"""Pydantic v2 schemas for request/response validation."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class _Base(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ─── Auth ─────────────────────────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    email: EmailStr
    username: str = Field(min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_-]+$")
    full_name: str | None = Field(default=None, max_length=255)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if not any(c.isupper() for c in v):
            raise ValueError("Password must contain at least one uppercase letter")
        if not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one digit")
        return v


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class RefreshRequest(BaseModel):
    refresh_token: str


# ─── Organization ─────────────────────────────────────────────────────────────

class OrgCreate(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    slug: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9-]+$")
    description: str | None = None


class OrgResponse(_Base):
    id: str
    name: str
    slug: str
    description: str | None
    plan: str
    avatar_url: str | None
    created_at: datetime
    github_installation_id: str | None = None


class OrgMemberResponse(_Base):
    id: str
    user_id: str
    org_id: str
    role: str
    joined_at: datetime


# ─── User ─────────────────────────────────────────────────────────────────────

class UserResponse(_Base):
    id: str
    email: str
    username: str
    full_name: str | None
    avatar_url: str | None
    is_email_verified: bool
    github_username: str | None = None
    created_at: datetime


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=255)
    bio: str | None = Field(default=None, max_length=500)
    avatar_url: str | None = None
    preferences: dict | None = None


# ─── Repository ───────────────────────────────────────────────────────────────

class RepoAddRequest(BaseModel):
    remote_url: str = Field(description="HTTPS or SSH git URL")
    name: str | None = Field(default=None, max_length=255)
    access_token: str | None = Field(
        default=None, description="PAT for private repositories"
    )
    default_branch: str = "main"


class RepoResponse(_Base):
    id: str
    org_id: str
    name: str
    full_name: str
    description: str | None
    provider: str
    remote_url: str
    default_branch: str
    status: str
    primary_language: str | None
    languages: list[str]
    file_count: int
    total_loc: int
    avg_cyclomatic_complexity: float | None
    maintainability_index: float | None
    tech_debt_hours: float | None
    issue_count: dict
    last_analyzed_at: datetime | None
    last_commit_hash: str | None
    analysis_progress: int
    is_private: bool
    stars: int
    created_at: datetime
    updated_at: datetime


class RepoSummary(_Base):
    id: str
    name: str
    full_name: str
    status: str
    primary_language: str | None
    languages: list[str]
    file_count: int
    total_loc: int
    last_analyzed_at: datetime | None
    analysis_progress: int
    created_at: datetime


# ─── Analysis Jobs ────────────────────────────────────────────────────────────

class JobResponse(_Base):
    id: str
    repo_id: str
    org_id: str
    job_type: str
    status: str
    progress: int
    current_step: str | None
    error_message: str | None
    result_summary: dict
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime


# ─── Q&A / Chat ───────────────────────────────────────────────────────────────

class ChatSessionResponse(_Base):
    id: str
    repo_id: str
    title: str
    message_count: int
    last_message_at: datetime | None
    created_at: datetime


class ChatMessageResponse(_Base):
    id: str
    session_id: str
    role: str
    content: str
    sources: list[dict[str, Any]]
    prompt_tokens: int | None
    completion_tokens: int | None
    thumbs_up: bool | None
    created_at: datetime


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    session_id: str | None = None
    top_k: int = Field(default=20, ge=5, le=50)
    use_graph: bool = True


class AskResponse(BaseModel):
    answer: str
    session_id: str
    message_id: str
    sources: list[dict[str, Any]]
    retrieval_ms: int
    generation_ms: int


# ─── Migration ────────────────────────────────────────────────────────────────

class MigrationStartRequest(BaseModel):
    migration_type: str
    target_files: list[str] = Field(
        default=[], description="Specific file paths. Empty = entire repo."
    )
    options: dict = Field(default_factory=dict)


class MigrationJobResponse(_Base):
    id: str
    repo_id: str
    migration_type: str
    status: str
    progress: int
    files_changed: int
    files_skipped: int
    diff_summary: str | None
    pr_url: str | None
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime


class FileDiffResponse(_Base):
    id: str
    migration_id: str
    file_path: str
    original_content: str
    migrated_content: str
    diff_unified: str | None
    changes_count: int
    status: str


# ─── PR Review ────────────────────────────────────────────────────────────────

class PRReviewRequest(BaseModel):
    diff_content: str | None = None
    pr_number: int | None = None
    pr_url: str | None = None
    base_branch: str = "main"
    head_branch: str | None = None


class PRReviewResponse(_Base):
    id: str
    repo_id: str
    pr_number: int | None
    pr_title: str | None
    pr_url: str | None
    status: str
    summary: str | None
    overall_score: int | None
    files_reviewed: int
    review_counts: dict
    impact_analysis: dict
    created_at: datetime
    completed_at: datetime | None


class PRReviewCommentResponse(_Base):
    id: str
    review_id: str
    file_path: str
    line: int | None
    severity: str
    comment: str
    suggestion: str | None
    category: str | None


# ─── Metrics ─────────────────────────────────────────────────────────────────

class FileMetricsResponse(_Base):
    id: str
    file_path: str
    language: str
    loc: int
    sloc: int
    function_count: int
    class_count: int
    avg_complexity: float | None
    max_complexity: float | None
    maintainability_index: float | None
    issue_counts: dict
    change_frequency: int


class RepoMetricsSummary(BaseModel):
    repo_id: str
    total_files: int
    total_loc: int
    total_sloc: int
    avg_cyclomatic: float
    max_cyclomatic: float
    maintainability_index: float | None
    issue_counts: dict
    top_complex_files: list[dict]
    language_breakdown: dict[str, int]
    tech_debt_hours: float


# ─── Code Issues ──────────────────────────────────────────────────────────────

class IssueResponse(_Base):
    id: str
    file_path: str
    issue_type: str
    severity: str
    title: str
    description: str
    suggestion: str | None
    line: int | None
    context: dict
    is_resolved: bool
    created_at: datetime


# ─── Pagination ───────────────────────────────────────────────────────────────

class PaginatedResponse(BaseModel):
    items: list[Any]
    total: int
    page: int
    page_size: int
    pages: int


# ─── API Keys ─────────────────────────────────────────────────────────────────

class APIKeyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    expires_at: datetime | None = None


class APIKeyResponse(_Base):
    id: str
    name: str
    key_prefix: str
    created_at: datetime
    expires_at: datetime | None
    last_used_at: datetime | None
    is_active: bool


class APIKeyCreatedResponse(APIKeyResponse):
    raw_key: str  # Only returned once on creation


# ─── Health ──────────────────────────────────────────────────────────────────

class HealthResponse(BaseModel):
    status: str
    service: str


class FullHealthResponse(BaseModel):
    status: str
    services: dict[str, bool]
