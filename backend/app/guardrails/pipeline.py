"""Guardrails pipeline orchestrator.

Coordinates pre-processing (input) and post-processing (output) guardrails.
"""

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from app.config import settings
from app.guardrails.prompt_injection import detect_injection, InjectionResult
from app.guardrails.pii_redactor import PIIRedactor, RedactionResult
from app.guardrails.output_validator import OutputValidator
from app.guardrails.confidence_calibrator import ConfidenceCalibrator
from app.utils.logging import get_logger
from app.utils.metrics import GUARDRAIL_TRIGGERED

logger = get_logger(__name__)


@dataclass
class GuardrailsResult:
    """Result of running the guardrails pipeline."""
    
    # Input guardrails
    injection_detected: bool
    injection_result: Optional[InjectionResult]
    redaction_result: Optional[RedactionResult]
    
    # Output guardrails
    validation_errors: List[str]
    calibration_notes: List[str]
    
    # Final state
    requires_human_review: bool
    human_review_reason: Optional[str]
    is_auto_actionable: bool
    
    # Metadata
    guardrails_triggered: List[Dict]
    
    def to_dict(self) -> Dict:
        """Convert to dictionary for storage."""
        return {
            "injection_detected": self.injection_detected,
            "injection_patterns": self.injection_result.matched_patterns if self.injection_result else [],
            "injection_confidence": self.injection_result.confidence if self.injection_result else 0.0,
            "entities_redacted": len(self.redaction_result.entities_found) if self.redaction_result else 0,
            "entity_types": [e["type"] for e in self.redaction_result.entities_found] if self.redaction_result else [],
            "validation_errors": self.validation_errors,
            "calibration_notes": self.calibration_notes,
            "requires_human_review": self.requires_human_review,
            "human_review_reason": self.human_review_reason,
            "is_auto_actionable": self.is_auto_actionable,
        }


class GuardrailsPipeline:
    """Pipeline for running input and output guardrails."""
    
    def __init__(
        self,
        enable_injection_detection: bool = True,
        enable_pii_redaction: bool = True,
    ) -> None:
        """Initialize the guardrails pipeline."""
        self.enable_injection_detection = enable_injection_detection
        self.enable_pii_redaction = enable_pii_redaction
        
        self.pii_redactor = PIIRedactor() if enable_pii_redaction else None
        self.output_validator = OutputValidator()
        self.confidence_calibrator = ConfidenceCalibrator()
        
        logger.info(
            "Guardrails pipeline initialized",
            injection_detection=enable_injection_detection,
            pii_redaction=enable_pii_redaction,
        )
    
    def run_input_guardrails(
        self,
        report_text: str,
        content_text: Optional[str] = None,
    ) -> Tuple[str, Optional[str], GuardrailsResult]:
        """
        Run input guardrails on a report.
        
        Returns:
            Tuple of (redacted_report, redacted_content, guardrails_result)
        """
        guardrails_triggered = []
        
        # 1. Prompt Injection Detection
        injection_result = None
        injection_detected = False
        
        if self.enable_injection_detection:
            combined_text = f"{report_text} {content_text or ''}"
            injection_result = detect_injection(combined_text)
            injection_detected = injection_result.is_suspicious
            
            if injection_detected:
                GUARDRAIL_TRIGGERED.labels(
                    guardrail_type="prompt_injection",
                    result="flagged",
                ).inc()
                guardrails_triggered.append({
                    "type": "prompt_injection",
                    "confidence": injection_result.confidence,
                    "patterns": injection_result.matched_patterns,
                })
                logger.warning(
                    "Prompt injection detected",
                    confidence=injection_result.confidence,
                    patterns=injection_result.matched_patterns,
                )
        
        # 2. PII Redaction
        redaction_result = None
        redacted_report = report_text
        redacted_content = content_text
        
        if self.enable_pii_redaction and self.pii_redactor:
            redacted_report, redacted_content, redaction_result = self.pii_redactor.redact_report(
                report_text, content_text
            )
            
            if redaction_result.entities_found:
                GUARDRAIL_TRIGGERED.labels(
                    guardrail_type="pii_redaction",
                    result="redacted",
                ).inc()
                guardrails_triggered.append({
                    "type": "pii_redaction",
                    "entities_found": len(redaction_result.entities_found),
                    "entity_types": [e["type"] for e in redaction_result.entities_found],
                })
                logger.info(
                    "PII redacted from report",
                    entities_count=len(redaction_result.entities_found),
                )
        
        # Create preliminary result (without output guardrails)
        result = GuardrailsResult(
            injection_detected=injection_detected,
            injection_result=injection_result,
            redaction_result=redaction_result,
            validation_errors=[],
            calibration_notes=[],
            requires_human_review=injection_detected and (injection_result.confidence >= 0.85 if injection_result else False),
            human_review_reason="High-confidence prompt injection detected" if injection_detected and (injection_result.confidence >= 0.85 if injection_result else False) else None,
            is_auto_actionable=False,  # Will be determined after output guardrails
            guardrails_triggered=guardrails_triggered,
        )
        
        return redacted_report, redacted_content, result
    
    def apply_output_guardrails(
        self,
        result: GuardrailsResult,
        category: "AbuseCategory",
        severity: "SeverityLevel",
        category_confidence: float,
        action_confidence: float,
        recommended_action: "RecommendedAction",
        report_text: str,
    ) -> GuardrailsResult:
        """
        Apply output guardrails and determine final state.
        
        Returns:
            Updated GuardrailsResult with final decisions
        """
        # Apply confidence calibration if needed
        # (This would be called during the pipeline - simplified here)
        
        # Apply hard escalation rules
        requires_human_review, human_review_reason, escalation_notes = self.confidence_calibrator.apply_hard_escalation_rules(
            category=category,
            severity=severity,
            category_confidence=category_confidence,
            action_confidence=action_confidence,
            recommended_action=recommended_action,
            report_text=report_text,
        )
        
        # If already flagged for injection, keep that reason
        if result.requires_human_review and result.human_review_reason:
            human_review_reason = f"{result.human_review_reason}; {human_review_reason}" if human_review_reason else result.human_review_reason
        
        # Determine if auto-actionable
        is_auto_actionable = self.confidence_calibrator.check_auto_actionable(
            requires_human_review=requires_human_review,
            category_confidence=category_confidence,
            action_confidence=action_confidence,
            recommended_action=recommended_action,
        )
        
        if requires_human_review:
            GUARDRAIL_TRIGGERED.labels(
                guardrail_type="escalation_rule",
                result="escalated",
            ).inc()
            result.guardrails_triggered.append({
                "type": "escalation_rule",
                "reason": human_review_reason,
            })
        
        # Update result
        result.requires_human_review = requires_human_review
        result.human_review_reason = human_review_reason
        result.is_auto_actionable = is_auto_actionable
        result.calibration_notes.extend(escalation_notes)
        
        return result


# Global instance
_pipeline: Optional[GuardrailsPipeline] = None


def get_guardrails_pipeline() -> GuardrailsPipeline:
    """Get or create the global guardrails pipeline."""
    global _pipeline
    if _pipeline is None:
        _pipeline = GuardrailsPipeline(
            enable_injection_detection=settings.ENABLE_PROMPT_INJECTION_DETECTION,
            enable_pii_redaction=settings.ENABLE_PII_REDACTION,
        )
    return _pipeline
