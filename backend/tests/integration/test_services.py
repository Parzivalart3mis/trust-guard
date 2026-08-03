"""Integration tests for the service layer against a real database session."""

import pytest
from app.models.audit_log import AuditLog
from app.models.enums import (
    AbuseCategory,
    ContentType,
    RecommendedAction,
    ReportSource,
    ReportStatus,
    SeverityLevel,
)
from app.models.policy_chunk import PolicyChunk
from app.models.triage_result import TriageResult
from app.schemas.policy import PolicyUploadRequest
from app.schemas.report import ReportCreate, ReportFilter, ReportUpdate
from app.services.dashboard_service import DashboardService
from app.services.policy_service import PolicyService
from app.services.report_service import ReportService
from sqlalchemy import select

pytestmark = pytest.mark.integration


async def _make_triage(session, report, **overrides):
    """Attach a triage result to a report."""
    defaults = {
        "report_id": report.id,
        "primary_category": AbuseCategory.HARASSMENT_BULLYING,
        "category_confidence": 0.9,
        "category_reasoning": "reasoning",
        "severity": SeverityLevel.P2_MEDIUM,
        "severity_confidence": 0.85,
        "severity_reasoning": "reasoning",
        "priority_score": 60,
        "recommended_action": RecommendedAction.WARN_USER,
        "action_confidence": 0.88,
        "action_justification": "justification",
        "policy_citations": [],
        "grounding_score": 0.8,
        "model_used": "gemini-2.5-pro",
        "total_tokens_used": 1200,
        "total_latency_ms": 3400,
        "pipeline_version": "2.0.0",
        "guardrails_triggered": [],
        "requires_human_review": False,
        "is_auto_actionable": True,
    }
    defaults.update(overrides)
    triage = TriageResult(**defaults)
    session.add(triage)
    await session.flush()
    return triage


