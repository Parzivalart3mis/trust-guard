"""API routes for dashboard."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.schemas.dashboard import DashboardStats, TrendData
from app.services.dashboard_service import DashboardService

router = APIRouter()


@router.get("/stats", response_model=DashboardStats)
async def get_dashboard_stats(
    db: AsyncSession = Depends(get_db),
) -> DashboardStats:
    """Get main dashboard statistics."""
    service = DashboardService(db)
    return await service.get_stats()


@router.get("/stats/trends", response_model=TrendData)
async def get_trends(
    metric: str,
    period: str = "7d",
    granularity: str = "daily",
    db: AsyncSession = Depends(get_db),
) -> TrendData:
    """Get time-series trend data."""
    # Placeholder - would implement actual trend aggregation
    return TrendData(
        metric=metric,
        period=period,
        granularity=granularity,
        data=[],
    )
