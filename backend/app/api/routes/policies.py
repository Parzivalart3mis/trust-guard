"""API routes for policy documents."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, write_rate_limit
from app.config import settings
from app.schemas.policy import (
    PolicyChunkRead,
    PolicyDocumentRead,
    PolicyList,
    PolicyUploadRequest,
)
from app.services.policy_service import PolicyService
from app.utils.exceptions import EmbeddingError
from app.utils.logging import get_logger

logger = get_logger(__name__)

router = APIRouter()


def _require_embeddings() -> None:
    """Indexing needs the embedding API; reads do not."""
    if not settings.llm_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=("Policy indexing is unavailable: GOOGLE_API_KEY is not configured."),
        )


@router.post("", response_model=PolicyDocumentRead, status_code=status.HTTP_201_CREATED)
async def upload_policy(
    data: PolicyUploadRequest,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(write_rate_limit),
) -> PolicyDocumentRead:
    """Upload a policy document, chunk it and index it for retrieval."""
    _require_embeddings()
    service = PolicyService(db)

    try:
        policy = await service.upload_policy(data)
    except EmbeddingError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to index policy: {exc.message}",
        ) from exc

    counts = await service.chunk_counts([policy.id])
    return PolicyDocumentRead.from_orm_policy(policy, counts.get(str(policy.id), 0))


@router.get("", response_model=PolicyList)
async def list_policies(
    include_inactive: bool = False,
    db: AsyncSession = Depends(get_db),
) -> PolicyList:
    """List policy documents with their chunk counts."""
    service = PolicyService(db)
    policies = await service.list_policies(include_inactive=include_inactive)
    counts = await service.chunk_counts([p.id for p in policies])

    return PolicyList(
        items=[PolicyDocumentRead.from_orm_policy(p, counts.get(str(p.id), 0)) for p in policies],
        total=len(policies),
    )


@router.get("/{policy_id}", response_model=PolicyDocumentRead)
async def get_policy(
    policy_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> PolicyDocumentRead:
    """Get a policy document by id."""
    service = PolicyService(db)
    policy = await service.get_policy(policy_id)
    if not policy:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Policy not found: {policy_id}",
        )

    counts = await service.chunk_counts([policy.id])
    return PolicyDocumentRead.from_orm_policy(policy, counts.get(str(policy.id), 0))


@router.get("/{policy_id}/chunks", response_model=list[PolicyChunkRead])
async def get_policy_chunks(
    policy_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> list[PolicyChunkRead]:
    """List a policy's chunks — useful for inspecting what RAG can retrieve."""
    service = PolicyService(db)
    if not await service.get_policy(policy_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Policy not found: {policy_id}",
        )

    chunks = await service.get_policy_chunks(policy_id)
    return [PolicyChunkRead.from_orm_chunk(c) for c in chunks]


@router.post("/{policy_id}/reindex", response_model=PolicyDocumentRead)
async def reindex_policy(
    policy_id: UUID,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(write_rate_limit),
) -> PolicyDocumentRead:
    """Re-chunk and re-embed a policy, replacing its existing chunks."""
    _require_embeddings()
    service = PolicyService(db)

    policy = await service.get_policy(policy_id)
    if not policy:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Policy not found: {policy_id}",
        )

    try:
        updated = await service.reindex_policy(policy)
    except EmbeddingError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to reindex policy: {exc.message}",
        ) from exc

    counts = await service.chunk_counts([updated.id])
    return PolicyDocumentRead.from_orm_policy(updated, counts.get(str(updated.id), 0))


@router.delete("/{policy_id}", response_model=PolicyDocumentRead)
async def deactivate_policy(
    policy_id: UUID,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(write_rate_limit),
) -> PolicyDocumentRead:
    """Retire a policy. Soft delete: retrieval skips it, the audit history keeps it."""
    service = PolicyService(db)
    policy = await service.get_policy(policy_id)
    if not policy:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Policy not found: {policy_id}",
        )

    updated = await service.deactivate_policy(policy)
    counts = await service.chunk_counts([updated.id])
    return PolicyDocumentRead.from_orm_policy(updated, counts.get(str(updated.id), 0))
