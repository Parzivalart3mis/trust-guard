"""Schemas for dashboard analytics."""

from typing import Any

from pydantic import BaseModel, Field


class CategoryDistribution(BaseModel):
    """Report counts by abuse category."""

    fraud_scam: int = 0
    harassment_bullying: int = 0
    hate_speech: int = 0
    spam_inauthentic: int = 0
    violence_threats: int = 0
    csam_child_safety: int = 0
    ip_violation: int = 0
    other: int = 0


class SeverityDistribution(BaseModel):
    """Report counts by severity level."""

    P0_critical: int = 0
    P1_high: int = 0
    P2_medium: int = 0
    P3_low: int = 0
    P4_informational: int = 0


class ActionDistribution(BaseModel):
    """Report counts by recommended action."""

    no_action: int = 0
    warn_user: int = 0
    restrict_feature: int = 0
    temp_suspend_24h: int = 0
    temp_suspend_7d: int = 0
    temp_suspend_30d: int = 0
    permanent_ban: int = 0
    content_removal: int = 0
    escalate_law_enforcement: int = 0
    escalate_human_review: int = 0


class StatusDistribution(BaseModel):
    """Report counts by workflow status."""

    submitted: int = 0
    triaging: int = 0
    triaged: int = 0
    human_review: int = 0
    action_taken: int = 0
    dismissed: int = 0
    appealed: int = 0


class HourlyStat(BaseModel):
    """Report volume within a single hour."""

    hour: str
    count: int


class TopReportedUser(BaseModel):
    """A frequently reported account."""

    user_id: str
    report_count: int


class DashboardStats(BaseModel):
    """Everything the reviewer dashboard needs in one request."""

    # Overview
    total_reports: int
    reports_today: int
    pending_review: int
    avg_triage_time_ms: float

    # Distributions
    category_distribution: CategoryDistribution
    severity_distribution: SeverityDistribution
    action_distribution: ActionDistribution
    status_distribution: StatusDistribution

    # Rates (0.0 - 1.0)
    auto_actionable_rate: float
    escalation_rate: float
    avg_confidence: float
    avg_grounding_score: float

    # Time series
    reports_by_hour: list[HourlyStat] = Field(default_factory=list)

    top_reported_users: list[TopReportedUser] = Field(default_factory=list)

    # Model usage keyed by model id. A fixed set of per-model fields meant the
    # dashboard silently reported zeros the moment a model name changed.
    model_usage: dict[str, int] = Field(default_factory=dict)
    total_tokens_used: int = 0


class TrendPoint(BaseModel):
    """A single point on a trend line."""

    bucket: str
    value: float
    count: int = 0


class TrendData(BaseModel):
    """Time-series trend data for one metric."""

    metric: str
    period: str
    granularity: str
    data: list[TrendPoint] = Field(default_factory=list)


class SystemInfo(BaseModel):
    """Runtime configuration exposed to the dashboard."""

    pipeline_version: str
    primary_model: str
    fallback_model: str
    embedding_model: str
    llm_provider: str = "google-gemini"
    llm_configured: bool
    guardrails: dict[str, Any] = Field(default_factory=dict)
