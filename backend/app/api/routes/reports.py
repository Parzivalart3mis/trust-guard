"""API routes for abuse reports."""

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AsyncSessionLocal, get_db, write_rate_limit
from app.config import settings
from app.models.enums import AbuseCategory, ReportStatus, SeverityLevel
from app.schemas.audit import AuditLogRead, AuditTimeline
from app.schemas.report import (
    ReportCreate,
    ReportFilter,
    ReportList,
    ReportRead,
    ReportUpdate,
)
from app.services.report_service import ReportService
from app.services.triage_service import TriageService
from app.utils.logging import get_logger

logger = get_logger(__name__)

router = APIRouter()


async def _triage_in_background(report_id: str) -> None:
    """Run triage after the response is sent.

    Uses its own session: the request-scoped session is closed by the time
    background tasks run.
    """
    async with AsyncSessionLocal() as session:
        try:
            await TriageService(session).triage_report(report_id)
            await session.commit()
        except Exception as exc:
            await session.rollback()
            logger.error("Background triage failed", report_id=report_id, error=str(exc))


@router.post("", response_model=ReportRead, status_code=status.HTTP_201_CREATED)
async def create_report(
    data: ReportCreate,
    background_tasks: BackgroundTasks,
    auto_triage: bool = Query(
        default=True,
        description="Queue the report for triage immediately after submission",
    ),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(write_rate_limit),
) -> ReportRead:
    """Submit a new abuse report.

    Triage runs in the background so submission stays fast; poll
    ``GET /triage/{report_id}`` or re-read the report for the result.
    """
    service = ReportService(db)
    report = await service.create_report(data)
    response = ReportRead.from_orm_report(report)

    if auto_triage and settings.AUTO_TRIAGE_ON_SUBMIT and settings.llm_configured:
        # Committed by get_db before the background task opens its own session.
        background_tasks.add_task(_triage_in_background, str(report.id))

    return response


@router.get("", response_model=ReportList)
async def list_reports(
    status_filter: ReportStatus | None = Query(None, alias="status"),
    category: AbuseCategory | None = None,
    severity: SeverityLevel | None = None,
    reporter_id: str | None = None,
    reported_id: str | None = None,
    requires_review: bool | None = None,
    search: str | None = Query(None, max_length=200),
    sort_by: str = Query("created_at", pattern="^(created_at|updated_at|priority)$"),
    sort_order: str = Query("desc", pattern="^(asc|desc)$"),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> ReportList:
    """List reports with filtering, search, sorting and pagination."""
    service = ReportService(db)

    filters = ReportFilter(
        status=status_filter,
        category=category,
        severity=severity,
        reporter_id=reporter_id,
        reported_id=reported_id,
        requires_review=requires_review,
        search=search,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        per_page=per_page,
    )

    reports, total = await service.list_reports(filters)
    pages = (total + per_page - 1) // per_page if total else 0

    return ReportList(
        items=[ReportRead.from_orm_report(r) for r in reports],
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
    """Get a single report by id."""
    report = await ReportService(db).get_report(report_id)
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Report not found: {report_id}",
        )
    return ReportRead.from_orm_report(report)


@router.patch("/{report_id}", response_model=ReportRead)
async def update_report(
    report_id: UUID,
    data: ReportUpdate,
    reviewer_id: str = Query(..., min_length=1, description="ID of the reviewer"),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(write_rate_limit),
) -> ReportRead:
    """Record a human reviewer's decision on a report."""
    service = ReportService(db)
    report = await service.get_report(report_id)
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Report not found: {report_id}",
        )

    updated = await service.update_report(report, data, reviewer_id)
    return ReportRead.from_orm_report(updated)


# Kept for backwards compatibility with the original API surface.
@router.patch("/{report_id}/status", response_model=ReportRead, include_in_schema=False)
async def update_report_status(
    report_id: UUID,
    data: ReportUpdate,
    reviewer_id: str = Query(..., min_length=1),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(write_rate_limit),
) -> ReportRead:
    """Deprecated alias for ``PATCH /reports/{report_id}``."""
    return await update_report(report_id, data, reviewer_id, db, None)


@router.get("/{report_id}/audit", response_model=AuditTimeline)
async def get_report_audit_trail(
    report_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> AuditTimeline:
    """Full audit trail for a report — every guardrail, agent and status change."""
    service = ReportService(db)
    report = await service.get_report(report_id, with_triage=False)
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Report not found: {report_id}",
        )

    events = await service.get_audit_trail(report_id)
    return AuditTimeline(
        report_id=report_id,
        events=[AuditLogRead.model_validate(e) for e in events],
        total_events=len(events),
    )
