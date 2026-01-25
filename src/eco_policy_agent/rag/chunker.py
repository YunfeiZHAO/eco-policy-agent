"""
Hierarchical document chunking for RAG systems.

This module implements a chunking strategy that respects document structure
while maintaining semantic coherence for better retrieval performance.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List

from eco_policy_agent.utils.pdf_parser import DocumentSection, ParsedDocument


class ChunkingStrategy(Enum):
    """Different chunking strategies for documents."""

    HIERARCHICAL = "hierarchical"  # Use document structure (sections, subsections)
    FIXED_SIZE = "fixed_size"  # Fixed-size chunks with overlap
    SEMANTIC = "semantic"  # Sentence-based with semantic awareness
    HYBRID = "hybrid"  # Combine multiple strategies


@dataclass
class DocumentChunk:
    """Represents a chunk of a document ready for embedding."""

    chunk_id: str
    content: str
    metadata: dict[str, Any]
    section_path: list[str]  # Hierarchical path to this chunk
    parent_section: str


class DocumentChunker:
    """
    Splits documents into chunks while preserving structure and semantics.

    Chunking Strategy:
    - Primary: Hierarchical - respects document sections
    - Fallback: Fixed-size with overlap for unstructured content
    - Preserves context by including section headers
    - Maintains parent-child relationships for hierarchical retrieval

    Parameters (with rationale):
    - chunk_size: 512 tokens (approx 400 words)
      * Rationale: Balance between specificity and context
      * Large enough to contain complete thoughts
      * Small enough for precise retrieval
      * Optimal for most embedding models

    - chunk_overlap: 50 tokens (approx 38 words)
      * Rationale: Maintain context across chunk boundaries
      * Prevents cutting off important information
      * Helps with edge cases where concepts span chunks

    - min_chunk_size: 100 tokens
      * Rationale: Avoid too-small chunks that lack context
      * Filter out noise like page numbers, headers
    """

    def __init__(
        self,
        strategy: ChunkingStrategy = ChunkingStrategy.HIERARCHICAL,
        chunk_size: int = 512,
        chunk_overlap: int = 50,
        min_chunk_size: int = 100,
    ):
        """
        Initialize the document chunker.

        Args:
            strategy: Chunking strategy to use
            chunk_size: Target chunk size in tokens
            chunk_overlap: Overlap between chunks in tokens
            min_chunk_size: Minimum chunk size in tokens
        """
        self.strategy = strategy
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.min_chunk_size = min_chunk_size

    def chunk_document(self, document: ParsedDocument) -> list[DocumentChunk]:
        """
        Split a document into chunks based on the configured strategy.

        Args:
            document: Parsed document to chunk

        Returns:
            List of DocumentChunk objects
        """
        if self.strategy == ChunkingStrategy.HIERARCHICAL:
            return self._chunk_hierarchical(document)
        elif self.strategy == ChunkingStrategy.FIXED_SIZE:
            return self._chunk_fixed_size(document)
        elif self.strategy == ChunkingStrategy.SEMANTIC:
            return self._chunk_semantic(document)
        elif self.strategy == ChunkingStrategy.HYBRID:
            return self._chunk_hybrid(document)
        else:
            raise ValueError(f"Unknown chunking strategy: {self.strategy}")

    def _chunk_hierarchical(self, document: ParsedDocument) -> list[DocumentChunk]:
        """
        Chunk document preserving hierarchical structure.

        Strategy:
        1. Use document sections as natural boundaries
        2. If sections are too large, split them further
        3. If sections are too small, merge with siblings
        4. Include section path for context

        Args:
            document: Parsed document

        Returns:
            List of DocumentChunk objects
        """
        chunks = []
        chunk_id = 0

        for section in document.sections:
            # Get the section content
            content = section.content

            # Skip empty or very small sections
            if len(content.split()) < self.min_chunk_size // 4:
                continue

            # If section is small enough, keep it as is
            if len(content.split()) <= self.chunk_size:
                chunk = DocumentChunk(
                    chunk_id=f"{document.source_path}_{chunk_id}",
                    content=self._add_section_context(section, content),
                    metadata={
                        "source": document.source_path,
                        "section_title": section.title,
                        "section_level": section.level,
                        "page_num": section.page_num,
                        "chunk_type": "section",
                        "word_count": len(content.split()),
                    },
                    section_path=self._get_section_path(document, section),
                    parent_section=section.title
                )
                chunks.append(chunk)
                chunk_id += 1
            else:
                # Section is too large, need to split
                sub_chunks = self._split_large_section(
                    document, section, chunk_id
                )
                chunks.extend(sub_chunks)
                chunk_id += len(sub_chunks)

        return chunks

    def _chunk_fixed_size(self, document: ParsedDocument) -> list[DocumentChunk]:
        """
        Chunk document into fixed-size pieces with overlap.

        Args:
            document: Parsed document

        Returns:
            List of DocumentChunk objects
        """
        chunks = []
        words = document.full_text.split()
        chunk_id = 0

        # Calculate word counts from token limits (approximate 1 token = 0.75 words)
        target_words = int(self.chunk_size * 0.75)
        overlap_words = int(self.chunk_overlap * 0.75)

        for i in range(0, len(words), target_words - overlap_words):
            chunk_words = words[i:i + target_words]

            if len(chunk_words) < self.min_chunk_size // 4:
                continue

            content = " ".join(chunk_words)

            chunk = DocumentChunk(
                chunk_id=f"{document.source_path}_{chunk_id}",
                content=content,
                metadata={
                    "source": document.source_path,
                    "chunk_type": "fixed_size",
                    "word_count": len(chunk_words),
                    "start_index": i,
                    "end_index": i + len(chunk_words),
                },
                section_path=[],
                parent_section=document.title
            )
            chunks.append(chunk)
            chunk_id += 1

        return chunks

    def _chunk_semantic(self, document: ParsedDocument) -> list[DocumentChunk]:
        """
        Chunk document based on semantic boundaries (sentences/paragraphs).

        Args:
            document: Parsed document

        Returns:
            List of DocumentChunk objects
        """
        chunks: list[DocumentChunk] = []
        chunk_id = 0

        # Split into paragraphs
        paragraphs = document.full_text.split("\n\n")

        current_chunk: list[str] = []
        current_size = 0
        target_words = int(self.chunk_size * 0.75)

        for para in paragraphs:
            para_words = len(para.split())

            # Skip very short paragraphs
            if para_words < self.min_chunk_size // 10:
                continue

            # If paragraph is very long, split it
            if para_words > target_words:
                if current_chunk:
                    content = "\n\n".join(current_chunk)
                    chunks.append(self._create_semantic_chunk(
                        document, content, chunk_id, current_size
                    ))
                    chunk_id += 1
                    current_chunk = []
                    current_size = 0

                # Split the long paragraph
                sentences = para.split(". ")
                current_sentence_chunk: list[str] = []
                current_sentence_size = 0

                for sentence in sentences:
                    sentence_words = len(sentence.split())
                    if current_sentence_size + sentence_words > target_words:
                        if current_sentence_chunk:
                            content = ". ".join(current_sentence_chunk)
                            chunks.append(self._create_semantic_chunk(
                                document, content, chunk_id, current_sentence_size
                            ))
                            chunk_id += 1
                        current_sentence_chunk = [sentence]
                        current_sentence_size = sentence_words
                    else:
                        current_sentence_chunk.append(sentence)
                        current_sentence_size += sentence_words

                if current_sentence_chunk:
                    content = ". ".join(current_sentence_chunk)
                    chunks.append(self._create_semantic_chunk(
                        document, content, chunk_id, current_sentence_size
                    ))
                    chunk_id += 1
            else:
                # Check if we need to start a new chunk
                if current_size + para_words > target_words and current_chunk:
                    content = "\n\n".join(current_chunk)
                    chunks.append(self._create_semantic_chunk(
                        document, content, chunk_id, current_size
                    ))
                    chunk_id += 1
                    current_chunk = []
                    current_size = 0

                current_chunk.append(para)
                current_size += para_words

        # Don't forget the last chunk
        if current_chunk:
            content = "\n\n".join(current_chunk)
            chunks.append(self._create_semantic_chunk(
                document, content, chunk_id, current_size
            ))

        return chunks

    def _chunk_hybrid(self, document: ParsedDocument) -> list[DocumentChunk]:
        """
        Combine hierarchical and semantic chunking.

        Strategy:
        1. Use hierarchical structure when available
        2. Fall back to semantic chunking for large sections
        3. Preserve section context in all chunks

        Args:
            document: Parsed document

        Returns:
            List of DocumentChunk objects
        """
        if document.sections:
            # Use hierarchical for structured parts
            return self._chunk_hierarchical(document)
        else:
            # Fall back to semantic for unstructured
            return self._chunk_semantic(document)

    def _split_large_section(
        self,
        document: ParsedDocument,
        section: DocumentSection,
        start_chunk_id: int,
    ) -> list[DocumentChunk]:
        """
        Split a large section into smaller chunks.

        Args:
            document: Source document
            section: Section to split
            start_chunk_id: Starting chunk ID

        Returns:
            List of DocumentChunk objects
        """
        chunks: list[DocumentChunk] = []
        paragraphs = section.content.split("\n\n")

        current_chunk: list[str] = []
        current_size = 0
        target_words = int(self.chunk_size * 0.75)
        chunk_id = start_chunk_id

        for para in paragraphs:
            para_words = len(para.split())

            if current_size + para_words > target_words and current_chunk:
                # Save current chunk
                content = "\n\n".join(current_chunk)
                chunks.append(DocumentChunk(
                    chunk_id=f"{document.source_path}_{chunk_id}",
                    content=self._add_section_context(section, content),
                    metadata={
                        "source": document.source_path,
                        "section_title": section.title,
                        "section_level": section.level,
                        "page_num": section.page_num,
                        "chunk_type": "section_split",
                        "word_count": current_size,
                    },
                    section_path=self._get_section_path(document, section),
                    parent_section=section.title
                ))
                chunk_id += 1
                current_chunk = []
                current_size = 0

            current_chunk.append(para)
            current_size += para_words

        # Last chunk
        if current_chunk:
            content = "\n\n".join(current_chunk)
            chunks.append(DocumentChunk(
                chunk_id=f"{document.source_path}_{chunk_id}",
                content=self._add_section_context(section, content),
                metadata={
                    "source": document.source_path,
                    "section_title": section.title,
                    "section_level": section.level,
                    "page_num": section.page_num,
                    "chunk_type": "section_split",
                    "word_count": current_size,
                },
                section_path=self._get_section_path(document, section),
                parent_section=section.title
            ))

        return chunks

    def _add_section_context(
        self, section: DocumentSection, content: str
    ) -> str:
        """Add section title as context to the content."""
        return f"Section: {section.title}\n\n{content}"

    def _get_section_path(
        self, document: ParsedDocument, section: DocumentSection
    ) -> list[str]:
        """
        Get the hierarchical path to a section.

        Args:
            document: Source document
            section: Target section

        Returns:
            List of section titles from root to target
        """
        # Build section hierarchy
        path = [document.title]

        # Find parent sections
        for s in document.sections:
            if s.level < section.level:
                path.append(s.title)
            if s == section:
                break

        return path

    def _create_semantic_chunk(
        self,
        document: ParsedDocument,
        content: str,
        chunk_id: int,
        word_count: int,
    ) -> DocumentChunk:
        """Create a semantic chunk with appropriate metadata."""
        return DocumentChunk(
            chunk_id=f"{document.source_path}_{chunk_id}",
            content=content,
            metadata={
                "source": document.source_path,
                "chunk_type": "semantic",
                "word_count": word_count,
            },
            section_path=[document.title],
            parent_section=document.title
        )
