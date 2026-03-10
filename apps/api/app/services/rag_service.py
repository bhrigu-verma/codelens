"""Hybrid RAG pipeline: Vector + BM25 + Graph expansion → RRF fusion.

Pipeline:
1. Embed query (nomic-embed via HuggingFace)
2. Vector search in Qdrant (function + class + file levels)
3. BM25 keyword search over stored function bodies
4. Graph expansion via Neo4j (callers/callees)
5. Reciprocal Rank Fusion (RRF) to merge ranked lists
6. Build structured context for LLM prompt
"""

from __future__ import annotations

import time
from typing import Any

import structlog
from sentence_transformers import SentenceTransformer

from app.config import get_settings
from app.core.constants import ChunkLevel
from app.core.qdrant import search_vectors
from app.core.neo4j import run_query
from app.core.redis import cache_get, cache_set

logger = structlog.get_logger(__name__)

_embedding_model: SentenceTransformer | None = None

# BM25 in-memory index (repo_id → BM25Okapi)
_bm25_indexes: dict[str, Any] = {}
_bm25_corpus: dict[str, list[dict]] = {}  # repo_id → list of {id, name, body}


def _get_embedding_model() -> SentenceTransformer:
    global _embedding_model
    if _embedding_model is None:
        settings = get_settings()
        logger.info("loading_embedding_model", model=settings.embedding_model)
        _embedding_model = SentenceTransformer(settings.embedding_model, trust_remote_code=True)
    return _embedding_model


def embed_text(text: str) -> list[float]:
    """Embed a single text string."""
    model = _get_embedding_model()
    # nomic-embed requires task prefix
    prefixed = f"search_query: {text}"
    embedding = model.encode(prefixed, normalize_embeddings=True)
    return embedding.tolist()


def embed_code(code: str, context: str = "") -> list[float]:
    """Embed a code snippet with optional context."""
    model = _get_embedding_model()
    # Use code prefix for nomic-embed
    text = f"search_document: {context}\n{code}" if context else f"search_document: {code}"
    embedding = model.encode(text, normalize_embeddings=True)
    return embedding.tolist()


def embed_batch(texts: list[str], is_query: bool = False) -> list[list[float]]:
    """Batch embed multiple texts efficiently."""
    model = _get_embedding_model()
    prefix = "search_query: " if is_query else "search_document: "
    prefixed = [f"{prefix}{t}" for t in texts]
    embeddings = model.encode(prefixed, normalize_embeddings=True, batch_size=64, show_progress_bar=False)
    return [e.tolist() for e in embeddings]


# ─── BM25 ─────────────────────────────────────────────────────────────────────

def build_bm25_index(repo_id: str, documents: list[dict]) -> None:
    """Build/rebuild BM25 index for a repository.

    Each document should have: id, name, body, file_path.
    """
    try:
        from rank_bm25 import BM25Okapi

        corpus_tokens = [_tokenize(d.get("body", "") + " " + d.get("name", "")) for d in documents]
        _bm25_indexes[repo_id] = BM25Okapi(corpus_tokens)
        _bm25_corpus[repo_id] = documents
        logger.info("bm25_index_built", repo_id=repo_id, docs=len(documents))
    except ImportError:
        logger.warning("rank_bm25_not_installed")


def bm25_search(repo_id: str, query: str, top_k: int = 20) -> list[dict]:
    """BM25 keyword search over a repository's code corpus."""
    if repo_id not in _bm25_indexes:
        return []
    try:
        query_tokens = _tokenize(query)
        scores = _bm25_indexes[repo_id].get_scores(query_tokens)
        corpus = _bm25_corpus[repo_id]
        ranked = sorted(
            [(corpus[i], float(scores[i])) for i in range(len(corpus))],
            key=lambda x: x[1],
            reverse=True,
        )[:top_k]
        return [{"document": doc, "score": score} for doc, score in ranked if score > 0]
    except Exception as e:
        logger.warning("bm25_search_failed", error=str(e))
        return []


def _tokenize(text: str) -> list[str]:
    """Simple tokenizer: lowercase + split on non-alphanumeric."""
    import re
    tokens = re.split(r"[^a-zA-Z0-9_]", text.lower())
    return [t for t in tokens if len(t) > 1]


# ─── Graph Expansion ──────────────────────────────────────────────────────────

async def expand_via_graph(
    repo_id: str,
    function_names: list[str],
    depth: int = 1,
) -> list[dict]:
    """Expand a set of functions to their callers/callees via Neo4j."""
    if not function_names:
        return []
    try:
        query = """
        MATCH (fn:Function)
        WHERE fn.repo_id = $repo_id AND fn.name IN $names
        OPTIONAL MATCH (fn)-[:CALLS]->(callee:Function)
        OPTIONAL MATCH (caller:Function)-[:CALLS]->(fn)
        RETURN fn.name AS name,
               fn.file_path AS file_path,
               fn.body AS body,
               collect(DISTINCT callee.name) AS callees,
               collect(DISTINCT caller.name) AS callers
        LIMIT 30
        """
        results = await run_query(query, {"repo_id": repo_id, "names": function_names})
        return results
    except Exception as e:
        logger.warning("graph_expansion_failed", error=str(e))
        return []


# ─── RRF Fusion ───────────────────────────────────────────────────────────────