class TestReportService:
    """Report CRUD, filtering and the audit trail."""

    async def test_create_persists_metadata(self, db_session):
        """`metadata=` collided with SQLAlchemy's reserved attribute before."""
        report = await ReportService(db_session).create_report(
            ReportCreate(
                reporter_user_id="r1",
                reported_user_id="u2",
                report_text="A user is spamming crypto links everywhere.",
                report_source=ReportSource.USER,
                metadata={"channel": "mobile", "app_version": "3.2.1"},
            )
        )
        assert report.id
        assert report.status is ReportStatus.SUBMITTED
        assert report.report_metadata == {"channel": "mobile", "app_version": "3.2.1"}

    async def test_create_writes_an_audit_event(self, db_session, sample_report_create):
        report = await ReportService(db_session).create_report(sample_report_create)
        events = (
            (await db_session.execute(select(AuditLog).where(AuditLog.report_id == report.id)))
            .scalars()
            .all()
        )
        assert [e.event_type for e in events] == ["report.submitted"]
        assert events[0].actor == "user:reporter_123"

    async def test_get_report_eager_loads_triage(self, db_session, created_report):
        """Serialisation touches triage_result; a lazy load would raise."""
        await _make_triage(db_session, created_report)
        await db_session.commit()

        service = ReportService(db_session)
        db_session.expunge_all()
        fetched = await service.get_report(created_report.id)
        assert fetched.triage_result is not None
        assert fetched.primary_category is AbuseCategory.HARASSMENT_BULLYING

    async def test_get_missing_report_returns_none(self, db_session):
        result = await ReportService(db_session).get_report("00000000-0000-0000-0000-000000000000")
        assert result is None

    async def test_list_returns_items_and_total(self, db_session):
        """The count query used a non-existent API and raised on every call."""
        service = ReportService(db_session)
        for i in range(5):
            await service.create_report(
                ReportCreate(
                    reporter_user_id=f"r{i}",
                    reported_user_id="target",
                    report_text=f"Report number {i} about repeated abuse.",
                )
            )
        await db_session.commit()

        reports, total = await service.list_reports(ReportFilter(per_page=2))
        assert total == 5
        assert len(reports) == 2

    async def test_pagination_walks_the_result_set(self, db_session):
        service = ReportService(db_session)
        for i in range(5):
            await service.create_report(
                ReportCreate(
                    reporter_user_id=f"r{i}",
                    reported_user_id="target",
                    report_text=f"Report number {i} about repeated abuse.",
                )
            )
        await db_session.commit()

        page1, _ = await service.list_reports(ReportFilter(page=1, per_page=3))
        page2, _ = await service.list_reports(ReportFilter(page=2, per_page=3))
        assert len(page1) == 3
        assert len(page2) == 2
        assert {r.id for r in page1}.isdisjoint({r.id for r in page2})

    async def test_status_filter(self, db_session, created_report):
        service = ReportService(db_session)
        created_report.status = ReportStatus.TRIAGED
        await db_session.commit()

        _triaged, total = await service.list_reports(ReportFilter(status=ReportStatus.TRIAGED))
        assert total == 1
        submitted, total_submitted = await service.list_reports(
            ReportFilter(status=ReportStatus.SUBMITTED)
        )
        assert total_submitted == 0
        assert submitted == []

    async def test_reporter_and_reported_filters(self, db_session, created_report):
        service = ReportService(db_session)
        _, by_reporter = await service.list_reports(ReportFilter(reporter_id="reporter_123"))
        _, by_reported = await service.list_reports(ReportFilter(reported_id="target_456"))
        _, by_other = await service.list_reports(ReportFilter(reporter_id="nobody"))
        assert by_reporter == 1
        assert by_reported == 1
        assert by_other == 0

    async def test_category_filter_joins_triage(self, db_session, created_report):
        await _make_triage(db_session, created_report, primary_category=AbuseCategory.FRAUD_SCAM)
        await db_session.commit()

        service = ReportService(db_session)
        _, matching = await service.list_reports(ReportFilter(category=AbuseCategory.FRAUD_SCAM))
        _, other = await service.list_reports(ReportFilter(category=AbuseCategory.HATE_SPEECH))
        assert matching == 1
        assert other == 0

    async def test_requires_review_filter(self, db_session, created_report):
        await _make_triage(db_session, created_report, requires_human_review=True)
        await db_session.commit()

        _, count = await ReportService(db_session).list_reports(ReportFilter(requires_review=True))
        assert count == 1

    async def test_search_matches_report_text(self, db_session):
        service = ReportService(db_session)
        await service.create_report(
            ReportCreate(
                reporter_user_id="r1",
                reported_user_id="u1",
                report_text="This account is running a cryptocurrency giveaway scam.",
            )
        )
        await service.create_report(
            ReportCreate(
                reporter_user_id="r2",
                reported_user_id="u2",
                report_text="Someone posted hateful slurs in the comments.",
            )
        )
        await db_session.commit()

        _, hits = await service.list_reports(ReportFilter(search="cryptocurrency"))
        assert hits == 1

    async def test_sort_order_is_respected(self, db_session):
        service = ReportService(db_session)
        for i in range(3):
            await service.create_report(
                ReportCreate(
                    reporter_user_id=f"r{i}",
                    reported_user_id="t",
                    report_text=f"Report {i} describing ongoing abusive behaviour.",
                )
            )
        await db_session.commit()

        newest, _ = await service.list_reports(ReportFilter(sort_order="desc"))
        oldest, _ = await service.list_reports(ReportFilter(sort_order="asc"))
        assert newest[0].id == oldest[-1].id

    async def test_sort_by_priority_uses_triage_join(self, db_session):
        service = ReportService(db_session)
        low = await service.create_report(
            ReportCreate(
                reporter_user_id="r1",
                reported_user_id="t1",
                report_text="A low priority report about minor spam behaviour.",
            )
        )
        high = await service.create_report(
            ReportCreate(
                reporter_user_id="r2",
                reported_user_id="t2",
                report_text="A high priority report about credible violent threats.",
            )
        )
        await _make_triage(db_session, low, priority_score=10)
        await _make_triage(db_session, high, priority_score=95)
        await db_session.commit()

        results, _ = await service.list_reports(ReportFilter(sort_by="priority", sort_order="desc"))
        assert results[0].id == high.id

    async def test_update_persists_reviewer_notes(self, db_session, created_report):
        """reviewer_notes were accepted by the API and then dropped."""
        service = ReportService(db_session)
        updated = await service.update_report(
            created_report,
            ReportUpdate(status=ReportStatus.ACTION_TAKEN, reviewer_notes="Confirmed."),
            reviewer_id="mod_7",
        )
        assert updated.status is ReportStatus.ACTION_TAKEN
        assert updated.reviewer_notes == "Confirmed."

    async def test_update_writes_an_audit_event(self, db_session, created_report):
        service = ReportService(db_session)
        await service.update_report(
            created_report,
            ReportUpdate(status=ReportStatus.DISMISSED, reviewer_notes="Not a violation"),
            reviewer_id="mod_7",
        )
        events = await service.get_audit_trail(created_report.id)
        update_events = [e for e in events if e.event_type == "report.updated"]
        assert update_events
        assert update_events[0].actor == "reviewer:mod_7"
        assert update_events[0].details["new_status"] == "dismissed"

    async def test_audit_trail_is_chronological(self, db_session, created_report):
        service = ReportService(db_session)
        await service.update_report(
            created_report, ReportUpdate(status=ReportStatus.TRIAGED), "mod_1"
        )
        events = await service.get_audit_trail(created_report.id)
        assert [e.event_type for e in events] == ["report.submitted", "report.updated"]


