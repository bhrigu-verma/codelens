"""Celery tasks package."""

from app.tasks.ingestion_tasks import trigger_analysis, analyze_repository, incremental_analysis
from app.tasks.analysis_tasks import (
    run_pr_review,
    refresh_embeddings,
    generate_architecture_doc,
    generate_commit_message,
)
from app.tasks.migration_tasks import run_migration
from app.tasks.monitoring_tasks import (
    health_check,
    scheduled_reanalysis,
    cleanup_old_jobs,
    snapshot_analytics,
)

__all__ = [
    "trigger_analysis",
    "analyze_repository",
    "incremental_analysis",
    "run_pr_review",
    "refresh_embeddings",
    "generate_architecture_doc",
    "generate_commit_message",
    "run_migration",
    "health_check",
    "scheduled_reanalysis",
    "cleanup_old_jobs",
    "snapshot_analytics",
]
