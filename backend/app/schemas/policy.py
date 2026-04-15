"""Schemas for policy documents."""

from datetime import datetime
from typing import Optional, List
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.enums import AbuseCategory


class PolicyDocumentBase(BaseModel):
    """Base schema for policy documents."""
    name: str = Field(..., max_length=200)
    category: Optional[AbuseCategory] = None
    version: str = Field(default="1.0", max_length=20)


class PolicyDocumentCreate(PolicyDocumentBase):
    """Schema for creating a policy document."""
    source_text: str = Field(..., min_length=1)


class PolicyDocumentRead(PolicyDocumentBase):
    """Schema for reading a policy document."""
    id: UUID
    is_active: bool
    created_at: datetime
    updated_at: datetime
    chunk_count: Optional[int] = None  # Populated in response
    
    class Config:
        from_attributes = True


class PolicyChunkRead(BaseModel):
    """Schema for reading a policy chunk."""
    id: UUID
    chunk_index: int
    chunk_text: str
    metadata: dict
    created_at: datetime
    
    class Config:
        from_attributes = True


class PolicyUploadRequest(BaseModel):
    """Request to upload a new policy document."""
    name: str = Field(..., max_length=200)
    category: Optional[AbuseCategory] = None
    source_text: str = Field(..., min_length=1)
    version: str = Field(default="1.0", max_length=20)


class PolicyList(BaseModel):
    """Paginated list of policies."""
    items: List[PolicyDocumentRead]
    total: int


class PolicySearchResult(BaseModel):
    """Result from policy search."""
    chunk_id: UUID
    text: str
    similarity_score: float
    policy_name: str
    metadata: dict
