"""Service for policy document management."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import AbuseCategory
from app.models.policy_chunk import PolicyChunk
from app.models.policy_document import PolicyDocument
from app.rag.chunker import Chunk, chunk_policy_document
from app.rag.embedder import get_embedder
from app.schemas.policy import PolicyUploadRequest
from app.utils.logging import get_logger

logger = get_logger(__name__)


class PolicyService:
    """Service for policy document operations."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.embedder = get_embedder()

    # ------------------------------------------------------------------
    # Indexing
    # ------------------------------------------------------------------
    async def _index_chunks(
        self,
        policy: PolicyDocument,
        chunks: Sequence[Chunk],
    ) -> list[PolicyChunk]:
        """Embed chunks and attach them to a policy document."""
        if not chunks:
            return []

        embeddings = await self.embedder.aembed([chunk.text for chunk in chunks])

        policy_chunks = [
            PolicyChunk(
                document_id=policy.id,
                chunk_index=chunk.metadata["chunk_index"],
                chunk_text=chunk.text,
                embedding=embedding,
                # Attribute is `chunk_metadata`; `metadata=` is reserved and
                # previously raised on every policy upload.
                chunk_metadata=chunk.metadata,
            )
            # strict=True: a length mismatch means the embedder dropped or
            # duplicated a chunk, and silently truncating would index the wrong
            # vector against the wrong text.
            for chunk, embedding in zip(chunks, embeddings, strict=True)
        ]
        self.session.add_all(policy_chunks)
        await self.session.flush()
        return policy_chunks

    async def upload_policy(self, data: PolicyUploadRequest) -> PolicyDocument:
        """Create a policy document, chunk it and index the chunks."""
        policy = PolicyDocument(
            name=data.name,
            category=data.category,
            source_text=data.source_text,
            version=data.version,
            is_active=True,
        )
        self.session.add(policy)
        await self.session.flush()

        chunks = chunk_policy_document(
            document_name=data.name,
            document_text=data.source_text,
            category=data.category.value if data.category else None,
        )
        policy_chunks = await self._index_chunks(policy, chunks)

        logger.info(
            "Policy uploaded and indexed",
            policy_id=policy.id,
            name=policy.name,
            chunks=len(policy_chunks),
        )
        return policy

    async def reindex_policy(self, policy: PolicyDocument) -> PolicyDocument:
        """Re-chunk and re-embed a policy, replacing its existing chunks."""
        # The previous implementation issued a SELECT and called it a delete,
        # so reindexing quietly doubled the chunks on every run.
        deleted = await self.session.execute(
            delete(PolicyChunk).where(PolicyChunk.document_id == policy.id)
        )
        await self.session.flush()

        chunks = chunk_policy_document(
            document_name=policy.name,
            document_text=policy.source_text,
            category=policy.category.value if policy.category else None,
        )
        policy_chunks = await self._index_chunks(policy, chunks)

        logger.info(
            "Policy reindexed",
            policy_id=policy.id,
            removed_chunks=deleted.rowcount,
            new_chunks=len(policy_chunks),
        )
        return policy

    # ------------------------------------------------------------------
    # Reads
    # ------------------------------------------------------------------
    async def list_policies(
        self,
        category: AbuseCategory | None = None,
        include_inactive: bool = False,
    ) -> list[PolicyDocument]:
        """List policy documents, newest first."""
        query = select(PolicyDocument)
        if not include_inactive:
            query = query.where(PolicyDocument.is_active.is_(True))
        if category:
            query = query.where(
                (PolicyDocument.category == category) | (PolicyDocument.category.is_(None))
            )
        query = query.order_by(PolicyDocument.name.asc())

        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def chunk_counts(self, policy_ids: Sequence[str]) -> dict[str, int]:
        """Chunk count per policy id, in a single query."""
        if not policy_ids:
            return {}
        result = await self.session.execute(
            select(PolicyChunk.document_id, func.count(PolicyChunk.id))
            .where(PolicyChunk.document_id.in_(list(policy_ids)))
            .group_by(PolicyChunk.document_id)
        )
        return {str(row[0]): row[1] for row in result.all()}

    async def get_policy(self, policy_id: str | UUID) -> PolicyDocument | None:
        """Fetch a policy document by id."""
        result = await self.session.execute(
            select(PolicyDocument).where(PolicyDocument.id == str(policy_id))
        )
        return result.scalar_one_or_none()

    async def get_policy_chunks(self, policy_id: str | UUID) -> list[PolicyChunk]:
        """Fetch every chunk of a policy, in document order."""
        result = await self.session.execute(
            select(PolicyChunk)
            .where(PolicyChunk.document_id == str(policy_id))
            .order_by(PolicyChunk.chunk_index)
        )
        return list(result.scalars().all())

    async def deactivate_policy(self, policy: PolicyDocument) -> PolicyDocument:
        """Retire a policy without deleting it (retrieval skips inactive docs)."""
        policy.is_active = False
        await self.session.flush()
        logger.info("Policy deactivated", policy_id=policy.id, name=policy.name)
        return policy
