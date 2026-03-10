"""Migration Celery tasks — run AI-assisted code migrations."""

from __future__ import annotations

import asyncio

import structlog

from app.core.celery_app import celery_app

logger = structlog.get_logger()


@celery_app.task(
    bind=True,
    name="migration.run_migration",
    queue="migration",
    max_retries=1,
    soft_time_limit=1800,
    time_limit=2000,
    acks_late=True,
)
def run_migration(
    self,
    migration_id: str,
    repo_id: str,
    org_id: str,
    migration_type: str,
    target_files: list[str],
    options: dict,
) -> str:
    """Perform AI migration and store per-file diffs."""

    async def _run():
        from app.core.database import AsyncSessionLocal
        from app.repositories import MigrationRepo, RepoRepo
        from app.services.ai_service import generate_file_migration
        from app.tasks.ingestion_tasks import _get_existing_clone, _clone_or_pull

        async with AsyncSessionLocal() as db:
            migration_repo = MigrationRepo(db)
            repo_repo = RepoRepo(db)

            await migration_repo.update(migration_id, status="running")

            repo = await repo_repo.get_by_id(repo_id)
            if not repo:
                await migration_repo.update(migration_id, status="failed", error="Repo not found")
                return

            clone_dir = _get_existing_clone(repo_id) or _clone_or_pull(
                repo.remote_url, repo.access_token, repo_id
            )

            from pathlib import Path
            diffs = []
            errors = []
            total = len(target_files)

            for idx, relative_path in enumerate(target_files, 1):
                file_path = Path(clone_dir) / relative_path
                if not file_path.exists():
                    errors.append(f"File not found: {relative_path}")
                    continue

                original = file_path.read_text(errors="replace")
                try:
                    migrated, explanation = await generate_file_migration(
                        original_code=original,
                        migration_type=migration_type,
                        file_path=relative_path,
                        options=options,
                    )
                    diffs.append({
                        "file_path": relative_path,
                        "original": original,
                        "migrated": migrated,
                        "explanation": explanation,
                        "status": "ready",
                    })
                except Exception as exc:
                    errors.append(f"{relative_path}: {exc}")
                    logger.warning("migration_file_error", path=relative_path, exc=str(exc))

                # Update progress
                progress = int((idx / total) * 100)
                await migration_repo.update(migration_id, progress=progress)

            final_status = "completed" if not errors else "partial"
            await migration_repo.update(
                migration_id,
                status=final_status,
                file_diffs=diffs,
                errors=errors,
                progress=100,
            )

    asyncio.get_event_loop().run_until_complete(_run())
    return f"migration:{migration_id}"
