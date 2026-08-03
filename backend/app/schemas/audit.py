"""Schemas for audit logs."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.fields import UTCDateTime


class AuditLogRead(BaseModel):
    """A single audit trail entry."""

    id: UUID
    report_id: UUID | None = None
    event_type: str
    actor: str
    details: dict = Field(default_factory=dict)
    created_at: UTCDateTime

    model_config = ConfigDict(from_attributes=True)


class AuditTimeline(BaseModel):
    """Chronological audit events for one report."""

    report_id: UUID
    events: list[AuditLogRead] = Field(default_factory=list)
    total_events: int


class AuditFilter(BaseModel):
    """Filter parameters for audit queries."""

    report_id: UUID | None = None
    event_type: str | None = None
    actor: str | None = None
    start_date: datetime | None = None
    end_date: datetime | None = None
    page: int = Field(1, ge=1)
    per_page: int = Field(50, ge=1, le=200)
