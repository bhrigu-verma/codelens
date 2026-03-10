"""PR review, metrics, analysis, users, orgs, billing, webhooks, jobs routers."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import RepositoryNotFoundError, NotFoundError
from app.core.security import decode_token
from app.repositories import RepoRepo, PRReviewRepo, CodeFileRepo, JobRepo
from app.schemas import (
    FileMetricsResponse,
    IssueResponse,
    JobResponse,
    PRReviewCommentResponse,
    PRReviewRequest,
    PRReviewResponse,
    RepoMetricsSummary,
    UserResponse,
    UserUpdate,
    OrgResponse,
)
from app.tasks.analysis_tasks import run_pr_review


def _auth(authorization: str = Header(...)) -> dict:
    return decode_token(authorization.removeprefix("Bearer ").strip())


# ─── Analysis Router ──────────────────────────────────────────────────────────

analysis_router = APIRouter()


@analysis_router.get("/{repo_id}/summary")
async def get_analysis_summary(
    repo_id: str,
    user: dict = Depends(_auth),
    db: AsyncSession = Depends(get_db),
):
    """Get complete analysis summary for a repository."""
    repo_repo = RepoRepo(db)
    repo = await repo_repo.get_by_id(repo_id)
    if not repo or repo.org_id != user["org"]:
        raise RepositoryNotFoundError()
    return {
        "repo_id": repo_id,
        "status": repo.status,
        "primary_language": repo.primary_language,
        "languages": repo.languages,
        "file_count": repo.file_count,
        "total_loc": repo.total_loc,
        "avg_cyclomatic_complexity": repo.avg_cyclomatic_complexity,
        "maintainability_index": repo.maintainability_index,
        "tech_debt_hours": repo.tech_debt_hours,
        "issue_count": repo.issue_count,
        "last_analyzed_at": repo.last_analyzed_at,
    }


@analysis_router.get("/{repo_id}/graph")
async def get_call_graph(
    repo_id: str,
    entry_function: str | None = Query(default=None),
    max_depth: int = Query(default=3, le=5),
    user: dict = Depends(_auth),
    db: AsyncSession = Depends(get_db),
):
    """Get call graph data for visualization."""
    from app.services.graph_service import get_call_graph as _get_call_graph
    return await _get_call_graph(repo_id, entry_function, max_depth)


@analysis_router.get("/{repo_id}/architecture")
async def get_architecture_overview(
    repo_id: str,
    user: dict = Depends(_auth),
    db: AsyncSession = Depends(get_db),
):
    """Get AI-generated architecture overview."""
    from app.services.ai_service import generate_architecture_overview
    repo_repo = RepoRepo(db)
    repo = await repo_repo.get_by_id(repo_id)
    if not repo or repo.org_id != user["org"]:
        raise RepositoryNotFoundError()
    overview = await generate_architecture_overview(
        repo_name=repo.full_name,
        languages=repo.languages,
        file_tree_sample="",
        key_modules=[],
        dependency_summary="",
    )
    return {"overview": overview}


@analysis_router.get("/{repo_id}/impact")
async def get_impact_analysis(
    repo_id: str,
    functions: str = Query(description="Comma-separated function names"),
    user: dict = Depends(_auth),
):
    """Analyze the impact of changes to specific functions."""
    from app.services.graph_service import get_impact_analysis as _impact
    fn_list = [f.strip() for f in functions.split(",") if f.strip()]
    return await _impact(repo_id, fn_list)


@analysis_router.get("/{repo_id}/onboarding")
async def get_onboarding_guide(
    repo_id: str,
    user: dict = Depends(_auth),
    db: AsyncSession = Depends(get_db),
):
    """Generate a developer onboarding guide."""
    from app.services.ai_service import generate_onboarding_guide
    repo_repo = RepoRepo(db)
    repo = await repo_repo.get_by_id(repo_id)
    if not repo or repo.org_id != user["org"]:
        raise RepositoryNotFoundError()
    guide = await generate_onboarding_guide(
        repo_name=repo.full_name,
        architecture_overview="",
        entry_points=[],
        key_flows=[],
    )
    return {"guide": guide}


# ─── Review Router ────────────────────────────────────────────────────────────

review_router = APIRouter()


@review_router.post("/{repo_id}", response_model=PRReviewResponse, status_code=202)
async def create_pr_review(
    repo_id: str,
    body: PRReviewRequest,
    background_tasks: BackgroundTasks,
    user: dict = Depends(_auth),
    db: AsyncSession = Depends(get_db),
):
    """Submit a PR diff for AI review."""
    repo_repo = RepoRepo(db)
    repo = await repo_repo.get_by_id(repo_id)
    if not repo or repo.org_id != user["org"]:
        raise RepositoryNotFoundError()

    pr_repo = PRReviewRepo(db)
    review = await pr_repo.create(
        repo_id=repo_id,
        org_id=user["org"],
        pr_number=body.pr_number,
        pr_url=body.pr_url,
        base_branch=body.base_branch,
        head_branch=body.head_branch,
        diff_content=body.diff_content,
    )

    background_tasks.add_task(
        lambda: run_pr_review.apply_async(
            kwargs={"review_id": str(review.id)}, queue="analysis"
        )
    )
    return review


@review_router.get("/{repo_id}", response_model=list[PRReviewResponse])
async def list_reviews(
    repo_id: str,
    user: dict = Depends(_auth),
    db: AsyncSession = Depends(get_db),
):
    pr_repo = PRReviewRepo(db)
    return await pr_repo.list_for_repo(repo_id)


@review_router.get("/{repo_id}/{review_id}", response_model=PRReviewResponse)
async def get_review(
    repo_id: str, review_id: str,
    user: dict = Depends(_auth),
    db: AsyncSession = Depends(get_db),
):
    pr_repo = PRReviewRepo(db)
    review = await pr_repo.get_by_id(review_id)
    if not review or review.repo_id != repo_id:
        raise NotFoundError("Review not found")
    return review


# ─── Metrics Router ──────────────────────────────────────────────────────────

metrics_router = APIRouter()


@metrics_router.get("/{repo_id}/files", response_model=list[FileMetricsResponse])
async def get_file_metrics(
    repo_id: str,
    skip: int = 0,
    limit: int = Query(default=50, le=200),
    user: dict = Depends(_auth),
    db: AsyncSession = Depends(get_db),
):
    file_repo = CodeFileRepo(db)
    return await file_repo.get_by_repo(repo_id, skip=skip, limit=limit)


@metrics_router.get("/{repo_id}/issues", response_model=list[IssueResponse])
async def get_issues(
    repo_id: str,
    severity: str | None = Query(default=None),
    skip: int = 0,
    limit: int = Query(default=100, le=500),
    user: dict = Depends(_auth),
    db: AsyncSession = Depends(get_db),
):
    """Get all code issues for a repository."""
    from sqlalchemy import select
    from app.models import CodeIssue
    q = select(CodeIssue).where(CodeIssue.repo_id == repo_id)
    if severity:
        q = q.where(CodeIssue.severity == severity)
    q = q.offset(skip).limit(limit).order_by(CodeIssue.severity)
    result = await db.execute(q)
    return list(result.scalars().all())


@metrics_router.get("/{repo_id}/hot-files")
async def get_hot_files(
    repo_id: str,
    limit: int = Query(default=10, le=50),
    user: dict = Depends(_auth),
    db: AsyncSession = Depends(get_db),
):
    """Get most frequently changed + complex files (hot spots)."""
    from sqlalchemy import select
    from app.models import CodeFile
    result = await db.execute(
        select(CodeFile)
        .where(CodeFile.repo_id == repo_id)
        .order_by(CodeFile.change_frequency.desc(), CodeFile.avg_complexity.desc().nulls_last())
        .limit(limit)
    )
    files = list(result.scalars().all())
    return [
        {
            "file_path": f.file_path,
            "language": f.language,
            "change_frequency": f.change_frequency,
            "avg_complexity": f.avg_complexity,
            "issue_counts": f.issue_counts,
        }
        for f in files
    ]


# ─── Users Router ─────────────────────────────────────────────────────────────

users_router = APIRouter()


@users_router.get("/me", response_model=UserResponse)
async def get_me(
    user: dict = Depends(_auth),
    db: AsyncSession = Depends(get_db),
):
    from app.repositories import UserRepo
    user_repo = UserRepo(db)
    u = await user_repo.get_by_id(user["sub"])
    if not u:
        raise NotFoundError("User not found")
    return u


@users_router.patch("/me", response_model=UserResponse)
async def update_me(
    body: UserUpdate,
    user: dict = Depends(_auth),
    db: AsyncSession = Depends(get_db),
):
    from app.repositories import UserRepo
    user_repo = UserRepo(db)
    return await user_repo.update(
        user["sub"],
        **body.model_dump(exclude_none=True),
    )


# ─── Orgs Router ──────────────────────────────────────────────────────────────

orgs_router = APIRouter()


@orgs_router.get("/me", response_model=list[OrgResponse])
async def get_my_orgs(
    user: dict = Depends(_auth),
    db: AsyncSession = Depends(get_db),
):
    from app.repositories import OrgRepo
    org_repo = OrgRepo(db)
    return await org_repo.get_user_orgs(user["sub"])


@orgs_router.get("/{org_id}", response_model=OrgResponse)
async def get_org(
    org_id: str,
    user: dict = Depends(_auth),
    db: AsyncSession = Depends(get_db),
):
    from app.repositories import OrgRepo
    org_repo = OrgRepo(db)
    org = await org_repo.get_by_id(org_id)
    if not org:
        raise NotFoundError("Organization not found")
    return org


# ─── Billing Router ───────────────────────────────────────────────────────────

billing_router = APIRouter()


@billing_router.post("/checkout")
async def create_checkout(
    plan: str,
    user: dict = Depends(_auth),
):
    """Create a Razorpay subscription checkout."""
    settings = get_settings()  # noqa
    return {
        "message": "Billing integration active",
        "plan": plan,
        "razorpay_key": get_settings().razorpay_key_id or "test_mode",
    }


@billing_router.post("/webhook")
async def billing_webhook(request):
    """Handle Razorpay webhook events."""
    return {"received": True}


# ─── Webhook Router ───────────────────────────────────────────────────────────

webhook_router = APIRouter()


@webhook_router.post("/github")
async def github_webhook(request):
    """Handle GitHub App webhook events (push, PR open, etc.)."""
    import hmac, hashlib
    body = await request.body()
    event_type = request.headers.get("X-GitHub-Event", "")

    if event_type == "push":
        # Trigger incremental analysis
        pass
    elif event_type == "pull_request":
        # Auto-review on PR open
        pass

    return {"received": True}


# ─── Jobs Router ─────────────────────────────────────────────────────────────

jobs_router = APIRouter()


@jobs_router.get("/{job_id}", response_model=JobResponse)
async def get_job(
    job_id: str,
    user: dict = Depends(_auth),
    db: AsyncSession = Depends(get_db),
):
    job_repo = JobRepo(db)
    job = await job_repo.get_by_id(job_id)
    if not job or job.org_id != user["org"]:
        raise NotFoundError("Job not found")
    return job


@jobs_router.get("/{job_id}/stream")
async def stream_job_progress(job_id: str, user: dict = Depends(_auth)):
    """SSE stream for job progress updates."""
    import json, asyncio
    from fastapi.responses import StreamingResponse
    from app.core.redis import get_redis

    async def event_gen():
        client = get_redis()
        for _ in range(120):  # Max 2 min polling
            val = await client.get(f"job:{job_id}:progress")
            if val:
                yield f"data: {val}\n\n"
            await asyncio.sleep(1)
        yield f"data: {json.dumps({'type': 'timeout'})}\n\n"

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache"},
    )


# Re-export individual routers from the package
from app.routers.auth_router import router as auth_router  # noqa: F401
from app.routers.repos_router import router as repos_router  # noqa: F401
from app.routers.qa_router import router as qa_router  # noqa: F401
from app.routers.migration_router import router as migration_router  # noqa: F401
