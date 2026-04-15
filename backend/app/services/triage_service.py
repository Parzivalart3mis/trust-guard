"""Service for triage operations."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.orchestrator import TriageOrchestrator
from app.models.enums import ReportStatus
from app.models.report import Report
from app.models.triage_result import TriageResult
from app.services.report_service import ReportService
from app.utils.logging import get_logger

logger = get_logger(__name__)


class TriageService:
    """Service for triage operations."""
    
    def __init__(self, session: AsyncSession) -> None:
        """Initialize with database session."""
        self.session = session
        self.report_service = ReportService(session)
    
    async def triage_report(
        self,
        report_id: str | UUID,
        force_reprocess: bool = False,
    ) -> TriageResult:
        """
        Run triage on a report.
        
        Args:
            report_id: ID of the report to triage
            force_reprocess: Whether to re-triage if already triaged
            
        Returns:
            The resulting TriageResult
        """
        # Get report
        report = await self.report_service.get_report(report_id)
        if not report:
            raise ValueError(f"Report not found: {report_id}")
        
        # Run triage
        orchestrator = TriageOrchestrator(self.session)
        triage_result, _ = await orchestrator.triage(report, force_reprocess)
        
        return triage_result
    
    async def get_triage_result(
        self,
        report_id: str | UUID,
    ) -> TriageResult | None:
        """Get triage result for a report."""
        report = await self.report_service.get_report(report_id)
        if not report:
            return None
        
        return report.triage_result
    
    async def batch_triage(
        self,
        report_ids: list[str | UUID],
    ) -> dict:
        """
        Queue multiple reports for triage.
        
        In production, this would queue to Celery. For now, process sequentially.
        """
        results = {
            "queued": len(report_ids),
            "processed": 0,
            "failed": 0,
            "results": [],
        }
        
        for report_id in report_ids:
            try:
                result = await self.triage_report(report_id)
                results["processed"] += 1
                results["results"].append({
                    "report_id": str(report_id),
                    "status": "success",
                    "triage_result_id": str(result.id),
                })
            except Exception as e:
                results["failed"] += 1
                results["results"].append({
                    "report_id": str(report_id),
                    "status": "error",
                    "error": str(e),
                })
        
        return results
