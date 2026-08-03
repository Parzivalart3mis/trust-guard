"""Enumeration types for the Trust & Safety system."""

from enum import Enum


class AbuseCategory(str, Enum):
    """Categories of abuse reports."""

    FRAUD_SCAM = "fraud_scam"
    HARASSMENT_BULLYING = "harassment_bullying"
    HATE_SPEECH = "hate_speech"
    SPAM_INAUTHENTIC = "spam_inauthentic"
    VIOLENCE_THREATS = "violence_threats"
    CSAM_CHILD_SAFETY = "csam_child_safety"
    IP_VIOLATION = "ip_violation"
    OTHER = "other"


class SeverityLevel(str, Enum):
    """Severity levels for triage results."""

    P0_CRITICAL = "P0_critical"
    P1_HIGH = "P1_high"
    P2_MEDIUM = "P2_medium"
    P3_LOW = "P3_low"
    P4_INFORMATIONAL = "P4_informational"


class ReportStatus(str, Enum):
    """Status of an abuse report."""

    SUBMITTED = "submitted"
    TRIAGING = "triaging"
    TRIAGED = "triaged"
    HUMAN_REVIEW = "human_review"
    ACTION_TAKEN = "action_taken"
    DISMISSED = "dismissed"
    APPEALED = "appealed"


class RecommendedAction(str, Enum):
    """Recommended enforcement actions."""

    NO_ACTION = "no_action"
    WARN_USER = "warn_user"
    RESTRICT_FEATURE = "restrict_feature"
    TEMP_SUSPEND_24H = "temp_suspend_24h"
    TEMP_SUSPEND_7D = "temp_suspend_7d"
    TEMP_SUSPEND_30D = "temp_suspend_30d"
    PERMANENT_BAN = "permanent_ban"
    CONTENT_REMOVAL = "content_removal"
    ESCALATE_LAW_ENFORCEMENT = "escalate_law_enforcement"
    ESCALATE_HUMAN_REVIEW = "escalate_human_review"


class ContentType(str, Enum):
    """Types of content that can be reported."""

    MESSAGE = "message"
    POST = "post"
    LISTING = "listing"
    PROFILE = "profile"
    COMMENT = "comment"
    REVIEW = "review"
    OTHER = "other"


class ReportSource(str, Enum):
    """Source of the abuse report."""

    USER = "user"
    AUTOMOD = "automod"
    PROACTIVE_SCAN = "proactive_scan"