def rrf_fusion(
    ranked_lists: list[list[dict]],
    id_key: str = "id",
    k: int = 60,
) -> list[dict]:
    """Reciprocal Rank Fusion over multiple ranked result lists.

    Each result dict must have an `id_key` field for deduplication.
    Returns merged list sorted by fused score descending.
    """
    scores: dict[str, float] = {}
    items: dict[str, dict] = {}

    for ranked in ranked_lists:
        for rank, item in enumerate(ranked, start=1):
            doc_id = str(item.get(id_key, item.get("document", {}).get("id", f"unknown_{rank}")))
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank)
            items[doc_id] = item

    return sorted(
        [{"item": items[doc_id], "rrf_score": score} for doc_id, score in scores.items()],
        key=lambda x: x["rrf_score"],
        reverse=True,
    )


# ─── Main Retrieval Pipeline ──────────────────────────────────────────────────

async def retrieve(
    query: str,
    org_id: str,
    repo_id: str,
    top_k: int = 20,
    use_graph: bool = True,
) -> tuple[list[dict], dict]:
    """Full hybrid retrieval: vector + BM25 + graph → RRF.

    Returns (context_chunks, metadata).
    """
    t_start = time.monotonic()
    metadata: dict[str, Any] = {}

    # 1. Embed query
    query_vector = embed_text(query)
    metadata["embedding_ms"] = round((time.monotonic() - t_start) * 1000)

    t_search = time.monotonic()
    # 2. Vector search across levels
    vector_results_fn = await search_vectors(
        ChunkLevel.FUNCTION, query_vector, org_id, repo_id, limit=top_k
    )
    vector_results_cls = await search_vectors(
        ChunkLevel.CLASS, query_vector, org_id, repo_id, limit=top_k // 2
    )
    vector_results_file = await search_vectors(
        ChunkLevel.FILE, query_vector, org_id, repo_id, limit=top_k // 4
    )
    metadata["vector_ms"] = round((time.monotonic() - t_search) * 1000)

    # 3. BM25 keyword search
    t_bm25 = time.monotonic()
    bm25_results = bm25_search(repo_id, query, top_k=top_k)
    metadata["bm25_ms"] = round((time.monotonic() - t_bm25) * 1000)

    # 4. Normalize into unified format
    def normalize_vector(r: dict) -> dict:
        p = r.get("payload", {})
        return {
            "id": str(r.get("id")),
            "name": p.get("name", ""),
            "body": p.get("body", ""),
            "file_path": p.get("file_path", ""),
            "language": p.get("language", ""),
            "source": "vector",
            "score": r.get("score", 0.0),
        }

    def normalize_bm25(r: dict) -> dict:
        doc = r.get("document", {})
        return {
            "id": str(doc.get("id", "")),
            "name": doc.get("name", ""),
            "body": doc.get("body", ""),
            "file_path": doc.get("file_path", ""),
            "language": doc.get("language", ""),
            "source": "bm25",
            "score": r.get("score", 0.0),
        }

    all_vector = (
        [normalize_vector(r) for r in vector_results_fn]
        + [normalize_vector(r) for r in vector_results_cls]
        + [normalize_vector(r) for r in vector_results_file]
    )
    all_bm25 = [normalize_bm25(r) for r in bm25_results]

    # 5. RRF fusion
    fused = rrf_fusion([all_vector, all_bm25], id_key="id")[:top_k]
    top_chunks = [f["item"] for f in fused]

    # 6. Graph expansion (optional)
    if use_graph and top_chunks:
        t_graph = time.monotonic()
        top_fn_names = [c["name"] for c in top_chunks[:5] if c.get("name")]
        graph_results = await expand_via_graph(repo_id, top_fn_names)
        metadata["graph_ms"] = round((time.monotonic() - t_graph) * 1000)

        # Add graph neighbors not already in results
        existing_ids = {c["id"] for c in top_chunks}
        for gr in graph_results:
            gr_id = gr.get("name", "")
            if gr_id not in existing_ids:
                top_chunks.append({
                    "id": gr_id,
                    "name": gr.get("name", ""),
                    "body": gr.get("body", ""),
                    "file_path": gr.get("file_path", ""),
                    "language": "",
                    "source": "graph",
                    "score": 0.3,  # Boost graph results moderately
                })

    metadata["total_ms"] = round((time.monotonic() - t_start) * 1000)
    metadata["chunk_count"] = len(top_chunks)
    metadata["sources"] = {
        "vector": len(all_vector),
        "bm25": len(all_bm25),
        "graph": len(top_chunks) - min(len(all_vector), top_k) if use_graph else 0,
    }

    return top_chunks, metadata


def build_prompt_context(chunks: list[dict], max_chars: int = 24000) -> str:
    """Convert retrieval results into a formatted prompt context string."""
    parts: list[str] = []
    total_chars = 0

    for chunk in chunks:
        file_path = chunk.get("file_path", "unknown")
        name = chunk.get("name", "")
        language = chunk.get("language", "")
        body = chunk.get("body", "")

        section = f"### {file_path} — `{name}`\n```{language}\n{body}\n```\n"
        if total_chars + len(section) > max_chars:
            break
        parts.append(section)
        total_chars += len(section)

    return "\n".join(parts)
