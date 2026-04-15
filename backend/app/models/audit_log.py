"""Audit log model for compliance and debugging."""

from typing import TYPE_CHECKING, Optional
from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, Text, DateTime
from sqlalchemy.dialects.postgresql import JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, UUIDMixin

if TYPE_CHECKING:
    from app.models.report import Report


class AuditLog(Base, UUIDMixin):
    """Immutable audit log entry."""
    
    __tablename__ = "audit_logs"
    
    report_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("reports.id", ondelete="SET NULL"),
        nullable=True,
    )
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    actor: Mapped[str] = mapped_column(String(100), nullable=False)
    details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=datetime.utcnow,
        nullable=False,
    )
    
    # Relationships
    report: Mapped[Optional["Report"]] = relationship("Report", back_populates="audit_logs")
    
    # Indexes
    __table_args__ = (
        Index("idx_audit_report", "report_id", "created_at"),
        Index("idx_audit_event", "event_type", "created_at"),
        Index("idx_audit_actor", "actor", "created_at"),
    )
    
    def __repr__(self) -> str:
        return f"<AuditLog(event={self.event_type}, actor={self.actor}, report={self.report_id})>"
