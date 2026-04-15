"""Policy chunk model for RAG embeddings."""

from typing import TYPE_CHECKING

from pgvector.sqlalchemy import Vector
from sqlalchemy import ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.policy_document import PolicyDocument


class PolicyChunk(Base, UUIDMixin, TimestampMixin):
    """Chunk of a policy document with embedding for RAG."""
    
    __tablename__ = "policy_chunks"
    
    document_id: Mapped[str] = mapped_column(
        ForeignKey("policy_documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list] = mapped_column(Vector(1024), nullable=False)
    chunk_metadata: Mapped[dict] = mapped_column("metadata", JSON, default=dict, nullable=False)
    
    # Relationships
    document: Mapped["PolicyDocument"] = relationship("PolicyDocument", back_populates="chunks")
    
    # Indexes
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
