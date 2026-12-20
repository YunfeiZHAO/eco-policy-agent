"""
PDF document parser for policy agreements -- LangChain native.

Returns LangChain ``Document`` objects directly so the output plugs
straight into any downstream splitter, retriever or LCEL chain.

Each ``Document`` represents one detected section of the PDF.
All document- and section-level information lives in ``metadata``::

    {
        "source":          str,   # absolute path to the PDF
        "document_title":  str,   # title of the overall PDF
        "section_title":   str,   # heading of this section
        "section_level":   int,   # 0 = root, 1 = article/chapter, 2+ = sub
        "page_num":        int,   # page where this section starts
        "chunk_type":      str,   # "section" or "document" (fallback)
    }

``PDFStructureLoader`` wraps the parser with the standard ``BaseLoader``
interface so it works as a drop-in loader in LangChain pipelines::

    from schema_to_workforce.utils.pdf_parser import PDFStructureLoader

    loader = PDFStructureLoader("agreement.pdf")
    docs   = loader.load()                   # list[Document]
    splits = splitter.split_documents(docs)  # further splitting
"""

import re
from pathlib import Path
from collections.abc import Iterator

import pypdf
from langchain_core.document_loaders.base import BaseLoader
from langchain_core.documents import Document
from schema_to_workforce.utils.treaty_structure import read_outline


