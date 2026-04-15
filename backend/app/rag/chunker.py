"""Policy document chunking strategy.

Uses section-aware chunking with overlap to preserve semantic boundaries.
"""

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from app.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class Chunk:
    """A single document chunk."""
    text: str
    metadata: Dict


class PolicyChunker:
    """Chunk policy documents for embedding and retrieval."""
    
    def __init__(
        self,
        max_chunk_size: int = 1000,
        overlap_tokens: int = 100,
    ) -> None:
        """
        Initialize the chunker.
        
        Args:
            max_chunk_size: Maximum tokens per chunk (approximate)
            overlap_tokens: Number of tokens to overlap between chunks
        """
        self.max_chunk_size = max_chunk_size
        self.overlap_tokens = overlap_tokens
        # Approximate tokens per word
        self.tokens_per_word = 1.3
    
    def _estimate_tokens(self, text: str) -> int:
        """Estimate token count from word count."""
        word_count = len(text.split())
        return int(word_count * self.tokens_per_word)
    
    def _parse_sections(self, text: str) -> List[Tuple[str, str]]:
        """
        Parse markdown document into sections.
        
        Returns:
            List of (section_header, section_content) tuples
        """
        # Split by headers (## or ###)
        pattern = r'^(#{2,3}\s+.+)$'
        parts = re.split(pattern, text, flags=re.MULTILINE)
        
        sections = []
        current_header = "Introduction"
        current_content = []
        
        for part in parts:
            if re.match(pattern, part):
                # Save previous section
                if current_content:
                    sections.append((
                        current_header,
                        '\n'.join(current_content).strip()
                    ))
                # Start new section
                current_header = part.strip()
                current_content = []
            else:
                current_content.append(part)
        
        # Add final section
        if current_content:
            sections.append((
                current_header,
                '\n'.join(current_content).strip()
            ))
        
        return sections
    
    def _split_at_boundaries(
        self,
        text: str,
        max_tokens: int,
    ) -> List[str]:
        """
        Split text at paragraph boundaries to stay under max_tokens.
        
        Returns:
            List of text segments
        """
        if self._estimate_tokens(text) <= max_tokens:
            return [text]
        
        paragraphs = text.split('\n\n')
        segments = []
        current_segment = []
        current_tokens = 0
        
        for paragraph in paragraphs:
            para_tokens = self._estimate_tokens(paragraph)
            
            if current_tokens + para_tokens > max_tokens and current_segment:
                # Save current segment
                segments.append('\n\n'.join(current_segment))
                # Start new segment with overlap
                # Include last 1-2 paragraphs for context
                overlap_count = min(2, len(current_segment))
                current_segment = current_segment[-overlap_count:] + [paragraph]
                current_tokens = sum(
                    self._estimate_tokens(p)
                    for p in current_segment
                )
            else:
                current_segment.append(paragraph)
                current_tokens += para_tokens
        
        # Add final segment
        if current_segment:
            segments.append('\n\n'.join(current_segment))
        
        return segments
    
    def chunk_document(
        self,
        document_name: str,
        document_text: str,
        category: Optional[str] = None,
    ) -> List[Chunk]:
        """
        Chunk a policy document.
        
        Strategy:
        1. Parse by headers to respect semantic boundaries
        2. If section exceeds max_chunk_size, split at paragraph boundaries
        3. Add 100-token overlap between consecutive chunks from same section
        
        Args:
            document_name: Name of the document
            document_text: Full document text
            category: Abuse category this policy covers (optional)
            
        Returns:
            List of Chunk objects
        """
        sections = self._parse_sections(document_text)
        chunks = []
        global_index = 0
        
        for section_header, section_content in sections:
            section_tokens = self._estimate_tokens(section_content)
            
            if section_tokens <= self.max_chunk_size:
                # Section fits in one chunk
                chunk_text = f"{section_header}\n\n{section_content}"
                chunks.append(Chunk(
                    text=chunk_text,
                    metadata={
                        "document_name": document_name,
                        "section_header": section_header,
                        "category": category,
                        "chunk_index": global_index,
                    }
                ))
                global_index += 1
            else:
                # Split section at paragraph boundaries
                segments = self._split_at_boundaries(
                    section_content,
                    self.max_chunk_size - self._estimate_tokens(section_header) - 10,  # Account for header
                )
                
                for i, segment in enumerate(segments):
                    # Add section header to each chunk for context
                    chunk_text = f"{section_header}\n\n{segment}"
                    chunks.append(Chunk(
                        text=chunk_text,
                        metadata={
                            "document_name": document_name,
                            "section_header": section_header,
                            "category": category,
                            "chunk_index": global_index,
                            "segment_index": i,
                            "total_segments": len(segments),
                        }
                    ))
                    global_index += 1
        
        # Update total chunks in metadata
        for chunk in chunks:
            chunk.metadata["total_chunks"] = len(chunks)
        
        logger.info(
            "Document chunked",
            document=document_name,
            sections=len(sections),
            chunks=len(chunks),
        )
        
        return chunks


def chunk_policy_document(
    document_name: str,
    document_text: str,
    category: Optional[str] = None,
) -> List[Chunk]:
    """Convenience function to chunk a policy document."""
    chunker = PolicyChunker()
    return chunker.chunk_document(document_name, document_text, category)
