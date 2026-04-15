"""Report model for abuse reports."""

from typing import TYPE_CHECKING, Optional

from sqlalchemy import JSON, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import ENUM
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import ContentType, ReportSource, ReportStatus

if TYPE_CHECKING:
    from app.models.audit_log import AuditLog
    from app.models.triage_result import TriageResult


class Report(Base, UUIDMixin, TimestampMixin):
    """Abuse report submitted by users or systems."""
    
    __tablename__ = "reports"
    
    # Reporter information
    reporter_user_id: Mapped[str] = mapped_column(String(100), nullable=False)
    reported_user_id: Mapped[str] = mapped_column(String(100), nullable=False)
    
    # Content information
    reported_content_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    reported_content_type: Mapped[Optional[ContentType]] = mapped_column(
        ENUM(ContentType, name="content_type", create_type=False, values_callable=lambda obj: [e.value for e in obj]),
        nullable=True,
    )
    
    # Report content
    report_text: Mapped[str] = mapped_column(Text, nullable=False)
    reported_content_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Metadata
    report_source: Mapped[ReportSource] = mapped_column(
        ENUM(ReportSource, name="report_source", create_type=False, values_callable=lambda obj: [e.value for e in obj]),
        nullable=False,
        default=ReportSource.USER,
    )
    status: Mapped[ReportStatus] = mapped_column(
        ENUM(ReportStatus, name="report_status", create_type=False, values_callable=lambda obj: [e.value for e in obj]),
        nullable=False,
        default=ReportStatus.SUBMITTED,
    )
    report_metadata: Mapped[dict] = mapped_column("metadata", JSON, default=dict, nullable=False)
    
    # Relationships
    triage_result: Mapped[Optional["TriageResult"]] = relationship(
        "TriageResult",
        back_populates="report",
        uselist=False,
    )
    audit_logs: Mapped[list["AuditLog"]] = relationship(
        "AuditLog",
        back_populates="report",
    )
    
    # Indexes for common queries
    __table_args__ = (
        Index("idx_reports_status", "status"),
        Index("idx_reports_created", "created_at"),
        Index("idx_reports_reported_user", "reported_user_id"),
        Index("idx_reports_reporter", "reporter_user_id"),
    )
    
    def __repr__(self) -> str:
        return f"<Report(id={self.id}, status={self.status}, category={self.primary_category if self.triage_result else 'N/A'})>"
    
    @property
    def primary_category(self) -> Optional[str]:
        """Get the primary category from triage result if available."""
        if self.triage_result:
            return self.triage_result.primary_category
        return None
