from functools import lru_cache
from typing import Any

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # App
    app_name: str = "CodeLens"
    environment: str = "development"
    debug: bool = False
    secret_key: str
    cors_origins: str = "http://localhost:3000"

    # Database
    database_url: str
    database_pool_size: int = 10
    database_max_overflow: int = 20
    database_echo: bool = False

    # Redis
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"
    redis_cache_ttl: int = 3600  # 1 hour default

    # Storage (MinIO)
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = "codelens_minio"
    minio_secret_key: str = "codelens_minio_secret"
    minio_bucket: str = "codelens-repos"
    minio_secure: bool = False

    # Neo4j
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "codelens_neo4j_secret"
    neo4j_max_connection_pool_size: int = 50

    # Qdrant
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    qdrant_api_key: str | None = None

    # AI — Groq (free, required)
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    groq_code_model: str = "llama-3.3-70b-versatile"
    groq_max_tokens: int = 8192
    groq_temperature: float = 0.1  # Low temp for code tasks

    # AI — Gemini (free, optional backup)
    google_gemini_api_key: str = ""
    gemini_model: str = "gemini-1.5-flash"

    # AI — Embeddings (HuggingFace)
    huggingface_api_key: str = ""
    embedding_model: str = "nomic-ai/nomic-embed-text-v1.5"
    embedding_dimension: int = 768

    # GitHub Integration
    github_app_id: str = ""
    github_app_private_key: str = ""
    github_client_id: str = ""
    github_client_secret: str = ""
    github_webhook_secret: str = ""

    # Billing (Razorpay)
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""

    # Notifications
    resend_api_key: str = ""
    email_from: str = "noreply@codelens.dev"

    # Monitoring
    sentry_dsn: str = ""

    # Repo analysis settings
    max_repo_size_mb: int = 500
    max_file_size_kb: int = 1024
    analysis_timeout_minutes: int = 30
    clone_timeout_seconds: int = 120

    # Rate limiting (requests per minute per tier)
    rate_limit_starter: int = 30
    rate_limit_pro: int = 120
    rate_limit_team: int = 600
    rate_limit_enterprise: int = 6000

    # JWT
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 30

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, v: str) -> str:
        if not v.startswith("postgresql"):
            raise ValueError("DATABASE_URL must be a PostgreSQL connection string")
        return v

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_development(self) -> bool:
        return self.environment == "development"

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def is_testing(self) -> bool:
        return self.environment == "testing"

    @property
    def sync_database_url(self) -> str:
        """Synchronous DB URL for Alembic."""
        return self.database_url.replace("postgresql+asyncpg://", "postgresql://")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
