"""Redis connection pool and helper utilities."""

from collections.abc import AsyncGenerator
from typing import Any

import structlog
from redis.asyncio import Redis, ConnectionPool
from redis.asyncio.retry import Retry
from redis.backoff import ExponentialBackoff
from redis.exceptions import BusyLoadingError, ConnectionError, TimeoutError

from app.config import get_settings

logger = structlog.get_logger(__name__)

_pool: ConnectionPool | None = None
_client: Redis | None = None


def _get_pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        settings = get_settings()
        retry = Retry(
            ExponentialBackoff(cap=10, base=0.1),
            retries=3,
            supported_errors=(ConnectionError, TimeoutError, BusyLoadingError),
        )
        _pool = ConnectionPool.from_url(
            settings.redis_url,
            max_connections=20,
            decode_responses=True,
            retry=retry,
        )
    return _pool


def get_redis() -> Redis:
    """Get the shared Redis client (singleton)."""
    global _client
    if _client is None:
        _client = Redis(connection_pool=_get_pool())
    return _client


async def close_redis() -> None:
    """Close the Redis connection pool."""
    global _client, _pool
    if _client:
        await _client.aclose()
        _client = None
    if _pool:
        await _pool.aclose()
        _pool = None
    logger.info("redis_connection_closed")


async def check_redis_connection() -> bool:
    """Health check for Redis."""
    try:
        client = get_redis()
        return await client.ping()
    except Exception as e:
        logger.error("redis_health_check_failed", error=str(e))
        return False


# ─── Cache helpers ────────────────────────────────────────────────────────────

async def cache_set(key: str, value: str, ttl: int | None = None) -> None:
    """Set a cache key with optional TTL (seconds)."""
    client = get_redis()
    settings = get_settings()
    await client.set(key, value, ex=ttl or settings.redis_cache_ttl)


async def cache_get(key: str) -> str | None:
    """Get a cache key."""
    client = get_redis()
    return await client.get(key)


async def cache_delete(key: str) -> None:
    """Delete a cache key."""
    client = get_redis()
    await client.delete(key)


async def cache_delete_pattern(pattern: str) -> int:
    """Delete all keys matching a pattern. Returns count deleted."""
    client = get_redis()
    keys = await client.keys(pattern)
    if keys:
        return await client.delete(*keys)
    return 0


async def increment_counter(key: str, amount: int = 1, ttl: int | None = None) -> int:
    """Atomic increment counter. Returns new value."""
    client = get_redis()
    value = await client.incrby(key, amount)
    if ttl and value == amount:  # First increment — set TTL
        await client.expire(key, ttl)
    return value


async def publish_event(channel: str, message: str) -> None:
    """Publish a message to a Redis pub/sub channel."""
    client = get_redis()
    await client.publish(channel, message)
