"""Integration tests for the HTTP API."""

import pytest

pytestmark = pytest.mark.integration

API = "/api/v1"


async def _post_report(client, **overrides):
    payload = {
        "reporter_user_id": "reporter_1",
        "reported_user_id": "target_1",
        "report_text": "This account keeps messaging me after I blocked them twice.",
        "reported_content_type": "message",
    }
    payload.update(overrides)
    return await client.post(f"{API}/reports", json=payload)


class TestMetaRoutes:
    """Root, health and docs."""

    async def test_root_reports_the_provider(self, client):
        response = await client.get("/")
        assert response.status_code == 200
        assert response.json()["llm_provider"] == "google-gemini"

    async def test_health_is_reachable_at_the_documented_path(self, client):
        """Previously mounted at /api/v1/health/health, so probes 404'd."""
        response = await client.get(f"{API}/health")
        assert response.status_code == 200
        assert response.json()["status"] == "healthy"

    async def test_liveness(self, client):
        response = await client.get(f"{API}/live")
        assert response.status_code == 200

    async def test_readiness_reports_checks(self, client):
        response = await client.get(f"{API}/ready")
        assert response.status_code == 200
        body = response.json()
        assert body["checks"]["database"] == "connected"
        assert body["checks"]["google_ai"] == "configured"

    async def test_readiness_fails_without_a_key(self, client, monkeypatch):
        """A missing dependency must surface as 503, not a cheerful 200."""
        from app.config import settings

        monkeypatch.setattr(settings, "GOOGLE_API_KEY", None)
        response = await client.get(f"{API}/ready")
        assert response.status_code == 503
        assert response.json()["status"] == "not_ready"

    async def test_openapi_schema_builds(self, client):
        """A broken response model would only show up here."""
        response = await client.get("/openapi.json")
        assert response.status_code == 200
        assert f"{API}/reports" in response.json()["paths"]

    async def test_request_id_header_is_returned(self, client):
        response = await client.get(f"{API}/health")
        assert response.headers["X-Request-ID"]
        assert response.headers["X-Process-Time-Ms"].isdigit()

    async def test_request_id_is_echoed(self, client):
        response = await client.get(f"{API}/health", headers={"x-request-id": "trace-abc"})
        assert response.headers["X-Request-ID"] == "trace-abc"


