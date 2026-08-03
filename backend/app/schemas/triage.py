"""Schemas for triage results."""

from typing import TYPE_CHECKING, Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import AbuseCategory, RecommendedAction, SeverityLevel
from app.schemas.fields import UTCDateTime

if TYPE_CHECKING:  # pragma: no cover
    from app.schemas.audit import AuditLogRead
    from app.schemas.report import ReportRead


class PolicyCitation(BaseModel):
    """A policy passage cited as grounding for a recommendation."""

    chunk_id: str
    text: str
    similarity_score: float
    policy_name: str


class GuardrailEvent(BaseModel):
    """One guardrail that fired during triage."""

    type: str
    # Shape varies per guardrail (patterns, entity counts, escalation reason).
    model_config = ConfigDict(extra="allow")


class TriageResultRead(BaseModel):
    """A triage result as returned by the API."""

    id: UUID
    report_id: UUID

    # Classification
    primary_category: AbuseCategory
    secondary_category: AbuseCategory | None = None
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
    policy_citations: list[PolicyCitation] = Field(default_factory=list)
    grounding_score: float | None = None

    # Flags
    requires_human_review: bool
    human_review_reason: str | None = None
    is_auto_actionable: bool

    # Pipeline metadata
    model_used: str
    total_tokens_used: int
    total_latency_ms: int
    pipeline_version: str
    guardrails_triggered: list[dict] = Field(default_factory=list)

    created_at: UTCDateTime

    model_config = ConfigDict(from_attributes=True)


class TriageResultDetail(TriageResultRead):
    """Triage result plus the originating report and its audit trail."""

    report: "ReportRead"
    audit_timeline: list["AuditLogRead"] = Field(default_factory=list)


class TriageStartRequest(BaseModel):
    """Request to manually trigger triage."""

    force_reprocess: bool = Field(
        default=False,
        description="Re-run the pipeline even if the report was already triaged",
    )


class TriageBatchRequest(BaseModel):
    """Request to triage several reports in one call."""

    report_ids: list[UUID] = Field(..., min_length=1, max_length=100)
    force_reprocess: bool = False


class TriageBatchItem(BaseModel):
    """Per-report outcome within a batch."""

    report_id: UUID
    status: str
    triage_result_id: UUID | None = None
    error: str | None = None


class TriageBatchResponse(BaseModel):
    """Response from a batch triage request."""

    queued: int
    processed: int
    failed: int
    results: list[TriageBatchItem] = Field(default_factory=list)
    message: str


def _rebuild() -> None:
    """Resolve the forward references declared above."""
    from app.schemas.audit import AuditLogRead
    from app.schemas.report import ReportRead

    TriageResultDetail.model_rebuild(
        _types_namespace={"ReportRead": ReportRead, "AuditLogRead": AuditLogRead}
    )


_rebuild()


def build_detail(
    triage: Any,
    report: Any,
    audit_events: list[Any],
) -> TriageResultDetail:
    """Assemble a detail response from ORM objects."""
    from app.schemas.audit import AuditLogRead
    from app.schemas.report import ReportRead

    base = TriageResultRead.model_validate(triage)
    return TriageResultDetail(
        **base.model_dump(),
        report=ReportRead.from_orm_report(report),
        audit_timeline=[AuditLogRead.model_validate(e) for e in audit_events],
    )
