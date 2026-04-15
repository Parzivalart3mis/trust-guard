"""API routes for triage operations."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.schemas.triage import (
    TriageBatchRequest,
    TriageBatchResponse,
    TriageResultDetail,
    TriageResultRead,
    TriageStartRequest,
)
from app.services.report_service import ReportService
from app.services.triage_service import TriageService
from app.utils.logging import get_logger

logger = get_logger(__name__)

router = APIRouter()


@router.post("/batch", response_model=TriageBatchResponse)
async def batch_triage(
    request: TriageBatchRequest,
    db: AsyncSession = Depends(get_db),
) -> TriageBatchResponse:
    """Batch triage multiple reports."""
    service = TriageService(db)

    # Process batch
    results = await service.batch_triage(request.report_ids)

    return TriageBatchResponse(
        queued=results["queued"],
        message=f"Processed {results['processed']} successfully, {results['failed']} failed",
    )


@router.post("/{report_id}", response_model=TriageResultRead)
async def triage_report(
    report_id: UUID,
    request: TriageStartRequest = TriageStartRequest(),
    db: AsyncSession = Depends(get_db),
) -> TriageResultRead:
    """Manually trigger triage for a report."""
    # Check report exists
    report_service = ReportService(db)
    report = await report_service.get_report(report_id)

    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Report not found: {report_id}",
        )

    # Run triage
    triage_service = TriageService(db)
    result = await triage_service.triage_report(
        report_id,
        force_reprocess=request.force_reprocess,
    )

    return TriageResultRead.model_validate(result)


@router.get("/{report_id}", response_model=TriageResultRead)
async def get_triage_result(
    report_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> TriageResultRead:
    """Get triage result for a report."""
    service = TriageService(db)
    result = await service.get_triage_result(report_id)

    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Triage result not found for report: {report_id}",
        )

    return TriageResultRead.model_validate(result)
