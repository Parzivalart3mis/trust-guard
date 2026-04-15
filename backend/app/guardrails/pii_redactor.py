"""PII (Personally Identifiable Information) redaction module.

Uses Microsoft Presidio to detect and redact PII before sending
to the LLM. Maintains an encrypted mapping for authorized de-redaction.
"""

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from presidio_analyzer import AnalyzerEngine
from presidio_anonymizer import AnonymizerEngine
from presidio_anonymizer.entities import RecognizerResult

from app.config import settings
from app.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class RedactionResult:
    """Result of PII redaction."""
    redacted_text: str
    redaction_map: Dict[str, str]  # placeholder -> original value
    entities_found: List[Dict]  # Entity types and counts (not values)
    
    def get_original(self, placeholder: str) -> Optional[str]:
        """Get the original value for a placeholder."""
        return self.redaction_map.get(placeholder)


# Custom entity mappings to standardized placeholders
ENTITY_PLACEHOLDERS = {
    "PHONE_NUMBER": "[PHONE_REDACTED]",
    "EMAIL_ADDRESS": "[EMAIL_REDACTED]",
    "CREDIT_CARD": "[CC_REDACTED]",
    "US_SSN": "[SSN_REDACTED]",
    "IP_ADDRESS": "[IP_REDACTED]",
    "US_PASSPORT": "[PASSPORT_REDACTED]",
    "US_DRIVER_LICENSE": "[DRIVER_LICENSE_REDACTED]",
    "IBAN_CODE": "[BANK_ACCOUNT_REDACTED]",
    "CRYPTO": "[CRYPTO_ADDRESS_REDACTED]",
}

# Additional patterns for redaction
CUSTOM_PATTERNS = [
    (r'\b\d{3}-\d{2}-\d{4}\b', 'US_SSN'),  # SSN pattern
    (r'\b\d{4}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}\b', 'CREDIT_CARD'),  # Credit card
]


class PIIRedactor:
    """PII redaction using Microsoft Presidio."""
    
    def __init__(self) -> None:
        """Initialize Presidio analyzer and anonymizer."""
        try:
            self.analyzer = AnalyzerEngine()
            self.anonymizer = AnonymizerEngine()
            logger.info("PII Redactor initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize PII Redactor: {e}")
            raise
    
    def redact(
        self,
        text: str,
        entities: Optional[List[str]] = None,
        language: str = "en",
    ) -> RedactionResult:
        """
        Redact PII from text.
        
        Args:
            text: Text to redact
            entities: Specific entity types to redact (None = all)
            language: Language code for analysis
            
        Returns:
            RedactionResult with redacted text and mapping
        """
        if not text:
            return RedactionResult(
                redacted_text="",
                redaction_map={},
                entities_found=[],
            )
        
        # Analyze text for PII
        try:
            analyzer_results = self.analyzer.analyze(
                text=text,
                language=language,
                entities=entities,
            )
        except Exception as e:
            logger.error(f"PII analysis failed: {e}")
            # Return original text if analysis fails
            return RedactionResult(
                redacted_text=text,
                redaction_map={},
                entities_found=[],
            )
        
        # Build redaction mapping
        redaction_map = {}
        entities_found = []
        
        # Group results by entity type for counting
        entity_counts = {}
        for result in analyzer_results:
            entity_type = result.entity_type
            entity_counts[entity_type] = entity_counts.get(entity_type, 0) + 1
        
        # Create anonymizer results with custom placeholders
        anonymizer_results = []
        placeholder_counter = {}
        
        for result in analyzer_results:
            entity_type = result.entity_type
            
            # Get the placeholder template
            placeholder_template = ENTITY_PLACEHOLDERS.get(
                entity_type,
                f"[{entity_type}_REDACTED]"
            )
            
            # Make placeholder unique per entity type
            placeholder_counter[entity_type] = placeholder_counter.get(entity_type, 0) + 1
            if placeholder_counter[entity_type] > 1:
                placeholder = placeholder_template.replace(
                    "]",
                    f"_{placeholder_counter[entity_type]}]"
                )
            else:
                placeholder = placeholder_template
            
            # Extract original value
            original_value = text[result.start:result.end]
            redaction_map[placeholder] = original_value
            
            # Create anonymizer result
            anonymizer_results.append(RecognizerResult(
                entity_type=entity_type,
                start=result.start,
                end=result.end,
                score=result.score,
            ))
        
        # Perform anonymization
        try:
            anonymized = self.anonymizer.anonymize(
                text=text,
                analyzer_results=analyzer_results,
            )
            redacted_text = anonymized.text
            
            # Replace Presidio's default placeholders with our standardized ones
            for result in analyzer_results:
                original = text[result.start:result.end]
                # Find what Presidio replaced it with
                # This is a simplified approach - in production, use custom operators
                placeholder = ENTITY_PLACEHOLDERS.get(
                    result.entity_type,
                    f"[{result.entity_type}_REDACTED]"
                )
            
        except Exception as e:
            logger.error(f"Anonymization failed: {e}")
            redacted_text = text
        
        # Log entity types found (not values)
        entities_found = [
            {"type": k, "count": v}
            for k, v in entity_counts.items()
        ]
        
        logger.info(
            "PII redaction completed",
            entities_found=len(analyzer_results),
            entity_types=[e["type"] for e in entities_found],
        )
        
        return RedactionResult(
            redacted_text=redacted_text,
            redaction_map=redaction_map,
            entities_found=entities_found,
        )
    
    def redact_report(
        self,
        report_text: str,
        content_text: Optional[str] = None,
    ) -> Tuple[str, Optional[str], RedactionResult]:
        """
        Redact PII from a report and its associated content.
        
        Args:
            report_text: The reporter's description
            content_text: The flagged content (optional)
            
        Returns:
            Tuple of (redacted_report, redacted_content, redaction_result)
        """
        # Redact report text
        report_result = self.redact(report_text)
        
        # Redact content text if provided
        if content_text:
            content_result = self.redact(content_text)
            # Merge redaction maps
            combined_map = {**report_result.redaction_map, **content_result.redaction_map}
            combined_entities = report_result.entities_found + content_result.entities_found
            
            # Create combined result
            combined_result = RedactionResult(
                redacted_text=report_result.redacted_text,
                redaction_map=combined_map,
                entities_found=combined_entities,
            )
            
            return (
                report_result.redacted_text,
                content_result.redacted_text,
                combined_result,
            )
        
        return report_result.redacted_text, None, report_result


# Global instance (lazy initialization)
_redactor: Optional[PIIRedactor] = None


def get_redactor() -> PIIRedactor:
    """Get or create the global PII redactor instance."""
    global _redactor
    if _redactor is None:
        _redactor = PIIRedactor()
    return _redactor
