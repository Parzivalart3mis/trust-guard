"""Policy retrieval using pgvector similarity search."""

from typing import List, Optional

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.enums import AbuseCategory
from app.models.policy_chunk import PolicyChunk
from app.rag.embedder import get_embedder
from app.schemas.policy import PolicySearchResult
from app.utils.exceptions import RAGError
from app.utils.logging import get_logger
from app.utils.metrics import RAG_RETRIEVAL_LATENCY

logger = get_logger(__name__)


class PolicyRetriever:
    """Retrieve relevant policy chunks using vector similarity search."""
    
    def __init__(
        self,
        top_k: int = 10,
        final_k: int = 3,
        similarity_threshold: float = 0.65,
    ) -> None:
        """
        Initialize the retriever.
        
        Args:
            top_k: Number of initial candidates to retrieve
            final_k: Number of results after re-ranking
            similarity_threshold: Minimum cosine similarity (0-1)
        """
        self.top_k = top_k
        self.final_k = final_k
        self.similarity_threshold = similarity_threshold
    
    def _build_retrieval_query(
        self,
        category: Optional[AbuseCategory] = None,
    ) -> str:
        """
        Build the pgvector retrieval query.
        
        Strategy:
        - Filter by category if specified
        - Order by cosine similarity
        - Return top_k results
        """
        # Base query
        base_query = """
            SELECT 
                pc.id,
                pc.chunk_text,
                pc.metadata,
                pd.name as policy_name,
                1 - (pc.embedding <=> :embedding) AS similarity
            FROM policy_chunks pc
            JOIN policy_documents pd ON pc.document_id = pd.id
            WHERE pd.is_active = true
        """
        
        # Add category filter if specified
        if category:
            # Include chunks from the specific category AND general guidelines (null category)
            base_query += """
                AND (pd.category = :category OR pd.category IS NULL)
            """
        
        # Order and limit
        base_query += """
            ORDER BY pc.embedding <=> :embedding
            LIMIT :limit
        """
        
        return base_query
    
    async def retrieve(
        self,
        session: AsyncSession,
        query_text: str,
        category: Optional[AbuseCategory] = None,
    ) -> List[PolicySearchResult]:
        """
        Retrieve relevant policy chunks for a query.
        
        Strategy:
        1. Embed the query
        2. Retrieve top-k chunks from pgvector
        3. Filter by similarity threshold
        4. Return top results
        
        Args:
            session: Database session
            query_text: The query text (constructed from report + classification)
            category: Filter by abuse category
            
        Returns:
            List of PolicySearchResult
            
        Raises:
            RAGError: If retrieval fails
        """
        # Generate query embedding
        try:
            embedder = get_embedder()
            query_embedding = embedder.embed_query(query_text)
        except Exception as e:
            logger.error(f"Failed to embed query: {e}")
            raise RAGError(f"Query embedding failed: {e}", "embed")
        
        # Execute retrieval query
        try:
            with RAG_RETRIEVAL_LATENCY.time():
                sql = text(self._build_retrieval_query(category))
                
                result = await session.execute(
                    sql,
                    {
                        "embedding": str(query_embedding),
                        "category": category.value if category else None,
                        "limit": self.top_k,
                    }
                )
                
                rows = result.fetchall()
        except Exception as e:
            logger.error(f"Retrieval query failed: {e}")
            raise RAGError(f"Retrieval query failed: {e}", "retrieve")
        
        # Build results
        results = []
        for row in rows:
            similarity = row.similarity
            
            # Filter by similarity threshold
            if similarity < self.similarity_threshold:
                continue
            
            results.append(PolicySearchResult(
                chunk_id=row.id,
                text=row.chunk_text,
                similarity_score=round(similarity, 4),
                policy_name=row.policy_name,
                metadata=row.metadata,
            ))
        
        # Return top final_k results
        results = results[:self.final_k]
        
        logger.info(
            "Policy retrieval completed",
            query_length=len(query_text),
            category=category.value if category else None,
            candidates_found=len(rows),
            results_returned=len(results),
            avg_similarity=sum(r.similarity_score for r in results) / len(results) if results else 0,
        )
        
        return results
    
    async def retrieve_for_classification(
        self,
        session: AsyncSession,
        classification_reasoning: str,
        category: AbuseCategory,
    ) -> List[PolicySearchResult]:
        """
        Retrieve policy chunks relevant to a classification.
        
        Constructs a retrieval query from the classification reasoning
        rather than raw report text (which may contain slang/PII).
        
        Args:
            session: Database session
            classification_reasoning: LLM's reasoning for the classification
            category: The classified category
            
        Returns:
            List of PolicySearchResult
        """
        # Construct retrieval query
        query = f"Policy for {category.value}: {classification_reasoning}"
        
        return await self.retrieve(
            session=session,
            query_text=query,
            category=category,
        )


# Global instance
_retriever: Optional[PolicyRetriever] = None


def get_retriever() -> PolicyRetriever:
    """Get or create the global retriever instance."""
    global _retriever
    if _retriever is None:
        _retriever = PolicyRetriever(
            top_k=settings.VECTOR_TOP_K,
            similarity_threshold=settings.VECTOR_SIMILARITY_THRESHOLD,
        )
    return _retriever
