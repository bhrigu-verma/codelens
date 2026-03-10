"""Neo4j async driver — code knowledge graph."""

import contextlib
from collections.abc import AsyncGenerator
from typing import Any

import structlog
from neo4j import AsyncDriver, AsyncGraphDatabase, AsyncSession
from neo4j.exceptions import ServiceUnavailable

from app.config import get_settings
from app.core.exceptions import GraphDBError

logger = structlog.get_logger(__name__)

_driver: AsyncDriver | None = None


def get_neo4j_driver() -> AsyncDriver:
    """Get the Neo4j async driver singleton."""
    global _driver
    if _driver is None:
        settings = get_settings()
        _driver = AsyncGraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_user, settings.neo4j_password),
            max_connection_pool_size=settings.neo4j_max_connection_pool_size,
            connection_timeout=10,
        )
    return _driver


@contextlib.asynccontextmanager
async def get_neo4j_session() -> AsyncGenerator[AsyncSession, None]:
    """Context manager yielding a Neo4j session."""
    driver = get_neo4j_driver()
    async with driver.session() as session:
        try:
            yield session
        except Exception as e:
            logger.error("neo4j_session_error", error=str(e))
            raise GraphDBError(f"Graph DB operation failed: {e}") from e


async def close_neo4j() -> None:
    """Close the Neo4j driver."""
    global _driver
    if _driver:
        await _driver.close()
        _driver = None
        logger.info("neo4j_driver_closed")


async def check_neo4j_connection() -> bool:
    """Health check for Neo4j."""
    try:
        driver = get_neo4j_driver()
        await driver.verify_connectivity()
        return True
    except (ServiceUnavailable, Exception) as e:
        logger.error("neo4j_health_check_failed", error=str(e))
        return False


async def run_query(
    query: str,
    parameters: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Execute a Cypher query and return results."""
    async with get_neo4j_session() as session:
        result = await session.run(query, parameters or {})
        return [record.data() async for record in result]


async def setup_neo4j_constraints() -> None:
    """Create Neo4j schema constraints (idempotent)."""
    constraints = [
        # Repository node constraint
        "CREATE CONSTRAINT repo_id IF NOT EXISTS FOR (r:Repository) REQUIRE r.id IS UNIQUE",
        "CREATE CONSTRAINT file_id IF NOT EXISTS FOR (f:File) REQUIRE f.id IS UNIQUE",
        "CREATE CONSTRAINT function_id IF NOT EXISTS FOR (fn:Function) REQUIRE fn.id IS UNIQUE",
        "CREATE CONSTRAINT class_id IF NOT EXISTS FOR (c:Class) REQUIRE c.id IS UNIQUE",
        "CREATE CONSTRAINT module_id IF NOT EXISTS FOR (m:Module) REQUIRE m.id IS UNIQUE",
        # Indexes for fast lookups
        "CREATE INDEX function_name IF NOT EXISTS FOR (fn:Function) ON (fn.name)",
        "CREATE INDEX file_path IF NOT EXISTS FOR (f:File) ON (f.file_path)",
        "CREATE INDEX function_repo IF NOT EXISTS FOR (fn:Function) ON (fn.repo_id)",
    ]
    async with get_neo4j_session() as session:
        for constraint in constraints:
            try:
                await session.run(constraint)
            except Exception as e:
                # Ignore if already exists
                if "already exists" not in str(e).lower():
                    logger.warning("neo4j_constraint_setup_warning", constraint=constraint, error=str(e))
    logger.info("neo4j_constraints_setup_complete")
