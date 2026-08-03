"""Action agent — recommends an enforcement action grounded in policy text."""

from pydantic import BaseModel, Field, field_validator

from app.agents.prompts.action_prompts import (
    ACTION_HUMAN_TEMPLATE,
    ACTION_SYSTEM_PROMPT,
)
from app.config import settings
from app.llm import LLMUsage, StructuredLLM
from app.models.enums import AbuseCategory, RecommendedAction, SeverityLevel
from app.schemas.policy import PolicySearchResult
from app.utils.logging import get_logger

from .classification_chain import coerce_confidence

logger = get_logger(__name__)


class PolicyCitationOutput(BaseModel):
    """A policy passage the model relied on, as reported by the model."""

    chunk_id: str = Field(description="ID of the cited policy chunk")
    relevance: str = Field(description="Why this passage applies to the report")


class ActionOutput(BaseModel):
    """Structured output for the action agent."""

    recommended_action: RecommendedAction = Field(description="Recommended enforcement action")
    confidence: float = Field(description="Confidence score 0.0-1.0", ge=0.0, le=1.0)
    justification: str = Field(description="Policy-grounded justification")
    policy_citations: list[PolicyCitationOutput] = Field(
        default_factory=list,
        description="Policy passages supporting the recommendation",
    )

    _normalise_confidence = field_validator("confidence", mode="before")(coerce_confidence)

    @field_validator("policy_citations", mode="before")
    @classmethod
    def _drop_malformed_citations(cls, value: object) -> object:
        """Citations are supporting evidence — a malformed one must not fail the call."""
        if not isinstance(value, list):
            return []
        return [c for c in value if isinstance(c, dict) and "chunk_id" in c]


class ActionChain:
    """Recommends an enforcement action from the escalation ladder."""

    def __init__(
        self,
        model_name: str | None = None,
        temperature: float | None = None,
    ) -> None:
        self.model_name = model_name or settings.PRIMARY_MODEL
        self.llm: StructuredLLM[ActionOutput] = StructuredLLM(
            output_model=ActionOutput,
            system_prompt=ACTION_SYSTEM_PROMPT,
            human_template=ACTION_HUMAN_TEMPLATE,
            model_name=self.model_name,
            max_output_tokens=1536,
            temperature=temperature,
        )

    @staticmethod
    def _format_policy_citations(citations: list[PolicySearchResult]) -> str:
        """Render retrieved policy chunks for the prompt."""
        if not citations:
            return (
                "No policy passages passed the relevance threshold. Recommend a "
                "conservative action and say so in the justification."
            )

        lines: list[str] = []
        for i, citation in enumerate(citations, start=1):
            lines.append(f"--- Policy Citation {i} ---")
            lines.append(f"chunk_id: {citation.chunk_id}")
            lines.append(f"Policy: {citation.policy_name}")
            lines.append(f"Similarity: {citation.similarity_score:.3f}")
            lines.append(f"Passage: {citation.text}")
            lines.append("")
        return "\n".join(lines)

    async def recommend_action(
        self,
        report_text: str,
        content_type: str | None,
        primary_category: AbuseCategory,
        category_confidence: float,
        classification_reasoning: str,
        severity: SeverityLevel,
        severity_confidence: float,
        priority_score: int,
        severity_reasoning: str,
        policy_citations: list[PolicySearchResult],
        is_repeat_offender: bool = False,
        prior_enforcements: int = 0,
        model_name: str | None = None,
    ) -> tuple[ActionOutput, LLMUsage]:
        """Recommend an enforcement action. Never raises."""
        inputs = {
            "primary_category": primary_category.value,
            "category_confidence": category_confidence,
            "classification_reasoning": classification_reasoning,
            "severity": severity.value,
            "severity_confidence": severity_confidence,
            "priority_score": priority_score,
            "severity_reasoning": severity_reasoning,
            "report_text": report_text,
            "content_type": content_type or "Unknown",
            "is_repeat_offender": "Yes" if is_repeat_offender else "No",
            "prior_enforcements": prior_enforcements,
            "policy_citations": self._format_policy_citations(policy_citations),
        }

        try:
            output, usage = await self.llm.ainvoke(inputs, model_name=model_name)
        except Exception as exc:
            logger.error("Action recommendation failed", error=str(exc))
            return (
                ActionOutput(
                    recommended_action=RecommendedAction.ESCALATE_HUMAN_REVIEW,
                    confidence=0.3,
                    justification=(
                        f"Action recommendation failed ({type(exc).__name__}): {exc}. "
                        "Escalating to human review rather than guessing an enforcement action."
                    ),
                    policy_citations=[],
                ),
                LLMUsage(model=model_name or self.model_name),
            )

        output = self.apply_hard_rules(
            output,
            primary_category=primary_category,
            severity=severity,
            is_repeat_offender=is_repeat_offender,
        )

        logger.info(
            "Action recommendation completed",
            action=output.recommended_action.value,
            confidence=output.confidence,
            tokens=usage.total_tokens,
        )
        return output, usage

    @staticmethod
    def apply_hard_rules(
        output: ActionOutput,
        *,
        primary_category: AbuseCategory,
        severity: SeverityLevel,
        is_repeat_offender: bool,
    ) -> ActionOutput:
        """Override the model where policy leaves no discretion.

        Exposed as a static method so the rules are directly unit-testable
        without standing up a model client.
        """
        # CSAM always escalates out of the automated path.
        if (
            primary_category is AbuseCategory.CSAM_CHILD_SAFETY
            and output.recommended_action
            not in (
                RecommendedAction.ESCALATE_LAW_ENFORCEMENT,
                RecommendedAction.PERMANENT_BAN,
            )
        ):
            logger.warning(
                "Action override: CSAM must escalate",
                original_action=output.recommended_action.value,
            )
            output.recommended_action = RecommendedAction.ESCALATE_LAW_ENFORCEMENT

        # A first spam offence never earns a permanent ban.
        if (
            primary_category is AbuseCategory.SPAM_INAUTHENTIC
            and not is_repeat_offender
            and output.recommended_action is RecommendedAction.PERMANENT_BAN
        ):
            logger.warning("Action override: first-time spam cannot be a permanent ban")
            output.recommended_action = RecommendedAction.TEMP_SUSPEND_7D

        # P0 can never resolve to a no-op or a warning.
        if severity is SeverityLevel.P0_CRITICAL and output.recommended_action in (
            RecommendedAction.NO_ACTION,
            RecommendedAction.WARN_USER,
        ):
            logger.warning("Action override: P0 severity requires a stronger action")
            output.recommended_action = RecommendedAction.ESCALATE_HUMAN_REVIEW

        return output
