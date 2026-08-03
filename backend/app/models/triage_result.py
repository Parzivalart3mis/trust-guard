"""Triage result model for LLM pipeline outputs."""

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import AbuseCategory, RecommendedAction, SeverityLevel
from app.models.types import enum_column, json_column, uuid_column

if TYPE_CHECKING:
    from app.models.report import Report


class TriageResult(Base, UUIDMixin, TimestampMixin):
    """Result of the LLM triage pipeline for one report."""

    __tablename__ = "triage_results"

    report_id: Mapped[str] = mapped_column(
        uuid_column(),
        ForeignKey("reports.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )

    # --- Classification -------------------------------------------------
    primary_category: Mapped[AbuseCategory] = mapped_column(
        enum_column(AbuseCategory, "abuse_category"),
        nullable=False,
    )
    secondary_category: Mapped[AbuseCategory | None] = mapped_column(
        enum_column(AbuseCategory, "abuse_category"),
        nullable=True,
    )
    # Stored as float rather than DECIMAL: the previous DECIMAL(4,3) mapping
    # returned Decimal objects that Pydantic then rejected against `float`
    # response fields, and 3 dp of precision is not meaningful for a
    # calibrated confidence anyway.
    category_confidence: Mapped[float] = mapped_column(nullable=False)
    category_reasoning: Mapped[str] = mapped_column(Text, nullable=False)

    # --- Severity -------------------------------------------------------
    severity: Mapped[SeverityLevel] = mapped_column(
        enum_column(SeverityLevel, "severity_level"),
        nullable=False,
    )
    severity_confidence: Mapped[float] = mapped_column(nullable=False)
    severity_reasoning: Mapped[str] = mapped_column(Text, nullable=False)
    priority_score: Mapped[int] = mapped_column(Integer, nullable=False)

    # --- Action ---------------------------------------------------------
    recommended_action: Mapped[RecommendedAction] = mapped_column(
        enum_column(RecommendedAction, "recommended_action"),
        nullable=False,
    )
    action_confidence: Mapped[float] = mapped_column(nullable=False)
    action_justification: Mapped[str] = mapped_column(Text, nullable=False)

    # --- RAG grounding --------------------------------------------------
    policy_citations: Mapped[list] = mapped_column(json_column(), default=list, nullable=False)
    grounding_score: Mapped[float | None] = mapped_column(nullable=True)

    # --- Pipeline metadata ----------------------------------------------
    model_used: Mapped[str] = mapped_column(String(50), nullable=False)
    total_tokens_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    pipeline_version: Mapped[str] = mapped_column(String(20), nullable=False)
    guardrails_triggered: Mapped[list] = mapped_column(json_column(), default=list, nullable=False)

    # --- Flags ----------------------------------------------------------
    requires_human_review: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    human_review_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_auto_actionable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    report: Mapped["Report"] = relationship("Report", back_populates="triage_result")

    __table_args__ = (
        Index("idx_triage_category", "primary_category"),
        Index("idx_triage_severity", "severity"),
        Index("idx_triage_priority", "priority_score"),
        Index(
            "idx_triage_requires_review",
            "requires_human_review",
            postgresql_where="requires_human_review = true",
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<TriageResult(report={self.report_id}, "
            f"category={self.primary_category}, "
            f"severity={self.severity}, "
            f"action={self.recommended_action})>"
        )
