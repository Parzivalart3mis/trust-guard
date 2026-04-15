"""Schemas for triage results."""

from datetime import datetime
from typing import Optional, List, Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.enums import (
    AbuseCategory,
    RecommendedAction,
    SeverityLevel,
)


class PolicyCitation(BaseModel):
    """A single policy citation from RAG."""
    chunk_id: UUID
    text: str
    similarity_score: float
    policy_name: str


class TriageResultRead(BaseModel):
    """Schema for reading a triage result."""
    id: UUID
    report_id: UUID
    
    # Classification
    primary_category: AbuseCategory
    secondary_category: Optional[AbuseCategory] = None
    category_confidence: float = Field(..., ge=0.0, le=1.0)
    category_reasoning: str
    
    # Severity
    severity: SeverityLevel
    severity_confidence: float = Field(..., ge=0.0, le=1.0)
    severity_reasoning: str
    priority_score: int = Field(..., ge=1, le=100)
    
    # Action
    recommended_action: RecommendedAction
    action_confidence: float = Field(..., ge=0.0, le=1.0)
    action_justification: str
    
    # RAG grounding
    policy_citations: List[PolicyCitation]
    grounding_score: Optional[float] = None
    
    # Flags
    requires_human_review: bool
    human_review_reason: Optional[str] = None
    is_auto_actionable: bool
    
    # Metadata
    model_used: str
    total_tokens_used: int
    total_latency_ms: int
    pipeline_version: str
    guardrails_triggered: List[dict]
    
    created_at: datetime
    
    class Config:
        from_attributes = True


class TriageResultDetail(TriageResultRead):
    """Extended schema with full report details."""
    report: "ReportRead"
    audit_timeline: List["AuditLogRead"]


class TriageStartRequest(BaseModel):
    """Request to manually trigger triage."""
    force_reprocess: bool = False  # Re-triage even if already triaged


class TriageBatchRequest(BaseModel):
    """Request to batch triage multiple reports."""
    report_ids: List[UUID] = Field(..., min_length=1, max_length=100)


class TriageBatchResponse(BaseModel):
    """Response from batch triage request."""
    queued: int
    message: str


# Forward references
from app.schemas.report import ReportRead
from app.schemas.audit import AuditLogRead

TriageResultDetail.model_rebuild()
