"""Report model for abuse reports."""

from typing import TYPE_CHECKING, Optional

from sqlalchemy import Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import (
    AbuseCategory,
    ContentType,
    ReportSource,
    ReportStatus,
    SeverityLevel,
)
from app.models.types import enum_column, json_column

if TYPE_CHECKING:
    from app.models.audit_log import AuditLog
    from app.models.triage_result import TriageResult


class Report(Base, UUIDMixin, TimestampMixin):
    """Abuse report submitted by a user or an automated system."""

    __tablename__ = "reports"

    # Reporter information
    reporter_user_id: Mapped[str] = mapped_column(String(100), nullable=False)
    reported_user_id: Mapped[str] = mapped_column(String(100), nullable=False)

    # Content information
    reported_content_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    reported_content_type: Mapped[ContentType | None] = mapped_column(
        enum_column(ContentType, "content_type"),
        nullable=True,
    )

    # Report content
    report_text: Mapped[str] = mapped_column(Text, nullable=False)
    reported_content_text: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Metadata. The attribute is `report_metadata` because `metadata` is
    # reserved by SQLAlchemy's declarative base; the DB column stays `metadata`.
    report_source: Mapped[ReportSource] = mapped_column(
        enum_column(ReportSource, "report_source"),
        nullable=False,
        default=ReportSource.USER,
    )
    status: Mapped[ReportStatus] = mapped_column(
        enum_column(ReportStatus, "report_status"),
        nullable=False,
        default=ReportStatus.SUBMITTED,
        index=True,
    )
    report_metadata: Mapped[dict] = mapped_column(
        "metadata", json_column(), default=dict, nullable=False
    )

    # Notes left by a human reviewer when they resolve the report.
    reviewer_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Relationships
    triage_result: Mapped[Optional["TriageResult"]] = relationship(
        "TriageResult",
        back_populates="report",
        uselist=False,
        cascade="all, delete-orphan",
    )
    audit_logs: Mapped[list["AuditLog"]] = relationship(
        "AuditLog",
        back_populates="report",
        order_by="AuditLog.created_at",
    )

    __table_args__ = (
        Index("idx_reports_status", "status"),
        Index("idx_reports_created", "created_at"),
        Index("idx_reports_reported_user", "reported_user_id"),
        Index("idx_reports_reporter", "reporter_user_id"),
    )

    def __repr__(self) -> str:
        return f"<Report(id={self.id}, status={self.status})>"

    # ------------------------------------------------------------------
    # Convenience accessors used by the read schemas.
    #
    # These read the *already loaded* relationship. Callers that need them must
    # eager-load `triage_result` (ReportService does); touching a lazy
    # relationship from async code raises MissingGreenlet.
    # ------------------------------------------------------------------
    @property
    def primary_category(self) -> AbuseCategory | None:
        """Category assigned by triage, if the report has been triaged."""
        return self.triage_result.primary_category if self.triage_result else None

    @property
    def severity(self) -> SeverityLevel | None:
        """Severity assigned by triage, if the report has been triaged."""
        return self.triage_result.severity if self.triage_result else None

    @property
    def priority_score(self) -> int | None:
        """Priority score assigned by triage, if available."""
        return self.triage_result.priority_score if self.triage_result else None

    @property
    def requires_human_review(self) -> bool:
        """Whether triage flagged this report for a human."""
        return bool(self.triage_result and self.triage_result.requires_human_review)
