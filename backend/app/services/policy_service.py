"""Service for policy document management."""

from typing import List, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import AbuseCategory
from app.models.policy_chunk import PolicyChunk
from app.models.policy_document import PolicyDocument
from app.rag.chunker import chunk_policy_document
from app.rag.embedder import get_embedder
from app.schemas.policy import PolicyUploadRequest
from app.utils.logging import get_logger

logger = get_logger(__name__)


class PolicyService:
    """Service for policy document operations."""
    
    def __init__(self, session: AsyncSession) -> None:
        """Initialize with database session."""
        self.session = session
        self.embedder = get_embedder()
    
    async def upload_policy(
        self,
        data: PolicyUploadRequest,
    ) -> PolicyDocument:
        """Upload a new policy document, chunk it, and generate embeddings."""
        # Create policy document
        policy = PolicyDocument(
            name=data.name,
            category=data.category,
            source_text=data.source_text,
            version=data.version,
            is_active=True,
        )
        
        self.session.add(policy)
        await self.session.flush()
        
        # Chunk the document
        chunks = chunk_policy_document(
            document_name=data.name,
            document_text=data.source_text,
            category=data.category.value if data.category else None,
        )
        
        # Generate embeddings
        chunk_texts = [chunk.text for chunk in chunks]
        embeddings = self.embedder.embed(chunk_texts)
        
        # Create policy chunks
        policy_chunks = []
        for chunk, embedding in zip(chunks, embeddings):
            policy_chunk = PolicyChunk(
                document_id=policy.id,
                chunk_index=chunk.metadata["chunk_index"],
                chunk_text=chunk.text,
                embedding=embedding,
                metadata=chunk.metadata,
            )
            policy_chunks.append(policy_chunk)
        
        self.session.add_all(policy_chunks)
        await self.session.flush()
        
        logger.info(
            "Policy uploaded and indexed",
            policy_id=policy.id,
            name=policy.name,
            chunks=len(policy_chunks),
        )
        
        return policy
    
    async def list_policies(
        self,
        category: Optional[AbuseCategory] = None,
    ) -> List[PolicyDocument]:
        """List policy documents."""
        query = select(PolicyDocument).where(PolicyDocument.is_active == True)
        
        if category:
            query = query.where(
                (PolicyDocument.category == category) | (PolicyDocument.category.is_(None))
            )
        
        result = await self.session.execute(query)
        return list(result.scalars().all())
    
    async def get_policy(
        self,
        policy_id: str | UUID,
    ) -> Optional[PolicyDocument]:
        """Get a policy by ID."""
        result = await self.session.execute(
            select(PolicyDocument).where(PolicyDocument.id == str(policy_id))
        )
        return result.scalar_one_or_none()
    
    async def get_policy_chunks(
        self,
        policy_id: str | UUID,
    ) -> List[PolicyChunk]:
        """Get all chunks for a policy."""
        result = await self.session.execute(
            select(PolicyChunk)
            .where(PolicyChunk.document_id == str(policy_id))
            .order_by(PolicyChunk.chunk_index)
        )
        return list(result.scalars().all())
    
    async def reindex_policy(
        self,
        policy: PolicyDocument,
    ) -> PolicyDocument:
        """Re-chunk and re-embed a policy."""
        # Delete existing chunks
        await self.session.execute(
            select(PolicyChunk).where(PolicyChunk.document_id == policy.id)
        )
        await self.session.flush()
        
        # Re-chunk
        chunks = chunk_policy_document(
            document_name=policy.name,
            document_text=policy.source_text,
            category=policy.category.value if policy.category else None,
        )
        
        # Generate embeddings
        chunk_texts = [chunk.text for chunk in chunks]
        embeddings = self.embedder.embed(chunk_texts)
        
        # Create new chunks
        policy_chunks = []
        for chunk, embedding in zip(chunks, embeddings):
            policy_chunk = PolicyChunk(
                document_id=policy.id,
                chunk_index=chunk.metadata["chunk_index"],
                chunk_text=chunk.text,
                embedding=embedding,
                metadata=chunk.metadata,
            )
            policy_chunks.append(policy_chunk)
        
        self.session.add_all(policy_chunks)
        await self.session.flush()
        
        logger.info(
            "Policy reindexed",
            policy_id=policy.id,
            new_chunks=len(policy_chunks),
        )
        
        return policy
