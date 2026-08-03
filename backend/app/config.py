"""Application configuration using pydantic-settings."""

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# libpq connection parameters that asyncpg does not accept as keyword
# arguments. SQLAlchemy forwards them verbatim, so they must be removed.
_LIBPQ_ONLY_PARAMS = frozenset(
    {
        "channel_binding",
        "gssencmode",
        "options",
        "sslcompression",
        "target_session_attrs",
    }
)


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ------------------------------------------------------------------
    # Database
    # ------------------------------------------------------------------
    # Supabase/Neon hand out "postgresql://..." so we normalise to asyncpg.
    DATABASE_URL: str = "postgresql+asyncpg://tsagent:tsagent_dev@db:5432/trust_safety"

    @property
    def async_database_url(self) -> str:
        """Return DATABASE_URL with the asyncpg driver, however it was supplied.

        Hosted Postgres providers (Neon, Supabase, Render) hand out libpq-style
        URLs. SQLAlchemy's asyncpg dialect forwards unrecognised query params
        straight to ``asyncpg.connect()``, which rejects every libpq-only name:
        ``sslmode`` raises ``TypeError: unexpected keyword argument``.

        Dropping ``sslmode`` outright would silently downgrade to asyncpg's
        ``ssl='prefer'`` default, so the requested mode is translated to the
        ``ssl`` argument asyncpg does understand.
        """
        url = self.DATABASE_URL
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+asyncpg://", 1)
        elif url.startswith("postgresql://") and "+asyncpg" not in url:
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)

        if "+asyncpg" not in url or "?" not in url:
            return url

        base, _, query = url.partition("?")
        kept: list[str] = []
        ssl_mode: str | None = None

        for param in query.split("&"):
            if not param:
                continue
            key, _, value = param.partition("=")
            if key == "sslmode":
                ssl_mode = value
            elif key in _LIBPQ_ONLY_PARAMS:
                # Meaningful to libpq, unknown to asyncpg — dropping is the
                # only option that still connects.
                continue
            else:
                kept.append(param)

        if ssl_mode and ssl_mode != "disable":
            kept.append(f"ssl={ssl_mode}")
        elif ssl_mode == "disable":
            kept.append("ssl=disable")

        return f"{base}?{'&'.join(kept)}" if kept else base

    @property
    def is_sqlite(self) -> bool:
        """True when running against SQLite (tests / local smoke runs)."""
        return self.DATABASE_URL.startswith("sqlite")

    # ------------------------------------------------------------------
    # Google AI (Gemini) — the only LLM provider used by this system
    # ------------------------------------------------------------------
    GOOGLE_API_KEY: str | None = None

    # Reasoning model for nuanced classification / severity / action calls.
    # The `-latest` aliases track Google's current release, which matters
    # because named versions are retired for new API keys without notice.
    PRIMARY_MODEL: str = "gemini-flash-latest"
    # Cheaper, faster model for pre-filtered or clear-cut reports.
    FALLBACK_MODEL: str = "gemini-3.5-flash-lite"
    USE_FALLBACK_MODEL: bool = True

    # Gemini "thinking" budget in tokens. -1 lets the model decide, 0 disables
    # thinking entirely (flash / flash-lite only). None omits the parameter.
    THINKING_BUDGET: int | None = None

    LLM_TEMPERATURE: float = Field(default=0.0, ge=0.0, le=2.0)
    LLM_TIMEOUT_SECONDS: int = Field(default=60, ge=5, le=600)
    LLM_MAX_RETRIES: int = Field(default=3, ge=0, le=10)

    # ------------------------------------------------------------------
    # Embeddings (Google) & vector search
    # ------------------------------------------------------------------
    EMBEDDING_MODEL: str = "gemini-embedding-001"
    # gemini-embedding-001 is a Matryoshka model: any dimension in [128, 3072]
    # is valid. 1024 matches the pgvector column created by migration 002.
    EMBEDDING_DIMENSION: int = Field(default=1024, ge=128, le=3072)
    EMBEDDING_BATCH_SIZE: int = Field(default=16, ge=1, le=100)
    # Seeding embeds hundreds of chunks against a per-minute quota, so it gets
    # a larger retry budget than an interactive request would tolerate.
    EMBEDDING_MAX_RETRIES: int = Field(default=6, ge=0, le=12)

    VECTOR_SIMILARITY_THRESHOLD: float = Field(default=0.65, ge=0.0, le=1.0)
    VECTOR_TOP_K: int = Field(default=10, ge=1, le=100)
    VECTOR_FINAL_K: int = Field(default=3, ge=1, le=20)

    # ------------------------------------------------------------------
    # Application
    # ------------------------------------------------------------------
    SECRET_KEY: str = "change-me-in-production"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"
    ALLOWED_ORIGINS: str = "http://localhost:3000,http://localhost:5173"

    # ------------------------------------------------------------------
    # Guardrails
    # ------------------------------------------------------------------
    ENABLE_PROMPT_INJECTION_DETECTION: bool = True
    ENABLE_PII_REDACTION: bool = True

    # ------------------------------------------------------------------
    # Pipeline
    # ------------------------------------------------------------------
    PIPELINE_VERSION: str = "2.0.0"
    MAX_TRIAGE_LATENCY_MS: int = 60_000
    MAX_RETRIES: int = 3
    # Reports submitted through the API are triaged in a background task.
    AUTO_TRIAGE_ON_SUBMIT: bool = True
    # Max reports accepted in a single batch-triage request.
    MAX_BATCH_SIZE: int = Field(default=25, ge=1, le=100)

    # ------------------------------------------------------------------
    # Rate limiting (requests per hour, per client IP)
    # ------------------------------------------------------------------
    RATE_LIMIT_ENABLED: bool = True
    TRIAGE_RATE_LIMIT_PER_HOUR: int = Field(default=100, ge=1)
    WRITE_RATE_LIMIT_PER_HOUR: int = Field(default=500, ge=1)

    @field_validator("LOG_LEVEL")
    @classmethod
    def _validate_log_level(cls, value: str) -> str:
        allowed = {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG", "NOTSET"}
        upper = value.upper()
        if upper not in allowed:
            raise ValueError(f"LOG_LEVEL must be one of {sorted(allowed)}, got {value!r}")
        return upper

    @property
    def allowed_origin_list(self) -> list[str]:
        """CORS origins as a list."""
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        """Check if running in production mode."""
        return not self.DEBUG

    @property
    def llm_configured(self) -> bool:
        """Whether a Google AI key is present. Drives /health/ready reporting."""
        return bool(self.GOOGLE_API_KEY)


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


# Global settings instance
settings = get_settings()
