"""Analysis service — orchestrates parsing, indexing, embedding, graph building."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import structlog

from app.config import get_settings
from app.core.constants import AnalysisStatus, ChunkLevel, JobStatus, SKIP_DIRECTORIES
from app.core.database import get_db_session
from app.core.qdrant import upsert_vectors
from app.models import Repository, AnalysisJob, CodeFile, CodeFunction, CodeIssue
from app.repositories import RepoRepo, JobRepo, CodeFileRepo
from app.services.parser.tree_sitter_parser import parse_repository, ParsedFile
from app.services.parser.antipatterns import detect_antipatterns
from app.services.parser.metrics import compute_cognitive_complexity
from app.services.rag_service import embed_code, embed_batch, build_bm25_index
from app.services.graph_service import index_repository_graph, delete_repo_graph
from app.core.qdrant import delete_repo_vectors

logger = structlog.get_logger(__name__)


async def run_full_analysis(
    repo_id: str,
    org_id: str,
    job_id: str,
    repo_path: str,
    previous_hashes: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Full analysis pipeline for a repository.

    Steps:
    1. Parse all source files (tree-sitter)
    2. Detect antipatterns / code issues
    3. Embed code chunks → Qdrant
    4. Build BM25 index
    5. Build code graph → Neo4j
    6. Save metrics to PostgreSQL
    """
    summary: dict[str, Any] = {}
    repo_path_obj = Path(repo_path)

    async with get_db_session() as db:
        job_repo = JobRepo(db)
        repo_repo = RepoRepo(db)
        file_repo = CodeFileRepo(db)

        await _update_job(job_repo, job_id, JobStatus.RUNNING, 5, "Parsing source files")
        await _update_repo(repo_repo, repo_id, AnalysisStatus.INDEXING, 5)

        # ── Step 1: Parse ────────────────────────────────────────────────
        parsed_files = parse_repository(
            repo_path_obj,
            file_hashes=previous_hashes,
        )
        summary["files_parsed"] = len(parsed_files)
        logger.info("analysis_parsed", job=job_id, files=len(parsed_files))
        await _update_job(job_repo, job_id, JobStatus.RUNNING, 25, "Detecting code issues")
        await _update_repo(repo_repo, repo_id, AnalysisStatus.INDEXING, 25)

        # ── Step 2: Detect Issues + Save Files ───────────────────────────
        all_issues: list[dict] = []
        all_functions_db: list[dict] = []
        file_hashes_new: dict[str, str] = {}
        total_loc = 0
        total_sloc = 0
        language_counts: dict[str, int] = {}

        for pf in parsed_files:
            file_path_rel = str(Path(pf.file_path).relative_to(repo_path_obj))
            file_hashes_new[file_path_rel] = pf.content_hash
            lang_str = str(pf.language)
            language_counts[lang_str] = language_counts.get(lang_str, 0) + 1

            metrics = pf.metrics
            total_loc += metrics.get("loc", 0)
            total_sloc += metrics.get("sloc", 0)

            # Detect antipatterns
            issues = detect_antipatterns(
                source=pf.source,
                lang=pf.language,
                file_path=pf.file_path,
                functions=pf.functions,
                classes=pf.classes,
                file_metrics=metrics,
            )
            all_issues.extend(issues)

            # Upsert CodeFile record
            cf = await file_repo.upsert(
                repo_id=repo_id,
                file_path=pf.file_path,
                language=lang_str,
                content_hash=pf.content_hash,
                size_bytes=len(pf.source.encode()),
                loc=metrics.get("loc", 0),
                sloc=metrics.get("sloc", 0),
                function_count=len(pf.functions),
                class_count=len(pf.classes),
                import_count=len(pf.imports),
                avg_complexity=metrics.get("cyclomatic_complexity"),
                max_complexity=metrics.get("max_cyclomatic_complexity"),
                maintainability_index=metrics.get("maintainability_index"),
                issue_counts=_count_issues_by_severity(issues),
            )

            # Collect functions for bulk insert
            for fn in pf.functions:
                all_functions_db.append({
                    "id": str(uuid.uuid4()),
                    "file_id": cf.id,
                    "repo_id": repo_id,
                    "org_id": org_id,
                    "name": fn["name"],
                    "qualified_name": fn.get("qualified_name", fn["name"]),
                    "class_name": fn.get("class_name"),
                    "language": lang_str,
                    "start_line": fn.get("start_line", 0),
                    "end_line": fn.get("end_line", 0),
                    "body": fn.get("body", ""),
                    "docstring": fn.get("docstring"),
                    "parameters": fn.get("parameters", []),
                    "return_type": fn.get("return_type"),
                    "is_async": fn.get("is_async", False),
                    "is_method": fn.get("is_method", False),
                    "cyclomatic_complexity": None,
                    "cognitive_complexity": None,
                    "loc": fn.get("end_line", 0) - fn.get("start_line", 0) + 1,
                })

        # Bulk insert functions and issues
        issues_db = [{
            "id": str(uuid.uuid4()),
            "file_id": None,  # TODO: match back to file
            "repo_id": repo_id,
            "org_id": org_id,
            "issue_type": str(iss["type"]),
            "severity": str(iss["severity"]),
            "title": iss["title"],
            "description": iss["description"],
            "suggestion": iss.get("suggestion"),
            "line": iss.get("line"),
            "context": iss.get("context", {}),
        } for iss in all_issues]

        await _update_job(job_repo, job_id, JobStatus.RUNNING, 45, "Embedding code chunks")
        await _update_repo(repo_repo, repo_id, AnalysisStatus.EMBEDDING, 45)

        # ── Step 3: Embed → Qdrant ────────────────────────────────────────
        await _embed_and_index(parsed_files, org_id, repo_id)
        summary["vectors_indexed"] = len(all_functions_db)

        # Build BM25 index
        bm25_docs = [
            {
                "id": fn["id"],
                "name": fn["name"],
                "body": fn.get("body", ""),
                "file_path": fn.get("qualified_name", ""),
                "language": fn.get("language", ""),
            }
            for fn in all_functions_db
        ]
        build_bm25_index(repo_id, bm25_docs)

        await _update_job(job_repo, job_id, JobStatus.RUNNING, 70, "Building code graph")
        await _update_repo(repo_repo, repo_id, AnalysisStatus.BUILDING_GRAPH, 70)

        # ── Step 4: Graph → Neo4j ─────────────────────────────────────────
        repo = await repo_repo.get_by_id(repo_id)
        graph_stats = await index_repository_graph(
            repo_id=repo_id,
            org_id=org_id,
            repo_name=repo.name if repo else repo_id,
            parsed_files=parsed_files,
        )
        summary["graph"] = graph_stats

        await _update_job(job_repo, job_id, JobStatus.RUNNING, 90, "Saving metrics")

        # ── Step 5: Update Repo Aggregate Metrics ─────────────────────────
        primary_language = max(language_counts, key=language_counts.get) if language_counts else None
        all_cc = [
            m.get("cyclomatic_complexity", 0)
            for pf in parsed_files
            if (m := pf.metrics) and m.get("cyclomatic_complexity")
        ]
        avg_cc = sum(all_cc) / len(all_cc) if all_cc else 0.0

        await repo_repo.update(
            repo_id,
            status=AnalysisStatus.READY,
            analysis_progress=100,
            last_analyzed_at=datetime.now(UTC),
            file_count=len(parsed_files),
            total_loc=total_loc,
            primary_language=primary_language,
            languages=list(language_counts.keys()),
            avg_cyclomatic_complexity=round(avg_cc, 2),
            file_hashes=file_hashes_new,
            issue_count=_count_issues_by_severity(all_issues),
        )

        await job_repo.update(
            job_id,
            status=JobStatus.COMPLETED,
            progress=100,
            completed_at=datetime.now(UTC),
            result_summary=summary,
        )

    summary["status"] = "completed"
    logger.info("analysis_complete", job=job_id, **summary)
    return summary


