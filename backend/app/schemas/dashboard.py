"""Schemas for dashboard statistics."""

from typing import Dict, List, Any
from pydantic import BaseModel


class CategoryDistribution(BaseModel):
    """Distribution of reports by category."""
    fraud_scam: int = 0
    harassment_bullying: int = 0
    hate_speech: int = 0
    spam_inauthentic: int = 0
    violence_threats: int = 0
    csam_child_safety: int = 0
    ip_violation: int = 0
    other: int = 0


class SeverityDistribution(BaseModel):
    """Distribution of reports by severity."""
    P0_critical: int = 0
    P1_high: int = 0
    P2_medium: int = 0
    P3_low: int = 0
    P4_informational: int = 0


class ActionDistribution(BaseModel):
    """Distribution of recommended actions."""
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


class ModelUsage(BaseModel):
    """Usage statistics by LLM model."""
    claude_sonnet_4: int = 0
    claude_haiku_4_5: int = 0


class HourlyStat(BaseModel):
    """Statistics for a single hour."""
    hour: str
    count: int


class DashboardStats(BaseModel):
    """Main dashboard statistics."""
    # Overview
    total_reports: int
    reports_today: int
    avg_triage_time_ms: float
    
    # Distributions
    category_distribution: CategoryDistribution
    severity_distribution: SeverityDistribution
    action_distribution: ActionDistribution
    
    # Rates
    auto_actionable_rate: float  # 0.0 to 1.0
    escalation_rate: float  # 0.0 to 1.0
    avg_confidence: float  # 0.0 to 1.0
    
    # Time series
    reports_by_hour: List[HourlyStat]
    
    # Top reported users
    top_reported_users: List[Dict[str, Any]]
    
    # Model usage
    model_usage: ModelUsage


class TrendData(BaseModel):
    """Time-series trend data."""
    metric: str
    period: str  # 7d, 30d, 90d
    granularity: str  # hourly, daily
    data: List[Dict[str, Any]]
