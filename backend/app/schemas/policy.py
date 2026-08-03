"""Schemas for policy documents."""

from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import AbuseCategory
from app.schemas.fields import UTCDateTime


class PolicyDocumentBase(BaseModel):
    """Fields shared by policy create and read schemas."""

    name: str = Field(..., min_length=1, max_length=200)
    category: AbuseCategory | None = None
    version: str = Field(default="1.0", max_length=20)


class PolicyDocumentCreate(PolicyDocumentBase):
    """Payload for creating a policy document."""

    source_text: str = Field(..., min_length=1)


class PolicyDocumentRead(PolicyDocumentBase):
    """A policy document as returned by the API."""

    id: UUID
    is_active: bool
    created_at: UTCDateTime
    updated_at: UTCDateTime
    chunk_count: int = 0

    model_config = ConfigDict(from_attributes=True)

    @classmethod
    def from_orm_policy(cls, policy: Any, chunk_count: int = 0) -> "PolicyDocumentRead":
        """Build from an ORM policy plus a separately counted chunk total."""
        return cls(
            id=policy.id,
            name=policy.name,
            category=policy.category,
            version=policy.version,
            is_active=policy.is_active,
            created_at=policy.created_at,
            updated_at=policy.updated_at,
            chunk_count=chunk_count,
        )


class PolicyChunkRead(BaseModel):
    """A single embedded chunk of a policy document."""

    id: UUID
    chunk_index: int
    chunk_text: str
    # Serialised as `metadata` for API consumers. It cannot be *read* from the
    # ORM under that name — `PolicyChunk.metadata` is SQLAlchemy's MetaData —
    # so construction goes through from_orm_chunk below.
    chunk_metadata: dict = Field(default_factory=dict, serialization_alias="metadata")
    created_at: UTCDateTime

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    @classmethod
    def from_orm_chunk(cls, chunk: Any) -> "PolicyChunkRead":
        """Build from an ORM ``PolicyChunk``."""
        return cls(
            id=chunk.id,
            chunk_index=chunk.chunk_index,
            chunk_text=chunk.chunk_text,
            chunk_metadata=chunk.chunk_metadata or {},
            created_at=chunk.created_at,
        )


class PolicyUploadRequest(BaseModel):
    """Request to upload (or replace) a policy document."""

    name: str = Field(..., min_length=1, max_length=200)
    category: AbuseCategory | None = None
    source_text: str = Field(..., min_length=1)
    version: str = Field(default="1.0", max_length=20)


class PolicyList(BaseModel):
    """List of policy documents."""

    items: list[PolicyDocumentRead]
    total: int


class PolicySearchResult(BaseModel):
    """A chunk returned by vector search."""

    chunk_id: UUID
    text: str
    similarity_score: float
    policy_name: str
    metadata: dict = Field(default_factory=dict)
