"""Business logic for report CRUD operations."""

from typing import List, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditLog
from app.models.enums import ReportSource, ReportStatus
from app.models.report import Report
from app.schemas.report import ReportCreate, ReportFilter, ReportUpdate
from app.utils.logging import get_logger

logger = get_logger(__name__)


class ReportService:
    """Service for report operations."""
    
    def __init__(self, session: AsyncSession) -> None:
        """Initialize with database session."""
        self.session = session
    
    async def create_report(
        self,
        data: ReportCreate,
    ) -> Report:
        """Create a new abuse report."""
        report = Report(
            reporter_user_id=data.reporter_user_id,
            reported_user_id=data.reported_user_id,
            reported_content_id=data.reported_content_id,
            reported_content_type=data.reported_content_type,
            report_text=data.report_text,
            reported_content_text=data.reported_content_text,
            report_source=data.report_source,
            status=ReportStatus.SUBMITTED,
            metadata=data.metadata,
        )
        
        self.session.add(report)
        await self.session.flush()
        
        # Create audit log
        audit_entry = AuditLog(
            report_id=report.id,
            event_type="report.submitted",
            actor=f"user:{report.reporter_user_id}",
            details={
                "reported_user_id": report.reported_user_id,
                "content_type": report.reported_content_type.value if report.reported_content_type else None,
                "source": report.report_source.value,
            },
        )
        self.session.add(audit_entry)
        await self.session.flush()
        
        logger.info(
            "Report created",
            report_id=report.id,
            reporter=report.reporter_user_id,
            reported=report.reported_user_id,
        )
        
        return report
    
    async def get_report(
        self,
        report_id: str | UUID,
    ) -> Optional[Report]:
        """Get a report by ID."""
        result = await self.session.execute(
            select(Report).where(Report.id == str(report_id))
        )
        return result.scalar_one_or_none()
    
    async def list_reports(
        self,
        filters: Optional[ReportFilter] = None,
    ) -> tuple[List[Report], int]:
        """List reports with filtering."""
        filters = filters or ReportFilter()
        
        # Build base query
        query = select(Report)
        
        # Apply filters
        if filters.status:
            query = query.where(Report.status == filters.status)
        
        if filters.reporter_id:
            query = query.where(Report.reporter_user_id == filters.reporter_id)
        
        if filters.reported_id:
            query = query.where(Report.reported_user_id == filters.reported_id)
        
        # Category filter requires join with triage_result
        if filters.category:
            from app.models.triage_result import TriageResult
            query = query.join(TriageResult).where(
                TriageResult.primary_category == filters.category
            )
        
        # Severity filter requires join with triage_result
        if filters.severity:
            from app.models.triage_result import TriageResult
            query = query.join(TriageResult).where(
                TriageResult.severity == filters.severity
            )
        
        # Get total count
        count_result = await self.session.execute(
            select(select(Report).where(query.whereclause).subquery().c.id).count()
        )
        total = count_result.scalar() or 0
        
        # Apply sorting and pagination
        if filters.sort_by == "created_at":
            if filters.sort_order == "desc":
                query = query.order_by(Report.created_at.desc())
            else:
                query = query.order_by(Report.created_at.asc())
        
        offset = (filters.page - 1) * filters.per_page
        query = query.offset(offset).limit(filters.per_page)
        
        result = await self.session.execute(query)
        reports = list(result.scalars().all())
        
        return reports, total
    
    async def update_report(
        self,
        report: Report,
        data: ReportUpdate,
        reviewer_id: Optional[str] = None,
    ) -> Report:
        """Update a report (for human reviewers)."""
        old_status = report.status
        
        if data.status:
            report.status = data.status
        
        await self.session.flush()
        
        # Create audit log
        audit_entry = AuditLog(
            report_id=report.id,
            event_type="report.updated",
            actor=f"reviewer:{reviewer_id}" if reviewer_id else "system",
            details={
                "old_status": old_status.value,
                "new_status": report.status.value,
                "reviewer_notes": data.reviewer_notes,
            },
        )
        self.session.add(audit_entry)
        await self.session.flush()
        
        logger.info(
            "Report updated",
            report_id=report.id,
            old_status=old_status.value,
            new_status=report.status.value,
        )
        
        return report
