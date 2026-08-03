"""Unit tests for the RAG components."""

import pytest
from app.models.enums import AbuseCategory
from app.rag.chunker import Chunk, PolicyChunker, chunk_policy_document
from app.rag.embedder import Embedder, get_embedder, reset_embedder
from app.rag.retriever import PolicyRetriever, get_retriever, reset_retriever
from app.utils.exceptions import EmbeddingError, RAGError


class TestPolicyChunker:
    """Section-aware markdown chunking."""

    @pytest.fixture
    def chunker(self):
        return PolicyChunker()

    def test_preserves_section_headers(self, chunker, sample_policy_text):
        chunks = chunker.chunk_document("Test Policy", sample_policy_text)
        assert len(chunks) >= 2
        assert any("Harassment Policy" in c.text for c in chunks)
        assert any("Spam Policy" in c.text for c in chunks)

    def test_every_chunk_carries_its_header(self, chunker, sample_policy_text):
        """Chunks are retrieved out of context, so each needs its own header."""
        chunks = chunker.chunk_document("Test Policy", sample_policy_text)
        for chunk in chunks:
            assert chunk.metadata["section_header"]
            assert chunk.metadata["section_header"] in chunk.text

    def test_metadata_is_complete(self, chunker, sample_policy_text):
        chunks = chunker.chunk_document(
            "Harassment Policy", sample_policy_text, category="harassment_bullying"
        )
        assert chunks
        for i, chunk in enumerate(chunks):
            assert chunk.metadata["document_name"] == "Harassment Policy"
            assert chunk.metadata["category"] == "harassment_bullying"
            assert chunk.metadata["chunk_index"] == i
            assert chunk.metadata["total_chunks"] == len(chunks)

    def test_chunk_indices_are_unique_and_sequential(self, chunker, sample_policy_text):
        chunks = chunker.chunk_document("Doc", sample_policy_text)
        indices = [c.metadata["chunk_index"] for c in chunks]
        assert indices == list(range(len(chunks)))

    def test_respects_max_chunk_size(self):
        chunker = PolicyChunker(max_chunk_size=100)
        long_section = "## Section\n\n" + "\n\n".join(["word " * 60] * 12)
        chunks = chunker.chunk_document("Long Doc", long_section)
        assert len(chunks) > 1
        for chunk in chunks:
            # 1.3 tokens/word estimate plus header slack.
            assert chunker._estimate_tokens(chunk.text) < 300

    def test_short_document_yields_one_chunk(self, chunker):
        chunks = chunker.chunk_document("Short", "## Rule\n\nDo not do bad things.")
        assert len(chunks) == 1
        assert "Do not do bad things." in chunks[0].text

    def test_empty_document_yields_no_chunks(self, chunker):
        assert chunker.chunk_document("Empty", "") == []

    def test_document_with_no_headers_still_chunks(self, chunker):
        chunks = chunker.chunk_document("Plain", "Just a paragraph of policy text.")
        assert len(chunks) == 1
        assert "Just a paragraph" in chunks[0].text

    def test_convenience_function(self, sample_policy_text):
        chunks = chunk_policy_document(
            document_name="Harassment Policy",
            document_text=sample_policy_text,
            category=AbuseCategory.HARASSMENT_BULLYING.value,
        )
        assert chunks
        assert all(isinstance(c, Chunk) for c in chunks)
        assert all(c.metadata["document_name"] == "Harassment Policy" for c in chunks)

    def test_token_estimate_scales_with_length(self, chunker):
        assert chunker._estimate_tokens("one two three") < chunker._estimate_tokens(
            "one two three four five six"
        )


