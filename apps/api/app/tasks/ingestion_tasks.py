"""Ingestion Celery tasks — clone repos, pull updates, queue analysis."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import structlog
from celery import Task

from app.core.celery_app import celery_app
from app.core.constants import JobStatus, JobType

logger = structlog.get_logger()


class AnalysisBaseTask(Task):
    """Base task with DB session and job repo."""

    abstract = True
    _db_session = None

    async def _get_db(self):
        from app.core.database import AsyncSessionLocal
        if self._db_session is None:
            self._db_session = AsyncSessionLocal()
        return self._db_session

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        logger.error("task_failed", task_id=task_id, exc=str(exc))


@celery_app.task(
    bind=True,
    name="ingestion.trigger_analysis",
    queue="ingestion",
    max_retries=3,
    default_retry_delay=60,
    acks_late=True,
)
def trigger_analysis(self, repo_id: str, org_id: str, user_id: str) -> str:
    """Clone repo to temp dir and fire analysis tasks."""
    import asyncio

    async def _run():
        from app.core.database import AsyncSessionLocal
        from app.repositories import RepoRepo, JobRepo
        from app.core.constants import JobStatus, JobType

        async with AsyncSessionLocal() as db:
            repo_repo = RepoRepo(db)
            job_repo = JobRepo(db)

            repo = await repo_repo.get_by_id(repo_id)
            if not repo:
                logger.error("repo_not_found", repo_id=repo_id)
                return

            # Create or update the analysis job
            job = await job_repo.create(
                repo_id=repo_id,
                org_id=org_id,
                triggered_by_id=user_id,
                job_type=JobType.FULL_ANALYSIS,
                status=JobStatus.PENDING,
            )
            await job_repo.update_status(job.id, JobStatus.RUNNING)

            try:
                clone_dir = _clone_or_pull(
                    remote_url=repo.remote_url,
                    access_token=repo.access_token,
                    repo_id=repo_id,
                )
                # Chain analysis task
                analyze_repository.apply_async(
                    kwargs={
                        "repo_id": repo_id,
                        "org_id": org_id,
                        "job_id": str(job.id),
                        "clone_dir": clone_dir,
                    },
                    queue="analysis",
                )
            except Exception as exc:
                await job_repo.update_status(job.id, JobStatus.FAILED, error=str(exc))
                raise

    asyncio.get_event_loop().run_until_complete(_run())
    return f"queued:{repo_id}"


@celery_app.task(
    bind=True,
    name="ingestion.analyze_repository",
    queue="analysis",
    max_retries=1,
    soft_time_limit=3600,
    time_limit=4000,
    acks_late=True,
)
def analyze_repository(
    self,
    repo_id: str,
    org_id: str,
    job_id: str,
    clone_dir: str,
) -> str:
    """Run full AST parse + indexing on a cloned repository."""
    import asyncio

    async def _run():
        from app.core.database import AsyncSessionLocal
        from app.repositories import JobRepo
        from app.services.analysis_service import run_full_analysis

        async with AsyncSessionLocal() as db:
            job_repo = JobRepo(db)
            try:
                await run_full_analysis(
                    repo_id=repo_id,
                    org_id=org_id,
                    job_id=job_id,
                    clone_dir=clone_dir,
                    db=db,
                )
                await job_repo.update_status(job_id, JobStatus.COMPLETED)
            except Exception as exc:
                logger.exception("analysis_failed", repo_id=repo_id, exc=str(exc))
                await job_repo.update_status(job_id, JobStatus.FAILED, error=str(exc))
                raise

    asyncio.get_event_loop().run_until_complete(_run())
    return f"analyzed:{repo_id}"


@celery_app.task(
    bind=True,
    name="ingestion.incremental_analysis",
    queue="analysis",
    max_retries=2,
    acks_late=True,
)
def incremental_analysis(self, repo_id: str, org_id: str, commit_sha: str) -> str:
    """Run incremental analysis for changed files only."""
    import asyncio

    async def _run():
        from app.core.database import AsyncSessionLocal
        from app.repositories import RepoRepo, JobRepo
        from app.services.analysis_service import run_incremental_analysis

        async with AsyncSessionLocal() as db:
            repo_repo = RepoRepo(db)
            job_repo = JobRepo(db)

            repo = await repo_repo.get_by_id(repo_id)
            if not repo:
                return

            job = await job_repo.create(
                repo_id=repo_id,
                org_id=org_id,
                triggered_by_id="system",
                job_type=JobType.INCREMENTAL,
                status=JobStatus.RUNNING,
            )
            try:
                clone_dir = _get_existing_clone(repo_id)
                if not clone_dir:
                    # Fall back to full analysis
                    trigger_analysis.apply_async(
                        kwargs={"repo_id": repo_id, "org_id": org_id, "user_id": "system"},
                        queue="ingestion",
                    )
                    return

                await run_incremental_analysis(
                    repo_id=repo_id,
                    org_id=org_id,
                    job_id=str(job.id),
                    clone_dir=clone_dir,
                    commit_sha=commit_sha,
                    db=db,
                )
                await job_repo.update_status(job.id, JobStatus.COMPLETED)
            except Exception as exc:
                await job_repo.update_status(job.id, JobStatus.FAILED, error=str(exc))
                raise

    asyncio.get_event_loop().run_until_complete(_run())
    return f"incremental:{repo_id}@{commit_sha}"


# ─── Helpers ─────────────────────────────────────────────────────────────────

_CLONE_BASE = Path(tempfile.gettempdir()) / "codelens_clones"


def _clone_or_pull(remote_url: str, access_token: str | None, repo_id: str) -> str:
    """Clone or update repo; returns local path."""
    import git

    target = _CLONE_BASE / repo_id
    target.mkdir(parents=True, exist_ok=True)

    # Inject token for private repos
    if access_token:
        from urllib.parse import urlparse, urlunparse
        p = urlparse(remote_url)
        authed_url = urlunparse(p._replace(netloc=f"x-access-token:{access_token}@{p.netloc}"))
    else:
        authed_url = remote_url

    git_dir = target / ".git"
    if git_dir.exists():
        logger.info("pulling_existing_clone", repo_id=repo_id)
        repo = git.Repo(str(target))
        repo.remotes.origin.pull()
    else:
        logger.info("cloning_repo", repo_id=repo_id)
        git.Repo.clone_from(authed_url, str(target), depth=50)

    return str(target)


def _get_existing_clone(repo_id: str) -> str | None:
    target = _CLONE_BASE / repo_id
    if (target / ".git").exists():
        return str(target)
    return None
