"""Triage result model for LLM pipeline outputs."""

from typing import TYPE_CHECKING, Optional

from sqlalchemy import DECIMAL, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import ENUM, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import AbuseCategory, RecommendedAction, SeverityLevel

if TYPE_CHECKING:
    from app.models.report import Report


class TriageResult(Base, UUIDMixin, TimestampMixin):
    """Result of the LLM triage pipeline."""
    
    __tablename__ = "triage_results"
    
    # Foreign key to report
    report_id: Mapped[str] = mapped_column(
        ForeignKey("reports.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    
    # Classification output
    primary_category: Mapped[AbuseCategory] = mapped_column(
        ENUM(AbuseCategory, name="abuse_category", create_type=False, values_callable=lambda obj: [e.value for e in obj]),
        nullable=False,
    )
    secondary_category: Mapped[Optional[AbuseCategory]] = mapped_column(
        ENUM(AbuseCategory, name="abuse_category", create_type=False, values_callable=lambda obj: [e.value for e in obj]),
        nullable=True,
    )
    category_confidence: Mapped[float] = mapped_column(
        DECIMAL(4, 3),
        nullable=False,
    )
    category_reasoning: Mapped[str] = mapped_column(Text, nullable=False)
    
    # Severity output
    severity: Mapped[SeverityLevel] = mapped_column(
        ENUM(SeverityLevel, name="severity_level", create_type=False, values_callable=lambda obj: [e.value for e in obj]),
        nullable=False,
    )
    severity_confidence: Mapped[float] = mapped_column(
        DECIMAL(4, 3),
        nullable=False,
    )
    severity_reasoning: Mapped[str] = mapped_column(Text, nullable=False)
    priority_score: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    
    # Action recommendation
    recommended_action: Mapped[RecommendedAction] = mapped_column(
        ENUM(RecommendedAction, name="recommended_action", create_type=False, values_callable=lambda obj: [e.value for e in obj]),
        nullable=False,
    )
    action_confidence: Mapped[float] = mapped_column(
        DECIMAL(4, 3),
        nullable=False,
    )
    action_justification: Mapped[str] = mapped_column(Text, nullable=False)
    
    # RAG grounding
    policy_citations: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    grounding_score: Mapped[Optional[float]] = mapped_column(
        DECIMAL(4, 3),
        nullable=True,
    )
    
    # Pipeline metadata
    model_used: Mapped[str] = mapped_column(String(50), nullable=False)
    total_tokens_used: Mapped[int] = mapped_column(Integer, nullable=False)
    total_latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    pipeline_version: Mapped[str] = mapped_column(String(20), nullable=False)
    guardrails_triggered: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    
    # Flags
    requires_human_review: Mapped[bool] = mapped_column(
        default=False,
        nullable=False,
    )
    human_review_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_auto_actionable: Mapped[bool] = mapped_column(
        default=False,
        nullable=False,
    )
    
    # Relationships
    report: Mapped["Report"] = relationship("Report", back_populates="triage_result")
    
    # Indexes
    __table_args__ = (
        Index("idx_triage_category", "primary_category"),
        Index("idx_triage_severity", "severity"),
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
