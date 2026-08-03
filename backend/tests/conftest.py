"""Pytest configuration and shared fixtures.

Tests run against in-memory SQLite so the suite needs no external services.
The Postgres-only column types degrade to portable equivalents via
``app.models.types`` — see that module for the mechanism.
"""

import json
import os
from collections.abc import AsyncGenerator
from pathlib import Path

# Environment must be set before app.config is imported anywhere.
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("GOOGLE_API_KEY", "test-key-not-used")
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")
os.environ.setdefault("AUTO_TRIAGE_ON_SUBMIT", "false")
os.environ.setdefault("LOG_LEVEL", "WARNING")

import pytest
import pytest_asyncio
from app.models.base import Base
from app.models.enums import (
    AbuseCategory,
    RecommendedAction,
    ReportSource,
    SeverityLevel,
)
from app.schemas.report import ReportCreate
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest_asyncio.fixture
async def engine():
    """A fresh in-memory database per test.

    StaticPool keeps every connection pointed at the same in-memory database;
    without it each connection would see an empty schema.
    """
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False,
        future=True,
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(engine) -> AsyncGenerator[AsyncSession, None]:
    """A database session bound to the per-test engine."""
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        yield session
        await session.rollback()


@pytest_asyncio.fixture
async def client(engine) -> AsyncGenerator[AsyncClient, None]:
    """An HTTP client wired to the app with the test database injected."""
    from app.api.deps import get_db, reset_rate_limits
    from app.main import app

    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    reset_rate_limits()
    app.dependency_overrides[get_db] = _override_get_db

    # raise_app_exceptions=False so the app's own 500 handler produces the
    # response instead of the exception propagating into the test.
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Data fixtures
# ---------------------------------------------------------------------------
@pytest.fixture
def sample_report_payload() -> dict:
    """A valid POST /reports body."""
    return {
        "reporter_user_id": "reporter_123",
        "reported_user_id": "target_456",
        "report_text": "This user keeps sending me threatening messages after I blocked them.",
        "reported_content_type": "message",
        "reported_content_id": "content_789",
        "report_source": "user",
    }


@pytest.fixture
def sample_report_create(sample_report_payload) -> ReportCreate:
    """The same payload as a validated schema object."""
    return ReportCreate(**sample_report_payload)


@pytest_asyncio.fixture
async def created_report(db_session, sample_report_create):
    """A report persisted in the test database."""
    from app.services.report_service import ReportService

    report = await ReportService(db_session).create_report(sample_report_create)
    await db_session.commit()
    return report


@pytest.fixture
def sample_policy_text() -> str:
    """A small markdown policy document for chunker/RAG tests."""
    return """# Community Guidelines

## Harassment Policy

Harassment is targeted, repeated, unwanted behavior intended to intimidate,
demean, or cause emotional distress to individuals.

Prohibited behaviors include:
- Cyberstalking or following a user across multiple posts
- Creating new accounts to contact someone after being blocked
- Doxxing (publishing private information)
- Coordinated harassment campaigns

## Spam Policy

Spam is unsolicited bulk content intended to disrupt normal conversation.
Prohibited behaviors include:
- Bot networks posting promotional content
- Fake reviews for commercial gain
- Repetitive posting of identical content
"""


@pytest.fixture
def injection_attempts() -> list[dict]:
    """Labelled injection attempts from the shared fixture file."""
    return json.loads((FIXTURES_DIR / "injection_attempts.json").read_text())


@pytest.fixture
def labelled_reports() -> list[dict]:
    """Labelled sample reports from the shared fixture file."""
    return json.loads((FIXTURES_DIR / "sample_reports.json").read_text())


# ---------------------------------------------------------------------------
# Fake LLM plumbing
# ---------------------------------------------------------------------------
class FakeChain:
    """Stand-in for an agent chain that returns a canned output."""

    def __init__(self, output, usage_tokens: int = 100):
        from app.llm import LLMUsage

        self.output = output
        self.usage = LLMUsage(
            input_tokens=usage_tokens, output_tokens=0, model="fake-model", calls=1
        )
        self.calls: list[dict] = []

    async def __call__(self, **kwargs):
        self.calls.append(kwargs)
        return self.output, self.usage


@pytest.fixture
def fake_classification():
    """A confident harassment classification."""
    from app.agents.chains import ClassificationOutput

    return ClassificationOutput(
        primary_category=AbuseCategory.HARASSMENT_BULLYING,
        secondary_category=None,
        confidence=0.92,
        reasoning="The reporter describes repeated unwanted contact after blocking.",
    )


@pytest.fixture
def fake_severity():
    """A P2 severity score."""
    from app.agents.chains import SeverityOutput

    return SeverityOutput(
        severity=SeverityLevel.P2_MEDIUM,
        confidence=0.85,
        priority_score=65,
        reasoning="Repeated contact but no credible threat of physical harm.",
    )


@pytest.fixture
def fake_action():
    """A temporary suspension recommendation."""
    from app.agents.chains import ActionOutput

    return ActionOutput(
        recommended_action=RecommendedAction.TEMP_SUSPEND_7D,
        confidence=0.88,
        justification="Block evasion is explicitly prohibited by the harassment policy.",
        policy_citations=[],
    )


@pytest.fixture
def patched_pipeline(monkeypatch, fake_classification, fake_severity, fake_action):
    """Patch all three agent chains and RAG retrieval with deterministic fakes.

    Returns the fakes so a test can assert on what each agent received.
    """
    from app.agents.chains import ActionChain, ClassificationChain, SeverityChain
    from app.rag.retriever import PolicyRetriever

    classifier = FakeChain(fake_classification)
    severity = FakeChain(fake_severity)
    action = FakeChain(fake_action)

    monkeypatch.setattr(ClassificationChain, "classify", lambda self, **kw: classifier(**kw))
    monkeypatch.setattr(SeverityChain, "score_severity", lambda self, **kw: severity(**kw))
    monkeypatch.setattr(ActionChain, "recommend_action", lambda self, **kw: action(**kw))

    async def _no_policies(self, **kwargs):
        return []

    monkeypatch.setattr(PolicyRetriever, "retrieve_for_classification", _no_policies)

    return {
        "classifier": classifier,
        "severity": severity,
        "action": action,
        "source": ReportSource.USER,
    }
