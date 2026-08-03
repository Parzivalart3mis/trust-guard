"""Policy chunk model for RAG embeddings."""

from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.config import settings
from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.types import json_column, uuid_column, vector_column

if TYPE_CHECKING:
    from app.models.policy_document import PolicyDocument


class PolicyChunk(Base, UUIDMixin, TimestampMixin):
    """A chunk of a policy document with its embedding, for RAG retrieval."""

    __tablename__ = "policy_chunks"

    document_id: Mapped[str] = mapped_column(
        uuid_column(),
        ForeignKey("policy_documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list] = mapped_column(
        vector_column(settings.EMBEDDING_DIMENSION), nullable=False
    )
    # Attribute is `chunk_metadata` because `metadata` is reserved by the
    # declarative base; the DB column is still named `metadata`.
    chunk_metadata: Mapped[dict] = mapped_column(
        "metadata", json_column(), default=dict, nullable=False
    )

    document: Mapped["PolicyDocument"] = relationship("PolicyDocument", back_populates="chunks")

    __table_args__ = (
        Index("idx_policy_chunks_doc", "document_id"),
        Index(
            "idx_policy_chunks_embedding",
            "embedding",
            postgresql_using="ivfflat",
            postgresql_with={"lists": 100},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    def __repr__(self) -> str:
        return f"<PolicyChunk(document={self.document_id}, index={self.chunk_index})>"
