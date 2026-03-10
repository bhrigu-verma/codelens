"""FastAPI application factory with full lifespan management."""

import time
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import get_settings
from app.core.database import check_db_connection, close_db
from app.core.exceptions import CodeLensError
from app.core.neo4j import (
    check_neo4j_connection,
    close_neo4j,
    setup_neo4j_constraints,
)
from app.core.qdrant import (
    check_qdrant_connection,
    close_qdrant,
    setup_collections,
)
from app.core.redis import check_redis_connection, close_redis
from app.core.storage import ensure_bucket_exists

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Startup and shutdown lifecycle management."""
    settings = get_settings()
    logger.info("codelens_api_starting", environment=settings.environment)

    # ─── Startup ──────────────────────────────────────────────────────
    # Database
    db_ok = await check_db_connection()
    if not db_ok:
        logger.warning("database_not_ready_at_startup")

    # Redis
    redis_ok = await check_redis_connection()
    if not redis_ok:
        logger.warning("redis_not_ready_at_startup")

    # Neo4j
    neo4j_ok = await check_neo4j_connection()
    if neo4j_ok:
        await setup_neo4j_constraints()
    else:
        logger.warning("neo4j_not_ready_at_startup")

    # Qdrant
    qdrant_ok = await check_qdrant_connection()
    if qdrant_ok:
        await setup_collections()
    else:
        logger.warning("qdrant_not_ready_at_startup")

    # MinIO
    try:
        await ensure_bucket_exists()
    except Exception as e:
        logger.warning("minio_not_ready_at_startup", error=str(e))

    logger.info(
        "codelens_api_started",
        db=db_ok,
        redis=redis_ok,
        neo4j=neo4j_ok,
        qdrant=qdrant_ok,
    )

    yield

    # ─── Shutdown ─────────────────────────────────────────────────────
    logger.info("codelens_api_shutting_down")
    await close_db()
    await close_redis()
    await close_neo4j()
    await close_qdrant()
    logger.info("codelens_api_shutdown_complete")


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Log every request with timing."""

    async def dispatch(self, request: Request, call_next):
        start = time.monotonic()
        response = await call_next(request)
        duration_ms = round((time.monotonic() - start) * 1000, 2)
        logger.info(
            "http_request",
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            duration_ms=duration_ms,
            ip=request.client.host if request.client else None,
        )
        response.headers["X-Response-Time"] = f"{duration_ms}ms"
        return response


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="CodeLens API",
        description="AI-powered codebase intelligence — analysis, Q&A, migration, PR review",
        version="1.0.0",
        docs_url="/docs" if not settings.is_production else None,
        redoc_url="/redoc" if not settings.is_production else None,
        openapi_url="/openapi.json" if not settings.is_production else None,
        lifespan=lifespan,
    )

    # ─── Middleware ────────────────────────────────────────────────────
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Response-Time", "X-Request-ID"],
    )
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(RequestLoggingMiddleware)

    # ─── Global exception handlers ────────────────────────────────────
    @app.exception_handler(CodeLensError)
    async def codelens_error_handler(request: Request, exc: CodeLensError):
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": exc.to_dict()},
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception):
        logger.error(
            "unhandled_exception",
            path=request.url.path,
            error=type(exc).__name__,
            message=str(exc),
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"error": {"code": "internal_error", "message": "An unexpected error occurred"}},
        )

    # ─── Health endpoint ──────────────────────────────────────────────
    @app.get("/health", tags=["system"])
    async def health():
        return {"status": "ok", "service": "codelens-api"}

    @app.get("/health/full", tags=["system"])
    async def health_full():
        db = await check_db_connection()
        redis = await check_redis_connection()
        neo4j = await check_neo4j_connection()
        qdrant = await check_qdrant_connection()
        all_ok = all([db, redis, neo4j, qdrant])
        return JSONResponse(
            status_code=status.HTTP_200_OK if all_ok else status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "ok" if all_ok else "degraded",
                "services": {
                    "database": db,
                    "redis": redis,
                    "neo4j": neo4j,
                    "qdrant": qdrant,
                },
            },
        )

    # ─── Routers ──────────────────────────────────────────────────────
    from app.routers import (
        auth_router,
        repos_router,
        analysis_router,
        qa_router,
        migration_router,
        review_router,
        metrics_router,
        users_router,
        orgs_router,
        billing_router,
        webhook_router,
        jobs_router,
    )

    prefix = "/api/v1"
    app.include_router(auth_router.router, prefix=f"{prefix}/auth", tags=["auth"])
    app.include_router(users_router.router, prefix=f"{prefix}/users", tags=["users"])
    app.include_router(orgs_router.router, prefix=f"{prefix}/orgs", tags=["orgs"])
    app.include_router(repos_router.router, prefix=f"{prefix}/repos", tags=["repos"])
    app.include_router(analysis_router.router, prefix=f"{prefix}/analysis", tags=["analysis"])
    app.include_router(qa_router.router, prefix=f"{prefix}/qa", tags=["qa"])
    app.include_router(migration_router.router, prefix=f"{prefix}/migration", tags=["migration"])
    app.include_router(review_router.router, prefix=f"{prefix}/review", tags=["review"])
    app.include_router(metrics_router.router, prefix=f"{prefix}/metrics", tags=["metrics"])
    app.include_router(billing_router.router, prefix=f"{prefix}/billing", tags=["billing"])
    app.include_router(webhook_router.router, prefix=f"{prefix}/webhooks", tags=["webhooks"])
    app.include_router(jobs_router.router, prefix=f"{prefix}/jobs", tags=["jobs"])

    return app


app = create_app()
