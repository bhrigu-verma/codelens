"""Repositories router — add, list, trigger analysis, get status."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import (
    AnalysisInProgressError,
    InsufficientPermissionsError,
    NotFoundError,
    RepositoryNotFoundError,
    DuplicateRepositoryError,
)
from app.core.security import decode_token
from app.repositories import OrgRepo, RepoRepo, JobRepo
from app.schemas import (
    JobResponse,
    RepoAddRequest,
    RepoResponse,
    RepoSummary,
    PaginatedResponse,
)
from app.tasks.ingestion_tasks import trigger_analysis

router = APIRouter()


def _get_current_user(authorization: str = Header(...)) -> dict:
    token = authorization.removeprefix("Bearer ").strip()
    return decode_token(token)


@router.post("", response_model=RepoResponse, status_code=201)
async def add_repository(
    body: RepoAddRequest,
    background_tasks: BackgroundTasks,
    user: dict = Depends(_get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Add a new repository and start analysis."""
    org_id = user["org"]
    repo_repo = RepoRepo(db)

    # Check for duplicate
    existing = await repo_repo.get_by_url(org_id, body.remote_url)
    if existing:
        raise DuplicateRepositoryError()

    # Derive name from URL
    name = body.name or body.remote_url.rstrip("/").split("/")[-1].removesuffix(".git")
    full_name = "/".join(body.remote_url.rstrip("/").split("/")[-2:]).removesuffix(".git")

    repo = await repo_repo.create(
        org_id=org_id,
        name=name,
        full_name=full_name,
        remote_url=body.remote_url,
        default_branch=body.default_branch,
        access_token=body.access_token,
    )

    # Queue analysis
    background_tasks.add_task(_kick_analysis, repo.id, org_id, user["sub"])

    return repo


async def _kick_analysis(repo_id: str, org_id: str, user_id: str) -> None:
    """Start Celery analysis task."""
    trigger_analysis.apply_async(
        kwargs={"repo_id": repo_id, "org_id": org_id, "user_id": user_id},
        queue="ingestion",
    )


@router.get("", response_model=list[RepoSummary])
async def list_repositories(
    user: dict = Depends(_get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List all repositories for the current organization."""
    repo_repo = RepoRepo(db)
    return await repo_repo.get_by_org(user["org"])


@router.get("/{repo_id}", response_model=RepoResponse)
async def get_repository(
    repo_id: str,
    user: dict = Depends(_get_current_user),
    db: AsyncSession = Depends(get_db),
):
    repo_repo = RepoRepo(db)
    repo = await repo_repo.get_by_id(repo_id)
    if not repo or repo.org_id != user["org"]:
        raise RepositoryNotFoundError()
    return repo


@router.delete("/{repo_id}", status_code=204)
async def delete_repository(
    repo_id: str,
    user: dict = Depends(_get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Soft-delete a repository and its indexed data."""
    repo_repo = RepoRepo(db)
    repo = await repo_repo.get_by_id(repo_id)
    if not repo or repo.org_id != user["org"]:
        raise RepositoryNotFoundError()

    await repo_repo.update(repo_id, is_active=False)
    # Fire and forget cleanup
    from app.services.analysis_service import delete_repository_data
    import asyncio
    asyncio.create_task(delete_repository_data(repo_id))
    return None


@router.post("/{repo_id}/reanalyze", response_model=JobResponse, status_code=202)
async def reanalyze_repository(
    repo_id: str,
    background_tasks: BackgroundTasks,
    user: dict = Depends(_get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Trigger a fresh analysis of a repository."""
    repo_repo = RepoRepo(db)
    job_repo = JobRepo(db)

    repo = await repo_repo.get_by_id(repo_id)
    if not repo or repo.org_id != user["org"]:
        raise RepositoryNotFoundError()

    # Check no active job
    active = await job_repo.get_active_job(repo_id)
    if active:
        raise AnalysisInProgressError()

    background_tasks.add_task(_kick_analysis, repo_id, user["org"], user["sub"])

    # Return placeholder job (created by task)
    from app.core.constants import JobStatus, JobType
    job = await job_repo.create(
        repo_id=repo_id,
        org_id=user["org"],
        triggered_by_id=user["sub"],
        job_type=JobType.FULL_ANALYSIS,
        status=JobStatus.QUEUED,
    )
    return job


@router.get("/{repo_id}/jobs", response_model=list[JobResponse])
async def list_jobs(
    repo_id: str,
    user: dict = Depends(_get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List analysis jobs for a repository."""
    repo_repo = RepoRepo(db)
    repo = await repo_repo.get_by_id(repo_id)
    if not repo or repo.org_id != user["org"]:
        raise RepositoryNotFoundError()

    job_repo = JobRepo(db)
    return await job_repo.list_for_repo(repo_id)
