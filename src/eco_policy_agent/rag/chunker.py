"""
Document chunking built on LangChain text splitters.

Input is a ``List[Document]`` — the output of ``PDFParser.parse()`` — and
output is a ``List[DocumentChunk]`` ready for embedding and vector storage.

Each chunking strategy feeds the section Documents into a LangChain
text splitter so downstream code can plug directly into LangChain RAG chains.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List

from langchain_core.documents import Document
from langchain_text_splitters import CharacterTextSplitter, RecursiveCharacterTextSplitter


class ChunkingStrategy(Enum):
    HIERARCHICAL = "hierarchical"
    FIXED_SIZE = "fixed_size"
    SEMANTIC = "semantic"
    HYBRID = "hybrid"


@dataclass
class DocumentChunk:
    chunk_id: str
    content: str
    metadata: Dict[str, Any]
    section_path: List[str]
    parent_section: str


class DocumentChunker:
    """Chunk a list of LangChain Documents using the selected strategy.

    Input comes directly from ``PDFParser.parse()``::

        sections = PDFParser().parse("agreement.pdf")   # List[Document]
        chunks   = DocumentChunker().chunk_document(sections)
    """

    def __init__(
        self,
        strategy: ChunkingStrategy = ChunkingStrategy.HIERARCHICAL,
        chunk_size: int = 512,
        chunk_overlap: int = 50,
        min_chunk_size: int = 100,
    ) -> None:
        self.strategy = strategy
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.min_chunk_size = min_chunk_size

    def chunk_document(self, documents: List[Document]) -> List[DocumentChunk]:
        """Split *documents* into smaller chunks using the configured strategy.

        Args:
            documents: Section-level Documents from ``PDFParser.parse()``.

        Returns:
            List of ``DocumentChunk`` objects ready for embedding.
        """
        if not documents:
            return []

        source = documents[0].metadata.get("source", "unknown")

        if self.strategy == ChunkingStrategy.FIXED_SIZE:
            input_docs = self._merge_to_full_doc(documents)
            splitter = CharacterTextSplitter(
                chunk_size=int(self.chunk_size * 4),  # rough word-to-char ratio
                chunk_overlap=int(self.chunk_overlap * 4),
                separator=" ",
                keep_separator=False,
            )
        elif self.strategy == ChunkingStrategy.SEMANTIC:
            input_docs = self._merge_to_full_doc(documents)
            splitter = RecursiveCharacterTextSplitter(
                chunk_size=self.chunk_size,
                chunk_overlap=self.chunk_overlap,
                separators=["\n\n", "\n", ". ", " "],
            )
        else:  # HIERARCHICAL and HYBRID
            input_docs = self._filter_sections(documents)
            splitter = RecursiveCharacterTextSplitter(
                chunk_size=self.chunk_size,
                chunk_overlap=self.chunk_overlap,
                separators=["\n\n", "\n", ". ", " "],
            )

        splits = splitter.split_documents(input_docs)
        return self._to_chunks(splits, source)

    # ── helpers ───────────────────────────────────────────────────────

    def _filter_sections(self, documents: List[Document]) -> List[Document]:
        """Drop sections that are too short; fall back to full merge if empty."""
        min_words = max(1, self.min_chunk_size // 4)
        filtered = []
        for doc in documents:
            content = doc.page_content.strip()
            if len(content.split()) < min_words:
                continue
            meta = {
                **doc.metadata,
                "word_count": len(content.split()),
                "section_path": [doc.metadata.get("section_title", "")],
                "parent_section": doc.metadata.get("section_title", ""),
            }
            filtered.append(Document(page_content=content, metadata=meta))
        return filtered or self._merge_to_full_doc(documents)

    def _merge_to_full_doc(self, documents: List[Document]) -> List[Document]:
        """Merge all section Documents into a single full-text Document."""
        if not documents:
            return []
        full_text = "\n\n".join(d.page_content for d in documents if d.page_content.strip())
        first_meta = documents[0].metadata
        source = first_meta.get("source", "")
        title = first_meta.get("document_title", first_meta.get("section_title", ""))
        return [
            Document(
                page_content=full_text,
                metadata={
                    "source": source,
                    "section_title": title,
                    "document_title": title,
                    "section_level": 0,
                    "page_num": 1,
                    "chunk_type": "document",
                    "word_count": len(full_text.split()),
                    "section_path": [title],
                    "parent_section": title,
                },
            )
        ]

    def _to_chunks(self, docs: List[Document], source: str) -> List[DocumentChunk]:
        chunks: List[DocumentChunk] = []
        prefix = Path(source).stem or "doc"

        for idx, doc in enumerate(docs):
            content = doc.page_content.strip()
            if not content:
                continue

            meta = dict(doc.metadata)
            meta.setdefault("source", source)
            meta.setdefault("chunk_type", "split")
            meta.setdefault("word_count", len(content.split()))

            section_path = meta.get("section_path", [])
            parent_section = meta.get("parent_section", meta.get("section_title", ""))

            chunks.append(
                DocumentChunk(
                    chunk_id=f"{prefix}::chunk-{idx}",
                    content=content,
                    metadata=meta,
                    section_path=section_path if isinstance(section_path, list) else [section_path],
                    parent_section=parent_section,
                )
            )

        return chunks
