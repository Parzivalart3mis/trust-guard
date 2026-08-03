"""Business logic for report CRUD operations."""

from uuid import UUID

from sqlalchemy import String, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.audit_log import AuditLog
from app.models.base import utcnow
from app.models.enums import ReportStatus
from app.models.report import Report
from app.models.triage_result import TriageResult
from app.schemas.report import ReportCreate, ReportFilter, ReportUpdate
from app.utils.logging import get_logger

logger = get_logger(__name__)


class ReportService:
    """Service for report operations."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_report(self, data: ReportCreate) -> Report:
        """Create a new abuse report and its first audit entry."""
        report = Report(
            reporter_user_id=data.reporter_user_id,
            reported_user_id=data.reported_user_id,
            reported_content_id=data.reported_content_id,
            reported_content_type=data.reported_content_type,
            report_text=data.report_text,
            reported_content_text=data.reported_content_text,
            report_source=data.report_source,
            status=ReportStatus.SUBMITTED,
            # Attribute is `report_metadata`; passing `metadata=` here raised
            # "metadata is reserved" and made report creation impossible.
            report_metadata=data.report_metadata or {},
        )

        self.session.add(report)
        await self.session.flush()

        self.session.add(
            AuditLog(
                report_id=report.id,
                event_type="report.submitted",
                actor=f"user:{report.reporter_user_id}",
                details={
                    "reported_user_id": report.reported_user_id,
                    "content_type": (
                        report.reported_content_type.value if report.reported_content_type else None
                    ),
                    "source": report.report_source.value,
                    "report_length": len(report.report_text),
                },
            )
        )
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
        with_triage: bool = True,
    ) -> Report | None:
        """Fetch a report by id.

        ``triage_result`` is eager-loaded by default: it is read during
        serialisation and by the orchestrator, and lazy-loading a relationship
        inside async code raises ``MissingGreenlet``.
        """
        query = select(Report).where(Report.id == str(report_id))
        if with_triage:
            query = query.options(selectinload(Report.triage_result))

        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def get_report_with_audit(self, report_id: str | UUID) -> Report | None:
        """Fetch a report with both its triage result and audit trail loaded."""
        result = await self.session.execute(
            select(Report)
            .where(Report.id == str(report_id))
            .options(
                selectinload(Report.triage_result),
                selectinload(Report.audit_logs),
            )
        )
        return result.scalar_one_or_none()

    def _apply_filters(self, query, filters: ReportFilter):
        """Apply the shared WHERE clauses for list and count queries."""
        if filters.status:
            query = query.where(Report.status == filters.status)
        if filters.reporter_id:
            query = query.where(Report.reporter_user_id == filters.reporter_id)
        if filters.reported_id:
            query = query.where(Report.reported_user_id == filters.reported_id)
        if filters.search:
            pattern = f"%{filters.search}%"
            query = query.where(
                or_(
                    Report.report_text.ilike(pattern),
                    Report.reported_user_id.ilike(pattern),
                    Report.reporter_user_id.ilike(pattern),
                    Report.id.cast(String).ilike(pattern),
                )
            )

        # Triage-derived filters need the join; `isouter=False` is intentional
        # (an untriaged report cannot match a category or severity filter).
        needs_triage_join = (
            filters.category is not None
            or filters.severity is not None
            or filters.requires_review is not None
            or filters.sort_by == "priority"
        )
        if needs_triage_join:
            query = query.join(TriageResult, TriageResult.report_id == Report.id)
            if filters.category:
                query = query.where(TriageResult.primary_category == filters.category)
            if filters.severity:
                query = query.where(TriageResult.severity == filters.severity)
            if filters.requires_review is not None:
                query = query.where(TriageResult.requires_human_review == filters.requires_review)
        return query

    async def list_reports(
        self,
        filters: ReportFilter | None = None,
    ) -> tuple[list[Report], int]:
        """List reports with filtering, sorting and pagination."""
        filters = filters or ReportFilter()

        # Count and page queries share the same filters. The previous version
        # built `select(...).count()`, which is not a SQLAlchemy API at all and
        # raised AttributeError on every list request.
        count_query = self._apply_filters(select(func.count(Report.id)), filters)
        total = (await self.session.execute(count_query)).scalar() or 0

        query = self._apply_filters(
            select(Report).options(selectinload(Report.triage_result)), filters
        )

        descending = filters.sort_order == "desc"
        if filters.sort_by == "priority":
            order_col = TriageResult.priority_score
        elif filters.sort_by == "updated_at":
            order_col = Report.updated_at
        else:
            order_col = Report.created_at
        query = query.order_by(order_col.desc() if descending else order_col.asc())

        offset = (filters.page - 1) * filters.per_page
        query = query.offset(offset).limit(filters.per_page)

        result = await self.session.execute(query)
        return list(result.scalars().unique().all()), total

    async def update_report(
        self,
        report: Report,
        data: ReportUpdate,
        reviewer_id: str | None = None,
    ) -> Report:
        """Apply a human reviewer's decision to a report."""
        old_status = report.status

        if data.status is not None:
            report.status = data.status
        if data.reviewer_notes is not None:
            report.reviewer_notes = data.reviewer_notes
        report.updated_at = utcnow()

        await self.session.flush()

        self.session.add(
            AuditLog(
                report_id=report.id,
                event_type="report.updated",
                actor=f"reviewer:{reviewer_id}" if reviewer_id else "system",
                details={
                    "old_status": old_status.value,
                    "new_status": report.status.value,
                    "reviewer_notes": data.reviewer_notes,
                },
            )
        )
        await self.session.flush()

        logger.info(
            "Report updated",
            report_id=report.id,
            old_status=old_status.value,
            new_status=report.status.value,
            reviewer=reviewer_id,
        )
        return report

    async def get_audit_trail(self, report_id: str | UUID) -> list[AuditLog]:
        """Return the audit events for a report, oldest first."""
        result = await self.session.execute(
            select(AuditLog)
            .where(AuditLog.report_id == str(report_id))
            .order_by(AuditLog.created_at.asc())
        )
        return list(result.scalars().all())
