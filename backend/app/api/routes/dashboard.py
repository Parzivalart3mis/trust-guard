"""API routes for the reviewer dashboard."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.schemas.dashboard import DashboardStats, SystemInfo, TrendData
from app.services.dashboard_service import DashboardService

router = APIRouter()


@router.get("/stats", response_model=DashboardStats)
async def get_dashboard_stats(
    db: AsyncSession = Depends(get_db),
) -> DashboardStats:
    """Aggregate statistics for the dashboard landing view."""
    return await DashboardService(db).get_stats()


@router.get("/stats/trends", response_model=TrendData)
async def get_trends(
    metric: str = Query(
        "volume",
        description=(
            "volume | escalation_rate | auto_actionable_rate | avg_confidence | avg_latency_ms"
        ),
    ),
    period: str = Query("7d", pattern="^(24h|7d|30d|90d)$"),
    granularity: str = Query("daily", pattern="^(hourly|daily)$"),
    db: AsyncSession = Depends(get_db),
) -> TrendData:
    """Time-series data for one metric."""
    try:
        return await DashboardService(db).get_trends(
            metric=metric, period=period, granularity=granularity
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc


@router.get("/system", response_model=SystemInfo)
async def get_system_info() -> SystemInfo:
    """Active model and guardrail configuration."""
    return DashboardService.get_system_info()