class TestEmbedder:
    """Google AI embedding wrapper."""

    def teardown_method(self):
        reset_embedder()

    def test_defaults_come_from_settings(self):
        from app.config import settings

        embedder = Embedder()
        assert embedder.model == settings.EMBEDDING_MODEL
        assert embedder.dimension == settings.EMBEDDING_DIMENSION

    def test_explicit_overrides_win(self):
        embedder = Embedder(api_key="k", model="custom-model", dimension=256, batch_size=4)
        assert embedder.model == "custom-model"
        assert embedder.dimension == 256
        assert embedder.batch_size == 4

    def test_get_embedder_is_cached(self):
        assert get_embedder() is get_embedder()

    def test_missing_api_key_raises(self):
        embedder = Embedder(api_key=None)
        embedder.api_key = None
        with pytest.raises(EmbeddingError, match="GOOGLE_API_KEY"):
            embedder._client("RETRIEVAL_DOCUMENT")

    async def test_empty_input_short_circuits(self):
        embedder = Embedder(api_key="k")
        assert await embedder.aembed([]) == []

    async def test_empty_query_raises(self):
        embedder = Embedder(api_key="k")
        with pytest.raises(EmbeddingError, match="empty query"):
            await embedder.aembed_query("   ")

    async def test_batching_splits_requests(self, monkeypatch):
        """A 5-item request with batch_size=2 must issue 3 calls."""
        embedder = Embedder(api_key="k", dimension=4, batch_size=2)
        batches: list[int] = []

        async def _fake_batch(texts, task_type):
            batches.append(len(texts))
            return [[0.1] * 4 for _ in texts]

        monkeypatch.setattr(embedder, "_embed_batch", _fake_batch)

        result = await embedder.aembed(["a", "b", "c", "d", "e"])
        assert len(result) == 5
        assert batches == [2, 2, 1]

    async def test_dimension_mismatch_is_caught(self, monkeypatch):
        """A wrong-width vector must fail here, not inside pgvector."""
        embedder = Embedder(api_key="k", dimension=1024)

        async def _wrong_width(texts, task_type):
            return [[0.1] * 768 for _ in texts]

        monkeypatch.setattr(embedder, "_embed_batch", _wrong_width)

        with pytest.raises(EmbeddingError, match="dimension mismatch"):
            await embedder.aembed(["hello"])

    async def test_documents_helper_reads_chunk_text(self, monkeypatch):
        embedder = Embedder(api_key="k", dimension=3)
        seen: list[str] = []

        async def _fake_batch(texts, task_type):
            seen.extend(texts)
            return [[0.1, 0.2, 0.3] for _ in texts]

        monkeypatch.setattr(embedder, "_embed_batch", _fake_batch)

        chunks = [Chunk(text="alpha", metadata={}), Chunk(text="beta", metadata={})]
        result = await embedder.aembed_documents(chunks)
        assert seen == ["alpha", "beta"]
        assert len(result) == 2


