"""Business-rule validation of model output.

Structural validation (JSON shape, enum membership, value ranges) is enforced
by Pydantic inside ``app.llm.StructuredLLM``. What lives here is the part
Pydantic cannot express: whether a *valid* combination of category, severity
and action is a defensible enforcement decision.

The per-agent ``validate_*_output`` string parsers that used to sit here were
removed — they duplicated the Pydantic layer and nothing called them.
"""

import json
from typing import Any

from app.models.enums import (
    AbuseCategory,
    RecommendedAction,
    SeverityLevel,
)
from app.utils.logging import get_logger

logger = get_logger(__name__)

# Actions a user cannot come back from without an appeal. Recommending one of
# these on a low-severity report is an agent disagreement, not a judgement call.
IRREVERSIBLE_ACTIONS = frozenset(
    {
        RecommendedAction.PERMANENT_BAN,
        RecommendedAction.ESCALATE_LAW_ENFORCEMENT,
    }
)

LOW_SEVERITY_LEVELS = frozenset(
    {
        SeverityLevel.P2_MEDIUM,
        SeverityLevel.P3_LOW,
        SeverityLevel.P4_INFORMATIONAL,
    }
)


class OutputValidator:
    """Validator for LLM output structure and semantic correctness."""

    # Severity to allowed actions mapping
    SEVERITY_ACTION_MATRIX = {
        SeverityLevel.P0_CRITICAL: [
            RecommendedAction.PERMANENT_BAN,
            RecommendedAction.ESCALATE_LAW_ENFORCEMENT,
            RecommendedAction.ESCALATE_HUMAN_REVIEW,
            RecommendedAction.CONTENT_REMOVAL,
        ],
        SeverityLevel.P1_HIGH: [
            RecommendedAction.TEMP_SUSPEND_30D,
            RecommendedAction.TEMP_SUSPEND_7D,
            RecommendedAction.CONTENT_REMOVAL,
            RecommendedAction.ESCALATE_HUMAN_REVIEW,
        ],
        SeverityLevel.P2_MEDIUM: [
            RecommendedAction.WARN_USER,
            RecommendedAction.RESTRICT_FEATURE,
            RecommendedAction.TEMP_SUSPEND_24H,
            RecommendedAction.CONTENT_REMOVAL,
        ],
        SeverityLevel.P3_LOW: [
            RecommendedAction.NO_ACTION,
            RecommendedAction.WARN_USER,
        ],
        SeverityLevel.P4_INFORMATIONAL: [
            RecommendedAction.NO_ACTION,
        ],
    }

    # Category to required action mapping (hard rules)
    CATEGORY_REQUIRED_ACTIONS = {
        AbuseCategory.CSAM_CHILD_SAFETY: [
            RecommendedAction.ESCALATE_LAW_ENFORCEMENT,
            RecommendedAction.ESCALATE_HUMAN_REVIEW,
        ],
    }

    def validate_json_structure(
        self,
        raw_output: str,
        required_fields: list[str],
    ) -> tuple[bool, dict | None, list[str]]:
        """
        Validate that output is valid JSON with required fields.

        Returns:
            (is_valid, parsed_json, error_messages)
        """
        errors = []

        # Try to parse JSON
        try:
            data = json.loads(raw_output)
        except json.JSONDecodeError as e:
            errors.append(f"Invalid JSON: {e}")
            return False, None, errors

        # Check required fields
        for field in required_fields:
            if field not in data:
                errors.append(f"Missing required field: {field}")
            elif data[field] is None or data[field] == "":
                errors.append(f"Empty required field: {field}")

        # Validate confidence scores are in range
        for field in [
            "confidence",
            "category_confidence",
            "severity_confidence",
            "action_confidence",
        ]:
            if field in data:
                value = data[field]
                if not isinstance(value, (int, float)):
                    errors.append(f"{field} must be a number")
                elif not 0.0 <= value <= 1.0:
                    errors.append(f"{field} must be between 0.0 and 1.0, got {value}")

        # Validate reasoning text is non-trivial
        for field in [
            "reasoning",
            "category_reasoning",
            "severity_reasoning",
            "action_justification",
        ]:
            if field in data:
                value = data[field]
                if not isinstance(value, str) or len(value) < 10:
                    errors.append(f"{field} must be at least 10 characters")

        return len(errors) == 0, data, errors

    def validate_enum_values(
        self,
        data: dict[str, Any],
    ) -> list[str]:
        """Validate that enum values are valid."""
        errors = []

        # Validate category
        if "primary_category" in data:
            category = data["primary_category"]
            try:
                AbuseCategory(category)
            except ValueError:
                errors.append(f"Invalid primary_category: {category}")

        # Validate severity
        if "severity" in data:
            severity = data["severity"]
            try:
                SeverityLevel(severity)
            except ValueError:
                errors.append(f"Invalid severity: {severity}")

        # Validate action
        if "recommended_action" in data:
            action = data["recommended_action"]
            try:
                RecommendedAction(action)
            except ValueError:
                errors.append(f"Invalid recommended_action: {action}")

        # Validate secondary category if present
        if data.get("secondary_category"):
            try:
                AbuseCategory(data["secondary_category"])
            except ValueError:
                errors.append(f"Invalid secondary_category: {data['secondary_category']}")

        return errors

    def check_severity_action_consistency(
        self,
        severity: SeverityLevel,
        action: RecommendedAction,
    ) -> tuple[bool, str]:
        """
        Check if the recommended action is consistent with the severity level.

        Returns:
            (is_consistent, message)
        """
        allowed_actions = self.SEVERITY_ACTION_MATRIX.get(severity, [])

        if action in allowed_actions:
            return True, "Action is consistent with severity"

        # Under-reaction: a P0 must never resolve to a no-op.
        if severity is SeverityLevel.P0_CRITICAL and action in (
            RecommendedAction.NO_ACTION,
            RecommendedAction.WARN_USER,
        ):
            return False, (
                f"P0 severity with action '{action.value}' is inconsistent — "
                f"critical reports cannot resolve to a no-op"
            )

        # Over-reaction: an irreversible sanction on a moderate-or-lower
        # severity means the severity and action agents disagreed about how
        # serious this is. Observed in practice — a P2 (priority 40/100) report
        # came back recommending a permanent ban with nothing flagging it.
        # The recommendation may still be right, but a human should confirm it.
        if action in IRREVERSIBLE_ACTIONS and severity in LOW_SEVERITY_LEVELS:
            return False, (
                f"'{action.value}' is irreversible but severity is only "
                f"'{severity.value}' — severity and action agents disagree"
            )

        # Anything else is unusual but defensible; the LLM may have edge-case
        # reasoning the matrix does not encode.
        return True, (
            f"Action '{action.value}' with severity '{severity.value}' — "
            f"unusual but possible"
        )

    def check_category_action_consistency(
        self,
        category: AbuseCategory,
        action: RecommendedAction,
    ) -> tuple[bool, str]:
        """
        Check if the action is appropriate for the category (hard rules).

        Returns:
            (is_consistent, message)
        """
        # CSAM must escalate
        if category == AbuseCategory.CSAM_CHILD_SAFETY:
            required = self.CATEGORY_REQUIRED_ACTIONS[category]
            if action not in required:
                return False, f"CSAM reports must escalate, got {action}"

        # Spam should not result in permanent ban on first occurrence
        if category == AbuseCategory.SPAM_INAUTHENTIC and action == RecommendedAction.PERMANENT_BAN:
            return False, "First-time spam should not result in permanent ban"

        return True, "Category-action consistency OK"
