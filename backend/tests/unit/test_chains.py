"""Unit tests for the agent chains."""

import pytest
from app.agents.chains import (
    ActionChain,
    ActionOutput,
    ClassificationChain,
    ClassificationOutput,
    SeverityChain,
    SeverityOutput,
)
from app.agents.chains.classification_chain import blank_to_none, coerce_confidence
from app.agents.chains.severity_chain import FALLBACK_SEVERITY
from app.models.enums import AbuseCategory, RecommendedAction, SeverityLevel
from app.schemas.policy import PolicySearchResult


class TestOutputCoercion:
    """Tolerating the shapes models actually emit."""

    @pytest.mark.parametrize(
        "raw,expected",
        [(0.85, 0.85), ("0.85", 0.85), ("85%", 0.85), (85, 0.85), (1.0, 1.0), (0, 0)],
    )
    def test_confidence_coercion(self, raw, expected):
        assert coerce_confidence(raw) == pytest.approx(expected)

    def test_unparseable_confidence_is_left_for_pydantic(self):
        assert coerce_confidence("very high") == "very high"

    @pytest.mark.parametrize("raw", ["", "none", "None", "null", "n/a", "  "])
    def test_blank_strings_become_none(self, raw):
        assert blank_to_none(raw) is None

    def test_real_value_survives(self):
        assert blank_to_none("fraud_scam") == "fraud_scam"

    def test_classification_output_accepts_percent_confidence(self):
        output = ClassificationOutput(
            primary_category="fraud_scam",
            secondary_category="",
            confidence="92%",
            reasoning="Clear advance-fee pattern.",
        )
        assert output.confidence == pytest.approx(0.92)
        assert output.secondary_category is None

    def test_severity_output_coerces_float_priority(self):
        output = SeverityOutput(
            severity="P1_high", confidence=0.8, priority_score=84.6, reasoning="x"
        )
        assert output.priority_score == 85

    def test_action_output_drops_malformed_citations(self):
        output = ActionOutput(
            recommended_action="warn_user",
            confidence=0.8,
            justification="Policy says so.",
            policy_citations=["not-a-dict", {"chunk_id": "abc", "relevance": "y"}],
        )
        assert len(output.policy_citations) == 1
        assert output.policy_citations[0].chunk_id == "abc"


class TestClassificationChain:
    """Classification agent behaviour."""

    async def test_returns_output_and_usage(self, monkeypatch):
        chain = ClassificationChain(model_name="fake")
        expected = ClassificationOutput(
            primary_category=AbuseCategory.FRAUD_SCAM,
            confidence=0.9,
            reasoning="Fake listing with an off-platform payment request.",
        )

        from app.llm import LLMUsage

        async def _fake(inputs, model_name=None):
            return expected, LLMUsage(input_tokens=100, output_tokens=20, calls=1)

        monkeypatch.setattr(chain.llm, "ainvoke", _fake)

        output, usage = await chain.classify("A scam report")
        assert output.primary_category is AbuseCategory.FRAUD_SCAM
        assert usage.total_tokens == 120

    async def test_failure_escalates_instead_of_raising(self, monkeypatch):
        """A provider outage must not lose the report."""
        chain = ClassificationChain(model_name="fake")

        async def _boom(inputs, model_name=None):
            raise RuntimeError("provider down")

        monkeypatch.setattr(chain.llm, "ainvoke", _boom)

        output, usage = await chain.classify("A report")
        assert output.primary_category is AbuseCategory.OTHER
        assert output.confidence == 0.0
        assert "failed" in output.reasoning.lower()
        assert usage.total_tokens == 0

    async def test_passes_every_prompt_variable(self, monkeypatch):
        chain = ClassificationChain(model_name="fake")
        captured = {}

        from app.llm import LLMUsage

        async def _capture(inputs, model_name=None):
            captured.update(inputs)
            return (
                ClassificationOutput(
                    primary_category=AbuseCategory.OTHER, confidence=0.5, reasoning="x"
                ),
                LLMUsage(),
            )

        monkeypatch.setattr(chain.llm, "ainvoke", _capture)

        await chain.classify(
            report_text="R",
            content_text="C",
            content_type="post",
            reporter_id="r1",
            reported_user_id="u2",
        )
        assert captured["report_text"] == "R"
        assert captured["content_text"] == "C"
        assert captured["reporter_id"] == "r1"
        assert captured["categories"]


