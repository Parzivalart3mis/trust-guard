"""Service for dashboard analytics."""

from datetime import datetime, timedelta
from typing import Dict, List, Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import AbuseCategory, RecommendedAction, SeverityLevel
from app.models.report import Report
from app.models.triage_result import TriageResult
from app.schemas.dashboard import (
    ActionDistribution,
    CategoryDistribution,
    DashboardStats,
    HourlyStat,
    ModelUsage,
    SeverityDistribution,
)
from app.utils.logging import get_logger

logger = get_logger(__name__)


class DashboardService:
    """Service for dashboard statistics."""
    
    def __init__(self, session: AsyncSession) -> None:
        """Initialize with database session."""
        self.session = session
    
    async def get_stats(self) -> DashboardStats:
        """Get main dashboard statistics."""
        # Total reports
        total_result = await self.session.execute(
            select(func.count(Report.id))
        )
        total_reports = total_result.scalar() or 0
        
        # Reports today
        today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        today_result = await self.session.execute(
            select(func.count(Report.id)).where(Report.created_at >= today_start)
        )
        reports_today = today_result.scalar() or 0
        
        # Category distribution
        category_result = await self.session.execute(
            select(TriageResult.primary_category, func.count(TriageResult.id))
            .group_by(TriageResult.primary_category)
        )
        category_counts = {row[0]: row[1] for row in category_result.all()}
        
        category_dist = CategoryDistribution(
            fraud_scam=category_counts.get(AbuseCategory.FRAUD_SCAM, 0),
            harassment_bullying=category_counts.get(AbuseCategory.HARASSMENT_BULLYING, 0),
            hate_speech=category_counts.get(AbuseCategory.HATE_SPEECH, 0),
            spam_inauthentic=category_counts.get(AbuseCategory.SPAM_INAUTHENTIC, 0),
            violence_threats=category_counts.get(AbuseCategory.VIOLENCE_THREATS, 0),
            csam_child_safety=category_counts.get(AbuseCategory.CSAM_CHILD_SAFETY, 0),
            ip_violation=category_counts.get(AbuseCategory.IP_VIOLATION, 0),
            other=category_counts.get(AbuseCategory.OTHER, 0),
        )
        
        # Severity distribution
        severity_result = await self.session.execute(
            select(TriageResult.severity, func.count(TriageResult.id))
            .group_by(TriageResult.severity)
        )
        severity_counts = {row[0]: row[1] for row in severity_result.all()}
        
        severity_dist = SeverityDistribution(
            P0_critical=severity_counts.get(SeverityLevel.P0_CRITICAL, 0),
            P1_high=severity_counts.get(SeverityLevel.P1_HIGH, 0),
            P2_medium=severity_counts.get(SeverityLevel.P2_MEDIUM, 0),
            P3_low=severity_counts.get(SeverityLevel.P3_LOW, 0),
            P4_informational=severity_counts.get(SeverityLevel.P4_INFORMATIONAL, 0),
        )
        
        # Action distribution
        action_result = await self.session.execute(
            select(TriageResult.recommended_action, func.count(TriageResult.id))
            .group_by(TriageResult.recommended_action)
        )
        action_counts = {row[0]: row[1] for row in action_result.all()}
        
        action_dist = ActionDistribution(
            no_action=action_counts.get(RecommendedAction.NO_ACTION, 0),
            warn_user=action_counts.get(RecommendedAction.WARN_USER, 0),
            restrict_feature=action_counts.get(RecommendedAction.RESTRICT_FEATURE, 0),
            temp_suspend_24h=action_counts.get(RecommendedAction.TEMP_SUSPEND_24H, 0),
            temp_suspend_7d=action_counts.get(RecommendedAction.TEMP_SUSPEND_7D, 0),
            temp_suspend_30d=action_counts.get(RecommendedAction.TEMP_SUSPEND_30D, 0),
            permanent_ban=action_counts.get(RecommendedAction.PERMANENT_BAN, 0),
            content_removal=action_counts.get(RecommendedAction.CONTENT_REMOVAL, 0),
            escalate_law_enforcement=action_counts.get(RecommendedAction.ESCALATE_LAW_ENFORCEMENT, 0),
            escalate_human_review=action_counts.get(RecommendedAction.ESCALATE_HUMAN_REVIEW, 0),
        )
        
        # Average triage time
        latency_result = await self.session.execute(
            select(func.avg(TriageResult.total_latency_ms))
        )
        avg_latency = latency_result.scalar() or 0
        
        # Escalation rate
        escalation_result = await self.session.execute(
            select(func.count(TriageResult.id)).where(TriageResult.requires_human_review == True)
        )
        escalated = escalation_result.scalar() or 0
        total_triaged = await self.session.execute(select(func.count(TriageResult.id)))
        total_triaged_count = total_triaged.scalar() or 0
        escalation_rate = escalated / total_triaged_count if total_triaged_count > 0 else 0
        
        # Auto-actionable rate
        auto_result = await self.session.execute(
            select(func.count(TriageResult.id)).where(TriageResult.is_auto_actionable == True)
        )
        auto_actionable = auto_result.scalar() or 0
        auto_rate = auto_actionable / total_triaged_count if total_triaged_count > 0 else 0
        
        # Average confidence
        confidence_result = await self.session.execute(
            select(func.avg(TriageResult.category_confidence))
        )
        avg_confidence = confidence_result.scalar() or 0
        
        # Reports by hour (last 24 hours)
        hours_ago_24 = datetime.utcnow() - timedelta(hours=24)
        hourly_result = await self.session.execute(
            select(
                func.date_trunc('hour', Report.created_at),
                func.count(Report.id)
            )
            .where(Report.created_at >= hours_ago_24)
            .group_by(func.date_trunc('hour', Report.created_at))
            .order_by(func.date_trunc('hour', Report.created_at))
        )
        hourly_stats = [
            HourlyStat(hour=str(row[0]), count=row[1])
            for row in hourly_result.all()
        ]
        
        # Model usage
        model_result = await self.session.execute(
            select(TriageResult.model_used, func.count(TriageResult.id))
            .group_by(TriageResult.model_used)
        )
        model_counts = {row[0]: row[1] for row in model_result.all()}
        
        model_usage = ModelUsage(
            claude_sonnet_4=model_counts.get("claude-sonnet-4-20250514", 0),
            claude_haiku_4_5=model_counts.get("claude-haiku-4-5-20251001", 0),
        )
        
        # Top reported users (top 5)
        top_users_result = await self.session.execute(
            select(
                Report.reported_user_id,
                func.count(Report.id).label('report_count')
            )
            .group_by(Report.reported_user_id)
            .order_by(func.count(Report.id).desc())
            .limit(5)
        )
        top_users = [
            {
                "user_id": row[0],
                "report_count": row[1],
            }
            for row in top_users_result.all()
        ]
        
        return DashboardStats(
            total_reports=total_reports,
            reports_today=reports_today,
            avg_triage_time_ms=float(avg_latency),
            category_distribution=category_dist,
            severity_distribution=severity_dist,
            action_distribution=action_dist,
            auto_actionable_rate=round(auto_rate, 2),
            escalation_rate=round(escalation_rate, 2),
            avg_confidence=round(float(avg_confidence), 2) if avg_confidence else 0.0,
            reports_by_hour=hourly_stats,
            top_reported_users=top_users,
            model_usage=model_usage,
        )