class TestPolicyService:
    """Policy indexing and retrieval bookkeeping."""

    @pytest.fixture(autouse=True)
    def stub_embedder(self, monkeypatch):
        """Deterministic embeddings so the tests need no network."""

        class _Stub:
            async def aembed(self, texts, task_type=None):
                return [[0.1] * 8 for _ in texts]

        monkeypatch.setattr("app.services.policy_service.get_embedder", lambda: _Stub())

    async def test_upload_chunks_and_indexes(self, db_session, sample_policy_text):
        service = PolicyService(db_session)
        policy = await service.upload_policy(
            PolicyUploadRequest(
                name="Harassment Policy",
                category=AbuseCategory.HARASSMENT_BULLYING,
                source_text=sample_policy_text,
            )
        )
        await db_session.commit()

        chunks = await service.get_policy_chunks(policy.id)
        assert len(chunks) >= 2
        # `metadata=` is reserved; the attribute is chunk_metadata.
        assert all(c.chunk_metadata["document_name"] == "Harassment Policy" for c in chunks)

    async def test_reindex_replaces_rather_than_duplicates(self, db_session, sample_policy_text):
        """The old implementation ran a SELECT and called it a delete."""
        service = PolicyService(db_session)
        policy = await service.upload_policy(
            PolicyUploadRequest(name="Policy", source_text=sample_policy_text)
        )
        await db_session.commit()
        original = len(await service.get_policy_chunks(policy.id))

        await service.reindex_policy(policy)
        await db_session.commit()

        total = (
            (
                await db_session.execute(
                    select(PolicyChunk).where(PolicyChunk.document_id == policy.id)
                )
            )
            .scalars()
            .all()
        )
        assert len(total) == original

    async def test_chunk_counts_are_batched(self, db_session, sample_policy_text):
        service = PolicyService(db_session)
        a = await service.upload_policy(
            PolicyUploadRequest(name="A", source_text=sample_policy_text)
        )
        b = await service.upload_policy(
            PolicyUploadRequest(name="B", source_text=sample_policy_text)
        )
        await db_session.commit()

        counts = await service.chunk_counts([a.id, b.id])
        assert set(counts) == {str(a.id), str(b.id)}
        assert all(v > 0 for v in counts.values())

    async def test_chunk_counts_of_nothing(self, db_session):
        assert await PolicyService(db_session).chunk_counts([]) == {}

    async def test_deactivate_hides_from_listing(self, db_session, sample_policy_text):
        service = PolicyService(db_session)
        policy = await service.upload_policy(
            PolicyUploadRequest(name="Retired", source_text=sample_policy_text)
        )
        await service.deactivate_policy(policy)
        await db_session.commit()

        assert await service.list_policies() == []
        assert len(await service.list_policies(include_inactive=True)) == 1


