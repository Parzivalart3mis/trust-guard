"""Audit log model for compliance and debugging."""

from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, UUIDMixin, utcnow
from app.models.types import json_column, uuid_column

if TYPE_CHECKING:
    from app.models.report import Report


class AuditLog(Base, UUIDMixin):
    """Immutable audit log entry.

    Append-only by convention: nothing in the codebase updates or deletes these
    rows, which is what makes them usable for appeals and compliance review.
    """

    __tablename__ = "audit_logs"

    report_id: Mapped[str | None] = mapped_column(
        uuid_column(),
        ForeignKey("reports.id", ondelete="SET NULL"),
        nullable=True,
    )
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    actor: Mapped[str] = mapped_column(String(100), nullable=False)
    details: Mapped[dict] = mapped_column(json_column(), default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        nullable=False,
    )

    report: Mapped[Optional["Report"]] = relationship("Report", back_populates="audit_logs")

    __table_args__ = (
        Index("idx_audit_report", "report_id", "created_at"),
        Index("idx_audit_event", "event_type", "created_at"),
        Index("idx_audit_actor", "actor", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<AuditLog(event={self.event_type}, actor={self.actor}, report={self.report_id})>"
