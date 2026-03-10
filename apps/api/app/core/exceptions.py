"""Application exceptions with proper HTTP status codes."""

from typing import Any


class CodeLensError(Exception):
    """Base exception for all CodeLens errors."""

    status_code: int = 500
    error_code: str = "internal_error"
    message: str = "An internal error occurred"

    def __init__(self, message: str | None = None, details: Any = None) -> None:
        self.message = message or self.__class__.message
        self.details = details
        super().__init__(self.message)

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"code": self.error_code, "message": self.message}
        if self.details:
            d["details"] = self.details
        return d


# ─── Authentication & Authorization ──────────────────────────────────────────

class AuthenticationError(CodeLensError):
    status_code = 401
    error_code = "authentication_failed"
    message = "Authentication failed"


class InvalidTokenError(AuthenticationError):
    error_code = "invalid_token"
    message = "Token is invalid or expired"


class InsufficientPermissionsError(CodeLensError):
    status_code = 403
    error_code = "insufficient_permissions"
    message = "You do not have permission to perform this action"


class InvalidAPIKeyError(AuthenticationError):
    error_code = "invalid_api_key"
    message = "API key is invalid or revoked"


# ─── Resource Errors ──────────────────────────────────────────────────────────

class NotFoundError(CodeLensError):
    status_code = 404
    error_code = "not_found"
    message = "Resource not found"


class RepositoryNotFoundError(NotFoundError):
    error_code = "repository_not_found"
    message = "Repository not found"


class UserNotFoundError(NotFoundError):
    error_code = "user_not_found"
    message = "User not found"


class JobNotFoundError(NotFoundError):
    error_code = "job_not_found"
    message = "Analysis job not found"


class SessionNotFoundError(NotFoundError):
    error_code = "session_not_found"
    message = "Chat session not found"


class ConflictError(CodeLensError):
    status_code = 409
    error_code = "conflict"
    message = "Resource already exists"


class DuplicateRepositoryError(ConflictError):
    error_code = "duplicate_repository"
    message = "This repository has already been added"


# ─── Validation ───────────────────────────────────────────────────────────────

class ValidationError(CodeLensError):
    status_code = 422
    error_code = "validation_error"
    message = "Validation failed"


class UnsupportedLanguageError(ValidationError):
    error_code = "unsupported_language"
    message = "Programming language not supported"


class UnsupportedMigrationError(ValidationError):
    error_code = "unsupported_migration"
    message = "Migration type not supported for this language"


# ─── Repository & Parsing Errors ──────────────────────────────────────────────

class RepositoryCloneError(CodeLensError):
    status_code = 422
    error_code = "clone_failed"
    message = "Failed to clone repository"


class RepositoryTooLargeError(CodeLensError):
    status_code = 413
    error_code = "repository_too_large"
    message = "Repository exceeds maximum allowed size"


class ParseError(CodeLensError):
    status_code = 500
    error_code = "parse_failed"
    message = "Failed to parse source code"


class AnalysisInProgressError(CodeLensError):
    status_code = 409
    error_code = "analysis_in_progress"
    message = "Analysis is already in progress for this repository"


# ─── AI / LLM Errors ──────────────────────────────────────────────────────────

class LLMError(CodeLensError):
    status_code = 503
    error_code = "llm_error"
    message = "AI model failed to generate a response"


class LLMRateLimitError(LLMError):
    error_code = "llm_rate_limit"
    message = "AI model rate limit exceeded, please try again"


class LLMContextTooLargeError(LLMError):
    status_code = 422
    error_code = "context_too_large"
    message = "Input is too large for the AI model"


class EmbeddingError(CodeLensError):
    status_code = 503
    error_code = "embedding_failed"
    message = "Failed to generate embeddings"


class VectorStoreError(CodeLensError):
    status_code = 503
    error_code = "vector_store_error"
    message = "Vector store operation failed"


class GraphDBError(CodeLensError):
    status_code = 503
    error_code = "graph_db_error"
    message = "Graph database operation failed"


# ─── Migration Errors ─────────────────────────────────────────────────────────

class MigrationError(CodeLensError):
    status_code = 500
    error_code = "migration_failed"
    message = "Code migration failed"


class MigrationTestFailureError(MigrationError):
    error_code = "migration_tests_failed"
    message = "Migrated code failed test validation"


# ─── Billing & Quota ─────────────────────────────────────────────────────────

class QuotaExceededError(CodeLensError):
    status_code = 429
    error_code = "quota_exceeded"
    message = "Monthly quota exceeded — please upgrade your plan"


class RepositoryLimitError(QuotaExceededError):
    error_code = "repository_limit_reached"
    message = "Repository limit reached for your plan"


class BillingError(CodeLensError):
    status_code = 402
    error_code = "billing_error"
    message = "Billing operation failed"


# ─── External Service Errors ─────────────────────────────────────────────────

class GitHubAPIError(CodeLensError):
    status_code = 503
    error_code = "github_api_error"
    message = "GitHub API request failed"


class StorageError(CodeLensError):
    status_code = 503
    error_code = "storage_error"
    message = "Storage operation failed"


class RateLimitError(CodeLensError):
    status_code = 429
    error_code = "rate_limit_exceeded"
    message = "Rate limit exceeded — please slow down"
