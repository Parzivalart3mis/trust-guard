"""LangChain chain for action recommendation agent."""

from typing import Any, List, Optional

from langchain_anthropic import ChatAnthropic
from langchain_core.output_parsers import JsonOutputParser
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from app.agents.prompts.action_prompts import (
    ACTION_HUMAN_TEMPLATE,
    ACTION_SYSTEM_PROMPT,
)
from app.config import settings
from app.models.enums import AbuseCategory, RecommendedAction, SeverityLevel
from app.schemas.policy import PolicySearchResult
from app.utils.logging import get_logger

from .classification_chain import TokenUsageHandler

logger = get_logger(__name__)


class PolicyCitationOutput(BaseModel):
    """Policy citation in action output."""
    chunk_id: str = Field(description="ID of the policy chunk")
    relevance: str = Field(description="Explanation of why this passage applies")


class ActionOutput(BaseModel):
    """Structured output for action agent."""
    recommended_action: RecommendedAction = Field(description="Recommended enforcement action")
    confidence: float = Field(description="Confidence score 0.0-1.0", ge=0.0, le=1.0)
    justification: str = Field(description="Policy-grounded justification")
    policy_citations: List[PolicyCitationOutput] = Field(
        default_factory=list,
        description="Relevant policy citations",
    )


class ActionChain:
    """LangChain chain for action recommendation."""
    
    def __init__(
        self,
        model_name: Optional[str] = None,
        temperature: float = 0.0,
    ) -> None:
        """
        Initialize the action chain.
        
        Args:
            model_name: Claude model to use
            temperature: Sampling temperature
        """
        self.model_name = model_name or settings.PRIMARY_MODEL
        self.temperature = temperature
        
        self.llm = ChatAnthropic(
            model=self.model_name,
            temperature=temperature,
            max_tokens=1500,
            anthropic_api_key=settings.ANTHROPIC_API_KEY,
        )
        
        self.prompt = ChatPromptTemplate.from_messages([
            ("system", ACTION_SYSTEM_PROMPT),
            ("human", ACTION_HUMAN_TEMPLATE),
        ])
        
        self.parser = JsonOutputParser(pydantic_object=ActionOutput)
        self.chain = self.prompt | self.llm | self.parser
        
        logger.info(f"Action chain initialized with model: {self.model_name}")
    
    def _format_policy_citations(
        self,
        citations: List[PolicySearchResult],
    ) -> str:
        """Format policy citations for the prompt."""
        if not citations:
            return "No specific policy passages retrieved."
        
        lines = []
        for i, citation in enumerate(citations):
            lines.append(f"\n--- Policy Citation {i+1} ---")
            lines.append(f"Policy: {citation.policy_name}")
            lines.append(f"Passage: {citation.text}")
            lines.append(f"Similarity Score: {citation.similarity_score:.3f}")
            lines.append("")
        
        return "\n".join(lines)
    
    async def recommend_action(
        self,
        report_text: str,
        content_type: Optional[str],
        primary_category: AbuseCategory,
        category_confidence: float,
        classification_reasoning: str,
        severity: SeverityLevel,
        severity_confidence: float,
        priority_score: int,
        severity_reasoning: str,
        policy_citations: List[PolicySearchResult],
        is_repeat_offender: bool = False,
        prior_enforcements: int = 0,
    ) -> tuple[ActionOutput, int]:
        """
        Recommend an enforcement action.
        
        Returns:
            Tuple of (ActionOutput, total_tokens_used)
        """
        usage_handler = TokenUsageHandler()
        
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
            result = await self.chain.ainvoke(
                inputs,
                config={"callbacks": [usage_handler]},
            )
            
            output = ActionOutput(**result)
            
            # Hard rules enforcement
            
            # CSAM must escalate
            if primary_category == AbuseCategory.CSAM_CHILD_SAFETY:
                if output.recommended_action not in [
                    RecommendedAction.ESCALATE_LAW_ENFORCEMENT,
                    RecommendedAction.PERMANENT_BAN,
                ]:
                    logger.warning(
                        "Action override: CSAM must escalate",
                        original_action=output.recommended_action.value,
                    )
                    output.recommended_action = RecommendedAction.ESCALATE_LAW_ENFORCEMENT
            
            # Spam first-time should not be permanent ban
            if (primary_category == AbuseCategory.SPAM_INAUTHENTIC and 
                not is_repeat_offender and
                output.recommended_action == RecommendedAction.PERMANENT_BAN):
                logger.warning(
                    "Action override: First-time spam cannot be permanent ban",
                )
                output.recommended_action = RecommendedAction.TEMP_SUSPEND_7D
            
            # P0 must have high-stakes action
            if severity == SeverityLevel.P0_CRITICAL:
                if output.recommended_action in [
                    RecommendedAction.NO_ACTION,
                    RecommendedAction.WARN_USER,
                ]:
                    logger.warning(
                        "Action override: P0 severity requires stronger action",
                    )
                    output.recommended_action = RecommendedAction.ESCALATE_HUMAN_REVIEW
            
            logger.info(
                "Action recommendation completed",
                action=output.recommended_action.value,
                confidence=output.confidence,
                tokens=usage_handler.total_tokens,
            )
            
            return output, usage_handler.total_tokens
            
        except Exception as e:
            logger.error(f"Action recommendation failed: {e}")
            
            # Safe fallback based on severity
            if severity == SeverityLevel.P0_CRITICAL:
                fallback_action = RecommendedAction.ESCALATE_HUMAN_REVIEW
            elif severity == SeverityLevel.P1_HIGH:
                fallback_action = RecommendedAction.TEMP_SUSPEND_7D
            else:
                fallback_action = RecommendedAction.ESCALATE_HUMAN_REVIEW
            
            fallback = ActionOutput(
                recommended_action=fallback_action,
                confidence=0.3,
                justification=f"Action recommendation failed: {e}. Escalating to human review for safety.",
                policy_citations=[],
            )
            
            return fallback, usage_handler.total_tokens