async def _embed_and_index(
    parsed_files: list[ParsedFile],
    org_id: str,
    repo_id: str,
) -> None:
    """Embed all functions and index into Qdrant."""
    fn_points: list[dict] = []
    cls_points: list[dict] = []
    file_points: list[dict] = []

    for pf in parsed_files:
        file_text = pf.source[:4000]  # Truncate for file-level embedding
        file_vector = embed_code(file_text, context=pf.file_path)
        file_points.append({
            "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{repo_id}:{pf.file_path}")),
            "vector": file_vector,
            "payload": {
                "org_id": org_id,
                "repo_id": repo_id,
                "file_path": pf.file_path,
                "language": str(pf.language),
                "loc": pf.metrics.get("loc", 0),
            },
        })

        # Function-level embeddings
        texts = [fn.get("body", "") for fn in pf.functions]
        if texts:
            vectors = embed_batch(texts)
            for fn, vec in zip(pf.functions, vectors):
                fn_id = str(uuid.uuid5(
                    uuid.NAMESPACE_URL,
                    f"{repo_id}:{pf.file_path}:{fn['name']}:{fn.get('start_line', 0)}",
                ))
                fn_points.append({
                    "id": fn_id,
                    "vector": vec,
                    "payload": {
                        "org_id": org_id,
                        "repo_id": repo_id,
                        "file_path": pf.file_path,
                        "name": fn["name"],
                        "body": fn.get("body", "")[:1000],
                        "language": str(pf.language),
                        "start_line": fn.get("start_line", 0),
                    },
                })

        # Class-level embeddings
        for cls in pf.classes:
            cls_id = str(uuid.uuid5(
                uuid.NAMESPACE_URL, f"{repo_id}:{pf.file_path}:{cls['name']}"
            ))
            cls_vector = embed_code(cls.get("body", "")[:2000], context=cls["name"])
            cls_points.append({
                "id": cls_id,
                "vector": cls_vector,
                "payload": {
                    "org_id": org_id,
                    "repo_id": repo_id,
                    "file_path": pf.file_path,
                    "name": cls["name"],
                    "body": cls.get("body", "")[:1000],
                    "language": str(pf.language),
                    "methods": cls.get("methods", []),
                },
            })

    # Upsert all to Qdrant (in batches of 100)
    for i in range(0, len(fn_points), 100):
        await upsert_vectors(ChunkLevel.FUNCTION, fn_points[i:i + 100])
    for i in range(0, len(cls_points), 100):
        await upsert_vectors(ChunkLevel.CLASS, cls_points[i:i + 100])
    for i in range(0, len(file_points), 100):
        await upsert_vectors(ChunkLevel.FILE, file_points[i:i + 100])


async def delete_repository_data(repo_id: str) -> None:
    """Delete all indexed data for a repository."""
    await delete_repo_vectors(repo_id)
    await delete_repo_graph(repo_id)
    logger.info("repo_data_deleted", repo_id=repo_id)


def _count_issues_by_severity(issues: list[dict]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for issue in issues:
        sev = str(issue.get("severity", "info"))
        counts[sev] = counts.get(sev, 0) + 1
    return counts


async def _update_job(
    repo: JobRepo, job_id: str, status: str, progress: int, step: str
) -> None:
    await repo.update(job_id, status=status, progress=progress, current_step=step)


async def _update_repo(
    repo: RepoRepo, repo_id: str, status: str, progress: int
) -> None:
    await repo.update(repo_id, status=status, analysis_progress=progress)
