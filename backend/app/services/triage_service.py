"""Service for triage operations."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.orchestrator import TriageOrchestrator
from app.models.triage_result import TriageResult
from app.services.report_service import ReportService
from app.utils.exceptions import ReportNotFoundError
from app.utils.logging import get_logger

logger = get_logger(__name__)


class TriageService:
    """Coordinates triage runs and their persistence."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.report_service = ReportService(session)

    async def triage_report(
        self,
        report_id: str | UUID,
        force_reprocess: bool = False,
    ) -> TriageResult:
        """Run the triage pipeline on one report.

        Raises:
            ReportNotFoundError: if the report does not exist.
        """
        report = await self.report_service.get_report(report_id)
        if not report:
            raise ReportNotFoundError(str(report_id))

        orchestrator = TriageOrchestrator(self.session)
        triage_result, _ = await orchestrator.triage(report, force_reprocess)
        return triage_result

    async def get_triage_result(self, report_id: str | UUID) -> TriageResult | None:
        """Fetch the stored triage result for a report, if any.

        Queried directly rather than through ``report.triage_result``: an
        identity-mapped Report loaded before triage caches the relationship as
        None, and ``expire_on_commit=False`` means that stale value survives
        the commit.
        """
        result = await self.session.execute(
            select(TriageResult).where(TriageResult.report_id == str(report_id))
        )
        return result.scalar_one_or_none()

    async def batch_triage(
        self,
        report_ids: Sequence[str | UUID],
        force_reprocess: bool = False,
    ) -> dict:
        """Triage several reports, isolating failures.

        Each report is committed independently: one bad report must not roll
        back the reports that already succeeded.
        """
        results: list[dict] = []
        processed = 0
        failed = 0

        for report_id in report_ids:
            try:
                result = await self.triage_report(report_id, force_reprocess)
                await self.session.commit()
                processed += 1
                results.append(
                    {
                        "report_id": str(report_id),
                        "status": "success",
                        "triage_result_id": str(result.id),
                        "error": None,
                    }
                )
            except Exception as exc:
                await self.session.rollback()
                failed += 1
                logger.error(
                    "Batch triage item failed",
                    report_id=str(report_id),
                    error=str(exc),
                )
                results.append(
                    {
                        "report_id": str(report_id),
                        "status": "error",
                        "triage_result_id": None,
                        "error": str(exc),
                    }
                )

        return {
            "queued": len(report_ids),
            "processed": processed,
            "failed": failed,
            "results": results,
        }
