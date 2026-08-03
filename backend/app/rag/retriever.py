"""Policy retrieval using pgvector similarity search."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.enums import AbuseCategory
from app.rag.embedder import get_embedder
from app.schemas.policy import PolicySearchResult
from app.utils.exceptions import RAGError
from app.utils.logging import get_logger
from app.utils.metrics import RAG_RETRIEVAL_LATENCY

logger = get_logger(__name__)

# Category-scoped chunks rank above generic community-guideline chunks at equal
# similarity, so a specific policy wins when both are relevant.
_CATEGORY_BOOST = 0.03

_RETRIEVAL_SQL = """
    SELECT
        pc.id            AS chunk_id,
        pc.chunk_text    AS chunk_text,
        pc.metadata      AS chunk_metadata,
        pd.name          AS policy_name,
        pd.category      AS policy_category,
        1 - (pc.embedding <=> CAST(:embedding AS vector)) AS similarity
    FROM policy_chunks pc
    JOIN policy_documents pd ON pc.document_id = pd.id
    WHERE pd.is_active = true
    {category_filter}
    ORDER BY pc.embedding <=> CAST(:embedding AS vector)
    LIMIT :limit
"""

# Chunks for the classified category plus uncategorised general guidelines.
_CATEGORY_FILTER = "AND (pd.category = CAST(:category AS abuse_category) OR pd.category IS NULL)"

# Longest error detail worth keeping. Database drivers echo bound parameters
# back in their messages; ours include a 1024-dimension embedding.
_MAX_ERROR_CHARS = 300


def _brief(exc: BaseException) -> str:
    """First line of an exception message, truncated for logging."""
    message = str(exc).split("\n", 1)[0]
    if len(message) > _MAX_ERROR_CHARS:
        return f"{message[:_MAX_ERROR_CHARS]}… (truncated)"
    return message


class PolicyRetriever:
    """Retrieve relevant policy chunks using vector similarity search."""

    def __init__(
        self,
        top_k: int | None = None,
        final_k: int | None = None,
        similarity_threshold: float | None = None,
    ) -> None:
        """
        Args:
            top_k: Candidates pulled from pgvector before filtering.
            final_k: Citations handed to the action agent.
            similarity_threshold: Minimum cosine similarity to keep a candidate.
        """
        self.top_k = top_k if top_k is not None else settings.VECTOR_TOP_K
        self.final_k = final_k if final_k is not None else settings.VECTOR_FINAL_K
        self.similarity_threshold = (
            similarity_threshold
            if similarity_threshold is not None
            else settings.VECTOR_SIMILARITY_THRESHOLD
        )

    def _build_retrieval_query(self, category: AbuseCategory | None = None) -> str:
        """Build the pgvector retrieval SQL."""
        return _RETRIEVAL_SQL.format(category_filter=_CATEGORY_FILTER if category else "")

    @staticmethod
    def build_query_text(classification_reasoning: str, category: AbuseCategory) -> str:
        """Build the retrieval query string.

        Uses the classifier's reasoning rather than the raw report so the query
        is written in policy vocabulary, not the reporter's slang — and so
        redacted PII placeholders do not pollute the embedding.
        """
        reasoning = (classification_reasoning or "").strip()
        readable = category.value.replace("_", " ")
        if not reasoning:
            return f"Enforcement policy for {readable}"
        return f"Enforcement policy for {readable}. Case details: {reasoning}"

    async def retrieve(
        self,
        session: AsyncSession,
        query_text: str,
        category: AbuseCategory | None = None,
    ) -> list[PolicySearchResult]:
        """Retrieve the most relevant policy chunks for a query.

        Returns an empty list rather than raising when nothing clears the
        similarity threshold — an ungrounded recommendation is handled
        downstream by the action agent and the grounding score.

        Raises:
            RAGError: if embedding or the database query fails.
        """
        try:
            embedder = get_embedder()
            query_embedding = await embedder.aembed_query(query_text)
        except Exception as exc:
            detail = _brief(exc)
            logger.error("Failed to embed retrieval query", error=detail)
            raise RAGError(f"Query embedding failed: {detail}", "embed") from exc

        try:
            with RAG_RETRIEVAL_LATENCY.time():
                result = await session.execute(
                    text(self._build_retrieval_query(category)),
                    {
                        "embedding": str(query_embedding),
                        "category": category.value if category else None,
                        "limit": self.top_k,
                    },
                )
                rows = result.mappings().all()
        except Exception as exc:
            # SQLAlchemy renders bound parameters into the message, and one of
            # ours is a 1024-dimension vector — ~14KB of noise per failure.
            detail = _brief(exc)
            logger.error("Policy retrieval query failed", error=detail)
            raise RAGError(f"Retrieval query failed: {detail}", "retrieve") from exc

        candidates: list[tuple[float, PolicySearchResult]] = []
        for row in rows:
            similarity = float(row["similarity"])
            if similarity < self.similarity_threshold:
                continue

            rank_score = similarity
            if category and row["policy_category"] == category.value:
                rank_score += _CATEGORY_BOOST

            candidates.append(
                (
                    rank_score,
                    PolicySearchResult(
                        chunk_id=row["chunk_id"],
                        text=row["chunk_text"],
                        similarity_score=round(similarity, 4),
                        policy_name=row["policy_name"],
                        metadata=row["chunk_metadata"] or {},
                    ),
                )
            )

        candidates.sort(key=lambda pair: pair[0], reverse=True)
        results = [item for _, item in candidates[: self.final_k]]

        logger.info(
            "Policy retrieval completed",
            query_length=len(query_text),
            category=category.value if category else None,
            candidates_found=len(rows),
            above_threshold=len(candidates),
            results_returned=len(results),
            avg_similarity=(
                round(sum(r.similarity_score for r in results) / len(results), 4)
                if results
                else 0.0
            ),
        )
        return results

    async def retrieve_for_classification(
        self,
        session: AsyncSession,
        classification_reasoning: str,
        category: AbuseCategory,
    ) -> list[PolicySearchResult]:
        """Retrieve policy chunks relevant to a classification."""
        return await self.retrieve(
            session=session,
            query_text=self.build_query_text(classification_reasoning, category),
            category=category,
        )


_retriever: PolicyRetriever | None = None


def get_retriever() -> PolicyRetriever:
    """Get or create the process-wide retriever."""
    global _retriever
    if _retriever is None:
        _retriever = PolicyRetriever()
    return _retriever


def reset_retriever() -> None:
    """Drop the cached retriever (used by tests)."""
    global _retriever
    _retriever = None
