"""LangChain chain for severity scoring agent."""

from typing import Any, Optional

from langchain_anthropic import ChatAnthropic
from langchain_core.output_parsers import JsonOutputParser
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from app.agents.prompts.severity_prompts import (
    SEVERITY_HUMAN_TEMPLATE,
    SEVERITY_SYSTEM_PROMPT,
)
from app.config import settings
from app.models.enums import AbuseCategory, SeverityLevel
from app.utils.logging import get_logger

from .classification_chain import TokenUsageHandler

logger = get_logger(__name__)


class SeverityOutput(BaseModel):
    """Structured output for severity agent."""
    severity: SeverityLevel = Field(description="Severity level P0-P4")
    confidence: float = Field(description="Confidence score 0.0-1.0", ge=0.0, le=1.0)
    priority_score: int = Field(description="Priority score 1-100", ge=1, le=100)
    reasoning: str = Field(description="Explanation of severity determination")


class SeverityChain:
    """LangChain chain for severity scoring."""
    
    def __init__(
        self,
        model_name: Optional[str] = None,
        temperature: float = 0.0,
    ) -> None:
        """
        Initialize the severity chain.
        
        Args:
            model_name: Claude model to use
            temperature: Sampling temperature
        """
        self.model_name = model_name or settings.PRIMARY_MODEL
        self.temperature = temperature
        
        self.llm = ChatAnthropic(
            model=self.model_name,
            temperature=temperature,
            max_tokens=1000,
            anthropic_api_key=settings.ANTHROPIC_API_KEY,
        )
        
        self.prompt = ChatPromptTemplate.from_messages([
            ("system", SEVERITY_SYSTEM_PROMPT),
            ("human", SEVERITY_HUMAN_TEMPLATE),
        ])
        
        self.parser = JsonOutputParser(pydantic_object=SeverityOutput)
        self.chain = self.prompt | self.llm | self.parser
        
        logger.info(f"Severity chain initialized with model: {self.model_name}")
    
    async def score_severity(
        self,
        report_text: str,
        content_text: Optional[str],
        content_type: Optional[str],
        primary_category: AbuseCategory,
        category_confidence: float,
        classification_reasoning: str,
        reporter_history: Optional[dict] = None,
        reported_history: Optional[dict] = None,
    ) -> tuple[SeverityOutput, int]:
        """
        Score severity for a classified report.
        
        Returns:
            Tuple of (SeverityOutput, total_tokens_used)
        """
        usage_handler = TokenUsageHandler()
        
        # Default history if not provided
        reporter_history = reporter_history or {
            "total_reports": 0,
            "upheld_reports": 0,
            "categories": [],
        }
        reported_history = reported_history or {
            "total_reports": 0,
            "upheld_reports": 0,
            "categories": [],
            "risk_score": 0.0,
        }
        
        inputs = {
            "primary_category": primary_category.value,
            "category_confidence": category_confidence,
            "classification_reasoning": classification_reasoning,
            "report_text": report_text,
            "content_text": content_text or "Not provided",
            "reporter_total_reports": reporter_history.get("total_reports", 0),
            "reporter_upheld_reports": reporter_history.get("upheld_reports", 0),
            "reporter_categories": reporter_history.get("categories", []),
            "reported_total_reports": reported_history.get("total_reports", 0),
            "reported_upheld_reports": reported_history.get("upheld_reports", 0),
            "reported_categories": reported_history.get("categories", []),
            "reported_risk_score": reported_history.get("risk_score", 0.0),
            "content_type": content_type or "Unknown",
        }
        
        try:
            result = await self.chain.ainvoke(
                inputs,
                config={"callbacks": [usage_handler]},
            )
            
            output = SeverityOutput(**result)
            
            # Hard rule: CSAM must be P0
            if primary_category == AbuseCategory.CSAM_CHILD_SAFETY:
                if output.severity != SeverityLevel.P0_CRITICAL:
                    logger.warning(
                        "Severity override: CSAM must be P0",
                        original_severity=output.severity.value,
                    )
                    output.severity = SeverityLevel.P0_CRITICAL
                    output.priority_score = 100
            
            logger.info(
                "Severity scoring completed",
                severity=output.severity.value,
                priority_score=output.priority_score,
                tokens=usage_handler.total_tokens,
            )
            
            return output, usage_handler.total_tokens
            
        except Exception as e:
            logger.error(f"Severity scoring failed: {e}")
            
            # Fallback: Use category-based severity
            if primary_category == AbuseCategory.CSAM_CHILD_SAFETY:
                fallback_severity = SeverityLevel.P0_CRITICAL
                priority = 100
            elif primary_category == AbuseCategory.VIOLENCE_THREATS:
                fallback_severity = SeverityLevel.P1_HIGH
                priority = 85
            elif primary_category == AbuseCategory.HATE_SPEECH:
                fallback_severity = SeverityLevel.P2_MEDIUM
                priority = 70
            else:
                fallback_severity = SeverityLevel.P2_MEDIUM
                priority = 50
            
            fallback = SeverityOutput(
                severity=fallback_severity,
                confidence=0.5,
                priority_score=priority,
                reasoning=f"Severity scoring failed: {e}. Using category-based fallback.",
            )
            
            return fallback, usage_handler.total_tokens
