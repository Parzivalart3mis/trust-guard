"""LangChain chain for classification agent."""

import json
from typing import Any, Dict, Optional

from langchain_anthropic import ChatAnthropic
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.output_parsers import JsonOutputParser
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from app.agents.prompts.classifier_prompts import (
    CLASSIFIER_HUMAN_TEMPLATE,
    CLASSIFIER_SYSTEM_PROMPT,
    format_category_definitions,
)
from app.config import settings
from app.models.enums import AbuseCategory
from app.utils.logging import get_logger

logger = get_logger(__name__)


class ClassificationOutput(BaseModel):
    """Structured output for classification agent."""
    primary_category: AbuseCategory = Field(description="Primary abuse category")
    secondary_category: Optional[AbuseCategory] = Field(
        description="Secondary category if multi-label",
        default=None,
    )
    confidence: float = Field(description="Confidence score 0.0-1.0", ge=0.0, le=1.0)
    reasoning: str = Field(description="2-3 sentence explanation")


class TokenUsageHandler(BaseCallbackHandler):
    """Track token usage from Anthropic API."""
    
    def __init__(self) -> None:
        super().__init__()
        self.input_tokens = 0
        self.output_tokens = 0
    
    def on_llm_end(self, response: Any, **kwargs: Any) -> None:
        """Capture token usage from LLM response."""
        if hasattr(response, 'usage'):
            self.input_tokens += getattr(response.usage, 'input_tokens', 0)
            self.output_tokens += getattr(response.usage, 'output_tokens', 0)
        elif isinstance(response, dict) and 'usage' in response:
            usage = response['usage']
            self.input_tokens += usage.get('input_tokens', 0)
            self.output_tokens += usage.get('output_tokens', 0)
    
    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


class ClassificationChain:
    """LangChain chain for abuse classification."""
    
    def __init__(
        self,
        model_name: Optional[str] = None,
        temperature: float = 0.0,
    ) -> None:
        """
        Initialize the classification chain.
        
        Args:
            model_name: Claude model to use (defaults to PRIMARY_MODEL)
            temperature: Sampling temperature (0.0 for deterministic)
        """
        self.model_name = model_name or settings.PRIMARY_MODEL
        self.temperature = temperature
        
        # Initialize LLM
        self.llm = ChatAnthropic(
            model=self.model_name,
            temperature=temperature,
            max_tokens=1000,
            anthropic_api_key=settings.ANTHROPIC_API_KEY,
        )
        
        # Create prompt template
        self.prompt = ChatPromptTemplate.from_messages([
            ("system", CLASSIFIER_SYSTEM_PROMPT),
            ("human", CLASSIFIER_HUMAN_TEMPLATE),
        ])
        
        # Create parser
        self.parser = JsonOutputParser(pydantic_object=ClassificationOutput)
        
        # Compose chain
        self.chain = self.prompt | self.llm | self.parser
        
        logger.info(f"Classification chain initialized with model: {self.model_name}")
    
    async def classify(
        self,
        report_text: str,
        content_text: Optional[str] = None,
        content_type: Optional[str] = None,
        reporter_id: str = "unknown",
        reported_user_id: str = "unknown",
    ) -> tuple[ClassificationOutput, int]:
        """
        Classify a report.
        
        Returns:
            Tuple of (ClassificationOutput, total_tokens_used)
        """
        # Set up usage tracking
        usage_handler = TokenUsageHandler()
        
        # Prepare inputs
        inputs = {
            "categories": format_category_definitions(),
            "report_text": report_text,
            "content_text": content_text or "Not provided",
            "content_type": content_type or "Unknown",
            "reporter_id": reporter_id,
            "reported_user_id": reported_user_id,
        }
        
        try:
            # Run chain
            result = await self.chain.ainvoke(
                inputs,
                config={"callbacks": [usage_handler]},
            )
            
            # Parse result into Pydantic model
            output = ClassificationOutput(**result)
            
            logger.info(
                "Classification completed",
                category=output.primary_category.value,
                confidence=output.confidence,
                tokens=usage_handler.total_tokens,
            )
            
            return output, usage_handler.total_tokens
            
        except Exception as e:
            logger.error(f"Classification failed: {e}")
            # Return safe fallback
            fallback = ClassificationOutput(
                primary_category=AbuseCategory.OTHER,
                secondary_category=None,
                confidence=0.0,
                reasoning=f"Classification failed: {e}. Escalating to human review.",
            )
            return fallback, usage_handler.total_tokens
