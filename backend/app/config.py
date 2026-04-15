"""Application configuration using pydantic-settings."""

from functools import lru_cache
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )
    
    # Database — Supabase gives "postgresql://..." so we normalise to asyncpg scheme
    DATABASE_URL: str = "postgresql+asyncpg://tsagent:tsagent_dev@db:5432/trust_safety"

    @property
    def async_database_url(self) -> str:
        """Return DATABASE_URL with asyncpg driver regardless of how it was supplied."""
        url = self.DATABASE_URL
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+asyncpg://", 1)
        elif url.startswith("postgresql://") and "+asyncpg" not in url:
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
        return url
    
    # Redis
    REDIS_URL: str = "redis://redis:6379/0"
    
    # LLM API Keys
    ANTHROPIC_API_KEY: Optional[str] = None
    VOYAGE_API_KEY: Optional[str] = None
    
    # Application
    SECRET_KEY: str = "change-me-in-production"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"
    ALLOWED_ORIGINS: str = "http://localhost:3000"
    
    # Model Configuration
    USE_FALLBACK_MODEL: bool = True
    FALLBACK_MODEL: str = "claude-haiku-4-5-20251001"
    PRIMARY_MODEL: str = "claude-sonnet-4-20250514"
    
    # Rate Limiting
    TRIAGE_RATE_LIMIT: str = "100/hour"
    
    # PII Redaction
    PRESIDIO_ANALYZER_LANGUAGE: str = "en"
    
    # Vector Search
    EMBEDDING_DIMENSION: int = 1024
    VECTOR_SIMILARITY_THRESHOLD: float = 0.65
    VECTOR_TOP_K: int = 10
    
    # Guardrails
    ENABLE_PROMPT_INJECTION_DETECTION: bool = True
    ENABLE_PII_REDACTION: bool = True
    
    # Pipeline
    PIPELINE_VERSION: str = "1.0.0"
    MAX_TRIAGE_LATENCY_MS: int = 30000
    MAX_RETRIES: int = 3
    
    @property
    def is_production(self) -> bool:
        """Check if running in production mode."""
        return not self.DEBUG


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


# Global settings instance
settings = get_settings()
