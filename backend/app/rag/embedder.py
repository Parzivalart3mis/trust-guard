"""Embedding generation using Voyage AI (voyage-3-large, 1024-dim)."""

import time
from typing import List, Optional

import voyageai

from app.config import settings
from app.utils.exceptions import EmbeddingError
from app.utils.logging import get_logger
from app.utils.metrics import RAG_EMBEDDING_LATENCY

logger = get_logger(__name__)


class Embedder:
    """Generate embeddings using Voyage AI."""

    def __init__(self, api_key: Optional[str] = None, model: str = "voyage-3-large") -> None:
        self.model = model
        self.api_key = api_key or settings.VOYAGE_API_KEY
        self.dimension = settings.EMBEDDING_DIMENSION

        if not self.api_key:
            logger.warning("Voyage API key not set — embeddings will fail")
        else:
            voyageai.api_key = self.api_key
            self.client = voyageai.Client()

    def embed(self, texts: List[str], batch_size: int = 1) -> List[List[float]]:
        """
        Generate embeddings for a list of texts.

        batch_size defaults to 1 so each request stays well under the
        free-tier 10K TPM limit (one chunk ≈ 200-400 tokens).
        A 21-second sleep between batches keeps us under 3 RPM.
        """
        if not texts:
            return []
        if not self.api_key:
            raise EmbeddingError("Voyage API key not configured")

        all_embeddings: List[List[float]] = []

        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            if i > 0:
                time.sleep(21)  # Stay under free-tier 3 RPM limit

            try:
                with RAG_EMBEDDING_LATENCY.time():
                    result = self.client.embed(
                        texts=batch,
                        model=self.model,
                        input_type="document",
                    )
                all_embeddings.extend(result.embeddings)
                logger.debug(
                    "Batch embedded",
                    batch_size=len(batch),
                    total_processed=i + len(batch),
                )
            except Exception as e:
                logger.error(f"Embedding failed: {e}")
                raise EmbeddingError(
                    f"Failed to generate embeddings: {e}",
                    text_preview=batch[0][:100] if batch else None,
                )

        return all_embeddings

    def embed_query(self, text: str) -> List[float]:
        """Generate embedding for a single query."""
        if not self.api_key:
            raise EmbeddingError("Voyage API key not configured")
        try:
            with RAG_EMBEDDING_LATENCY.time():
                result = self.client.embed(
                    texts=[text],
                    model=self.model,
                    input_type="query",
                )
            return result.embeddings[0]
        except Exception as e:
            logger.error(f"Query embedding failed: {e}")
            raise EmbeddingError(f"Failed to generate query embedding: {e}", text_preview=text[:100])

    def embed_documents(self, chunks: List) -> List[List[float]]:
        """Generate embeddings for policy chunks."""
        return self.embed([chunk.text for chunk in chunks])


_embedder: Optional[Embedder] = None


def get_embedder() -> Embedder:
    """Get or create the global embedder instance."""
    global _embedder
    if _embedder is None:
        _embedder = Embedder()
    return _embedder
