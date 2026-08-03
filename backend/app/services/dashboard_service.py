"""Service for dashboard analytics."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import Integer, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.enums import (
    AbuseCategory,
    RecommendedAction,
    ReportStatus,
    SeverityLevel,
)
from app.models.report import Report
from app.models.triage_result import TriageResult
from app.schemas.dashboard import (
    ActionDistribution,
    CategoryDistribution,
    DashboardStats,
    HourlyStat,
    SeverityDistribution,
    StatusDistribution,
    SystemInfo,
    TopReportedUser,
    TrendData,
    TrendPoint,
)
from app.utils.logging import get_logger

logger = get_logger(__name__)

_PERIOD_DAYS = {"24h": 1, "7d": 7, "30d": 30, "90d": 90}
_VALID_METRICS = {
    "volume",
    "escalation_rate",
    "auto_actionable_rate",
    "avg_confidence",
    "avg_latency_ms",
}


def _enum_key(value: object) -> str:
    """Normalise a DB enum value (Enum member or raw string) to its string form."""
    return value.value if hasattr(value, "value") else str(value)


class DashboardService:
    """Aggregate statistics for the reviewer dashboard."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def _counts_by(self, column) -> dict[str, int]:
        """Return ``{value: count}`` grouped by an enum column."""
        result = await self.session.execute(select(column, func.count()).group_by(column))
        return {_enum_key(row[0]): row[1] for row in result.all() if row[0] is not None}

    async def get_stats(self) -> DashboardStats:
        """Build the full dashboard payload."""
        total_reports = (await self.session.execute(select(func.count(Report.id)))).scalar() or 0

        today_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        reports_today = (
            await self.session.execute(
                select(func.count(Report.id)).where(Report.created_at >= today_start)
            )
        ).scalar() or 0

        status_counts = await self._counts_by(Report.status)
        category_counts = await self._counts_by(TriageResult.primary_category)
        severity_counts = await self._counts_by(TriageResult.severity)
        action_counts = await self._counts_by(TriageResult.recommended_action)

        # One pass for every triage aggregate instead of six round trips.
        aggregate = (
            await self.session.execute(
                select(
                    func.count(TriageResult.id),
                    func.avg(TriageResult.total_latency_ms),
                    func.avg(TriageResult.category_confidence),
                    func.avg(TriageResult.grounding_score),
                    func.sum(TriageResult.total_tokens_used),
                    func.sum(func.cast(TriageResult.requires_human_review, Integer)),
                    func.sum(func.cast(TriageResult.is_auto_actionable, Integer)),
                )
            )
        ).one()

        (
            total_triaged,
            avg_latency,
            avg_confidence,
            avg_grounding,
            total_tokens,
            escalated,
            auto_actionable,
        ) = aggregate

        total_triaged = int(total_triaged or 0)
        escalated = int(escalated or 0)
        auto_actionable = int(auto_actionable or 0)

        pending_review = status_counts.get(ReportStatus.HUMAN_REVIEW.value, 0) + status_counts.get(
            ReportStatus.SUBMITTED.value, 0
        )

        model_usage = await self._counts_by(TriageResult.model_used)

        return DashboardStats(
            total_reports=total_reports,
            reports_today=reports_today,
            pending_review=pending_review,
            avg_triage_time_ms=round(float(avg_latency or 0.0), 1),
            category_distribution=CategoryDistribution(
                **{c.value: category_counts.get(c.value, 0) for c in AbuseCategory}
            ),
            severity_distribution=SeverityDistribution(
                **{s.value: severity_counts.get(s.value, 0) for s in SeverityLevel}
            ),
            action_distribution=ActionDistribution(
                **{a.value: action_counts.get(a.value, 0) for a in RecommendedAction}
            ),
            status_distribution=StatusDistribution(
                **{s.value: status_counts.get(s.value, 0) for s in ReportStatus}
            ),
            auto_actionable_rate=_rate(auto_actionable, total_triaged),
            escalation_rate=_rate(escalated, total_triaged),
            avg_confidence=round(float(avg_confidence or 0.0), 3),
            avg_grounding_score=round(float(avg_grounding or 0.0), 3),
            reports_by_hour=await self._reports_by_hour(),
            top_reported_users=await self._top_reported_users(),
            model_usage=model_usage,
            total_tokens_used=int(total_tokens or 0),
        )

    async def _reports_by_hour(self, hours: int = 24) -> list[HourlyStat]:
        """Report volume per hour for the last ``hours`` hours."""
        since = datetime.now(UTC) - timedelta(hours=hours)
        bucket = self._date_bucket(Report.created_at, "hour")

        result = await self.session.execute(
            select(bucket.label("bucket"), func.count(Report.id))
            .where(Report.created_at >= since)
            .group_by(bucket)
            .order_by(bucket)
        )
        return [HourlyStat(hour=str(row[0]), count=row[1]) for row in result.all()]

    async def _top_reported_users(self, limit: int = 5) -> list[TopReportedUser]:
        """Accounts with the most reports filed against them."""
        result = await self.session.execute(
            select(Report.reported_user_id, func.count(Report.id).label("report_count"))
            .group_by(Report.reported_user_id)
            .order_by(func.count(Report.id).desc())
            .limit(limit)
        )
        return [TopReportedUser(user_id=row[0], report_count=row[1]) for row in result.all()]

    def _date_bucket(self, column, granularity: str):
        """Truncate a timestamp to hour/day, portably across Postgres and SQLite."""
        if settings.is_sqlite:
            fmt = "%Y-%m-%d %H:00:00" if granularity == "hour" else "%Y-%m-%d"
            return func.strftime(fmt, column)
        return func.date_trunc(granularity, column)

    async def get_trends(
        self,
        metric: str = "volume",
        period: str = "7d",
        granularity: str = "daily",
    ) -> TrendData:
        """Time-series for one metric.

        Previously this endpoint returned a hardcoded empty list, so the
        dashboard's trend chart was always blank.
        """
        if metric not in _VALID_METRICS:
            raise ValueError(f"Unknown metric {metric!r}. Valid metrics: {sorted(_VALID_METRICS)}")
        if period not in _PERIOD_DAYS:
            raise ValueError(f"Unknown period {period!r}. Valid periods: {sorted(_PERIOD_DAYS)}")

        days = _PERIOD_DAYS[period]
        since = datetime.now(UTC) - timedelta(days=days)
        unit = "hour" if granularity == "hourly" else "day"

        if metric == "volume":
            bucket = self._date_bucket(Report.created_at, unit)
            query = (
                select(bucket.label("bucket"), func.count(Report.id))
                .where(Report.created_at >= since)
                .group_by(bucket)
                .order_by(bucket)
            )
            rows = (await self.session.execute(query)).all()
            data = [
                TrendPoint(bucket=str(row[0]), value=float(row[1]), count=row[1]) for row in rows
            ]
            return TrendData(metric=metric, period=period, granularity=granularity, data=data)

        # Remaining metrics all aggregate over triage_results.
        value_expr = {
            "escalation_rate": func.avg(func.cast(TriageResult.requires_human_review, Integer)),
            "auto_actionable_rate": func.avg(func.cast(TriageResult.is_auto_actionable, Integer)),
            "avg_confidence": func.avg(TriageResult.category_confidence),
            "avg_latency_ms": func.avg(TriageResult.total_latency_ms),
        }[metric]

        bucket = self._date_bucket(TriageResult.created_at, unit)
        query = (
            select(bucket.label("bucket"), value_expr, func.count(TriageResult.id))
            .where(TriageResult.created_at >= since)
            .group_by(bucket)
            .order_by(bucket)
        )
        rows = (await self.session.execute(query)).all()
        data = [
            TrendPoint(
                bucket=str(row[0]),
                value=round(float(row[1] or 0.0), 4),
                count=row[2],
            )
            for row in rows
        ]
        return TrendData(metric=metric, period=period, granularity=granularity, data=data)

    @staticmethod
    def get_system_info() -> SystemInfo:
        """Runtime configuration, surfaced on the dashboard's system panel."""
        return SystemInfo(
            pipeline_version=settings.PIPELINE_VERSION,
            primary_model=settings.PRIMARY_MODEL,
            fallback_model=settings.FALLBACK_MODEL,
            embedding_model=settings.EMBEDDING_MODEL,
            llm_configured=settings.llm_configured,
            guardrails={
                "prompt_injection_detection": settings.ENABLE_PROMPT_INJECTION_DETECTION,
                "pii_redaction": settings.ENABLE_PII_REDACTION,
                "similarity_threshold": settings.VECTOR_SIMILARITY_THRESHOLD,
            },
        )


def _rate(numerator: int, denominator: int) -> float:
    """Safe ratio rounded to 3 dp."""
    return round(numerator / denominator, 3) if denominator else 0.0
