"""Policy document model for community guidelines."""

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import AbuseCategory
from app.models.types import enum_column

if TYPE_CHECKING:
    from app.models.policy_chunk import PolicyChunk


class PolicyDocument(Base, UUIDMixin, TimestampMixin):
    """A community guideline or enforcement policy document."""

    __tablename__ = "policy_documents"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[AbuseCategory | None] = mapped_column(
        enum_column(AbuseCategory, "abuse_category"),
        nullable=True,
    )
    source_text: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[str] = mapped_column(String(20), default="1.0", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    chunks: Mapped[list["PolicyChunk"]] = relationship(
        "PolicyChunk",
        back_populates="document",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    __table_args__ = (
        Index("idx_policy_docs_category", "category"),
        Index("idx_policy_docs_active", "is_active"),
    )

    def __repr__(self) -> str:
        return (
            f"<PolicyDocument(name={self.name}, category={self.category}, version={self.version})>"
        )
