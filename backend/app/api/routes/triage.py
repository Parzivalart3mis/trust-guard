"""API routes for triage operations."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, triage_rate_limit
from app.config import settings
from app.schemas.triage import (
    TriageBatchItem,
    TriageBatchRequest,
    TriageBatchResponse,
    TriageResultDetail,
    TriageResultRead,
    TriageStartRequest,
    build_detail,
)
from app.services.report_service import ReportService
from app.services.triage_service import TriageService
from app.utils.exceptions import ReportNotFoundError
from app.utils.logging import get_logger

logger = get_logger(__name__)

router = APIRouter()


def _require_llm() -> None:
    """Reject triage requests when no Google AI key is configured."""
    if not settings.llm_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Triage is unavailable: GOOGLE_API_KEY is not configured. "
                "Set it in the environment to enable the pipeline."
            ),
        )


@router.post("/batch", response_model=TriageBatchResponse)
async def batch_triage(
    request: TriageBatchRequest,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(triage_rate_limit),
) -> TriageBatchResponse:
    """Triage several reports in one request.

    Failures are isolated per report, so a partial success still returns 200
    with the per-report outcome. The old implementation reported a hardcoded
    "queued" count and swallowed which reports actually failed.
    """
    _require_llm()

    if len(request.report_ids) > settings.MAX_BATCH_SIZE:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Batch size exceeds the maximum of {settings.MAX_BATCH_SIZE}",
        )

    outcome = await TriageService(db).batch_triage(
        request.report_ids, force_reprocess=request.force_reprocess
    )

    return TriageBatchResponse(
        queued=outcome["queued"],
        processed=outcome["processed"],
        failed=outcome["failed"],
        results=[TriageBatchItem(**item) for item in outcome["results"]],
        message=(f"{outcome['processed']} triaged successfully, {outcome['failed']} failed"),
    )


@router.post("/{report_id}", response_model=TriageResultRead)
async def triage_report(
    report_id: UUID,
    request: TriageStartRequest = TriageStartRequest(),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(triage_rate_limit),
) -> TriageResultRead:
    """Run (or re-run) the triage pipeline for a report."""
    _require_llm()

    try:
        result = await TriageService(db).triage_report(
            report_id, force_reprocess=request.force_reprocess
        )
    except ReportNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=exc.message) from exc

    return TriageResultRead.model_validate(result)


@router.get("/{report_id}", response_model=TriageResultRead)
async def get_triage_result(
    report_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> TriageResultRead:
    """Get the stored triage result for a report."""
    result = await TriageService(db).get_triage_result(report_id)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No triage result for report: {report_id}",
        )
    return TriageResultRead.model_validate(result)


@router.get("/{report_id}/detail", response_model=TriageResultDetail)
async def get_triage_detail(
    report_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> TriageResultDetail:
    """Triage result together with the report and its full audit timeline.

    One request instead of three for the reviewer detail view.
    """
    service = ReportService(db)
    report = await service.get_report_with_audit(report_id)
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Report not found: {report_id}",
        )
    if not report.triage_result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No triage result for report: {report_id}",
        )

    return build_detail(report.triage_result, report, report.audit_logs)
