"""Policy document model for community guidelines."""

from typing import TYPE_CHECKING, Optional, List

from sqlalchemy import Index, String, Text
from sqlalchemy.dialects.postgresql import ENUM
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import AbuseCategory

if TYPE_CHECKING:
    from app.models.policy_chunk import PolicyChunk


class PolicyDocument(Base, UUIDMixin, TimestampMixin):
    """Community guideline or policy document."""
    
    __tablename__ = "policy_documents"
    
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[Optional[AbuseCategory]] = mapped_column(
        ENUM(AbuseCategory, name="abuse_category", create_type=False, values_callable=lambda obj: [e.value for e in obj]),
        nullable=True,
    )
    source_text: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[str] = mapped_column(String(20), default="1.0", nullable=False)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    
    # Relationships
    chunks: Mapped[List["PolicyChunk"]] = relationship(
        "PolicyChunk",
        back_populates="document",
        cascade="all, delete-orphan",
    )
    
    # Indexes
    __table_args__ = (
        Index("idx_policy_docs_category", "category"),
        Index("idx_policy_docs_active", "is_active"),
    )
    
    def __repr__(self) -> str:
        return f"<PolicyDocument(name={self.name}, category={self.category}, version={self.version})>"
