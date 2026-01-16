"""
PDF document parser for policy agreements.

This module handles parsing PDF documents while preserving document structure
for hierarchical chunking strategies.
"""

from pathlib import Path
from typing import List, Dict, Any
import pypdf
from dataclasses import dataclass


@dataclass
class DocumentSection:
    """Represents a section of the document with hierarchical information."""
    level: int  # 0 for document root, 1 for main sections, 2 for subsections, etc.
    title: str
    content: str
    page_num: int
    metadata: Dict[str, Any]


@dataclass
class ParsedDocument:
    """Represents a fully parsed PDF document."""
    source_path: str
    title: str
    sections: List[DocumentSection]
    full_text: str
    metadata: Dict[str, Any]


class PDFParser:
    """
    Parser for PDF documents with structure awareness.

    This parser extracts text from PDFs and attempts to identify document structure
    (sections, subsections, etc.) based on formatting patterns common in policy documents.
    """

    def __init__(self, detect_structure: bool = True):
        """
        Initialize the PDF parser.

        Args:
            detect_structure: Whether to attempt automatic structure detection
        """
        self.detect_structure = detect_structure

    def parse(self, pdf_path: str | Path) -> ParsedDocument:
        """
        Parse a PDF document and extract its structure.

        Args:
            pdf_path: Path to the PDF file

        Returns:
            ParsedDocument containing the document structure and content
        """
        pdf_path = Path(pdf_path)
        if not pdf_path.exists():
            raise FileNotFoundError(f"PDF file not found: {pdf_path}")

        reader = pypdf.PdfReader(str(pdf_path))
        full_text = ""
        sections = []

        # Extract text page by page
        for page_num, page in enumerate(reader.pages, start=1):
            page_text = page.extract_text()
            full_text += page_text + "\n\n"

            if self.detect_structure:
                # Try to identify sections based on common patterns
                page_sections = self._extract_sections_from_page(
                    page_text, page_num
                )
                sections.extend(page_sections)

        # Get document title from first page or filename
        title = self._extract_title(reader, pdf_path)

        # If no structure detected, create a single root section
        if not sections:
            sections = [
                DocumentSection(
                    level=0,
                    title=title,
                    content=full_text.strip(),
                    page_num=1,
                    metadata={"source": str(pdf_path)}
                )
            ]

        return ParsedDocument(
            source_path=str(pdf_path),
            title=title,
            sections=sections,
            full_text=full_text.strip(),
            metadata={
                "num_pages": len(reader.pages),
                "source": str(pdf_path)
            }
        )

    def _extract_sections_from_page(
        self, page_text: str, page_num: int
    ) -> List[DocumentSection]:
        """
        Extract sections from a page of text.

        This uses common patterns in policy documents to identify section headings.
        Patterns include:
        - Article/Chapter/Section keywords
        - Numbered sections (1., 2., etc.)
        - All-caps or bold-style headings

        Args:
            page_text: Text content of the page
            page_num: Page number

        Returns:
            List of DocumentSection objects
        """
        sections = []
        lines = page_text.split("\n")

        current_section = None
        current_content = []

        # Common patterns for section headings in policy documents
        section_patterns = [
            "^Article\\s+[IVX]+",  # Article I, Article II, etc.
            "^Section\\s+\\d+",     # Section 1, Section 2, etc.
            "^Chapter\\s+[IVX]+",   # Chapter I, Chapter II, etc.
            "^\\d+\\.\\s+",         # 1., 2., 3. (numbered sections)
            "^\\d+\\.\\d+\\.\\s+",  # 1.1, 1.2 (subsections)
            "^[A-Z]+$",             # All caps words (likely headings)
        ]

        for line in lines:
            line = line.strip()
            if not line:
                continue

            # Check if this line is a section heading
            is_heading = False
            heading_level = 1

            for pattern in section_patterns:
                import re
                if re.match(pattern, line, re.IGNORECASE):
                    is_heading = True
                    # Determine level based on pattern
                    if "Article" in pattern or "Chapter" in pattern:
                        heading_level = 1
                    elif "Section" in pattern or re.match("^\\d+\\.\\s+", line):
                        heading_level = 2
                    elif re.match("^\\d+\\.\\d+\\.\\s+", line):
                        heading_level = 3
                    else:
                        heading_level = 2
                    break

            if is_heading:
                # Save previous section if exists
                if current_section:
                    sections.append(DocumentSection(
                        level=current_section["level"],
                        title=current_section["title"],
                        content="\n".join(current_content).strip(),
                        page_num=page_num,
                        metadata={}
                    ))

                # Start new section
                current_section = {"title": line, "level": heading_level}
                current_content = []
            else:
                if current_section is None:
                    # Create root section if none exists
                    current_section = {"title": "Content", "level": 0}
                current_content.append(line)

        # Don't forget the last section
        if current_section:
            sections.append(DocumentSection(
                level=current_section["level"],
                title=current_section["title"],
                content="\n".join(current_content).strip(),
                page_num=page_num,
                metadata={}
            ))

        return sections

    def _extract_title(self, reader: pypdf.PdfReader, pdf_path: Path) -> str:
        """
        Extract the document title from the PDF.

        Tries to get title from metadata, otherwise uses filename.

        Args:
            reader: PyPDF reader object
            pdf_path: Path to the PDF file

        Returns:
            Document title
        """
        # Try PDF metadata first
        if reader.metadata and reader.metadata.get("/Title"):
            return reader.metadata.get("/Title")

        # Fallback to filename
        return pdf_path.stem.replace("_", " ").title()

    def parse_multiple(self, pdf_paths: List[str | Path]) -> List[ParsedDocument]:
        """
        Parse multiple PDF documents.

        Args:
            pdf_paths: List of paths to PDF files

        Returns:
            List of ParsedDocument objects
        """
        documents = []
        for path in pdf_paths:
            try:
                doc = self.parse(path)
                documents.append(doc)
            except Exception as e:
                print(f"Warning: Failed to parse {path}: {e}")

        return documents