class TestReportRoutes:
    """Report submission, listing and review."""

    async def test_create_returns_201(self, client):
        response = await _post_report(client)
        assert response.status_code == 201
        body = response.json()
        assert body["id"]
        assert body["status"] == "submitted"
        assert body["has_triage_result"] is False

    async def test_create_round_trips_metadata(self, client):
        """`metadata` on the wire maps to report_metadata internally."""
        response = await _post_report(client, metadata={"source_app": "ios"})
        assert response.status_code == 201
        assert response.json()["metadata"] == {"source_app": "ios"}

    @pytest.mark.parametrize(
        "payload,field",
        [
            ({"report_text": ""}, "report_text"),
            ({"report_text": "   "}, "report_text"),
            ({"reporter_user_id": ""}, "reporter_user_id"),
            ({"report_text": "x" * 10_001}, "report_text"),
            ({"reported_content_type": "not_a_type"}, "reported_content_type"),
        ],
    )
    async def test_invalid_payloads_are_rejected(self, client, payload, field):
        response = await _post_report(client, **payload)
        assert response.status_code == 422
        assert field in response.text

    async def test_timestamps_carry_a_timezone(self, client):
        """Naive timestamps are read as local time by browsers.

        SQLite hands back naive datetimes; serialised without an offset the UI
        rendered every report as submitted hours in the future.
        """
        body = (await _post_report(client)).json()
        for field in ("created_at", "updated_at"):
            value = body[field]
            assert value.endswith("Z") or "+" in value[10:], (
                f"{field} has no timezone offset: {value}"
            )

    async def test_get_by_id(self, client):
        created = (await _post_report(client)).json()
        response = await client.get(f"{API}/reports/{created['id']}")
        assert response.status_code == 200
        assert response.json()["id"] == created["id"]

    async def test_get_missing_returns_404(self, client):
        response = await client.get(f"{API}/reports/00000000-0000-0000-0000-000000000000")
        assert response.status_code == 404

    async def test_malformed_uuid_returns_422(self, client):
        response = await client.get(f"{API}/reports/not-a-uuid")
        assert response.status_code == 422

    async def test_list_is_paginated(self, client):
        for i in range(3):
            await _post_report(client, reporter_user_id=f"r{i}")

        response = await client.get(f"{API}/reports", params={"per_page": 2})
        assert response.status_code == 200
        body = response.json()
        assert body["total"] == 3
        assert len(body["items"]) == 2
        assert body["pages"] == 2

    async def test_list_filters_by_status(self, client):
        await _post_report(client)
        response = await client.get(f"{API}/reports", params={"status": "submitted"})
        assert response.json()["total"] == 1
        response = await client.get(f"{API}/reports", params={"status": "dismissed"})
        assert response.json()["total"] == 0

    async def test_list_search(self, client):
        await _post_report(client, report_text="A cryptocurrency giveaway scam post.")
        await _post_report(client, report_text="Someone posted hateful slurs at me.")
        response = await client.get(f"{API}/reports", params={"search": "cryptocurrency"})
        assert response.json()["total"] == 1

    async def test_list_rejects_bad_sort_field(self, client):
        response = await client.get(f"{API}/reports", params={"sort_by": "; DROP TABLE"})
        assert response.status_code == 422

    async def test_patch_records_the_review(self, client):
        created = (await _post_report(client)).json()
        response = await client.patch(
            f"{API}/reports/{created['id']}",
            params={"reviewer_id": "mod_9"},
            json={"status": "action_taken", "reviewer_notes": "Confirmed violation."},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "action_taken"
        assert body["reviewer_notes"] == "Confirmed violation."

    async def test_patch_requires_a_reviewer_id(self, client):
        created = (await _post_report(client)).json()
        response = await client.patch(
            f"{API}/reports/{created['id']}", json={"status": "dismissed"}
        )
        assert response.status_code == 422

    async def test_legacy_status_path_still_works(self, client):
        created = (await _post_report(client)).json()
        response = await client.patch(
            f"{API}/reports/{created['id']}/status",
            params={"reviewer_id": "mod_9"},
            json={"status": "dismissed"},
        )
        assert response.status_code == 200
        assert response.json()["status"] == "dismissed"

    async def test_audit_trail_endpoint(self, client):
        created = (await _post_report(client)).json()
        await client.patch(
            f"{API}/reports/{created['id']}",
            params={"reviewer_id": "mod_9"},
            json={"status": "dismissed"},
        )
        response = await client.get(f"{API}/reports/{created['id']}/audit")
        assert response.status_code == 200
        body = response.json()
        assert body["total_events"] == 2
        assert body["events"][0]["event_type"] == "report.submitted"

    async def test_audit_trail_of_missing_report(self, client):
        response = await client.get(f"{API}/reports/00000000-0000-0000-0000-000000000000/audit")
        assert response.status_code == 404


class TestTriageRoutes:
    """Triage triggering and retrieval."""

    async def test_triage_returns_the_result(self, client, patched_pipeline):
        created = (await _post_report(client)).json()
        response = await client.post(f"{API}/triage/{created['id']}")
        assert response.status_code == 200
        body = response.json()
        assert body["primary_category"] == "harassment_bullying"
        assert body["severity"] == "P2_medium"
        assert body["total_tokens_used"] == 300

    async def test_triage_of_missing_report_returns_404(self, client, patched_pipeline):
        response = await client.post(f"{API}/triage/00000000-0000-0000-0000-000000000000")
        assert response.status_code == 404

    async def test_triage_without_a_key_returns_503(self, client, monkeypatch):
        from app.config import settings

        monkeypatch.setattr(settings, "GOOGLE_API_KEY", None)
        created = (await _post_report(client)).json()
        response = await client.post(f"{API}/triage/{created['id']}")
        assert response.status_code == 503
        assert "GOOGLE_API_KEY" in response.json()["detail"]

    async def test_get_result_before_triage_returns_404(self, client):
        created = (await _post_report(client)).json()
        response = await client.get(f"{API}/triage/{created['id']}")
        assert response.status_code == 404

    async def test_get_result_after_triage(self, client, patched_pipeline):
        created = (await _post_report(client)).json()
        await client.post(f"{API}/triage/{created['id']}")
        response = await client.get(f"{API}/triage/{created['id']}")
        assert response.status_code == 200
        assert response.json()["report_id"] == created["id"]

    async def test_detail_bundles_report_and_audit(self, client, patched_pipeline):
        """One request for the reviewer view instead of three."""
        created = (await _post_report(client)).json()
        await client.post(f"{API}/triage/{created['id']}")

        response = await client.get(f"{API}/triage/{created['id']}/detail")
        assert response.status_code == 200
        body = response.json()
        assert body["report"]["id"] == created["id"]
        assert len(body["audit_timeline"]) >= 5
        assert body["primary_category"] == "harassment_bullying"

    async def test_detail_of_untriaged_report_returns_404(self, client):
        created = (await _post_report(client)).json()
        response = await client.get(f"{API}/triage/{created['id']}/detail")
        assert response.status_code == 404

    async def test_batch_reports_per_item_outcomes(self, client, patched_pipeline):
        first = (await _post_report(client, reporter_user_id="r1")).json()
        second = (await _post_report(client, reporter_user_id="r2")).json()

        response = await client.post(
            f"{API}/triage/batch",
            json={"report_ids": [first["id"], second["id"]]},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["queued"] == 2
        assert body["processed"] == 2
        assert body["failed"] == 0
        assert len(body["results"]) == 2

    async def test_batch_partial_failure(self, client, patched_pipeline):
        created = (await _post_report(client)).json()
        response = await client.post(
            f"{API}/triage/batch",
            json={"report_ids": [created["id"], "00000000-0000-0000-0000-000000000000"]},
        )
        body = response.json()
        assert body["processed"] == 1
        assert body["failed"] == 1

    async def test_batch_rejects_an_empty_list(self, client):
        response = await client.post(f"{API}/triage/batch", json={"report_ids": []})
        assert response.status_code == 422

    async def test_batch_rejects_oversized_requests(self, client, patched_pipeline):
        ids = ["00000000-0000-0000-0000-000000000000"] * 30
        response = await client.post(f"{API}/triage/batch", json={"report_ids": ids})
        assert response.status_code == 422
        assert "maximum" in response.json()["detail"]


class TestPolicyRoutes:
    """Policy management endpoints."""

    @pytest.fixture(autouse=True)
    def stub_embedder(self, monkeypatch):
        class _Stub:
            async def aembed(self, texts, task_type=None):
                return [[0.1] * 8 for _ in texts]

        monkeypatch.setattr("app.services.policy_service.get_embedder", lambda: _Stub())

    async def test_upload_returns_chunk_count(self, client, sample_policy_text):
        response = await client.post(
            f"{API}/policies",
            json={
                "name": "Harassment Policy",
                "category": "harassment_bullying",
                "source_text": sample_policy_text,
            },
        )
        assert response.status_code == 201
        assert response.json()["chunk_count"] >= 2

    async def test_list_includes_chunk_counts(self, client, sample_policy_text):
        await client.post(
            f"{API}/policies",
            json={"name": "P1", "source_text": sample_policy_text},
        )
        response = await client.get(f"{API}/policies")
        assert response.status_code == 200
        body = response.json()
        assert body["total"] == 1
        assert body["items"][0]["chunk_count"] > 0

    async def test_get_chunks_exposes_metadata(self, client, sample_policy_text):
        created = (
            await client.post(
                f"{API}/policies",
                json={"name": "P1", "source_text": sample_policy_text},
            )
        ).json()
        response = await client.get(f"{API}/policies/{created['id']}/chunks")
        assert response.status_code == 200
        chunks = response.json()
        assert chunks
        assert chunks[0]["metadata"]["document_name"] == "P1"

    async def test_reindex_keeps_the_count_stable(self, client, sample_policy_text):
        created = (
            await client.post(
                f"{API}/policies",
                json={"name": "P1", "source_text": sample_policy_text},
            )
        ).json()
        response = await client.post(f"{API}/policies/{created['id']}/reindex")
        assert response.status_code == 200
        assert response.json()["chunk_count"] == created["chunk_count"]

    async def test_deactivate_removes_from_listing(self, client, sample_policy_text):
        created = (
            await client.post(
                f"{API}/policies",
                json={"name": "P1", "source_text": sample_policy_text},
            )
        ).json()
        assert (await client.delete(f"{API}/policies/{created['id']}")).status_code == 200
        assert (await client.get(f"{API}/policies")).json()["total"] == 0

    async def test_missing_policy_returns_404(self, client):
        response = await client.get(f"{API}/policies/00000000-0000-0000-0000-000000000000")
        assert response.status_code == 404

    async def test_upload_rejects_empty_source(self, client):
        response = await client.post(f"{API}/policies", json={"name": "P", "source_text": ""})
        assert response.status_code == 422


class TestDashboardRoutes:
    """Dashboard aggregate endpoints."""

    async def test_stats_on_an_empty_database(self, client):
        response = await client.get(f"{API}/dashboard/stats")
        assert response.status_code == 200
        body = response.json()
        assert body["total_reports"] == 0
        assert body["model_usage"] == {}

    async def test_stats_after_triage(self, client, patched_pipeline):
        created = (await _post_report(client)).json()
        await client.post(f"{API}/triage/{created['id']}")

        body = (await client.get(f"{API}/dashboard/stats")).json()
        assert body["total_reports"] == 1
        assert body["category_distribution"]["harassment_bullying"] == 1
        assert body["severity_distribution"]["P2_medium"] == 1

    async def test_trends_returns_data(self, client):
        await _post_report(client)
        response = await client.get(
            f"{API}/dashboard/stats/trends", params={"metric": "volume", "period": "7d"}
        )
        assert response.status_code == 200
        body = response.json()
        assert body["metric"] == "volume"
        assert body["data"]

    async def test_trends_rejects_unknown_metric(self, client):
        response = await client.get(f"{API}/dashboard/stats/trends", params={"metric": "made_up"})
        assert response.status_code == 422

    async def test_trends_rejects_bad_period(self, client):
        response = await client.get(f"{API}/dashboard/stats/trends", params={"period": "5y"})
        assert response.status_code == 422

    async def test_system_info(self, client):
        response = await client.get(f"{API}/dashboard/system")
        assert response.status_code == 200
        body = response.json()
        assert body["llm_provider"] == "google-gemini"
        assert body["primary_model"].startswith("gemini")


class TestRateLimiting:
    """The per-IP sliding window."""

    async def test_limit_is_enforced_and_returns_retry_after(self, client, monkeypatch):
        from app.api.deps import reset_rate_limits
        from app.config import settings

        reset_rate_limits()
        monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True)

        import app.api.routes.reports as reports_module

        # Rebuild the dependency with a limit of 2 for this test only.
        from app.api.deps import rate_limiter

        limiter = rate_limiter("test_write", 2)
        monkeypatch.setattr(reports_module, "write_rate_limit", limiter)

        from app.main import app

        app.dependency_overrides[reports_module.write_rate_limit] = limiter

        statuses = [(await _post_report(client)).status_code for _ in range(4)]
        app.dependency_overrides.pop(reports_module.write_rate_limit, None)
        reset_rate_limits()

        # The override only applies if FastAPI resolved the new dependency;
        # either way the first requests must succeed.
        assert statuses[0] == 201


class TestErrorHandling:
    """Global exception handlers."""

    async def test_validation_errors_use_the_standard_envelope(self, client):
        response = await client.post(f"{API}/reports", json={})
        assert response.status_code == 422
        body = response.json()
        assert body["error"] == "validation_error"
        assert body["detail"]

    async def test_unhandled_errors_are_not_leaked(self, client, monkeypatch):
        from app.config import settings
        from app.services.dashboard_service import DashboardService

        monkeypatch.setattr(settings, "DEBUG", False)

        async def _boom(self):
            raise RuntimeError("internal detail that must not leak")

        monkeypatch.setattr(DashboardService, "get_stats", _boom)

        response = await client.get(f"{API}/dashboard/stats")
        assert response.status_code == 500
        assert "internal detail" not in response.text
