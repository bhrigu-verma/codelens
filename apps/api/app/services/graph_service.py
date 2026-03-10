"""Neo4j graph service — build and query the code knowledge graph.

Node types: Repository, File, Function, Class, Module
Edge types: CALLS, IMPORTS, INHERITS, IMPLEMENTS, CONTAINS, DEPENDS_ON
"""

from __future__ import annotations

from typing import Any

import structlog

from app.core.neo4j import get_neo4j_session, run_query
from app.services.parser.tree_sitter_parser import ParsedFile

logger = structlog.get_logger(__name__)


# ─── Build Graph from Parsed Files ───────────────────────────────────────────

async def index_repository_graph(
    repo_id: str,
    org_id: str,
    repo_name: str,
    parsed_files: list[ParsedFile],
) -> dict[str, int]:
    """Build the code knowledge graph for a repository.

    Creates nodes for Repository, Files, Functions, Classes and
    edges for CALLS, IMPORTS, INHERITS relationships.

    Returns stats dict with counts.
    """
    stats = {
        "files": 0,
        "functions": 0,
        "classes": 0,
        "call_edges": 0,
        "import_edges": 0,
        "inherit_edges": 0,
    }

    async with get_neo4j_session() as session:
        # Upsert Repository node
        await session.run(
            """
            MERGE (r:Repository {id: $repo_id})
            SET r.name = $name, r.org_id = $org_id
            """,
            repo_id=repo_id, name=repo_name, org_id=org_id,
        )

        for pf in parsed_files:
            file_id = f"{repo_id}:{pf.file_path}"
            language = pf.language

            # File node
            await session.run(
                """
                MERGE (f:File {id: $file_id})
                SET f.path = $path,
                    f.language = $language,
                    f.repo_id = $repo_id,
                    f.content_hash = $hash
                MERGE (r:Repository {id: $repo_id})
                MERGE (r)-[:CONTAINS]->(f)
                """,
                file_id=file_id,
                path=pf.file_path,
                language=str(language),
                repo_id=repo_id,
                hash=pf.content_hash,
            )
            stats["files"] += 1

            # Function nodes
            for fn in pf.functions:
                fn_id = f"{repo_id}:{pf.file_path}:{fn['name']}:{fn.get('start_line', 0)}"
                await session.run(
                    """
                    MERGE (fn:Function {id: $fn_id})
                    SET fn.name = $name,
                        fn.file_path = $file_path,
                        fn.language = $language,
                        fn.repo_id = $repo_id,
                        fn.org_id = $org_id,
                        fn.start_line = $start_line,
                        fn.end_line = $end_line,
                        fn.body = $body,
                        fn.is_async = $is_async
                    MERGE (f:File {id: $file_id})
                    MERGE (f)-[:CONTAINS]->(fn)
                    """,
                    fn_id=fn_id,
                    name=fn["name"],
                    file_path=pf.file_path,
                    language=str(language),
                    repo_id=repo_id,
                    org_id=org_id,
                    start_line=fn.get("start_line", 0),
                    end_line=fn.get("end_line", 0),
                    body=fn.get("body", "")[:2000],  # Trim for graph storage
                    is_async=fn.get("is_async", False),
                    file_id=file_id,
                )
                stats["functions"] += 1

            # Class nodes
            for cls in pf.classes:
                cls_id = f"{repo_id}:{pf.file_path}:{cls['name']}"
                await session.run(
                    """
                    MERGE (c:Class {id: $cls_id})
                    SET c.name = $name,
                        c.file_path = $file_path,
                        c.language = $language,
                        c.repo_id = $repo_id,
                        c.is_abstract = $is_abstract
                    MERGE (f:File {id: $file_id})
                    MERGE (f)-[:CONTAINS]->(c)
                    """,
                    cls_id=cls_id,
                    name=cls["name"],
                    file_path=pf.file_path,
                    language=str(language),
                    repo_id=repo_id,
                    is_abstract=cls.get("is_abstract", False),
                    file_id=file_id,
                )
                stats["classes"] += 1

                # Inheritance edges
                for base in cls.get("base_classes", []):
                    await session.run(
                        """
                        MATCH (child:Class {id: $cls_id})
                        MERGE (parent:Class {name: $base_name, repo_id: $repo_id})
                        MERGE (child)-[:INHERITS]->(parent)
                        """,
                        cls_id=cls_id, base_name=base, repo_id=repo_id,
                    )
                    stats["inherit_edges"] += 1

    # Build CALLS edges (second pass — needs all functions indexed)
    await _build_call_edges(repo_id, parsed_files, stats)

    logger.info("graph_indexed", repo_id=repo_id, **stats)
    return stats


