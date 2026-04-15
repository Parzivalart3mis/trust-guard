"""API routes for abuse reports."""

from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.models.enums import ReportStatus
from app.schemas.report import (
    ReportCreate,
    ReportFilter,
    ReportList,
    ReportRead,
    ReportUpdate,
)
from app.services.report_service import ReportService
from app.utils.logging import get_logger

logger = get_logger(__name__)

router = APIRouter()


@router.post("", response_model=ReportRead, status_code=status.HTTP_201_CREATED)
async def create_report(
    data: ReportCreate,
    db: AsyncSession = Depends(get_db),
) -> ReportRead:
    """Submit a new abuse report."""
    service = ReportService(db)
    report = await service.create_report(data)
    
    # Trigger async triage (would be Celery in production)
    # For now, we'll handle synchronously or in background
    
    return ReportRead.model_validate(report)


@router.get("", response_model=ReportList)
async def list_reports(
    status: ReportStatus | None = None,
    reporter_id: str | None = None,
    reported_id: str | None = None,
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> ReportList:
    """List reports with filtering."""
    service = ReportService(db)
    
    filters = ReportFilter(
        status=status,
        reporter_id=reporter_id,
        reported_id=reported_id,
        page=page,
        per_page=per_page,
    )
    
    reports, total = await service.list_reports(filters)
    pages = (total + per_page - 1) // per_page
    
    return ReportList(
        items=[ReportRead.model_validate(r) for r in reports],
        total=total,
        page=page,
        per_page=per_page,
        pages=pages,
    )


@router.get("/{report_id}", response_model=ReportRead)
async def get_report(
    report_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> ReportRead:
    """Get a single report by ID."""
    service = ReportService(db)
    report = await service.get_report(report_id)
    
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Report not found: {report_id}",
        )
    
    return ReportRead.model_validate(report)


@router.patch("/{report_id}/status", response_model=ReportRead)
async def update_report_status(
    report_id: UUID,
    data: ReportUpdate,
    reviewer_id: str = Query(..., description="ID of the reviewer making the change"),
    db: AsyncSession = Depends(get_db),
) -> ReportRead:
    """Update report status (for human reviewers)."""
    service = ReportService(db)
    report = await service.get_report(report_id)
    
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Report not found: {report_id}",
        )
    
    updated = await service.update_report(report, data, reviewer_id)
    return ReportRead.model_validate(updated)
