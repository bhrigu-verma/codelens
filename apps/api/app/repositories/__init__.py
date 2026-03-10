"""Repository layer — async CRUD for all database models."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select, update, delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import (
    User,
    Organization,
    OrgMember,
    Repository,
    AnalysisJob,
    CodeFile,
    CodeFunction,
    CodeIssue,
    ChatSession,
    ChatMessage,
    MigrationJob,
    MigrationFileDiff,
    PRReview,
    PRReviewComment,
    RefreshToken,
    APIKey,
    Subscription,
)
from app.core.constants import AnalysisStatus, JobStatus


# ─── User Repository ──────────────────────────────────────────────────────────

class UserRepo:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_by_id(self, user_id: str) -> User | None:
        result = await self.db.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()

    async def get_by_email(self, email: str) -> User | None:
        result = await self.db.execute(select(User).where(User.email == email))
        return result.scalar_one_or_none()

    async def get_by_username(self, username: str) -> User | None:
        result = await self.db.execute(select(User).where(User.username == username))
        return result.scalar_one_or_none()

    async def get_by_github_id(self, github_id: str) -> User | None:
        result = await self.db.execute(select(User).where(User.github_id == github_id))
        return result.scalar_one_or_none()

    async def create(self, **kwargs) -> User:
        user = User(**kwargs)
        self.db.add(user)
        await self.db.flush()
        return user

    async def update(self, user_id: str, **kwargs) -> User | None:
        await self.db.execute(
            update(User).where(User.id == user_id).values(**kwargs)
        )
        return await self.get_by_id(user_id)

    async def save_refresh_token(
        self,
        user_id: str,
        token_hash: str,
        expires_at: Any,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> RefreshToken:
        rt = RefreshToken(
            user_id=user_id,
            token_hash=token_hash,
            expires_at=expires_at,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        self.db.add(rt)
        await self.db.flush()
        return rt

    async def get_refresh_token(self, token_hash: str) -> RefreshToken | None:
        result = await self.db.execute(
            select(RefreshToken)
            .where(RefreshToken.token_hash == token_hash)
            .where(RefreshToken.revoked_at.is_(None))
        )
        return result.scalar_one_or_none()

    async def revoke_refresh_token(self, token_hash: str) -> None:
        from datetime import UTC, datetime
        await self.db.execute(
            update(RefreshToken)
            .where(RefreshToken.token_hash == token_hash)
            .values(revoked_at=datetime.now(UTC))
        )


# ─── Organization Repository ──────────────────────────────────────────────────

class OrgRepo:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_by_id(self, org_id: str) -> Organization | None:
        result = await self.db.execute(select(Organization).where(Organization.id == org_id))
        return result.scalar_one_or_none()

    async def get_by_slug(self, slug: str) -> Organization | None:
        result = await self.db.execute(select(Organization).where(Organization.slug == slug))
        return result.scalar_one_or_none()

    async def create(self, **kwargs) -> Organization:
        org = Organization(**kwargs)
        self.db.add(org)
        await self.db.flush()
        return org

    async def update(self, org_id: str, **kwargs) -> Organization | None:
        await self.db.execute(
            update(Organization).where(Organization.id == org_id).values(**kwargs)
        )
        return await self.get_by_id(org_id)

    async def add_member(
        self, org_id: str, user_id: str, role: str, invited_by_id: str | None = None
    ) -> OrgMember:
        member = OrgMember(
            org_id=org_id, user_id=user_id, role=role, invited_by_id=invited_by_id
        )
        self.db.add(member)
        await self.db.flush()
        return member

    async def get_member(self, org_id: str, user_id: str) -> OrgMember | None:
        result = await self.db.execute(
            select(OrgMember)
            .where(OrgMember.org_id == org_id)
            .where(OrgMember.user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def get_user_orgs(self, user_id: str) -> list[Organization]:
        result = await self.db.execute(
            select(Organization)
            .join(OrgMember, OrgMember.org_id == Organization.id)
            .where(OrgMember.user_id == user_id)
            .where(Organization.is_active.is_(True))
        )
        return list(result.scalars().all())


# ─── Repository Repo ──────────────────────────────────────────────────────────

class RepoRepo:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_by_id(self, repo_id: str) -> Repository | None:
        result = await self.db.execute(
            select(Repository).where(Repository.id == repo_id)
        )
        return result.scalar_one_or_none()

    async def get_by_org(self, org_id: str, active_only: bool = True) -> list[Repository]:
        q = select(Repository).where(Repository.org_id == org_id)
        if active_only:
            q = q.where(Repository.is_active.is_(True))
        result = await self.db.execute(q.order_by(Repository.created_at.desc()))
        return list(result.scalars().all())

    async def get_by_url(self, org_id: str, remote_url: str) -> Repository | None:
        result = await self.db.execute(
            select(Repository)
            .where(Repository.org_id == org_id)
            .where(Repository.remote_url == remote_url)
        )
        return result.scalar_one_or_none()

    async def create(self, **kwargs) -> Repository:
        repo = Repository(**kwargs)
        self.db.add(repo)
        await self.db.flush()
        return repo

    async def update(self, repo_id: str, **kwargs) -> Repository | None:
        await self.db.execute(
            update(Repository).where(Repository.id == repo_id).values(**kwargs)
        )
        return await self.get_by_id(repo_id)

    async def update_status(
        self, repo_id: str, status: str, progress: int = 0, step: str | None = None
    ) -> None:
        vals: dict[str, Any] = {"status": status, "analysis_progress": progress}
        if step:
            vals["current_step"] = step
        await self.db.execute(update(Repository).where(Repository.id == repo_id).values(**vals))

    async def count_by_org(self, org_id: str) -> int:
        result = await self.db.execute(
            select(func.count(Repository.id))
            .where(Repository.org_id == org_id)
            .where(Repository.is_active.is_(True))
        )
        return result.scalar_one()


# ─── Analysis Job Repo ────────────────────────────────────────────────────────

class JobRepo:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_by_id(self, job_id: str) -> AnalysisJob | None:
        result = await self.db.execute(
            select(AnalysisJob).where(AnalysisJob.id == job_id)
        )
        return result.scalar_one_or_none()

    async def get_active_job(self, repo_id: str) -> AnalysisJob | None:
        result = await self.db.execute(
            select(AnalysisJob)
            .where(AnalysisJob.repo_id == repo_id)
            .where(AnalysisJob.status.in_([JobStatus.QUEUED, JobStatus.RUNNING]))
            .order_by(AnalysisJob.created_at.desc())
        )
        return result.scalar_one_or_none()

    async def create(self, **kwargs) -> AnalysisJob:
        job = AnalysisJob(**kwargs)
        self.db.add(job)
        await self.db.flush()
        return job

    async def update(self, job_id: str, **kwargs) -> None:
        await self.db.execute(
            update(AnalysisJob).where(AnalysisJob.id == job_id).values(**kwargs)
        )

    async def list_for_repo(self, repo_id: str, limit: int = 20) -> list[AnalysisJob]:
        result = await self.db.execute(
            select(AnalysisJob)
            .where(AnalysisJob.repo_id == repo_id)
            .order_by(AnalysisJob.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())


# ─── Code File / Function / Issue Repos ──────────────────────────────────────

class CodeFileRepo:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def upsert(self, repo_id: str, file_path: str, **kwargs) -> CodeFile:
        result = await self.db.execute(
            select(CodeFile)
            .where(CodeFile.repo_id == repo_id)
            .where(CodeFile.file_path == file_path)
        )
        existing = result.scalar_one_or_none()
        if existing:
            for k, v in kwargs.items():
                setattr(existing, k, v)
            await self.db.flush()
            return existing
        else:
            cf = CodeFile(repo_id=repo_id, file_path=file_path, **kwargs)
            self.db.add(cf)
            await self.db.flush()
            return cf

    async def get_by_repo(self, repo_id: str, skip: int = 0, limit: int = 100) -> list[CodeFile]:
        result = await self.db.execute(
            select(CodeFile)
            .where(CodeFile.repo_id == repo_id)
            .offset(skip)
            .limit(limit)
            .order_by(CodeFile.avg_complexity.desc().nulls_last())
        )
        return list(result.scalars().all())

    async def delete_by_repo(self, repo_id: str) -> int:
        result = await self.db.execute(
            delete(CodeFile).where(CodeFile.repo_id == repo_id)
        )
        return result.rowcount

    async def bulk_insert_functions(self, functions: list[dict]) -> None:
        if functions:
            await self.db.execute(CodeFunction.__table__.insert(), functions)

    async def bulk_insert_issues(self, issues: list[dict]) -> None:
        if issues:
            await self.db.execute(CodeIssue.__table__.insert(), issues)


# ─── Chat Repos ───────────────────────────────────────────────────────────────

class ChatRepo:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create_session(self, **kwargs) -> ChatSession:
        s = ChatSession(**kwargs)
        self.db.add(s)
        await self.db.flush()
        return s

    async def get_session(self, session_id: str) -> ChatSession | None:
        result = await self.db.execute(
            select(ChatSession)
            .where(ChatSession.id == session_id)
            .options(selectinload(ChatSession.messages))
        )
        return result.scalar_one_or_none()

    async def get_sessions_for_repo(self, repo_id: str, user_id: str) -> list[ChatSession]:
        result = await self.db.execute(
            select(ChatSession)
            .where(ChatSession.repo_id == repo_id)
            .where(ChatSession.user_id == user_id)
            .where(ChatSession.is_active.is_(True))
            .order_by(ChatSession.last_message_at.desc().nulls_last())
        )
        return list(result.scalars().all())

    async def add_message(self, **kwargs) -> ChatMessage:
        m = ChatMessage(**kwargs)
        self.db.add(m)
        await self.db.execute(
            update(ChatSession)
            .where(ChatSession.id == kwargs["session_id"])
            .values(
                message_count=ChatSession.message_count + 1,
                last_message_at=func.now(),
            )
        )
        await self.db.flush()
        return m


# ─── Migration Repo ───────────────────────────────────────────────────────────

class MigrationRepo:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create(self, **kwargs) -> MigrationJob:
        job = MigrationJob(**kwargs)
        self.db.add(job)
        await self.db.flush()
        return job

    async def get_by_id(self, migration_id: str) -> MigrationJob | None:
        result = await self.db.execute(
            select(MigrationJob)
            .where(MigrationJob.id == migration_id)
            .options(selectinload(MigrationJob.file_diffs))
        )
        return result.scalar_one_or_none()

    async def update(self, migration_id: str, **kwargs) -> None:
        await self.db.execute(
            update(MigrationJob).where(MigrationJob.id == migration_id).values(**kwargs)
        )

    async def list_for_repo(self, repo_id: str, limit: int = 20) -> list[MigrationJob]:
        result = await self.db.execute(
            select(MigrationJob)
            .where(MigrationJob.repo_id == repo_id)
            .order_by(MigrationJob.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def add_file_diff(self, **kwargs) -> MigrationFileDiff:
        diff = MigrationFileDiff(**kwargs)
        self.db.add(diff)
        await self.db.flush()
        return diff


# ─── PR Review Repo ───────────────────────────────────────────────────────────

class PRReviewRepo:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create(self, **kwargs) -> PRReview:
        review = PRReview(**kwargs)
        self.db.add(review)
        await self.db.flush()
        return review

    async def get_by_id(self, review_id: str) -> PRReview | None:
        result = await self.db.execute(
            select(PRReview)
            .where(PRReview.id == review_id)
            .options(selectinload(PRReview.comments))
        )
        return result.scalar_one_or_none()

    async def update(self, review_id: str, **kwargs) -> None:
        await self.db.execute(
            update(PRReview).where(PRReview.id == review_id).values(**kwargs)
        )

    async def list_for_repo(self, repo_id: str, limit: int = 20) -> list[PRReview]:
        result = await self.db.execute(
            select(PRReview)
            .where(PRReview.repo_id == repo_id)
            .order_by(PRReview.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())
