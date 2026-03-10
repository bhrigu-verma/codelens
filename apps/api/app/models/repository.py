"""SQLAlchemy ORM models — repositories and analysis jobs."""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.constants import AnalysisStatus, JobStatus, JobType, ProgrammingLanguage, RepositoryProvider


class Repository(Base):
    __tablename__ = "repositories"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    org_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(512), nullable=False)  # owner/repo
    description: Mapped[str | None] = mapped_column(Text)
    provider: Mapped[str] = mapped_column(String(50), default=RepositoryProvider.GITHUB)
    remote_url: Mapped[str] = mapped_column(Text, nullable=False)
    default_branch: Mapped[str] = mapped_column(String(255), default="main")
    clone_path: Mapped[str | None] = mapped_column(Text)  # Local path after cloning

    # Analysis state
    status: Mapped[str] = mapped_column(
        String(50), default=AnalysisStatus.PENDING, nullable=False, index=True
    )
    last_analyzed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_commit_hash: Mapped[str | None] = mapped_column(String(64))
    analysis_progress: Mapped[int] = mapped_column(Integer, default=0)  # 0-100

    # Detected metadata
    languages: Mapped[list] = mapped_column(ARRAY(String), default=list)
    primary_language: Mapped[str | None] = mapped_column(String(50))
    file_count: Mapped[int] = mapped_column(Integer, default=0)
    total_loc: Mapped[int] = mapped_column(Integer, default=0)
    size_kb: Mapped[int] = mapped_column(Integer, default=0)

    # Aggregate metrics (latest analysis snapshot)
    avg_cyclomatic_complexity: Mapped[float | None] = mapped_column(Float)
    maintainability_index: Mapped[float | None] = mapped_column(Float)
    tech_debt_hours: Mapped[float | None] = mapped_column(Float)
    issue_count: Mapped[dict] = mapped_column(JSONB, default=dict)  # severity → count
    file_hashes: Mapped[dict] = mapped_column(JSONB, default=dict)  # For incremental analysis

    # GitHub-specific
    github_repo_id: Mapped[str | None] = mapped_column(String(100))
    is_private: Mapped[bool] = mapped_column(Boolean, default=True)
    is_fork: Mapped[bool] = mapped_column(Boolean, default=False)
    stars: Mapped[int] = mapped_column(Integer, default=0)

    # Access
    access_token: Mapped[str | None] = mapped_column(Text)  # Encrypted PAT

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    # Relationships
    organization: Mapped["Organization"] = relationship(  # noqa: F821
        "Organization", back_populates="repositories"
    )
    analysis_jobs: Mapped[list["AnalysisJob"]] = relationship(
        "AnalysisJob", back_populates="repository", cascade="all, delete-orphan"
    )
    code_files: Mapped[list["CodeFile"]] = relationship(
        "CodeFile", back_populates="repository", cascade="all, delete-orphan"
    )
    chat_sessions: Mapped[list["ChatSession"]] = relationship(  # noqa: F821
        "ChatSession", back_populates="repository", cascade="all, delete-orphan"
    )
    migrations: Mapped[list["MigrationJob"]] = relationship(  # noqa: F821
        "MigrationJob", back_populates="repository", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Repository {self.full_name}>"


class AnalysisJob(Base):
    __tablename__ = "analysis_jobs"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    repo_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    org_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    triggered_by_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL")
    )
    job_type: Mapped[str] = mapped_column(String(50), default=JobType.FULL_ANALYSIS, nullable=False)
    status: Mapped[str] = mapped_column(String(50), default=JobStatus.QUEUED, nullable=False, index=True)
    celery_task_id: Mapped[str | None] = mapped_column(String(255))
    progress: Mapped[int] = mapped_column(Integer, default=0)
    current_step: Mapped[str | None] = mapped_column(String(255))
    error_message: Mapped[str | None] = mapped_column(Text)
    result_summary: Mapped[dict] = mapped_column(JSONB, default=dict)

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    repository: Mapped["Repository"] = relationship("Repository", back_populates="analysis_jobs")


class CodeFile(Base):
    __tablename__ = "code_files"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    repo_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(String(50), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)

    # Metrics
    loc: Mapped[int] = mapped_column(Integer, default=0)
    sloc: Mapped[int] = mapped_column(Integer, default=0)
    function_count: Mapped[int] = mapped_column(Integer, default=0)
    class_count: Mapped[int] = mapped_column(Integer, default=0)
    import_count: Mapped[int] = mapped_column(Integer, default=0)
    avg_complexity: Mapped[float | None] = mapped_column(Float)
    max_complexity: Mapped[float | None] = mapped_column(Float)
    maintainability_index: Mapped[float | None] = mapped_column(Float)

    # Issue counts
    issue_counts: Mapped[dict] = mapped_column(JSONB, default=dict)

    # Change tracking
    change_frequency: Mapped[int] = mapped_column(Integer, default=0)  # commit count touching this file
    last_modified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    repository: Mapped["Repository"] = relationship("Repository", back_populates="code_files")
    functions: Mapped[list["CodeFunction"]] = relationship(
        "CodeFunction", back_populates="code_file", cascade="all, delete-orphan"
    )
    issues: Mapped[list["CodeIssue"]] = relationship(
        "CodeIssue", back_populates="code_file", cascade="all, delete-orphan"
    )


class CodeFunction(Base):
    __tablename__ = "code_functions"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    file_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("code_files.id", ondelete="CASCADE"), nullable=False, index=True
    )
    repo_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    org_id: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(512), nullable=False, index=True)
    qualified_name: Mapped[str] = mapped_column(String(1024))
    class_name: Mapped[str | None] = mapped_column(String(512))
    language: Mapped[str] = mapped_column(String(50), nullable=False)
    start_line: Mapped[int] = mapped_column(Integer, nullable=False)
    end_line: Mapped[int] = mapped_column(Integer, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    docstring: Mapped[str | None] = mapped_column(Text)
    parameters: Mapped[list] = mapped_column(ARRAY(String), default=list)
    return_type: Mapped[str | None] = mapped_column(String(255))
    is_async: Mapped[bool] = mapped_column(Boolean, default=False)
    is_method: Mapped[bool] = mapped_column(Boolean, default=False)

    # Metrics
    cyclomatic_complexity: Mapped[int | None] = mapped_column(Integer)
    cognitive_complexity: Mapped[int | None] = mapped_column(Integer)
    loc: Mapped[int] = mapped_column(Integer, default=0)

    # Vector embedding (tracked externally in Qdrant, but store ID ref)
    qdrant_id: Mapped[str | None] = mapped_column(String(255))

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    code_file: Mapped["CodeFile"] = relationship("CodeFile", back_populates="functions")


class CodeIssue(Base):
    __tablename__ = "code_issues"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    file_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("code_files.id", ondelete="CASCADE"), nullable=False, index=True
    )
    repo_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    org_id: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)
    issue_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    suggestion: Mapped[str | None] = mapped_column(Text)
    line: Mapped[int | None] = mapped_column(Integer)
    context: Mapped[dict] = mapped_column(JSONB, default=dict)
    is_resolved: Mapped[bool] = mapped_column(Boolean, default=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    code_file: Mapped["CodeFile"] = relationship("CodeFile", back_populates="issues")