class TestPolicyRetriever:
    """pgvector retrieval, ranking and thresholds."""

    def teardown_method(self):
        reset_retriever()

    def test_defaults_come_from_settings(self):
        from app.config import settings

        retriever = PolicyRetriever()
        assert retriever.top_k == settings.VECTOR_TOP_K
        assert retriever.final_k == settings.VECTOR_FINAL_K
        assert retriever.similarity_threshold == settings.VECTOR_SIMILARITY_THRESHOLD

    def test_explicit_overrides_win(self):
        retriever = PolicyRetriever(top_k=5, final_k=2, similarity_threshold=0.8)
        assert (retriever.top_k, retriever.final_k, retriever.similarity_threshold) == (
            5,
            2,
            0.8,
        )

    def test_get_retriever_is_cached(self):
        assert get_retriever() is get_retriever()

    def test_query_text_uses_classification_reasoning(self):
        query = PolicyRetriever.build_query_text(
            "User posted dehumanising content targeting immigrants",
            AbuseCategory.HATE_SPEECH,
        )
        assert "hate speech" in query.lower()
        assert "immigrants" in query.lower()

    def test_query_text_survives_empty_reasoning(self):
        query = PolicyRetriever.build_query_text("", AbuseCategory.FRAUD_SCAM)
        assert "fraud scam" in query.lower()

    def test_category_filter_is_applied(self):
        retriever = PolicyRetriever()
        with_category = retriever._build_retrieval_query(AbuseCategory.HATE_SPEECH)
        without = retriever._build_retrieval_query(None)
        assert "AND (pd.category" in with_category
        assert "AND (pd.category" not in without
        # Both must still scope to active documents only.
        assert "pd.is_active = true" in with_category
        assert "pd.is_active = true" in without

    async def test_embedding_failure_becomes_rag_error(self, monkeypatch, db_session):
        from app.rag import embedder as embedder_module

        class _Broken:
            async def aembed_query(self, text):
                raise EmbeddingError("provider down")

        monkeypatch.setattr(embedder_module, "get_embedder", lambda: _Broken())
        monkeypatch.setattr("app.rag.retriever.get_embedder", lambda: _Broken(), raising=True)

        with pytest.raises(RAGError) as exc:
            await PolicyRetriever().retrieve(db_session, "some query")
        assert exc.value.operation == "embed"

    async def test_results_are_filtered_and_capped(self, monkeypatch):
        """Below-threshold rows are dropped and the result is capped at final_k."""
        retriever = PolicyRetriever(top_k=10, final_k=2, similarity_threshold=0.65)

        monkeypatch.setattr("app.rag.retriever.get_embedder", lambda: _StubEmbedder(), raising=True)

        rows = [
            _row("11111111-1111-1111-1111-111111111111", 0.95, "hate_speech"),
            _row("22222222-2222-2222-2222-222222222222", 0.80, None),
            _row("33333333-3333-3333-3333-333333333333", 0.72, "hate_speech"),
            _row("44444444-4444-4444-4444-444444444444", 0.40, "hate_speech"),
        ]
        session = _StubSession(rows)

        results = await retriever.retrieve(session, "query", category=AbuseCategory.HATE_SPEECH)

        assert len(results) == 2
        assert all(r.similarity_score >= 0.65 for r in results)
        assert results[0].similarity_score == 0.95

    async def test_category_chunks_outrank_generic_ones(self, monkeypatch):
        """At near-equal similarity the category-specific policy must win."""
        retriever = PolicyRetriever(top_k=10, final_k=1, similarity_threshold=0.6)
        monkeypatch.setattr("app.rag.retriever.get_embedder", lambda: _StubEmbedder(), raising=True)

        rows = [
            _row("11111111-1111-1111-1111-111111111111", 0.81, None, "Community Guidelines"),
            _row("22222222-2222-2222-2222-222222222222", 0.80, "hate_speech", "Hate Speech Policy"),
        ]
        results = await retriever.retrieve(
            _StubSession(rows), "query", category=AbuseCategory.HATE_SPEECH
        )
        assert results[0].policy_name == "Hate Speech Policy"

    async def test_no_matches_returns_empty_list(self, monkeypatch):
        """An ungrounded result is valid; retrieval must not raise."""
        retriever = PolicyRetriever(similarity_threshold=0.9)
        monkeypatch.setattr("app.rag.retriever.get_embedder", lambda: _StubEmbedder(), raising=True)
        rows = [_row("11111111-1111-1111-1111-111111111111", 0.2, None)]
        assert await retriever.retrieve(_StubSession(rows), "query") == []


# ---------------------------------------------------------------------------
# Test doubles
# ---------------------------------------------------------------------------
class _StubEmbedder:
    async def aembed_query(self, text):
        return [0.1] * 8


def _row(chunk_id, similarity, category, policy_name="Policy"):
    return {
        "chunk_id": chunk_id,
        "chunk_text": f"Policy text for {chunk_id}",
        "chunk_metadata": {"section_header": "## Rules"},
        "policy_name": policy_name,
        "policy_category": category,
        "similarity": similarity,
    }


class _StubSession:
    """Minimal AsyncSession stand-in returning canned mapping rows."""

    def __init__(self, rows):
        self._rows = rows

    async def execute(self, *args, **kwargs):
        rows = self._rows

        class _Result:
            def mappings(self):
                class _Mappings:
                    def all(inner_self):  # noqa: N805
                        return rows

                return _Mappings()

        return _Result()


class TestErrorTruncation:
    """Database errors must not flood the logs with embedding vectors."""

    def test_long_messages_are_truncated(self):
        from app.rag.retriever import _MAX_ERROR_CHARS, _brief

        # A driver error echoing a 1024-dimension bound parameter.
        vector = ", ".join(str(i / 1000) for i in range(1024))
        exc = Exception(f"syntax error near '<=>' [parameters: ('[{vector}]',)]")

        assert len(str(exc)) > 5_000
        brief = _brief(exc)
        assert len(brief) <= _MAX_ERROR_CHARS + 20
        assert "truncated" in brief

    def test_short_messages_pass_through(self):
        from app.rag.retriever import _brief

        assert _brief(Exception("connection refused")) == "connection refused"

    def test_only_the_first_line_is_kept(self):
        from app.rag.retriever import _brief

        assert _brief(Exception("failed\n[SQL: SELECT ...]\n[parameters: ...]")) == "failed"
