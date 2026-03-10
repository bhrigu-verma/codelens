"""Qdrant vector database client with multi-level collections."""

from typing import Any

import structlog
from qdrant_client import AsyncQdrantClient
from qdrant_client.http.exceptions import UnexpectedResponse
from qdrant_client.http.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchValue,
    PointStruct,
    VectorParams,
)

from app.config import get_settings
from app.core.constants import ChunkLevel
from app.core.exceptions import VectorStoreError

logger = structlog.get_logger(__name__)

_client: AsyncQdrantClient | None = None

# Collection names for each indexing level
COLLECTIONS = {
    ChunkLevel.FUNCTION: "code_functions",
    ChunkLevel.CLASS: "code_classes",
    ChunkLevel.FILE: "code_files",
    ChunkLevel.ARCHITECTURE: "code_architecture",
}


def get_qdrant() -> AsyncQdrantClient:
    """Get the Qdrant async client singleton."""
    global _client
    if _client is None:
        settings = get_settings()
        _client = AsyncQdrantClient(
            host=settings.qdrant_host,
            port=settings.qdrant_port,
            api_key=settings.qdrant_api_key or None,
            timeout=30,
        )
    return _client


async def close_qdrant() -> None:
    """Close the Qdrant client."""
    global _client
    if _client:
        await _client.close()
        _client = None
    logger.info("qdrant_client_closed")


async def check_qdrant_connection() -> bool:
    """Health check for Qdrant."""
    try:
        client = get_qdrant()
        await client.get_collections()
        return True
    except Exception as e:
        logger.error("qdrant_health_check_failed", error=str(e))
        return False


async def setup_collections() -> None:
    """Create Qdrant collections if they don't exist."""
    settings = get_settings()
    client = get_qdrant()
    dim = settings.embedding_dimension

    for level, collection_name in COLLECTIONS.items():
        try:
            await client.get_collection(collection_name)
            logger.debug("qdrant_collection_exists", collection=collection_name)
        except (UnexpectedResponse, Exception):
            try:
                await client.create_collection(
                    collection_name=collection_name,
                    vectors_config=VectorParams(
                        size=dim,
                        distance=Distance.COSINE,
                        on_disk=True,
                    ),
                )
                logger.info("qdrant_collection_created", collection=collection_name)
            except Exception as e:
                logger.error("qdrant_collection_create_failed", collection=collection_name, error=str(e))
                raise VectorStoreError(f"Failed to create collection {collection_name}: {e}") from e


async def upsert_vectors(
    level: ChunkLevel,
    points: list[dict[str, Any]],
) -> None:
    """Upsert vectors into a collection.

    Each point must have: id (str), vector (list[float]), payload (dict).
    """
    collection = COLLECTIONS[level]
    client = get_qdrant()
    try:
        qdrant_points = [
            PointStruct(
                id=p["id"],
                vector=p["vector"],
                payload=p["payload"],
            )
            for p in points
        ]
        await client.upsert(collection_name=collection, points=qdrant_points)
    except Exception as e:
        logger.error("qdrant_upsert_failed", collection=collection, count=len(points), error=str(e))
        raise VectorStoreError(f"Vector upsert failed: {e}") from e


async def search_vectors(
    level: ChunkLevel,
    query_vector: list[float],
    org_id: str,
    repo_id: str | None = None,
    limit: int = 20,
    score_threshold: float = 0.5,
) -> list[dict[str, Any]]:
    """Search for similar vectors, filtered by org and optionally repo."""
    collection = COLLECTIONS[level]
    client = get_qdrant()

    must_conditions = [FieldCondition(key="org_id", match=MatchValue(value=org_id))]
    if repo_id:
        must_conditions.append(FieldCondition(key="repo_id", match=MatchValue(value=repo_id)))

    try:
        results = await client.search(
            collection_name=collection,
            query_vector=query_vector,
            query_filter=Filter(must=must_conditions),
            limit=limit,
            score_threshold=score_threshold,
            with_payload=True,
        )
        return [
            {"id": r.id, "score": r.score, "payload": r.payload}
            for r in results
        ]
    except Exception as e:
        logger.error("qdrant_search_failed", collection=collection, error=str(e))
        raise VectorStoreError(f"Vector search failed: {e}") from e


async def delete_repo_vectors(repo_id: str) -> None:
    """Delete all vectors for a repository across all collections."""
    client = get_qdrant()
    for collection in COLLECTIONS.values():
        try:
            await client.delete(
                collection_name=collection,
                points_selector=Filter(
                    must=[FieldCondition(key="repo_id", match=MatchValue(value=repo_id))]
                ),
            )
        except Exception as e:
            logger.error("qdrant_delete_failed", collection=collection, repo_id=repo_id, error=str(e))
