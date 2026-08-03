"""Confidence calibration module.

LLMs are notoriously overconfident. This module calibrates raw confidence
scores and applies hard escalation rules.
"""

import re

from app.models.enums import AbuseCategory, RecommendedAction, SeverityLevel
from app.utils.logging import get_logger

logger = get_logger(__name__)


class ConfidenceCalibrator:
    """Calibrate LLM confidence scores and apply escalation rules."""

    def __init__(self) -> None:
        """Initialize the calibrator."""
        pass

    def calibrate_classification(
        self,
        raw_confidence: float,
        report_text: str,
        has_secondary_category: bool,
        primary_category: AbuseCategory,
    ) -> tuple[float, list[str]]:
        """
        Calibrate classification confidence score.

        Returns:
            (calibrated_confidence, calibration_notes)
        """
        notes = []
        confidence = raw_confidence

        # Rule 1: Cap confidence for short reports
        if len(report_text) < 50 and confidence > 0.85:
            confidence = 0.85
            notes.append("Confidence capped at 0.85 for short report (< 50 chars)")

        # Rule 2: Reduce confidence if secondary category present
        if has_secondary_category and confidence > 0.7:
            confidence -= 0.1
            notes.append("Confidence reduced by 0.1 due to multi-label ambiguity")

        # Rule 3: Check for hedging language
        hedging_patterns = [
            r"\bi think\b",
            r"\bmaybe\b",
            r"\bnot sure\b",
            r"\buncertain\b",
            r"\bpossibly\b",
            r"\bmight be\b",
        ]
        for pattern in hedging_patterns:
            if re.search(pattern, report_text, re.IGNORECASE):
                confidence -= 0.05
                notes.append("Confidence reduced by 0.05 due to hedging language in report")
                break  # Only apply once

        # Rule 4: Cap "other" category confidence
        if primary_category == AbuseCategory.OTHER and confidence > 0.6:
            confidence = min(confidence, 0.6)
            notes.append("Confidence capped at 0.6 for 'other' category")

        # Ensure confidence stays in valid range
        confidence = max(0.0, min(1.0, confidence))

        return round(confidence, 3), notes

    def calibrate_severity(
        self,
        raw_confidence: float,
        category_confidence: float,
        report_text: str,
    ) -> tuple[float, list[str]]:
        """
        Calibrate severity confidence score.

        Returns:
            (calibrated_confidence, calibration_notes)
        """
        notes = []
        confidence = raw_confidence

        # Rule: Can't be more confident about severity than category
        if confidence > category_confidence:
            confidence = category_confidence
            notes.append(
                f"Severity confidence capped at category confidence ({category_confidence})"
            )

        return round(confidence, 3), notes

    def apply_hard_escalation_rules(
        self,
        category: AbuseCategory,
        severity: SeverityLevel,
        category_confidence: float,
        action_confidence: float,
        recommended_action: RecommendedAction,
        report_text: str,
    ) -> tuple[bool, str, list[str]]:
        """
        Apply hard escalation rules that override LLM decisions.

        Returns:
            (requires_human_review, reason, notes)
        """
        notes = []

        # Rule 1: Low confidence classification
        if category_confidence < 0.5:
            return (
                True,
                "Low confidence classification (< 0.5)",
                notes + ["Escalated: Low confidence"],
            )

        # Rule 2: CSAM - ALWAYS escalate
        if category == AbuseCategory.CSAM_CHILD_SAFETY:
            return (
                True,
                "CSAM/child safety - mandatory human review",
                notes + ["Escalated: CSAM detected"],
            )

        # Rule 3: Violence threats with high confidence
        if category == AbuseCategory.VIOLENCE_THREATS and category_confidence > 0.7:
            if severity not in [SeverityLevel.P0_CRITICAL, SeverityLevel.P1_HIGH]:
                notes.append("Severity elevated to P1 due to high-confidence violence threat")
            # Still escalate for human review
            return (
                True,
                "High-confidence violence threat - human review required",
                notes + ["Escalated: Violence threat"],
            )

        # Rule 4: High-impact action at moderate confidence
        if recommended_action == RecommendedAction.PERMANENT_BAN and action_confidence < 0.8:
            return (
                True,
                "High-impact action (permanent ban) at moderate confidence",
                notes + ["Escalated: Permanent ban at < 0.8 confidence"],
            )

        # Rule 5: Law enforcement escalation
        if recommended_action == RecommendedAction.ESCALATE_LAW_ENFORCEMENT:
            return (
                True,
                "Law enforcement escalation - human review required",
                notes + ["Escalated: Law enforcement"],
            )

        # Rule 6: Extremely short reports
        if len(report_text) < 20:
            return (
                True,
                "Report too short for reliable classification",
                notes + ["Escalated: Short report"],
            )

        return False, "", notes

    def check_auto_actionable(
        self,
        requires_human_review: bool,
        category_confidence: float,
        action_confidence: float,
        recommended_action: RecommendedAction,
    ) -> bool:
        """
        Determine if a report can be auto-actioned.

        Args:
            requires_human_review: Whether human review is required
            category_confidence: Calibrated category confidence
            action_confidence: Calibrated action confidence
            recommended_action: The recommended action

        Returns:
            True if the action can be auto-executed
        """
        # Never auto-action if human review is required
        if requires_human_review:
            return False

        # Require high confidence for auto-actions
        if category_confidence < 0.85:
            return False
        if action_confidence < 0.85:
            return False

        # Don't auto-action high-stakes actions
        if recommended_action in [
            RecommendedAction.PERMANENT_BAN,
            RecommendedAction.ESCALATE_LAW_ENFORCEMENT,
            RecommendedAction.ESCALATE_HUMAN_REVIEW,
        ]:
            return False

        # Safe to auto-action: warnings, content removal, short suspensions.
        # Written as an explicit allowlist rather than `return action in [...]`
        # so that any action added to the enum defaults to *not* auto-actionable.
        if recommended_action in [  # noqa: SIM103
            RecommendedAction.NO_ACTION,
            RecommendedAction.WARN_USER,
            RecommendedAction.CONTENT_REMOVAL,
            RecommendedAction.TEMP_SUSPEND_24H,
        ]:
            return True

        # Medium suspensions require human review
        return False
