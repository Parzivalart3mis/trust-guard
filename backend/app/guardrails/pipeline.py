"""Guardrails pipeline orchestrator.

Coordinates pre-processing (input) and post-processing (output) guardrails.
"""

from dataclasses import dataclass, field

from app.config import settings
from app.guardrails.confidence_calibrator import ConfidenceCalibrator
from app.guardrails.output_validator import OutputValidator
from app.guardrails.pii_redactor import PIIRedactor, RedactionResult
from app.guardrails.prompt_injection import (
    REVIEW_THRESHOLD,
    InjectionResult,
    detect_injection,
)
from app.models.enums import AbuseCategory, RecommendedAction, SeverityLevel
from app.utils.logging import get_logger
from app.utils.metrics import GUARDRAIL_TRIGGERED

logger = get_logger(__name__)


@dataclass
class GuardrailsResult:
    """Accumulated state of every guardrail run against one report."""

    # Input guardrails
    injection_detected: bool
    injection_result: InjectionResult | None
    redaction_result: RedactionResult | None

    # Output guardrails
    validation_errors: list[str] = field(default_factory=list)
    calibration_notes: list[str] = field(default_factory=list)

    # Final state
    requires_human_review: bool = False
    human_review_reason: str | None = None
    is_auto_actionable: bool = False

    guardrails_triggered: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        """Serialise for the audit trail."""
        return {
            "injection_detected": self.injection_detected,
            "injection_patterns": (
                self.injection_result.matched_patterns if self.injection_result else []
            ),
            "injection_confidence": (
                self.injection_result.confidence if self.injection_result else 0.0
            ),
            "injection_suppressed_by_context": (
                self.injection_result.suppressed_by_context if self.injection_result else False
            ),
            "entities_redacted": (
                sum(e["count"] for e in self.redaction_result.entities_found)
                if self.redaction_result
                else 0
            ),
            "entity_types": (
                [e["type"] for e in self.redaction_result.entities_found]
                if self.redaction_result
                else []
            ),
            "validation_errors": self.validation_errors,
            "calibration_notes": self.calibration_notes,
            "requires_human_review": self.requires_human_review,
            "human_review_reason": self.human_review_reason,
            "is_auto_actionable": self.is_auto_actionable,
        }


