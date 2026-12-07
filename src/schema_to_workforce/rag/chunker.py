"""
Document chunking built on LangChain text splitters.

Input is a ``list[Document]`` — the output of ``PDFParser.parse()`` — and
output is a ``list[DocumentChunk]`` ready for embedding and vector storage.

Each chunking strategy feeds the section Documents into a LangChain
text splitter so downstream code can plug directly into LangChain RAG chains.
"""

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from schema_to_workforce.rag.chunk_coverage import (
    PREPROCESSING_VERSION, ChunkCoverageError, audit_chunks, fragment_spans, prepare_sections, shift_parts,
)
from schema_to_workforce.rag.evidence_scope import attach_chunk_locations


class ChunkingStrategy(Enum):
    HIERARCHICAL = "hierarchical"
    FIXED_SIZE = "fixed_size"
    SEMANTIC = "semantic"
    HYBRID = "hybrid"


@dataclass
class DocumentChunk:
    chunk_id: str
    content: str
    metadata: dict[str, Any]
    section_path: list[str]
    parent_section: str


@dataclass
class _SectionNode:
    title: str
    level: int
    content: str
    metadata: dict[str, Any]
    children: list["_SectionNode"]


class DocumentChunker:
    """Chunk a list of LangChain Documents using the selected strategy.

    Input comes directly from ``PDFParser.parse()``::

        sections = PDFParser().parse("agreement.pdf")   # list[Document]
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
        self.coverage_reports: dict[str, dict] = {}

    def chunk_document(self, documents: list[Document]) -> list[DocumentChunk]:
        """Split *documents* into smaller chunks using the configured strategy.

        Args:
            documents: Section-level Documents from ``PDFParser.parse()``.

        Returns:
            List of ``DocumentChunk`` objects ready for embedding.
        """
        if not documents:
            return []

        prepared = prepare_sections(documents)
        chunks = self._chunk_prepared(prepared)
        attach_chunk_locations(chunks, prepared)
        for chunk in chunks:
            chunk.metadata["preprocessing_version"] = PREPROCESSING_VERSION
        report = audit_chunks(prepared, chunks)
        source = documents[0].metadata.get("source", "unknown")
        self.coverage_reports[str(source)] = report
        if not report["complete"]:
            details = report["missing_spans"][:3] or report["errors"][:3]
            raise ChunkCoverageError(f"Chunk coverage failed: {details or 'No extracted text'}. No embedding was performed.")
        return chunks

    def _chunk_prepared(self, documents: list[Document]) -> list[DocumentChunk]:
        if not documents:
            return []

        source = documents[0].metadata.get("source", "unknown")

        if self.strategy == ChunkingStrategy.HIERARCHICAL:
            return self._chunk_hierarchical(documents, source)

        if self.strategy == ChunkingStrategy.FIXED_SIZE:
            return self._chunk_fixed_size(documents, source)
        elif self.strategy == ChunkingStrategy.SEMANTIC:
            input_docs = self._merge_to_full_doc(documents)
            splitter = RecursiveCharacterTextSplitter(
                chunk_size=self.chunk_size,
                chunk_overlap=self.chunk_overlap,
                add_start_index=True,
                separators=["\n\n", "\n", ". ", " "],
            )
        else:  # HYBRID: section-aware recursive splitting
            input_docs = self._filter_sections(documents)
            splitter = RecursiveCharacterTextSplitter(
                chunk_size=self.chunk_size,
                chunk_overlap=self.chunk_overlap,
                add_start_index=True,
                separators=["\n\n", "\n", ". ", " "],
            )

        splits = splitter.split_documents(input_docs)
        for doc in splits:
            doc.metadata["source_spans"] = fragment_spans(doc.metadata.pop("_coverage_parts", []),
                doc.metadata.get("start_index", -1), len(doc.page_content))
        if self.strategy == ChunkingStrategy.HYBRID:
            splits = self._apply_word_overlap(splits)
        return self._to_chunks(splits, source)

    # ── helpers ───────────────────────────────────────────────────────

    def _filter_sections(self, documents: list[Document]) -> list[Document]:
        """Preserve section-level evidence while enriching metadata."""
        filtered = []
        for doc in documents:
            content = doc.page_content.strip()
            if not content:
                continue
            meta = {
                **doc.metadata,
                "word_count": len(content.split()),
                "section_path": doc.metadata.get("section_path", [doc.metadata.get("section_title", "")]),
                "parent_section": doc.metadata.get("section_title", ""),
            }
            filtered.append(Document(page_content=content, metadata=meta))
        return filtered or self._merge_to_full_doc(documents)

    def _merge_to_full_doc(self, documents: list[Document]) -> list[Document]:
        """Merge all section Documents into a single full-text Document."""
        if not documents:
            return []
        full_text = "\n\n".join(d.page_content for d in documents if d.page_content.strip())
        parts = []
        offset = 0
        for d in documents:
            if d.page_content.strip():
                parts.extend(shift_parts(d.metadata.get("_coverage_parts", []), offset))
                offset += len(d.page_content) + 2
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
                    "_coverage_parts": parts,
                    "section_path": [title],
                    "parent_section": title,
                },
            )
        ]

    def _chunk_fixed_size(self, documents: list[Document], source: str) -> list[DocumentChunk]:
        """Split the full document into fixed-size character windows."""
        merged = self._merge_to_full_doc(documents)
        if not merged:
            return []

        doc = merged[0]
        text = doc.page_content.strip()
        if not text:
            return []

        window = max(1, int(self.chunk_size))
        overlap = min(max(0, int(self.chunk_overlap)), window - 1)
        step = window - overlap
        prefix = Path(source).stem or "doc"
        chunks: list[DocumentChunk] = []
        base_meta = {
            **dict(doc.metadata or {}),
            "source": source,
            "chunk_type": "fixed_size",
        }
        coverage_parts = base_meta.pop("_coverage_parts", [])
        section_path = base_meta.get("section_path", [])
        if not isinstance(section_path, list):
            section_path = [section_path]
        parent_section = base_meta.get("parent_section", base_meta.get("section_title", ""))

        for start in range(0, len(text), step):
            raw = text[start : start + window]
            content = raw.strip()
            if not content:
                continue
            meta = {
                **base_meta,
                "word_count": len(content.split()),
                "char_count": len(content),
                "fixed_start_char": start,
                "fixed_end_char": start + len(content),
                "fixed_window_chars": window,
                "fixed_overlap_chars": overlap,
                "source_spans": fragment_spans(coverage_parts, start + len(raw) - len(raw.lstrip()), len(content)),
            }
            chunks.append(
                DocumentChunk(
                    chunk_id=f"{prefix}::chunk-{len(chunks)}",
                    content=content,
                    metadata=meta,
                    section_path=section_path,
                    parent_section=parent_section,
                )
            )
            if start + window >= len(text):
                break

        return chunks

    def _chunk_hierarchical(self, documents: list[Document], source: str) -> list[DocumentChunk]:
        """Create chunks from the detected document hierarchy.

        The hierarchical strategy differs from fixed-size splitting in two ways:
        it first builds a section tree from ``section_level`` metadata, then emits
        chunks at section boundaries. A section is split by size only when that
        individual section is too large to fit in one chunk.
        """
        section_docs = self._filter_sections(documents)
        roots = self._build_section_tree(section_docs)
        chunks: list[DocumentChunk] = []
        prefix = Path(source).stem or "doc"

        for node in roots:
            self._append_hierarchical_chunks(node, [], chunks, prefix)

        return chunks

    def _build_section_tree(self, documents: list[Document]) -> list[_SectionNode]:
        root = _SectionNode(
            title="",
            level=-1,
            content="",
            metadata={},
            children=[],
        )
        stack: list[_SectionNode] = [root]

        for doc in documents:
            content = doc.page_content.strip()
            if not content:
                continue

            meta = dict(doc.metadata or {})
            level = self._metadata_level(meta)
            title = str(meta.get("section_title") or meta.get("document_title") or "Content").strip()
            node = _SectionNode(
                title=title,
                level=level,
                content=content,
                metadata=meta,
                children=[],
            )

            while stack and stack[-1].level >= level:
                stack.pop()

            parent = stack[-1] if stack else root
            parent.children.append(node)
            stack.append(node)

        return root.children

    @staticmethod
    def _metadata_level(metadata: dict[str, Any]) -> int:
        try:
            return int(metadata.get("section_level", 0))
        except (TypeError, ValueError):
            return 0

    def _append_hierarchical_chunks(
        self,
        node: _SectionNode,
        parent_path: list[str],
        chunks: list[DocumentChunk],
        prefix: str,
    ) -> None:
        title = node.title or "Content"
        section_path = [*parent_path, title]
        base_meta = {
            **node.metadata,
            "section_title": title,
            "section_path": section_path,
            "parent_section": parent_path[-1] if parent_path else title,
            "section_level": node.level,
            "chunk_type": "hierarchical_section",
        }
        section_text = self._section_text(title, node.content)
        parts = shift_parts(node.metadata.get("_coverage_parts", []), section_text.find(node.content))
        base_meta["_coverage_parts"] = parts
        child_summaries = [
            self._section_text(child.title, child.content)
            for child in node.children
            if child.content.strip()
        ]

        if (child_summaries and self._word_count(section_text) < self.min_chunk_size
                and not any(child.metadata.get("article_heading") for child in node.children)
                and all(not child.children for child in node.children)):
            merged = section_text
            merged_parts = list(parts)
            included_children = []
            for child, child_text in zip(node.children, child_summaries):
                candidate = f"{merged}\n\n{child_text}".strip()
                if len(candidate) > self.chunk_size:
                    break
                merged_parts.extend(shift_parts(child.metadata.get("_coverage_parts", []),
                    len(merged) + 2 + child_text.find(child.content)))
                merged = candidate
                included_children.append(child_text)
            if included_children:
                meta = {**base_meta, "contains_child_sections": True, "_coverage_parts": merged_parts}
                self._append_text_chunks(merged, meta, section_path, title, chunks, prefix)
                included_count = len(included_children)
                for child in node.children[included_count:]:
                    self._append_hierarchical_chunks(child, section_path, chunks, prefix)
                return

        self._append_text_chunks(section_text, base_meta, section_path, title, chunks, prefix)
        for child in node.children:
            self._append_hierarchical_chunks(child, section_path, chunks, prefix)

    def _append_text_chunks(
        self,
        text: str,
        metadata: dict[str, Any],
        section_path: list[str],
        parent_section: str,
        chunks: list[DocumentChunk],
        prefix: str,
    ) -> None:
        text = text.strip()
        if not text:
            return
        coverage_parts = metadata.get("_coverage_parts", [])
        clean_metadata = {k: v for k, v in metadata.items() if k != "_coverage_parts"}

        if len(text) <= self.chunk_size:
            split_docs = [Document(page_content=text, metadata={**clean_metadata, "start_index": 0})]
        else:
            splitter = RecursiveCharacterTextSplitter(
                chunk_size=self.chunk_size,
                chunk_overlap=self.chunk_overlap,
                add_start_index=True,
                separators=["\n\n", "\n", ". ", " "],
            )
            split_docs = splitter.split_documents([Document(page_content=text, metadata=clean_metadata)])

        for doc in split_docs:
            doc.metadata["source_spans"] = fragment_spans(coverage_parts,
                doc.metadata.get("start_index", -1), len(doc.page_content))

        split_docs = self._apply_word_overlap(split_docs)
        for split_index, doc in enumerate(split_docs):
            content = doc.page_content.strip()
            if not content:
                continue
            meta = dict(doc.metadata or {})
            content = self._section_text(str(meta.get("section_title", "")), content)
            meta["word_count"] = len(content.split())
            meta["hierarchical_chunk_index"] = split_index
            meta["hierarchical_chunk_count"] = len(split_docs)
            chunks.append(
                DocumentChunk(
                    chunk_id=f"{prefix}::chunk-{len(chunks)}",
                    content=content,
                    metadata=meta,
                    section_path=section_path,
                    parent_section=parent_section,
                )
            )

    @staticmethod
    def _section_text(title: str, content: str) -> str:
        content = content.strip()
        title = title.strip()
        if not title:
            return content
        if title.lower() in content[:200].lower():
            return content
        return f"{title}\n\n{content}".strip()

    @staticmethod
    def _word_count(text: str) -> int:
        return len(text.split())

    def _apply_word_overlap(self, docs: list[Document]) -> list[Document]:
        """Add explicit word-level overlap between adjacent chunks in the same section."""
        overlap_words = max(0, int(self.chunk_overlap))
        if overlap_words == 0 or len(docs) < 2:
            return docs

        overlapped: list[Document] = []
        previous_doc: Document | None = None
        for doc in docs:
            content = doc.page_content.strip()
            if not content:
                continue

            should_overlap = (
                previous_doc is not None
                and previous_doc.metadata.get("source") == doc.metadata.get("source")
                and previous_doc.metadata.get("section_title") == doc.metadata.get("section_title")
            )
            if should_overlap:
                previous_words = previous_doc.page_content.split()
                overlap = " ".join(previous_words[-overlap_words:])
                if overlap and not content.startswith(overlap):
                    content = f"{overlap}\n\n{content}"

            meta = dict(doc.metadata)
            meta["overlap_word_count"] = overlap_words if should_overlap else 0
            overlapped.append(Document(page_content=content, metadata=meta))
            previous_doc = doc

        return overlapped

    def _to_chunks(self, docs: list[Document], source: str) -> list[DocumentChunk]:
        chunks: list[DocumentChunk] = []
        prefix = Path(source).stem or "doc"

        for idx, doc in enumerate(docs):
            raw_content = doc.page_content.strip()
            if not raw_content:
                continue

            meta = dict(doc.metadata)
            meta.setdefault("source", source)
            meta.setdefault("chunk_type", "split")

            section_title = str(meta.get("section_title", "")).strip()
            if section_title and section_title.lower() not in raw_content[:200].lower():
                content = f"{section_title}\n\n{raw_content}"
            else:
                content = raw_content
            meta["word_count"] = len(content.split())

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
