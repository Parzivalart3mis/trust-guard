"""Classification agent — assigns an abuse category to a report."""

from pydantic import BaseModel, Field, field_validator

from app.agents.prompts.classifier_prompts import (
    CLASSIFIER_HUMAN_TEMPLATE,
    CLASSIFIER_SYSTEM_PROMPT,
    format_category_definitions,
)
from app.config import settings
from app.llm import LLMUsage, StructuredLLM
from app.models.enums import AbuseCategory
from app.utils.logging import get_logger
from app.utils.metrics import CLASSIFICATION_CONFIDENCE

logger = get_logger(__name__)


def coerce_confidence(value: object) -> object:
    """Accept "0.85", "85%" and 85 as well as 0.85.

    Gemini occasionally returns confidence as a percentage or a quoted string;
    rejecting those outright would escalate a perfectly good classification.
    """
    if isinstance(value, str):
        try:
            value = float(value.strip().rstrip("%"))
        except ValueError:
            return value
    if isinstance(value, (int, float)) and 1.0 < value <= 100.0:
        return float(value) / 100.0
    return value


def blank_to_none(value: object) -> object:
    """Models sometimes emit "", "none" or "n/a" instead of null."""
    if isinstance(value, str) and value.strip().lower() in {"", "none", "null", "n/a"}:
        return None
    return value


class ClassificationOutput(BaseModel):
    """Structured output for the classification agent."""

    primary_category: AbuseCategory = Field(description="Primary abuse category")
    secondary_category: AbuseCategory | None = Field(
        default=None,
        description="Secondary category if the report is multi-label, else null",
    )
    confidence: float = Field(description="Confidence score 0.0-1.0", ge=0.0, le=1.0)
    reasoning: str = Field(description="2-3 sentence explanation of the decision")

    _normalise_secondary = field_validator("secondary_category", mode="before")(blank_to_none)
    _normalise_confidence = field_validator("confidence", mode="before")(coerce_confidence)


class ClassificationChain:
    """Classifies an abuse report into one of eight categories."""

    def __init__(
        self,
        model_name: str | None = None,
        temperature: float | None = None,
    ) -> None:
        self.model_name = model_name or settings.PRIMARY_MODEL
        self.llm: StructuredLLM[ClassificationOutput] = StructuredLLM(
            output_model=ClassificationOutput,
            system_prompt=CLASSIFIER_SYSTEM_PROMPT,
            human_template=CLASSIFIER_HUMAN_TEMPLATE,
            model_name=self.model_name,
            max_output_tokens=1024,
            temperature=temperature,
        )

    async def classify(
        self,
        report_text: str,
        content_text: str | None = None,
        content_type: str | None = None,
        reporter_id: str = "unknown",
        reported_user_id: str = "unknown",
        model_name: str | None = None,
    ) -> tuple[ClassificationOutput, LLMUsage]:
        """Classify a report.

        Never raises: on failure it returns a zero-confidence ``other``
        classification, which the calibrator turns into a mandatory human
        review. Silently dropping a report is worse than escalating it.
        """
        inputs = {
            "categories": format_category_definitions(),
            "report_text": report_text,
            "content_text": content_text or "Not provided",
            "content_type": content_type or "Unknown",
            "reporter_id": reporter_id,
            "reported_user_id": reported_user_id,
        }

        try:
            output, usage = await self.llm.ainvoke(inputs, model_name=model_name)
        except Exception as exc:
            logger.error("Classification failed", error=str(exc))
            return (
                ClassificationOutput(
                    primary_category=AbuseCategory.OTHER,
                    secondary_category=None,
                    confidence=0.0,
                    reasoning=(
                        f"Automated classification failed ({type(exc).__name__}): {exc}. "
                        "Escalating to human review."
                    ),
                ),
                LLMUsage(model=model_name or self.model_name),
            )

        CLASSIFICATION_CONFIDENCE.observe(output.confidence)
        logger.info(
            "Classification completed",
            category=output.primary_category.value,
            confidence=output.confidence,
            tokens=usage.total_tokens,
        )
        return output, usage