class TestSeverityChain:
    """Severity agent behaviour and floors."""

    async def test_csam_is_forced_to_p0(self, monkeypatch):
        """The model must not be able to under-score CSAM."""
        chain = SeverityChain(model_name="fake")

        from app.llm import LLMUsage

        async def _understated(inputs, model_name=None):
            return (
                SeverityOutput(
                    severity=SeverityLevel.P3_LOW,
                    confidence=0.9,
                    priority_score=20,
                    reasoning="model got this wrong",
                ),
                LLMUsage(),
            )

        monkeypatch.setattr(chain.llm, "ainvoke", _understated)

        output, _ = await chain.score_severity(
            report_text="r",
            content_text=None,
            content_type=None,
            primary_category=AbuseCategory.CSAM_CHILD_SAFETY,
            category_confidence=0.9,
            classification_reasoning="reasoning",
        )
        assert output.severity is SeverityLevel.P0_CRITICAL
        assert output.priority_score == 100

    async def test_other_categories_are_not_overridden(self, monkeypatch):
        chain = SeverityChain(model_name="fake")

        from app.llm import LLMUsage

        async def _ok(inputs, model_name=None):
            return (
                SeverityOutput(
                    severity=SeverityLevel.P3_LOW,
                    confidence=0.9,
                    priority_score=25,
                    reasoning="minor spam",
                ),
                LLMUsage(),
            )

        monkeypatch.setattr(chain.llm, "ainvoke", _ok)

        output, _ = await chain.score_severity(
            report_text="r",
            content_text=None,
            content_type=None,
            primary_category=AbuseCategory.SPAM_INAUTHENTIC,
            category_confidence=0.9,
            classification_reasoning="reasoning",
        )
        assert output.severity is SeverityLevel.P3_LOW

    @pytest.mark.parametrize("category", list(AbuseCategory))
    async def test_every_category_has_a_fallback(self, category, monkeypatch):
        """No category may fall through to an undefined severity on failure."""
        chain = SeverityChain(model_name="fake")

        async def _boom(inputs, model_name=None):
            raise RuntimeError("down")

        monkeypatch.setattr(chain.llm, "ainvoke", _boom)

        output, _ = await chain.score_severity(
            report_text="r",
            content_text=None,
            content_type=None,
            primary_category=category,
            category_confidence=0.9,
            classification_reasoning="reasoning",
        )
        assert output.severity is FALLBACK_SEVERITY[category][0]
        assert 1 <= output.priority_score <= 100

    def test_csam_fallback_is_p0(self):
        assert FALLBACK_SEVERITY[AbuseCategory.CSAM_CHILD_SAFETY] == (
            SeverityLevel.P0_CRITICAL,
            100,
        )


class TestActionChain:
    """Action agent hard rules and formatting."""

    def _output(self, action: RecommendedAction) -> ActionOutput:
        return ActionOutput(
            recommended_action=action,
            confidence=0.9,
            justification="because policy",
            policy_citations=[],
        )

    def test_csam_always_escalates(self):
        result = ActionChain.apply_hard_rules(
            self._output(RecommendedAction.WARN_USER),
            primary_category=AbuseCategory.CSAM_CHILD_SAFETY,
            severity=SeverityLevel.P0_CRITICAL,
            is_repeat_offender=False,
        )
        assert result.recommended_action is RecommendedAction.ESCALATE_LAW_ENFORCEMENT

    def test_csam_permanent_ban_is_left_alone(self):
        result = ActionChain.apply_hard_rules(
            self._output(RecommendedAction.PERMANENT_BAN),
            primary_category=AbuseCategory.CSAM_CHILD_SAFETY,
            severity=SeverityLevel.P0_CRITICAL,
            is_repeat_offender=False,
        )
        assert result.recommended_action is RecommendedAction.PERMANENT_BAN

    def test_first_time_spam_cannot_be_permanently_banned(self):
        result = ActionChain.apply_hard_rules(
            self._output(RecommendedAction.PERMANENT_BAN),
            primary_category=AbuseCategory.SPAM_INAUTHENTIC,
            severity=SeverityLevel.P2_MEDIUM,
            is_repeat_offender=False,
        )
        assert result.recommended_action is RecommendedAction.TEMP_SUSPEND_7D

    def test_repeat_spam_may_be_permanently_banned(self):
        result = ActionChain.apply_hard_rules(
            self._output(RecommendedAction.PERMANENT_BAN),
            primary_category=AbuseCategory.SPAM_INAUTHENTIC,
            severity=SeverityLevel.P2_MEDIUM,
            is_repeat_offender=True,
        )
        assert result.recommended_action is RecommendedAction.PERMANENT_BAN

    @pytest.mark.parametrize("action", [RecommendedAction.NO_ACTION, RecommendedAction.WARN_USER])
    def test_p0_cannot_resolve_to_a_no_op(self, action):
        result = ActionChain.apply_hard_rules(
            self._output(action),
            primary_category=AbuseCategory.VIOLENCE_THREATS,
            severity=SeverityLevel.P0_CRITICAL,
            is_repeat_offender=False,
        )
        assert result.recommended_action is RecommendedAction.ESCALATE_HUMAN_REVIEW

    def test_citation_formatting_includes_chunk_ids(self):
        citations = [
            PolicySearchResult(
                chunk_id="11111111-1111-1111-1111-111111111111",
                text="No harassment allowed.",
                similarity_score=0.87,
                policy_name="Harassment Policy",
                metadata={},
            )
        ]
        formatted = ActionChain._format_policy_citations(citations)
        assert "Harassment Policy" in formatted
        assert "0.870" in formatted
        assert "11111111-1111-1111-1111-111111111111" in formatted

    def test_empty_citations_tell_the_model_to_be_conservative(self):
        formatted = ActionChain._format_policy_citations([])
        assert "conservative" in formatted.lower()

    async def test_failure_escalates_to_human_review(self, monkeypatch):
        chain = ActionChain(model_name="fake")

        async def _boom(inputs, model_name=None):
            raise RuntimeError("down")

        monkeypatch.setattr(chain.llm, "ainvoke", _boom)

        output, _ = await chain.recommend_action(
            report_text="r",
            content_type=None,
            primary_category=AbuseCategory.HARASSMENT_BULLYING,
            category_confidence=0.9,
            classification_reasoning="reasoning",
            severity=SeverityLevel.P2_MEDIUM,
            severity_confidence=0.8,
            priority_score=50,
            severity_reasoning="reasoning",
            policy_citations=[],
        )
        assert output.recommended_action is RecommendedAction.ESCALATE_HUMAN_REVIEW
        assert output.confidence < 0.5
