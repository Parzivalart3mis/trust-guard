"""Schemas for audit logs."""

from datetime import datetime
from typing import Optional, List, Any
from uuid import UUID

from pydantic import BaseModel


class AuditLogRead(BaseModel):
    """Schema for reading an audit log entry."""
    id: UUID
    report_id: Optional[UUID] = None
    event_type: str
    actor: str
    details: dict
    created_at: datetime
    
    class Config:
        from_attributes = True


class AuditTimeline(BaseModel):
    """Timeline of audit events for a report."""
    report_id: UUID
    events: List[AuditLogRead]
    total_events: int


class AuditFilter(BaseModel):
    """Filter parameters for audit queries."""
    report_id: Optional[UUID] = None
    event_type: Optional[str] = None
    actor: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    page: int = 1
    per_page: int = 20
