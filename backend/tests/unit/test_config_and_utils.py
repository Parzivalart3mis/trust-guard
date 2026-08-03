"""Unit tests for configuration, logging and error types."""

import pytest
from app.config import Settings
from app.utils.exceptions import (
    EmbeddingError,
    GuardrailError,
    InvalidOutputError,
    LLMError,
    PolicyNotFoundError,
    PromptInjectionDetected,
    RAGError,
    ReportNotFoundError,
    TriageError,
)
from app.utils.logging import bind_request_id, configure_logging, get_logger


class TestDatabaseUrlNormalisation:
    """Hosted Postgres providers hand out URLs asyncpg cannot use directly."""

    @pytest.mark.parametrize(
        "given,expected_prefix",
        [
            ("postgresql://u:p@host/db", "postgresql+asyncpg://"),
            ("postgres://u:p@host/db", "postgresql+asyncpg://"),
            ("postgresql+asyncpg://u:p@host/db", "postgresql+asyncpg://"),
        ],
    )
    def test_driver_is_normalised(self, given, expected_prefix):
        settings = Settings(DATABASE_URL=given)
        assert settings.async_database_url.startswith(expected_prefix)

    def test_sslmode_is_translated_not_dropped(self):
        """asyncpg rejects `sslmode` but accepts `ssl`.

        Dropping it would silently fall back to asyncpg's `prefer` default,
        which tolerates an unencrypted connection.
        """
        settings = Settings(DATABASE_URL="postgresql://u:p@host/db?sslmode=require")
        url = settings.async_database_url
        assert "sslmode" not in url
        assert "ssl=require" in url

    @pytest.mark.parametrize(
        "raw",
        [
            "postgresql://u:p@ep-x.us-east-2.aws.neon.tech/neondb?sslmode=require",
            "postgresql://u:p@ep-x.aws.neon.tech/neondb?sslmode=require&channel_binding=require",
            "postgresql://u:p@ep-x-pooler.aws.neon.tech/neondb?sslmode=require",
            "postgresql://postgres.ref:p@aws-0-us-east-1.pooler.supabase.com:5432/postgres",
            "postgres://u:p@host:5432/db",
        ],
    )
    def test_hosted_urls_produce_valid_asyncpg_kwargs(self, raw):
        """Every param SQLAlchemy forwards must be one asyncpg accepts."""
        import inspect

        import asyncpg
        from sqlalchemy.dialects.postgresql import asyncpg as pg_dialect
        from sqlalchemy.engine.url import make_url

        url = Settings(DATABASE_URL=raw).async_database_url
        _, params = pg_dialect.dialect().create_connect_args(make_url(url))

        accepted = set(inspect.signature(asyncpg.connect).parameters)
        rejected = set(params) - accepted
        assert not rejected, f"asyncpg would raise TypeError on: {sorted(rejected)}"

    def test_libpq_only_params_are_removed(self):
        settings = Settings(
            DATABASE_URL="postgresql://u:p@host/db?channel_binding=require&target_session_attrs=rw"
        )
        url = settings.async_database_url
        assert "channel_binding" not in url
        assert "target_session_attrs" not in url

    def test_asyncpg_params_are_preserved(self):
        """Anything asyncpg understands must survive the rewrite."""
        settings = Settings(DATABASE_URL="postgresql://u:p@host/db?application_name=trustguard")
        assert "application_name=trustguard" in settings.async_database_url

    def test_sqlite_is_left_alone(self):
        settings = Settings(DATABASE_URL="sqlite+aiosqlite:///:memory:")
        assert settings.async_database_url == "sqlite+aiosqlite:///:memory:"
        assert settings.is_sqlite is True


class TestSettingsValidation:
    """Configuration guardrails."""

    def test_bad_log_level_is_rejected(self):
        with pytest.raises(ValueError, match="LOG_LEVEL"):
            Settings(LOG_LEVEL="chatty")

    def test_log_level_is_upcased(self):
        assert Settings(LOG_LEVEL="debug").LOG_LEVEL == "DEBUG"

    def test_embedding_dimension_is_bounded(self):
        """gemini-embedding-001 supports 128-3072 dimensions."""
        with pytest.raises(ValueError):
            Settings(EMBEDDING_DIMENSION=99)
        with pytest.raises(ValueError):
            Settings(EMBEDDING_DIMENSION=5000)

    def test_similarity_threshold_is_bounded(self):
        with pytest.raises(ValueError):
            Settings(VECTOR_SIMILARITY_THRESHOLD=1.5)

    def test_origins_are_split(self):
        settings = Settings(ALLOWED_ORIGINS="http://a.com, http://b.com ,")
        assert settings.allowed_origin_list == ["http://a.com", "http://b.com"]

    def test_llm_configured_reflects_the_key(self):
        assert Settings(GOOGLE_API_KEY=None).llm_configured is False
        assert Settings(GOOGLE_API_KEY="abc").llm_configured is True

    def test_defaults_target_gemini(self):
        settings = Settings()
        assert settings.PRIMARY_MODEL.startswith("gemini")
        assert settings.FALLBACK_MODEL.startswith("gemini")
        assert settings.EMBEDDING_MODEL.startswith("gemini")

    def test_production_flag_is_the_inverse_of_debug(self):
        assert Settings(DEBUG=True).is_production is False
        assert Settings(DEBUG=False).is_production is True


class TestExceptions:
    """Exception hierarchy and payloads."""

    def test_hierarchy(self):
        assert issubclass(LLMError, TriageError)
        assert issubclass(InvalidOutputError, LLMError)
        assert issubclass(EmbeddingError, RAGError)
        assert issubclass(PolicyNotFoundError, RAGError)
        assert issubclass(PromptInjectionDetected, GuardrailError)
        assert issubclass(ReportNotFoundError, TriageError)

    def test_invalid_output_carries_validation_errors(self):
        error = InvalidOutputError("bad", raw_output="{}", validation_errors=["score: required"])
        assert error.validation_errors == ["score: required"]
        assert error.raw_output == "{}"
        assert error.details["validation_errors"] == ["score: required"]

    def test_report_not_found_includes_the_id(self):
        error = ReportNotFoundError("abc-123")
        assert "abc-123" in error.message
        assert error.report_id == "abc-123"

    def test_rag_error_records_the_operation(self):
        assert RAGError("boom", "retrieve").operation == "retrieve"

    def test_embedding_error_truncates_the_preview(self):
        error = EmbeddingError("boom", text_preview="hello")
        assert error.operation == "embed"
        assert error.details["text_preview"] == "hello"

    def test_prompt_injection_carries_the_evidence(self):
        error = PromptInjectionDetected("found", 0.9, ["direct_override"])
        assert error.confidence == 0.9
        assert error.patterns == ["direct_override"]
        assert error.guardrail_type == "prompt_injection"


class TestLogging:
    """Structured logging setup."""

    def test_configure_is_idempotent(self):
        configure_logging("INFO")
        configure_logging("DEBUG")
        assert get_logger("test") is not None

    def test_request_id_binding_does_not_raise(self):
        bind_request_id("req-123")
        get_logger("test").info("hello")