class PDFParser:
    """Structure-aware PDF parser that returns LangChain Documents.

    Each call to ``parse()`` yields one ``Document`` per detected section.
    Falls back to a single full-text Document when no structure is found.
    """

    # (regex pattern, heading level) pairs tried in order
    _SECTION_PATTERNS: list[tuple[str, int]] = [
        (r"^Article\s+(?:[IVXLCDM]+|\d+(?:\.\d+)*)(?:\b|:)", 1),
        (r"^Chapter\s+(?:[IVXLCDM]+|\d+(?:\.\d+)*)(?:\b|:)", 1),
        (r"^Annex\s+(?:[A-Z]|\d+(?:\.\d+)*)(?:\b|:)", 1),
        (r"^Schedule\s+(?:[A-Z]|\d+(?:\.\d+)*)(?:\b|:)", 1),
        (r"^Title\s+(?:[IVXLCDM]+|\d+(?:\.\d+)*)(?:\b|:)", 1),
        (r"^Part\s+(?:[IVXLCDM]+|\d+(?:\.\d+)*)(?:\b|:)", 1),
        (r"^Module\s+\d+(?:\.\d+)*(?:\b|:)", 1),
        (r"^Section\s+\d+(?:\.\d+)*(?:\b|:)", 2),
        (r"^\d+\.\d+\.\s*", 3),
        (r"^[A-Z]{3,}$", 2),
    ]

    def __init__(self, detect_structure: bool = True) -> None:
        self.detect_structure = detect_structure

    # ── public API ────────────────────────────────────────────────────

    def parse(self, pdf_path: str | Path) -> list[Document]:
        """Parse *pdf_path* and return one Document per detected section.

        Falls back to a single Document containing the full text when no
        sections are detected.
        """
        pdf_path = Path(pdf_path)
        if not pdf_path.exists():
            raise FileNotFoundError(f"PDF file not found: {pdf_path}")

        reader = pypdf.PdfReader(str(pdf_path))
        source = str(pdf_path)
        title = self._extract_title(reader, pdf_path)

        sections: list[Document] = []
        if self.detect_structure:
            # Parse one continuous heading stream: a paragraph at the top of the
            # next page still belongs to the previous article/chapter.
            sections = [Document(page_content=section.body or section.text,
                metadata={**section.metadata, "document_title": title})
                for section in read_outline(pdf_path)]

        # Fallback: single document with all text
        if not sections:
            full_text = "".join(
                (p.extract_text() or "") + "\n\n" for p in reader.pages
            ).strip()
            sections = [
                Document(
                    page_content=full_text,
                    metadata={
                        "source": source,
                        "document_title": title,
                        "section_title": title,
                        "section_level": 0,
                        "page_num": 1,
                        "chunk_type": "document",
                        "num_pages": len(reader.pages),
                    },
                )
            ]

        return sections

    def parse_multiple(self, pdf_paths: list[str | Path]) -> list[Document]:
        """Parse several PDFs and return a flat list of section Documents."""
        docs: list[Document] = []
        for path in pdf_paths:
            try:
                docs.extend(self.parse(path))
            except Exception as exc:
                print(f"Warning: Failed to parse {path}: {exc}")
        return docs

    # ── internal helpers ──────────────────────────────────────────────

    def _extract_section_docs(
        self, page_text: str, page_num: int, source: str, doc_title: str
    ) -> list[Document]:
        sections: list[Document] = []
        current_heading: dict | None = None
        current_lines: list[str] = []

        def _flush() -> None:
            if current_heading is None:
                return
            content = "\n".join(current_lines).strip()
            if content:
                sections.append(
                    Document(
                        page_content=content,
                        metadata={
                            "source": source,
                            "document_title": doc_title,
                            "section_title": current_heading["title"],
                            "article_heading": current_heading.get("article_heading", ""),
                            "article_title": current_heading.get("article_title", ""),
                            "section_level": current_heading["level"],
                            "page_num": page_num,
                            "chunk_type": "section",
                        },
                    )
                )

        for raw_line in page_text.split("\n"):
            line = raw_line.strip()
            if not line:
                continue
            level = self._heading_level(line)
            if level is not None:
                _flush()
                current_heading = self._heading_metadata(line, level)
                current_lines = []
            else:
                if current_heading is None:
                    current_heading = {"title": "Content", "level": 0}
                elif (
                    not current_lines
                    and current_heading.get("article_heading")
                    and not current_heading.get("article_title")
                    and self._looks_like_article_title(line)
                ):
                    current_heading["article_title"] = line
                    current_heading["title"] = f"{current_heading['article_heading']} {line}"
                    continue
                current_lines.append(line)

        _flush()
        return sections

    def _heading_level(self, line: str) -> int | None:
        for pattern, level in self._SECTION_PATTERNS:
            if re.match(pattern, line, re.IGNORECASE):
                return level
        return None

    @staticmethod
    def _heading_metadata(line: str, level: int) -> dict[str, str | int]:
        meta: dict[str, str | int] = {"title": line, "level": level}
        article_match = re.match(
            r"^(Article\s+(?:[IVXLCDM]+|\d+(?:\.\d+)*))(?:\b|:)\s*[:\-]?\s*(.*)$",
            line,
            re.IGNORECASE,
        )
        if article_match:
            article_heading = article_match.group(1).strip()
            inline_title = article_match.group(2).strip()
            meta["article_heading"] = article_heading
            meta["article_title"] = inline_title
            if inline_title:
                meta["title"] = f"{article_heading} {inline_title}"
        return meta

    @staticmethod
    def _looks_like_article_title(line: str) -> bool:
        words = line.split()
        if not 1 <= len(words) <= 14:
            return False
        if re.match(r"^\d+[\).\s]", line):
            return False
        if line.endswith((".", ";", ":")):
            return False
        alpha_chars = [ch for ch in line if ch.isalpha()]
        if not alpha_chars:
            return False
        uppercase_ratio = sum(1 for ch in alpha_chars if ch.isupper()) / len(alpha_chars)
        titlecase_words = sum(1 for word in words if word[:1].isupper())
        return uppercase_ratio > 0.45 or titlecase_words >= max(1, len(words) // 2)

    @staticmethod
    def _extract_title(reader: pypdf.PdfReader, pdf_path: Path) -> str:
        if reader.metadata and reader.metadata.get("/Title"):
            return str(reader.metadata["/Title"])
        return pdf_path.stem.replace("_", " ").title()


class PDFStructureLoader(BaseLoader):
    """LangChain ``BaseLoader`` wrapper around ``PDFParser``.

    Implements the standard `lazy_load` / `load` interface so it works
    as a drop-in in any LangChain ingestion pipeline::

        loader = PDFStructureLoader("data/raw/agreement.pdf")
        docs   = loader.load()
        splits = text_splitter.split_documents(docs)
    """

    def __init__(
        self, file_path: str | Path, detect_structure: bool = True
    ) -> None:
        self.file_path = Path(file_path)
        self._parser = PDFParser(detect_structure=detect_structure)

    def lazy_load(self) -> Iterator[Document]:
        yield from self._parser.parse(self.file_path)

    def load(self) -> list[Document]:
        return self._parser.parse(self.file_path)
