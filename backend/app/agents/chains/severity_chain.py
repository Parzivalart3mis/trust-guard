"""Severity agent — assigns a P0-P4 severity and a 1-100 priority score."""

from pydantic import BaseModel, Field, field_validator

from app.agents.prompts.severity_prompts import (
    SEVERITY_HUMAN_TEMPLATE,
    SEVERITY_SYSTEM_PROMPT,
)
from app.config import settings
from app.llm import LLMUsage, StructuredLLM
from app.models.enums import AbuseCategory, SeverityLevel
from app.utils.logging import get_logger

from .classification_chain import coerce_confidence

logger = get_logger(__name__)

# Deterministic floor used when the model is unavailable. Ordered most severe
# first so the pipeline degrades toward caution rather than toward inaction.
FALLBACK_SEVERITY: dict[AbuseCategory, tuple[SeverityLevel, int]] = {
    AbuseCategory.CSAM_CHILD_SAFETY: (SeverityLevel.P0_CRITICAL, 100),
    AbuseCategory.VIOLENCE_THREATS: (SeverityLevel.P1_HIGH, 85),
    AbuseCategory.HARASSMENT_BULLYING: (SeverityLevel.P2_MEDIUM, 70),
    AbuseCategory.HATE_SPEECH: (SeverityLevel.P2_MEDIUM, 70),
    AbuseCategory.FRAUD_SCAM: (SeverityLevel.P2_MEDIUM, 60),
    AbuseCategory.IP_VIOLATION: (SeverityLevel.P3_LOW, 40),
    AbuseCategory.SPAM_INAUTHENTIC: (SeverityLevel.P3_LOW, 35),
    AbuseCategory.OTHER: (SeverityLevel.P2_MEDIUM, 50),
}


class SeverityOutput(BaseModel):
    """Structured output for the severity agent."""

    severity: SeverityLevel = Field(description="Severity level P0-P4")
    confidence: float = Field(description="Confidence score 0.0-1.0", ge=0.0, le=1.0)
    priority_score: int = Field(description="Priority score 1-100", ge=1, le=100)
    reasoning: str = Field(description="Explanation of the severity determination")

    _normalise_confidence = field_validator("confidence", mode="before")(coerce_confidence)

    @field_validator("priority_score", mode="before")
    @classmethod
    def _coerce_priority(cls, value: object) -> object:
        if isinstance(value, str):
            try:
                return int(float(value.strip()))
            except ValueError:
                return value
        if isinstance(value, float):
            return round(value)
        return value


class SeverityChain:
    """Scores how urgently a classified report needs attention."""

    def __init__(
        self,
        model_name: str | None = None,
        temperature: float | None = None,
    ) -> None:
        self.model_name = model_name or settings.PRIMARY_MODEL
        self.llm: StructuredLLM[SeverityOutput] = StructuredLLM(
            output_model=SeverityOutput,
            system_prompt=SEVERITY_SYSTEM_PROMPT,
            human_template=SEVERITY_HUMAN_TEMPLATE,
            model_name=self.model_name,
            max_output_tokens=1024,
            temperature=temperature,
        )

    async def score_severity(
        self,
        report_text: str,
        content_text: str | None,
        content_type: str | None,
        primary_category: AbuseCategory,
        category_confidence: float,
        classification_reasoning: str,
        reporter_history: dict | None = None,
        reported_history: dict | None = None,
        model_name: str | None = None,
    ) -> tuple[SeverityOutput, LLMUsage]:
        """Score severity for a classified report. Never raises."""
        reporter_history = reporter_history or {}
        reported_history = reported_history or {}

        inputs = {
            "primary_category": primary_category.value,
            "category_confidence": category_confidence,
            "classification_reasoning": classification_reasoning,
            "report_text": report_text,
            "content_text": content_text or "Not provided",
            "content_type": content_type or "Unknown",
            "reporter_total_reports": reporter_history.get("total_reports", 0),
            "reporter_upheld_reports": reporter_history.get("upheld_reports", 0),
            "reporter_categories": reporter_history.get("categories", []),
            "reported_total_reports": reported_history.get("total_reports", 0),
            "reported_upheld_reports": reported_history.get("upheld_reports", 0),
            "reported_categories": reported_history.get("categories", []),
            "reported_risk_score": reported_history.get("risk_score", 0.0),
        }

        try:
            output, usage = await self.llm.ainvoke(inputs, model_name=model_name)
        except Exception as exc:
            logger.error("Severity scoring failed", error=str(exc))
            severity, priority = FALLBACK_SEVERITY.get(
                primary_category, (SeverityLevel.P2_MEDIUM, 50)
            )
            return (
                SeverityOutput(
                    severity=severity,
                    confidence=0.3,
                    priority_score=priority,
                    reasoning=(
                        f"Severity scoring failed ({type(exc).__name__}): {exc}. "
                        f"Applied the category floor for {primary_category.value}."
                    ),
                ),
                LLMUsage(model=model_name or self.model_name),
            )

        output = self._enforce_floor(output, primary_category)

        logger.info(
            "Severity scoring completed",
            severity=output.severity.value,
            priority_score=output.priority_score,
            tokens=usage.total_tokens,
        )
        return output, usage

    @staticmethod
    def _enforce_floor(
        output: SeverityOutput,
        primary_category: AbuseCategory,
    ) -> SeverityOutput:
        """Apply non-negotiable severity floors regardless of model output."""
        # Kept nested rather than combined: the outer test selects the category
        # this rule governs, the inner one asks whether an override is needed.
        # More floors will be added here as separate outer branches.
        if primary_category is AbuseCategory.CSAM_CHILD_SAFETY:  # noqa: SIM102
            if output.severity is not SeverityLevel.P0_CRITICAL:
                logger.warning(
                    "Severity override: CSAM is always P0",
                    original_severity=output.severity.value,
                )
                output.severity = SeverityLevel.P0_CRITICAL
                output.priority_score = 100
        return output