class GuardrailsPipeline:
    """Runs the input and output guardrail stages."""

    def __init__(
        self,
        enable_injection_detection: bool = True,
        enable_pii_redaction: bool = True,
    ) -> None:
        self.enable_injection_detection = enable_injection_detection
        self.enable_pii_redaction = enable_pii_redaction

        self.pii_redactor = PIIRedactor() if enable_pii_redaction else None
        self.output_validator = OutputValidator()
        self.confidence_calibrator = ConfidenceCalibrator()

    def run_input_guardrails(
        self,
        report_text: str,
        content_text: str | None = None,
    ) -> tuple[str, str | None, GuardrailsResult]:
        """Screen and redact report text before it reaches any model.

        Returns:
            (redacted_report, redacted_content, guardrails_result)
        """
        guardrails_triggered: list[dict] = []

        # 1. Prompt injection detection
        injection_result: InjectionResult | None = None
        injection_detected = False

        if self.enable_injection_detection:
            combined = f"{report_text}\n{content_text or ''}"
            injection_result = detect_injection(combined)
            injection_detected = injection_result.is_suspicious

            if injection_result.matched_patterns:
                GUARDRAIL_TRIGGERED.labels(
                    guardrail_type="prompt_injection",
                    result="flagged" if injection_detected else "suppressed",
                ).inc()
                guardrails_triggered.append(
                    {
                        "type": "prompt_injection",
                        "confidence": injection_result.confidence,
                        "patterns": injection_result.matched_patterns,
                        "suppressed_by_context": injection_result.suppressed_by_context,
                    }
                )
                if injection_detected:
                    logger.warning(
                        "Prompt injection detected",
                        confidence=injection_result.confidence,
                        patterns=injection_result.matched_patterns,
                    )

        # 2. PII redaction
        redaction_result: RedactionResult | None = None
        redacted_report = report_text
        redacted_content = content_text

        if self.enable_pii_redaction and self.pii_redactor:
            (
                redacted_report,
                redacted_content,
                redaction_result,
            ) = self.pii_redactor.redact_report(report_text, content_text)

            if redaction_result.entities_found:
                GUARDRAIL_TRIGGERED.labels(guardrail_type="pii_redaction", result="redacted").inc()
                guardrails_triggered.append(
                    {
                        "type": "pii_redaction",
                        "entities_found": sum(e["count"] for e in redaction_result.entities_found),
                        "entity_types": [e["type"] for e in redaction_result.entities_found],
                    }
                )
                logger.info(
                    "PII redacted from report",
                    entity_types=[e["type"] for e in redaction_result.entities_found],
                )

        needs_review = bool(
            injection_detected
            and injection_result
            and injection_result.confidence >= REVIEW_THRESHOLD
        )

        result = GuardrailsResult(
            injection_detected=injection_detected,
            injection_result=injection_result,
            redaction_result=redaction_result,
            requires_human_review=needs_review,
            human_review_reason=(
                "High-confidence prompt injection detected" if needs_review else None
            ),
            # Determined after the output stage.
            is_auto_actionable=False,
            guardrails_triggered=guardrails_triggered,
        )
        if injection_result and injection_result.notes:
            result.calibration_notes.extend(injection_result.notes)

        return redacted_report, redacted_content, result

    def apply_output_guardrails(
        self,
        result: GuardrailsResult,
        category: AbuseCategory,
        severity: SeverityLevel,
        category_confidence: float,
        action_confidence: float,
        recommended_action: RecommendedAction,
        report_text: str,
    ) -> GuardrailsResult:
        """Apply hard escalation rules and decide whether the result is auto-actionable."""
        # Consistency check between the severity and the recommended action.
        consistent, message = self.output_validator.check_severity_action_consistency(
            severity, recommended_action
        )
        if not consistent:
            result.validation_errors.append(message)
            GUARDRAIL_TRIGGERED.labels(guardrail_type="consistency_check", result="failed").inc()

        category_ok, category_message = self.output_validator.check_category_action_consistency(
            category, recommended_action
        )
        if not category_ok:
            result.validation_errors.append(category_message)
            GUARDRAIL_TRIGGERED.labels(guardrail_type="consistency_check", result="failed").inc()

        (
            requires_human_review,
            human_review_reason,
            escalation_notes,
        ) = self.confidence_calibrator.apply_hard_escalation_rules(
            category=category,
            severity=severity,
            category_confidence=category_confidence,
            action_confidence=action_confidence,
            recommended_action=recommended_action,
            report_text=report_text,
        )

        # A failed consistency check is itself grounds for review.
        if result.validation_errors and not requires_human_review:
            requires_human_review = True
            human_review_reason = "Output consistency check failed"

        # Preserve an earlier input-stage escalation reason.
        if result.requires_human_review and result.human_review_reason:
            requires_human_review = True
            human_review_reason = (
                f"{result.human_review_reason}; {human_review_reason}"
                if human_review_reason
                else result.human_review_reason
            )

        is_auto_actionable = self.confidence_calibrator.check_auto_actionable(
            requires_human_review=requires_human_review,
            category_confidence=category_confidence,
            action_confidence=action_confidence,
            recommended_action=recommended_action,
        )

        if requires_human_review:
            GUARDRAIL_TRIGGERED.labels(guardrail_type="escalation_rule", result="escalated").inc()
            result.guardrails_triggered.append(
                {"type": "escalation_rule", "reason": human_review_reason}
            )

        result.requires_human_review = requires_human_review
        result.human_review_reason = human_review_reason or None
        result.is_auto_actionable = is_auto_actionable
        result.calibration_notes.extend(escalation_notes)

        return result


_pipeline: GuardrailsPipeline | None = None


def get_guardrails_pipeline() -> GuardrailsPipeline:
    """Get or create the process-wide guardrails pipeline."""
    global _pipeline
    if _pipeline is None:
        _pipeline = GuardrailsPipeline(
            enable_injection_detection=settings.ENABLE_PROMPT_INJECTION_DETECTION,
            enable_pii_redaction=settings.ENABLE_PII_REDACTION,
        )
    return _pipeline
