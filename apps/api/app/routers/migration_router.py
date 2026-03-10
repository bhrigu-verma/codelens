"""Migration router — start and track code migrations."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import RepositoryNotFoundError, NotFoundError
from app.core.security import decode_token
from app.repositories import RepoRepo, MigrationRepo
from app.schemas import (
    FileDiffResponse,
    MigrationJobResponse,
    MigrationStartRequest,
)
from app.tasks.migration_tasks import run_migration

router = APIRouter()


def _auth(authorization: str = Header(...)) -> dict:
    return decode_token(authorization.removeprefix("Bearer ").strip())


@router.post("/{repo_id}", response_model=MigrationJobResponse, status_code=202)
async def start_migration(
    repo_id: str,
    body: MigrationStartRequest,
    background_tasks: BackgroundTasks,
    user: dict = Depends(_auth),
    db: AsyncSession = Depends(get_db),
):
    """Start a code migration job."""
    repo_repo = RepoRepo(db)
    repo = await repo_repo.get_by_id(repo_id)
    if not repo or repo.org_id != user["org"]:
        raise RepositoryNotFoundError()

    migration_repo = MigrationRepo(db)
    job = await migration_repo.create(
        repo_id=repo_id,
        org_id=user["org"],
        user_id=user["sub"],
        migration_type=body.migration_type,
        target_files=body.target_files,
        options=body.options,
    )

    background_tasks.add_task(
        _kick_migration, str(job.id), repo_id, user["org"],
        body.migration_type, body.target_files, body.options,
    )

    return job


async def _kick_migration(
    migration_id: str,
    repo_id: str,
    org_id: str,
    migration_type: str,
    target_files: list,
    options: dict,
) -> None:
    run_migration.apply_async(
        kwargs={
            "migration_id": migration_id,
            "repo_id": repo_id,
            "org_id": org_id,
            "migration_type": migration_type,
            "target_files": target_files,
            "options": options,
        },
        queue="migration",
    )


@router.get("/{repo_id}", response_model=list[MigrationJobResponse])
async def list_migrations(
    repo_id: str,
    user: dict = Depends(_auth),
    db: AsyncSession = Depends(get_db),
):
    """List migration jobs for a repository."""
    repo_repo = RepoRepo(db)
    repo = await repo_repo.get_by_id(repo_id)
    if not repo or repo.org_id != user["org"]:
        raise RepositoryNotFoundError()

    migration_repo = MigrationRepo(db)
    return await migration_repo.list_for_repo(repo_id)


@router.get("/{repo_id}/{migration_id}", response_model=MigrationJobResponse)
async def get_migration(
    repo_id: str,
    migration_id: str,
    user: dict = Depends(_auth),
    db: AsyncSession = Depends(get_db),
):
    """Get a specific migration job."""
    migration_repo = MigrationRepo(db)
    job = await migration_repo.get_by_id(migration_id)
    if not job or job.repo_id != repo_id:
        raise NotFoundError("Migration job not found")
    return job


@router.get("/{repo_id}/{migration_id}/diffs", response_model=list[FileDiffResponse])
async def get_migration_diffs(
    repo_id: str,
    migration_id: str,
    user: dict = Depends(_auth),
    db: AsyncSession = Depends(get_db),
):
    """Get per-file diffs for a migration."""
    migration_repo = MigrationRepo(db)
    job = await migration_repo.get_by_id(migration_id)
    if not job or job.repo_id != repo_id:
        raise NotFoundError("Migration job not found")
    return job.file_diffs


@router.post("/{repo_id}/{migration_id}/accept", status_code=200)
async def accept_migration(
    repo_id: str,
    migration_id: str,
    user: dict = Depends(_auth),
    db: AsyncSession = Depends(get_db),
):
    """Mark all migration diffs as accepted."""
    migration_repo = MigrationRepo(db)
    job = await migration_repo.get_by_id(migration_id)
    if not job or job.repo_id != repo_id:
        raise NotFoundError("Migration job not found")
    await migration_repo.update(migration_id, status="accepted")
    return {"message": "Migration accepted"}
