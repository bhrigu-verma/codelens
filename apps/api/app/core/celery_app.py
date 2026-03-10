"""Celery application factory with 4 task queues."""

from celery import Celery
from celery.signals import task_failure, task_success
from kombu import Exchange, Queue

import structlog

from app.config import get_settings

logger = structlog.get_logger(__name__)


def create_celery_app() -> Celery:
    settings = get_settings()

    app = Celery(
        "codelens",
        broker=settings.celery_broker_url,
        backend=settings.celery_result_backend,
        include=[
            "app.tasks.ingestion_tasks",
            "app.tasks.analysis_tasks",
            "app.tasks.migration_tasks",
            "app.tasks.monitoring_tasks",
        ],
    )

    # ─── Queues ────────────────────────────────────────────────────────
    default_exchange = Exchange("default", type="direct")
    ingestion_exchange = Exchange("ingestion", type="direct")
    analysis_exchange = Exchange("analysis", type="direct")
    migration_exchange = Exchange("migration", type="direct")
    monitoring_exchange = Exchange("monitoring", type="direct")

    app.conf.task_queues = (
        Queue("default", default_exchange, routing_key="default"),
        Queue("ingestion", ingestion_exchange, routing_key="ingestion"),
        Queue("analysis", analysis_exchange, routing_key="analysis"),
        Queue("migration", migration_exchange, routing_key="migration"),
        Queue("monitoring", monitoring_exchange, routing_key="monitoring"),
    )
    app.conf.task_default_queue = "default"
    app.conf.task_default_exchange = "default"
    app.conf.task_default_routing_key = "default"

    # ─── Serialization ────────────────────────────────────────────────
    app.conf.task_serializer = "json"
    app.conf.result_serializer = "json"
    app.conf.accept_content = ["json"]

    # ─── Behavior ─────────────────────────────────────────────────────
    app.conf.task_acks_late = True                # Ack after task completes
    app.conf.task_reject_on_worker_lost = True    # Requeue if worker dies
    app.conf.worker_prefetch_multiplier = 1       # One task at a time per worker
    app.conf.task_track_started = True
    app.conf.result_expires = 86400               # Results expire after 1 day
    app.conf.task_soft_time_limit = 1800          # 30 min soft limit
    app.conf.task_time_limit = 2100               # 35 min hard limit

    # ─── Dead Letter Queue ────────────────────────────────────────────
    app.conf.task_routes = {
        "app.tasks.ingestion_tasks.*": {"queue": "ingestion"},
        "app.tasks.analysis_tasks.*": {"queue": "analysis"},
        "app.tasks.migration_tasks.*": {"queue": "migration"},
        "app.tasks.monitoring_tasks.*": {"queue": "monitoring"},
    }

    # ─── Beat Schedule (periodic tasks) ───────────────────────────────
    from celery.schedules import crontab
    app.conf.beat_schedule = {
        "check-stale-repos": {
            "task": "app.tasks.monitoring_tasks.check_stale_repositories",
            "schedule": crontab(hour="*/6"),  # Every 6 hours
        },
        "cleanup-expired-jobs": {
            "task": "app.tasks.monitoring_tasks.cleanup_expired_jobs",
            "schedule": crontab(hour="2", minute="0"),  # Daily at 2 AM
        },
    }

    return app


celery_app = create_celery_app()


@task_failure.connect
def on_task_failure(task_id: str, exception: Exception, **kwargs) -> None:
    logger.error(
        "celery_task_failed",
        task_id=task_id,
        exception_type=type(exception).__name__,
        exception_message=str(exception),
    )


@task_success.connect
def on_task_success(result: object, **kwargs) -> None:
    logger.debug("celery_task_succeeded")
