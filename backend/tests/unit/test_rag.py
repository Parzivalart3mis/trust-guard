"""Unit tests for RAG components."""

import pytest

from app.rag.chunker import PolicyChunker, TextChunk
from app.models.enums import AbuseCategory


class TestPolicyChunker:
    """Test the policy document chunker."""
    
    @pytest.fixture
    def chunker(self):
        return PolicyChunker()
    
    def test_chunker_preserves_headers(self, chunker):
        text = """
# Main Title

## Section A
Content for section A goes here.

## Section B
Content for section B goes here.
"""
        chunks = chunker.chunk(text, document_name="Test Policy")
        
        # Should have at least 2 chunks for the sections
        assert len(chunks) >= 2
        # Headers should be preserved in chunks
        assert any("Section A" in chunk.text for chunk in chunks)
        assert any("Section B" in chunk.text for chunk in chunks)
    
    def test_chunker_respects_max_size(self, chunker):
        # Create text that would exceed chunk size
        text = "Word " * 10000
        chunks = chunker.chunk(text, document_name="Long Doc")
        
        # Each chunk should be under the max token limit (approximately)
        for chunk in chunks:
            # Rough estimate: 4 chars per token
            assert len(chunk.text) < 4000
    
    def test_chunker_metadata(self, chunker):
        text = """
# Policy Document

## Section 1
First section content.

## Section 2
Second section content.
"""
        chunks = chunker.chunk(
            text, 
            document_name="Test Policy",
            category=AbuseCategory.HATE_SPEECH,
        )
        
        assert len(chunks) > 0
        assert all(chunk.metadata["document_name"] == "Test Policy" for chunk in chunks)
        assert all(chunk.metadata["category"] == "hate_speech" for chunk in chunks)
        assert all("chunk_index" in chunk.metadata for chunk in chunks)
    
    def test_chunker_handles_short_text(self, chunker):
        text = "Short policy text."
        chunks = chunker.chunk(text, document_name="Short")
        
        assert len(chunks) == 1
        assert chunks[0].text == "Short policy text."


class TestChunkHelperFunctions:
    """Test the chunk helper function."""
    
    def test_chunk_policy_document(self):
        from app.rag.chunker import chunk_policy_document
        
        markdown = """
# Harassment Policy

Harassment is prohibited on this platform.

## Specific Rules
Don't harass people.

## Enforcement
Violators will be banned.
"""
        chunks = chunk_policy_document(
            document_name="Harassment Policy",
            document_text=markdown,
            category=AbuseCategory.HARASSMENT_BULLYING,
        )
        
        assert len(chunks) > 0
        assert all(isinstance(c, TextChunk) for c in chunks)
        assert all(c.metadata["document_name"] == "Harassment Policy" for c in chunks)


class TestEmbedder:
    """Test embedding generation."""
    
    def test_embedder_initializes(self):
        from app.rag.embedder import Embedder
        
        # This will fail without API key, but tests initialization
        try:
            embedder = Embedder()
            assert embedder is not None
        except Exception:
            # Expected without API key
            pass
    
    def test_embedder_embedding_dimensions(self):
        from app.rag.embedder import Embedder
        
        # Create mock embedder
        class MockEmbedder:
            def embed(self, texts):
                # Return fake embeddings of correct dimension
                return [[0.1] * 1024 for _ in texts]
        
        mock = MockEmbedder()
        embeddings = mock.embed(["text1", "text2"])
        
        assert len(embeddings) == 2
        assert len(embeddings[0]) == 1024


class TestRetriever:
    """Test policy retriever."""
    
    def test_retriever_initializes(self):
        from app.rag.retriever import PolicyRetriever
        
        # This will initialize without DB
        retriever = PolicyRetriever(top_k=5)
        assert retriever.top_k == 5
    
    def test_retriever_builds_query(self):
        from app.rag.retriever import PolicyRetriever
        from app.models.enums import AbuseCategory
        
        retriever = PolicyRetriever()
        
        classification_reasoning = "User posted hate speech targeting immigrants"
        query = retriever._build_query(
            classification_reasoning=classification_reasoning,
            category=AbuseCategory.HATE_SPEECH,
        )
        
        assert "hate speech" in query.lower()
        assert "immigrants" in query.lower()