class TestDashboardService:
    """Aggregate statistics."""

    async def test_empty_database_returns_zeros(self, db_session):
        stats = await DashboardService(db_session).get_stats()
        assert stats.total_reports == 0
        assert stats.escalation_rate == 0.0
        assert stats.avg_confidence == 0.0
        assert stats.model_usage == {}

    async def test_counts_and_distributions(self, db_session):
        service = ReportService(db_session)
        reports = []
        for i in range(3):
            reports.append(
                await service.create_report(
                    ReportCreate(
                        reporter_user_id=f"r{i}",
                        reported_user_id="repeat_offender",
                        report_text=f"Report {i} describing sustained harassment.",
                        reported_content_type=ContentType.MESSAGE,
                    )
                )
            )
        await _make_triage(db_session, reports[0], primary_category=AbuseCategory.FRAUD_SCAM)
        await _make_triage(
            db_session,
            reports[1],
            primary_category=AbuseCategory.HATE_SPEECH,
            severity=SeverityLevel.P1_HIGH,
            requires_human_review=True,
            is_auto_actionable=False,
        )
        await db_session.commit()

        stats = await DashboardService(db_session).get_stats()
        assert stats.total_reports == 3
        assert stats.category_distribution.fraud_scam == 1
        assert stats.category_distribution.hate_speech == 1
        assert stats.severity_distribution.P1_high == 1
        assert stats.escalation_rate == 0.5
        assert stats.auto_actionable_rate == 0.5
        assert stats.model_usage == {"gemini-2.5-pro": 2}
        assert stats.total_tokens_used == 2400

    async def test_top_reported_users(self, db_session):
        service = ReportService(db_session)
        for i in range(3):
            await service.create_report(
                ReportCreate(
                    reporter_user_id=f"r{i}",
                    reported_user_id="worst_offender",
                    report_text=f"Report {i} describing sustained harassment.",
                )
            )
        await service.create_report(
            ReportCreate(
                reporter_user_id="rx",
                reported_user_id="minor_offender",
                report_text="One-off report about a rude comment thread.",
            )
        )
        await db_session.commit()

        stats = await DashboardService(db_session).get_stats()
        assert stats.top_reported_users[0].user_id == "worst_offender"
        assert stats.top_reported_users[0].report_count == 3

    async def test_volume_trend_has_data(self, db_session, created_report):
        """This endpoint previously returned a hardcoded empty list."""
        trend = await DashboardService(db_session).get_trends(metric="volume", period="7d")
        assert trend.metric == "volume"
        assert trend.data
        assert sum(p.count for p in trend.data) == 1

    async def test_escalation_rate_trend(self, db_session, created_report):
        await _make_triage(db_session, created_report, requires_human_review=True)
        await db_session.commit()

        trend = await DashboardService(db_session).get_trends(
            metric="escalation_rate", period="30d"
        )
        assert trend.data
        assert trend.data[0].value == 1.0

    @pytest.mark.parametrize("metric", ["nonsense", "drop table"])
    async def test_unknown_metric_is_rejected(self, db_session, metric):
        with pytest.raises(ValueError, match="Unknown metric"):
            await DashboardService(db_session).get_trends(metric=metric)

    async def test_unknown_period_is_rejected(self, db_session):
        with pytest.raises(ValueError, match="Unknown period"):
            await DashboardService(db_session).get_trends(period="5y")

    def test_system_info_reports_google(self):
        info = DashboardService.get_system_info()
        assert info.llm_provider == "google-gemini"
        assert info.primary_model.startswith("gemini")
        assert "prompt_injection_detection" in info.guardrails