async def _build_call_edges(
    repo_id: str,
    parsed_files: list[ParsedFile],
    stats: dict,
) -> None:
    """Build CALLS edges by matching function call patterns in function bodies."""
    # Build name → id map for all known functions in this repo
    results = await run_query(
        "MATCH (fn:Function {repo_id: $repo_id}) RETURN fn.id AS id, fn.name AS name",
        {"repo_id": repo_id},
    )
    fn_name_to_id: dict[str, str] = {r["name"]: r["id"] for r in results}

    async with get_neo4j_session() as session:
        for pf in parsed_files:
            for fn in pf.functions:
                caller_id = f"{repo_id}:{pf.file_path}:{fn['name']}:{fn.get('start_line', 0)}"
                body = fn.get("body", "")

                # Find callees by looking for known function names in body
                for callee_name, callee_id in fn_name_to_id.items():
                    if callee_name == fn["name"]:
                        continue
                    if f"{callee_name}(" in body:
                        await session.run(
                            """
                            MATCH (caller:Function {id: $caller_id})
                            MATCH (callee:Function {id: $callee_id})
                            MERGE (caller)-[:CALLS]->(callee)
                            """,
                            caller_id=caller_id,
                            callee_id=callee_id,
                        )
                        stats["call_edges"] += 1


# ─── Graph Queries ────────────────────────────────────────────────────────────

async def get_call_graph(
    repo_id: str,
    entry_function: str | None = None,
    max_depth: int = 3,
    max_nodes: int = 100,
) -> dict[str, Any]:
    """Get call graph for visualization (nodes + edges for cytoscape.js)."""
    if entry_function:
        query = """
        MATCH path = (start:Function {repo_id: $repo_id, name: $fn_name})
            -[:CALLS*1..$depth]->(end:Function)
        WITH nodes(path) AS ns, relationships(path) AS rels
        UNWIND ns AS n
        WITH COLLECT(DISTINCT {id: n.id, name: n.name, file: n.file_path, type: 'function'}) AS nodes,
             rels
        UNWIND rels AS r
        RETURN nodes,
               COLLECT(DISTINCT {source: startNode(r).id, target: endNode(r).id, type: type(r)}) AS edges
        LIMIT $limit
        """
        results = await run_query(query, {
            "repo_id": repo_id, "fn_name": entry_function,
            "depth": max_depth, "limit": max_nodes,
        })
    else:
        query = """
        MATCH (caller:Function {repo_id: $repo_id})-[r:CALLS]->(callee:Function)
        WITH COLLECT(DISTINCT {id: caller.id, name: caller.name, file: caller.file_path, type: 'function'}) +
             COLLECT(DISTINCT {id: callee.id, name: callee.name, file: callee.file_path, type: 'function'}) AS nodes,
             COLLECT(DISTINCT {source: caller.id, target: callee.id, type: 'CALLS'}) AS edges
        RETURN nodes, edges
        LIMIT $limit
        """
        results = await run_query(query, {"repo_id": repo_id, "limit": max_nodes})

    if not results:
        return {"nodes": [], "edges": []}

    return {
        "nodes": results[0].get("nodes", []),
        "edges": results[0].get("edges", []),
    }


async def get_impact_analysis(
    repo_id: str,
    changed_functions: list[str],
) -> dict[str, Any]:
    """Find all functions affected by changes to the given functions."""
    query = """
    MATCH (changed:Function)
    WHERE changed.repo_id = $repo_id AND changed.name IN $changed_names
    MATCH (affected:Function)-[:CALLS*1..5]->(changed)
    RETURN COLLECT(DISTINCT {
        name: affected.name,
        file_path: affected.file_path,
        depth: length(shortestPath((affected)-[:CALLS*]->(changed)))
    }) AS affected_functions,
    COUNT(DISTINCT affected) AS affected_count
    """
    results = await run_query(query, {"repo_id": repo_id, "changed_names": changed_functions})
    if not results:
        return {"affected_functions": [], "affected_count": 0}
    return results[0]


async def get_dependency_graph(repo_id: str) -> dict[str, Any]:
    """Get module/file dependency graph."""
    query = """
    MATCH (f1:File {repo_id: $repo_id})-[r:IMPORTS]->(f2:File)
    RETURN COLLECT(DISTINCT {id: f1.id, path: f1.path, language: f1.language}) +
           COLLECT(DISTINCT {id: f2.id, path: f2.path, language: f2.language}) AS nodes,
           COLLECT(DISTINCT {source: f1.id, target: f2.id}) AS edges
    """
    results = await run_query(query, {"repo_id": repo_id})
    if not results:
        return {"nodes": [], "edges": []}
    return {"nodes": results[0].get("nodes", []), "edges": results[0].get("edges", [])}


async def delete_repo_graph(repo_id: str) -> None:
    """Delete all graph nodes and edges for a repository."""
    await run_query(
        """
        MATCH (n {repo_id: $repo_id})
        DETACH DELETE n
        """,
        {"repo_id": repo_id},
    )
    logger.info("repo_graph_deleted", repo_id=repo_id)
