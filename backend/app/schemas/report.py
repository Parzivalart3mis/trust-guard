"""Schemas for abuse reports."""

from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import inspect as sa_inspect

from app.models.enums import (
    AbuseCategory,
    ContentType,
    ReportSource,
    ReportStatus,
    SeverityLevel,
)
from app.schemas.fields import UTCDateTime

MAX_REPORT_CHARS = 10_000
MAX_CONTENT_CHARS = 20_000


def _loaded_triage(report: Any) -> Any:
    """Return ``report.triage_result`` only if it is already loaded.

    A report that was just inserted has no triage result and no loaded
    relationship; asking for one would emit a lazy SELECT, which is illegal
    inside an async request and raises MissingGreenlet.
    """
    state = sa_inspect(report, raiseerr=False)
    if state is not None and "triage_result" in state.unloaded:
        return None
    return report.triage_result


class ReportBase(BaseModel):
    """Fields shared by the report create and read schemas."""

    reporter_user_id: str = Field(..., min_length=1, max_length=100)
    reported_user_id: str = Field(..., min_length=1, max_length=100)
    reported_content_id: str | None = Field(None, max_length=100)
    reported_content_type: ContentType | None = None
    report_text: str = Field(..., min_length=1, max_length=MAX_REPORT_CHARS)
    reported_content_text: str | None = Field(None, max_length=MAX_CONTENT_CHARS)
    report_source: ReportSource = ReportSource.USER

    # Maps to `Report.report_metadata`; the DB column is still `metadata`.
    # Naming the field `metadata` here is what broke `model_validate(orm_report)`
    # before: reading `.metadata` off an ORM object returns SQLAlchemy's
    # MetaData instance, not the JSON column.
    report_metadata: dict = Field(
        default_factory=dict,
        alias="metadata",
        serialization_alias="metadata",
    )

    model_config = ConfigDict(populate_by_name=True)

    @field_validator("report_text")
    @classmethod
    def _report_text_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("report_text cannot be blank")
        return value.strip()


class ReportCreate(ReportBase):
    """Payload for submitting a new report."""


class ReportRead(ReportBase):
    """A report as returned by the API."""

    id: UUID
    status: ReportStatus
    created_at: UTCDateTime
    updated_at: UTCDateTime
    reviewer_notes: str | None = None

    # Denormalised triage summary, read from the eager-loaded relationship.
    primary_category: AbuseCategory | None = None
    severity: SeverityLevel | None = None
    priority_score: int | None = None
    requires_human_review: bool = False
    has_triage_result: bool = False

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    @classmethod
    def from_orm_report(cls, report: Any) -> "ReportRead":
        """Build from an ORM ``Report``.

        Explicit rather than ``model_validate``: reading ``.metadata`` off an
        ORM object returns SQLAlchemy's MetaData, and touching an unloaded
        ``triage_result`` from async code raises MissingGreenlet.
        """
        triage = _loaded_triage(report)
        return cls(
            id=report.id,
            reporter_user_id=report.reporter_user_id,
            reported_user_id=report.reported_user_id,
            reported_content_id=report.reported_content_id,
            reported_content_type=report.reported_content_type,
            report_text=report.report_text,
            reported_content_text=report.reported_content_text,
            report_source=report.report_source,
            report_metadata=report.report_metadata or {},
            status=report.status,
            created_at=report.created_at,
            updated_at=report.updated_at,
            reviewer_notes=report.reviewer_notes,
            primary_category=triage.primary_category if triage else None,
            severity=triage.severity if triage else None,
            priority_score=triage.priority_score if triage else None,
            requires_human_review=bool(triage and triage.requires_human_review),
            has_triage_result=triage is not None,
        )


class ReportUpdate(BaseModel):
    """Payload for a human reviewer updating a report."""

    status: ReportStatus | None = None
    reviewer_notes: str | None = Field(None, max_length=5_000)


class ReportList(BaseModel):
    """Paginated list of reports."""

    items: list[ReportRead]
    total: int
    page: int
    per_page: int
    pages: int


class ReportFilter(BaseModel):
    """Filter parameters for report queries."""

    status: ReportStatus | None = None
    category: AbuseCategory | None = None
    severity: SeverityLevel | None = None
    reporter_id: str | None = None
    reported_id: str | None = None
    requires_review: bool | None = None
    search: str | None = Field(None, max_length=200)
    page: int = Field(1, ge=1)
    per_page: int = Field(20, ge=1, le=100)
    sort_by: str = Field("created_at", pattern="^(created_at|updated_at|priority)$")
    sort_order: str = Field("desc", pattern="^(asc|desc)$")
