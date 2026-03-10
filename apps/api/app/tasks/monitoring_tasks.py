"""Monitoring Celery tasks — scheduled health checks + re-analysis."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import structlog

from app.core.celery_app import celery_app

logger = structlog.get_logger()


@celery_app.task(
    name="monitoring.health_check",
    queue="monitoring",
    max_retries=1,
    acks_late=True,
)
def health_check() -> dict:
    """Ping all external services and log status."""

    async def _run() -> dict:
        from app.core.database import async_engine
        from app.core.redis import get_redis

        results: dict[str, bool] = {}

        # Postgres
        try:
            async with async_engine.connect() as conn:
                await conn.execute("SELECT 1")
            results["postgres"] = True
        except Exception:
            results["postgres"] = False

        # Redis
        try:
            client = get_redis()
            await client.ping()
            results["redis"] = True
        except Exception:
            results["redis"] = False

        logger.info("health_check", **results)
        return results

    return asyncio.get_event_loop().run_until_complete(_run())


@celery_app.task(
    name="monitoring.scheduled_reanalysis",
    queue="monitoring",
    acks_late=True,
)
def scheduled_reanalysis() -> str:
    """Find repos with stale analysis and trigger incremental re-analysis."""

    async def _run() -> str:
        from app.core.database import AsyncSessionLocal
        from app.repositories import RepoRepo
        from app.tasks.ingestion_tasks import trigger_analysis

        async with AsyncSessionLocal() as db:
            repo_repo = RepoRepo(db)
            # Repos analyzed >24 h ago with auto_reanalyze enabled
            stale_cutoff = datetime.now(UTC) - timedelta(hours=24)
            stale_repos = await repo_repo.get_stale_repos(stale_cutoff)
            for repo in stale_repos:
                trigger_analysis.apply_async(
                    kwargs={
                        "repo_id": str(repo.id),
                        "org_id": str(repo.org_id),
                        "user_id": "scheduler",
                    },
                    queue="ingestion",
                )
                logger.info("scheduled_reanalysis_triggered", repo_id=str(repo.id))

        return f"triggered:{len(stale_repos)}"

    return asyncio.get_event_loop().run_until_complete(_run())


@celery_app.task(
    name="monitoring.cleanup_old_jobs",
    queue="monitoring",
    acks_late=True,
)
def cleanup_old_jobs(days: int = 30) -> str:
    """Delete analysis job records older than N days."""

    async def _run() -> str:
        from app.core.database import AsyncSessionLocal
        from sqlalchemy import delete
        from app.models import AnalysisJob

        cutoff = datetime.now(UTC) - timedelta(days=days)
        async with AsyncSessionLocal() as db:
            result = await db.execute(
                delete(AnalysisJob).where(AnalysisJob.created_at < cutoff)
            )
            await db.commit()
            count = result.rowcount
        logger.info("cleanup_old_jobs", deleted=count, days=days)
        return f"deleted:{count}"

    return asyncio.get_event_loop().run_until_complete(_run())


@celery_app.task(
    name="monitoring.snapshot_analytics",
    queue="monitoring",
    acks_late=True,
)
def snapshot_analytics() -> str:
    """Compute daily analytics snapshots for each active organization."""

    async def _run() -> str:
        from app.core.database import AsyncSessionLocal
        from sqlalchemy import select, func
        from app.models import Organization, Repository, CodeFile, CodeIssue

        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(Organization).where(Organization.is_active == True)  # noqa: E712
            )
            orgs = list(result.scalars().all())

            for org in orgs:
                await _snapshot_org(db, org)

        return f"snapshotted:{len(orgs)}"

    return asyncio.get_event_loop().run_until_complete(_run())


async def _snapshot_org(db, org) -> None:
    from sqlalchemy import select, func
    from app.models import Repository, CodeFile, AnalyticsSnapshot

    total_repos_q = await db.execute(
        select(func.count()).where(
            Repository.org_id == org.id, Repository.is_active == True  # noqa
        )
    )
    total_repos = total_repos_q.scalar_one()

    snapshot = AnalyticsSnapshot(
        org_id=org.id,
        snapshot_date=datetime.now(UTC).date(),
        total_repositories=total_repos,
        snapshots_json={},
    )
    db.add(snapshot)
    await db.commit()
