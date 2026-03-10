"""Analysis Celery tasks — PR review, embedding refresh, commit messages."""

from __future__ import annotations

import asyncio

import structlog

from app.core.celery_app import celery_app
from app.core.constants import JobStatus

logger = structlog.get_logger()


@celery_app.task(
    bind=True,
    name="analysis.run_pr_review",
    queue="analysis",
    max_retries=2,
    soft_time_limit=600,
    acks_late=True,
)
def run_pr_review(self, review_id: str) -> str:
    """Run AI review on a PR diff."""

    async def _run():
        from app.core.database import AsyncSessionLocal
        from app.repositories import PRReviewRepo
        from app.services.ai_service import generate_pr_review

        async with AsyncSessionLocal() as db:
            pr_repo = PRReviewRepo(db)
            review = await pr_repo.get_by_id(review_id)
            if not review:
                logger.error("review_not_found", review_id=review_id)
                return

            await pr_repo.update(review_id, status="processing")
            try:
                result = await generate_pr_review(
                    pr_title=f"PR #{review.pr_number}",
                    pr_description="",
                    diff=review.diff_content,
                    codebase_context="",
                )
                await pr_repo.update(
                    review_id,
                    status="completed",
                    review_output=result,
                    overall_score=result.get("overall_score", 0),
                    critical_issues=len(
                        [i for i in result.get("issues", []) if i.get("severity") == "critical"]
                    ),
                )
            except Exception as exc:
                await pr_repo.update(review_id, status="failed", error=str(exc))
                raise

    asyncio.get_event_loop().run_until_complete(_run())
    return f"reviewed:{review_id}"


@celery_app.task(
    bind=True,
    name="analysis.refresh_embeddings",
    queue="analysis",
    max_retries=1,
    soft_time_limit=1800,
    acks_late=True,
)
def refresh_embeddings(self, repo_id: str, org_id: str) -> str:
    """Re-embed all chunks for a repository (after model upgrade)."""

    async def _run():
        from app.core.database import AsyncSessionLocal
        from app.services.rag_service import reindex_repository

        async with AsyncSessionLocal() as db:
            await reindex_repository(repo_id=repo_id, org_id=org_id, db=db)

    asyncio.get_event_loop().run_until_complete(_run())
    return f"reindexed:{repo_id}"


@celery_app.task(
    bind=True,
    name="analysis.generate_architecture_doc",
    queue="analysis",
    max_retries=1,
    soft_time_limit=120,
    acks_late=True,
)
def generate_architecture_doc(self, repo_id: str, org_id: str) -> str:
    """Generate and cache architecture documentation."""

    async def _run():
        from app.core.database import AsyncSessionLocal
        from app.core.redis import cache_set
        from app.repositories import RepoRepo
        from app.services.ai_service import generate_architecture_overview

        async with AsyncSessionLocal() as db:
            repo_repo = RepoRepo(db)
            repo = await repo_repo.get_by_id(repo_id)
            if not repo:
                return

            overview = await generate_architecture_overview(
                repo_name=repo.full_name,
                languages=repo.languages or {},
                file_tree_sample="",
                key_modules=[],
                dependency_summary="",
            )
            await cache_set(
                f"arch_doc:{repo_id}",
                {"overview": overview, "repo_id": repo_id},
                ttl=3600 * 24,
            )

    asyncio.get_event_loop().run_until_complete(_run())
    return f"arch_doc:{repo_id}"


@celery_app.task(
    bind=True,
    name="analysis.generate_commit_message",
    queue="analysis",
    max_retries=2,
    soft_time_limit=30,
    acks_late=True,
)
def generate_commit_message(
    self, diff: str, context: str, task_id_key: str
) -> str:
    """Generate a conventional commit message from a diff."""

    async def _run() -> str:
        from app.core.redis import cache_set
        from app.services.ai_service import generate_commit_msg

        msg = await generate_commit_msg(diff=diff, context=context)
        await cache_set(f"commit_msg:{task_id_key}", {"message": msg}, ttl=600)
        return msg

    return asyncio.get_event_loop().run_until_complete(_run())
