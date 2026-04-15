"""Schemas for abuse reports."""

from datetime import datetime
from typing import Optional, List, Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.enums import ContentType, ReportSource, ReportStatus, AbuseCategory, SeverityLevel


class ReportBase(BaseModel):
    """Base schema for reports."""
    reporter_user_id: str = Field(..., max_length=100)
    reported_user_id: str = Field(..., max_length=100)
    reported_content_id: Optional[str] = Field(None, max_length=100)
    reported_content_type: Optional[ContentType] = None
    report_text: str = Field(..., min_length=1, max_length=10000)
    reported_content_text: Optional[str] = None
    report_source: ReportSource = ReportSource.USER
    metadata: dict = Field(default_factory=dict)


class ReportCreate(ReportBase):
    """Schema for creating a new report."""
    pass


class ReportRead(ReportBase):
    """Schema for reading a report."""
    id: UUID
    status: ReportStatus
    created_at: datetime
    updated_at: datetime
    
    # Triage result summary (if available)
    primary_category: Optional[AbuseCategory] = None
    severity: Optional[SeverityLevel] = None
    
    class Config:
        from_attributes = True


class ReportUpdate(BaseModel):
    """Schema for updating a report."""
    status: Optional[ReportStatus] = None
    reviewer_notes: Optional[str] = None


class ReportList(BaseModel):
    """Schema for paginated list of reports."""
    items: List[ReportRead]
    total: int
    page: int
    per_page: int
    pages: int


class ReportFilter(BaseModel):
    """Filter parameters for report queries."""
    status: Optional[ReportStatus] = None
    category: Optional[AbuseCategory] = None
    severity: Optional[SeverityLevel] = None
    reporter_id: Optional[str] = None
    reported_id: Optional[str] = None
    page: int = Field(1, ge=1)
    per_page: int = Field(20, ge=1, le=100)
    sort_by: str = "created_at"
    sort_order: str = "desc"
