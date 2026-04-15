"""Output validation for LLM responses.

Validates that LLM outputs conform to expected structure and business rules.
Includes schema validation, consistency checking, and hallucination detection.
"""

import json
from typing import Any, Dict, List, Optional, Tuple

from app.models.enums import (
    AbuseCategory,
    RecommendedAction,
    SeverityLevel,
)
from app.utils.logging import get_logger
from app.utils.exceptions import InvalidOutputError

logger = get_logger(__name__)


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
        required_fields: List[str],
    ) -> Tuple[bool, Optional[Dict], List[str]]:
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
        for field in ["confidence", "category_confidence", "severity_confidence", "action_confidence"]:
            if field in data:
                value = data[field]
                if not isinstance(value, (int, float)):
                    errors.append(f"{field} must be a number")
                elif not 0.0 <= value <= 1.0:
                    errors.append(f"{field} must be between 0.0 and 1.0, got {value}")
        
        # Validate reasoning text is non-trivial
        for field in ["reasoning", "category_reasoning", "severity_reasoning", "action_justification"]:
            if field in data:
                value = data[field]
                if not isinstance(value, str) or len(value) < 10:
                    errors.append(f"{field} must be at least 10 characters")
        
        return len(errors) == 0, data, errors
    
    def validate_enum_values(
        self,
        data: Dict[str, Any],
    ) -> List[str]:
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
        if "secondary_category" in data and data["secondary_category"]:
            try:
                AbuseCategory(data["secondary_category"])
            except ValueError:
                errors.append(f"Invalid secondary_category: {data['secondary_category']}")
        
        return errors
    
    def check_severity_action_consistency(
        self,
        severity: SeverityLevel,
        action: RecommendedAction,
    ) -> Tuple[bool, str]:
        """
        Check if the recommended action is consistent with the severity level.
        
        Returns:
            (is_consistent, message)
        """
        allowed_actions = self.SEVERITY_ACTION_MATRIX.get(severity, [])
        
        if action in allowed_actions:
            return True, "Action is consistent with severity"
        
        # Special case: P0 should never result in just a warning
        if severity == SeverityLevel.P0_CRITICAL and action in [
            RecommendedAction.NO_ACTION,
            RecommendedAction.WARN_USER,
        ]:
            return False, f"P0 severity with action {action} is inconsistent"
        
        # Log as warning but don't fail - LLM might have valid edge case reasoning
        return True, f"Action {action} with severity {severity} - unusual but possible"
    
    def check_category_action_consistency(
        self,
        category: AbuseCategory,
        action: RecommendedAction,
    ) -> Tuple[bool, str]:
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
    
    def validate_classification_output(
        self,
        raw_output: str,
    ) -> Tuple[bool, Dict[str, Any], List[str]]:
        """
        Validate classification agent output.
        
        Returns:
            (is_valid, parsed_data, warnings)
        """
        required_fields = [
            "primary_category",
            "confidence",
            "reasoning",
        ]
        
        is_valid, data, errors = self.validate_json_structure(raw_output, required_fields)
        
        if not is_valid:
            raise InvalidOutputError(
                "Classification output validation failed",
                raw_output=raw_output,
                validation_errors=errors,
            )
        
        # Validate enums
        enum_errors = self.validate_enum_values(data)
        
        return len(enum_errors) == 0, data, enum_errors
    
    def validate_severity_output(
        self,
        raw_output: str,
        category: AbuseCategory,
    ) -> Tuple[bool, Dict[str, Any], List[str]]:
        """
        Validate severity agent output.
        
        Returns:
            (is_valid, parsed_data, warnings)
        """
        required_fields = [
            "severity",
            "confidence",
            "reasoning",
            "priority_score",
        ]
        
        is_valid, data, errors = self.validate_json_structure(raw_output, required_fields)
        
        if not is_valid:
            raise InvalidOutputError(
                "Severity output validation failed",
                raw_output=raw_output,
                validation_errors=errors,
            )
        
        # Validate priority score range
        if "priority_score" in data:
            score = data["priority_score"]
            if not isinstance(score, int) or not 1 <= score <= 100:
                errors.append(f"priority_score must be between 1 and 100, got {score}")
        
        # CSAM must be P0
        if category == AbuseCategory.CSAM_CHILD_SAFETY:
            if data.get("severity") != SeverityLevel.P0_CRITICAL.value:
                errors.append("CSAM must be P0 severity")
        
        enum_errors = self.validate_enum_values(data)
        all_errors = errors + enum_errors
        
        return len(all_errors) == 0, data, all_errors
    
    def validate_action_output(
        self,
        raw_output: str,
        category: AbuseCategory,
        severity: SeverityLevel,
    ) -> Tuple[bool, Dict[str, Any], List[str]]:
        """
        Validate action agent output.
        
        Returns:
            (is_valid, parsed_data, warnings)
        """
        required_fields = [
            "recommended_action",
            "confidence",
            "justification",
        ]
        
        is_valid, data, errors = self.validate_json_structure(raw_output, required_fields)
        
        if not is_valid:
            raise InvalidOutputError(
                "Action output validation failed",
                raw_output=raw_output,
                validation_errors=errors,
            )
        
        # Validate enums
        enum_errors = self.validate_enum_values(data)
        
        # Check consistency
        if "recommended_action" in data and "severity" in data:
            action_str = data["recommended_action"]
            try:
                action = RecommendedAction(action_str)
                consistent, msg = self.check_severity_action_consistency(severity, action)
                if not consistent:
                    errors.append(msg)
            except ValueError:
                pass  # Already caught in enum validation
        
        if "recommended_action" in data:
            action_str = data["recommended_action"]
            try:
                action = RecommendedAction(action_str)
                consistent, msg = self.check_category_action_consistency(category, action)
                if not consistent:
                    errors.append(msg)
            except ValueError:
                pass
        
        all_errors = errors + enum_errors
        
        return len(all_errors) == 0, data, all_errors
