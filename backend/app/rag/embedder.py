"""Embedding generation using Google AI (gemini-embedding-001).

``gemini-embedding-001`` is a Matryoshka model, so we request 1024 dimensions
to match the ``vector(1024)`` column created by migration 002 — no schema
change was needed when moving off the previous provider.

The old implementation slept 21 seconds between single-item batches to stay
under a free-tier rate limit, which made seeding eight policies take minutes
and blocked the event loop. Here batching is real, the calls are async, and
retries use exponential backoff instead of a fixed sleep.
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from typing import Any

from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.config import settings
from app.utils.exceptions import EmbeddingError
from app.utils.logging import get_logger
from app.utils.metrics import RAG_EMBEDDING_LATENCY
from app.utils.retry import parse_retry_delay, wait_from_retry_info

logger = get_logger(__name__)

# Task types tell the model whether it is embedding a corpus document or a
# search query; using the right one measurably improves retrieval quality.
TASK_DOCUMENT = "RETRIEVAL_DOCUMENT"
TASK_QUERY = "RETRIEVAL_QUERY"


class TransientEmbeddingError(EmbeddingError):
    """Retryable embedding failure (rate limit / transient server error)."""

    def __init__(self, message: str) -> None:
        super().__init__(message)


_RETRYABLE_MARKERS = (
    "429",
    "500",
    "502",
    "503",
    "504",
    "rate limit",
    "resource exhausted",
    "quota",
    "deadline",
    "timeout",
    "unavailable",
    "connection",
)


def _is_retryable(exc: BaseException) -> bool:
    message = str(exc).lower()
    return any(marker in message for marker in _RETRYABLE_MARKERS)


class Embedder:
    """Generate embeddings with Google AI."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        dimension: int | None = None,
        batch_size: int | None = None,
    ) -> None:
        self.model = model or settings.EMBEDDING_MODEL
        self.api_key = api_key or settings.GOOGLE_API_KEY
        self.dimension = dimension or settings.EMBEDDING_DIMENSION
        self.batch_size = batch_size or settings.EMBEDDING_BATCH_SIZE
        self._document_client: Any = None
        self._query_client: Any = None

        if not self.api_key:
            logger.warning(
                "GOOGLE_API_KEY not set — embedding calls will fail until it is configured"
            )

    # ------------------------------------------------------------------
    # Client construction
    # ------------------------------------------------------------------
    def _client(self, task_type: str) -> Any:
        """Lazily build a task-specific embeddings client."""
        cached = self._document_client if task_type == TASK_DOCUMENT else self._query_client
        if cached is not None:
            return cached

        if not self.api_key:
            raise EmbeddingError("GOOGLE_API_KEY is not configured")

        from langchain_google_genai import GoogleGenerativeAIEmbeddings

        client = GoogleGenerativeAIEmbeddings(
            model=self.model,
            google_api_key=self.api_key,
            task_type=task_type,
            output_dimensionality=self.dimension,
        )
        if task_type == TASK_DOCUMENT:
            self._document_client = client
        else:
            self._query_client = client
        return client

    # ------------------------------------------------------------------
    # Core calls
    # ------------------------------------------------------------------
    async def _embed_batch(self, texts: Sequence[str], task_type: str) -> list[list[float]]:
        client = self._client(task_type)

        @retry(
            stop=stop_after_attempt(max(1, settings.EMBEDDING_MAX_RETRIES)),
            # Quota rejections state exactly how long to wait. Guessing with
            # plain exponential backoff gives up after ~7s on a window that
            # clears in 45, which is what made policy seeding fail.
            wait=wait_from_retry_info(wait_exponential(multiplier=1, min=1, max=30)),
            retry=retry_if_exception_type(TransientEmbeddingError),
            reraise=True,
        )
        async def _attempt() -> list[list[float]]:
            try:
                with RAG_EMBEDDING_LATENCY.time():
                    return await client.aembed_documents(list(texts))
            except Exception as exc:
                if _is_retryable(exc):
                    logger.warning(
                        "Transient embedding error, retrying",
                        error=str(exc)[:160],
                        batch_size=len(texts),
                        retry_after=parse_retry_delay(exc),
                    )
                    raise TransientEmbeddingError(str(exc)) from exc
                raise EmbeddingError(
                    f"Failed to generate embeddings: {exc}",
                    text_preview=texts[0][:100] if texts else None,
                ) from exc

        return await _attempt()

    async def aembed(
        self,
        texts: Sequence[str],
        task_type: str = TASK_DOCUMENT,
    ) -> list[list[float]]:
        """Embed a list of texts, batching to stay within request limits."""
        if not texts:
            return []

        results: list[list[float]] = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start : start + self.batch_size]
            embeddings = await self._embed_batch(batch, task_type)
            results.extend(embeddings)
            logger.debug(
                "Batch embedded",
                batch_size=len(batch),
                total_processed=len(results),
                total=len(texts),
            )

        self._validate_dimensions(results)
        return results

    async def aembed_query(self, text: str) -> list[float]:
        """Embed a single search query."""
        if not text or not text.strip():
            raise EmbeddingError("Cannot embed an empty query")

        client = self._client(TASK_QUERY)
        try:
            with RAG_EMBEDDING_LATENCY.time():
                embedding = await client.aembed_query(text)
        except Exception as exc:
            if _is_retryable(exc):
                # One retry for queries — a triage call should not stall on backoff.
                logger.warning("Transient query-embedding error, retrying once")
                embedding = await client.aembed_query(text)
            else:
                raise EmbeddingError(
                    f"Failed to generate query embedding: {exc}",
                    text_preview=text[:100],
                ) from exc

        self._validate_dimensions([embedding])
        return embedding

    async def aembed_documents(self, chunks: Sequence[Any]) -> list[list[float]]:
        """Embed policy chunks (objects exposing a ``.text`` attribute)."""
        return await self.aembed([chunk.text for chunk in chunks], TASK_DOCUMENT)

    # ------------------------------------------------------------------
    # Sync shims (scripts / non-async callers)
    # ------------------------------------------------------------------
    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Blocking wrapper around :meth:`aembed`. Not for use inside the API."""
        return asyncio.run(self.aembed(texts))

    def embed_query(self, text: str) -> list[float]:
        """Blocking wrapper around :meth:`aembed_query`."""
        return asyncio.run(self.aembed_query(text))

    # ------------------------------------------------------------------
    def _validate_dimensions(self, embeddings: list[list[float]]) -> None:
        """Guard against a silent model/schema dimension mismatch.

        Writing a wrong-width vector fails deep inside pgvector with an opaque
        error, so we catch it at the source.
        """
        for embedding in embeddings:
            if len(embedding) != self.dimension:
                raise EmbeddingError(
                    f"Embedding dimension mismatch: model returned {len(embedding)}, "
                    f"database column expects {self.dimension}. Check EMBEDDING_MODEL "
                    f"and EMBEDDING_DIMENSION."
                )


_embedder: Embedder | None = None


def get_embedder() -> Embedder:
    """Get or create the process-wide embedder."""
    global _embedder
    if _embedder is None:
        _embedder = Embedder()
    return _embedder


def reset_embedder() -> None:
    """Drop the cached embedder (used by tests)."""
    global _embedder
    _embedder = None
