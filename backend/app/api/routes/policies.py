"""API routes for policy documents."""

from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.schemas.policy import (
    PolicyDocumentRead,
    PolicyList,
    PolicyUploadRequest,
    PolicyChunkRead,
)
from app.services.policy_service import PolicyService
from app.utils.logging import get_logger

logger = get_logger(__name__)

router = APIRouter()


@router.post("", response_model=PolicyDocumentRead, status_code=status.HTTP_201_CREATED)
async def upload_policy(
    data: PolicyUploadRequest,
    db: AsyncSession = Depends(get_db),
) -> PolicyDocumentRead:
    """Upload a new policy document."""
    service = PolicyService(db)
    policy = await service.upload_policy(data)
    
    return PolicyDocumentRead.model_validate(policy)


@router.get("", response_model=PolicyList)
async def list_policies(
    db: AsyncSession = Depends(get_db),
) -> PolicyList:
    """List all policy documents."""
    service = PolicyService(db)
    policies = await service.list_policies()
    
    return PolicyList(
        items=[PolicyDocumentRead.model_validate(p) for p in policies],
        total=len(policies),
    )


@router.get("/{policy_id}", response_model=PolicyDocumentRead)
async def get_policy(
    policy_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> PolicyDocumentRead:
    """Get a policy document by ID."""
    service = PolicyService(db)
    policy = await service.get_policy(policy_id)
    
    if not policy:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Policy not found: {policy_id}",
        )
    
    return PolicyDocumentRead.model_validate(policy)


@router.get("/{policy_id}/chunks", response_model=List[PolicyChunkRead])
async def get_policy_chunks(
    policy_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> List[PolicyChunkRead]:
    """Get all chunks for a policy (for debugging RAG)."""
    service = PolicyService(db)
    
    # Verify policy exists
    policy = await service.get_policy(policy_id)
    if not policy:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Policy not found: {policy_id}",
        )
    
    chunks = await service.get_policy_chunks(policy_id)
    return [PolicyChunkRead.model_validate(c) for c in chunks]


@router.post("/{policy_id}/reindex", response_model=PolicyDocumentRead)
async def reindex_policy(
    policy_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> PolicyDocumentRead:
    """Re-chunk and re-embed a policy document."""
    service = PolicyService(db)
    
    policy = await service.get_policy(policy_id)
    if not policy:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Policy not found: {policy_id}",
        )
    
    updated = await service.reindex_policy(policy)
    return PolicyDocumentRead.model_validate(updated)
