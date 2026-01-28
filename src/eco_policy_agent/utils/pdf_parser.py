"""
PDF document parser for policy agreements.

This module handles parsing PDF documents while preserving document structure
for hierarchical chunking strategies.
"""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pypdf

from eco_policy_agent.config import get_logger
from eco_policy_agent.exceptions import DocumentParsingError
from eco_policy_agent.exceptions import FileNotFoundError as EcoFileNotFoundError


@dataclass
class DocumentSection:
    """Represents a section of the document with hierarchical information."""
    level: int  # 0 for document root, 1 for main sections, 2 for subsections, etc.
    title: str
    content: str
    page_num: int
    metadata: dict[str, Any]


@dataclass
class ParsedDocument:
    """Represents a fully parsed PDF document."""
    source_path: str
    title: str
    sections: list[DocumentSection]
    full_text: str
    metadata: dict[str, Any]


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
        self.logger = get_logger(__name__)

    def parse(self, pdf_path: str | Path) -> ParsedDocument:
        """
        Parse a PDF or text document and extract its structure.

        Args:
            pdf_path: Path to the PDF or text file

        Returns:
            ParsedDocument containing the document structure and content

        Raises:
            EcoFileNotFoundError: If file doesn't exist
            DocumentParsingError: If parsing fails
        """
        pdf_path = Path(pdf_path)
        if not pdf_path.exists():
            raise EcoFileNotFoundError(str(pdf_path), "Document parsing")

        # Check if it's a text file
        if pdf_path.suffix.lower() in ['.txt', '.text', '.md']:
            return self._parse_text_file(pdf_path)

        # Otherwise parse as PDF
        return self._parse_pdf_file(pdf_path)

    def _parse_text_file(self, text_path: Path) -> ParsedDocument:
        """
        Parse a text file and extract its structure.

        Args:
            text_path: Path to the text file

        Returns:
            ParsedDocument containing the document structure and content
        """
        self.logger.info(f"Parsing text file: {text_path}")

        try:
            with open(text_path, encoding='utf-8') as f:
                full_text = f.read()
        except UnicodeDecodeError:
            # Try with different encoding
            try:
                with open(text_path, encoding='latin-1') as f:
                    full_text = f.read()
            except Exception as e:
                raise DocumentParsingError(
                    f"Failed to read text file: {text_path}",
                    {"error": str(e), "text_path": str(text_path)}
                ) from e
        except Exception as e:
            raise DocumentParsingError(
                f"Failed to read text file: {text_path}",
                {"error": str(e), "text_path": str(text_path)}
            ) from e

        # Extract sections from text
        sections = []
        if self.detect_structure:
            sections = self._extract_sections_from_page(full_text, 1)

        # Get title from filename or first line
        title = text_path.stem.replace("_", " ").replace("-", " ").title()
        lines = full_text.strip().split("\n")
        if lines and len(lines[0].strip()) < 100:
            # First line might be a title if it's reasonably short
            title = lines[0].strip()

        # If no structure detected, create a single root section
        if not sections:
            self.logger.debug(f"No structure detected in {text_path}, creating single root section")
            sections = [
                DocumentSection(
                    level=0,
                    title=title,
                    content=full_text.strip(),
                    page_num=1,
                    metadata={"source": str(text_path)}
                )
            ]
        else:
            self.logger.debug(f"Detected {len(sections)} sections in {text_path}")

        parsed_doc = ParsedDocument(
            source_path=str(text_path),
            title=title,
            sections=sections,
            full_text=full_text.strip(),
            metadata={
                "num_pages": 1,
                "source": str(text_path),
                "file_type": "text"
            }
        )

        self.logger.info(f"Successfully parsed {text_path}: 1 page, {len(sections)} sections")
        return parsed_doc

    def _parse_pdf_file(self, pdf_path: Path) -> ParsedDocument:
        """
        Parse a PDF document and extract its structure.

        Args:
            pdf_path: Path to the PDF file

        Returns:
            ParsedDocument containing the document structure and content

        Raises:
            DocumentParsingError: If PDF parsing fails
        """
        self.logger.info(f"Parsing PDF: {pdf_path}")

        try:
            reader = pypdf.PdfReader(str(pdf_path))
        except Exception as e:
            raise DocumentParsingError(
                f"Failed to read PDF file: {pdf_path}",
                {"error": str(e), "pdf_path": str(pdf_path)}
            ) from e
        full_text = ""
        sections = []

        # Extract text page by page
        try:
            for page_num, page in enumerate(reader.pages, start=1):
                page_text = page.extract_text()
                if page_text is None:
                    self.logger.warning(f"Page {page_num} has no extractable text")
                    page_text = ""
                full_text += page_text + "\n\n"

                if self.detect_structure:
                    # Try to identify sections based on common patterns
                    page_sections = self._extract_sections_from_page(
                        page_text, page_num
                    )
                    sections.extend(page_sections)
        except Exception as e:
            raise DocumentParsingError(
                f"Failed to extract text from PDF: {pdf_path}",
                {"error": str(e), "pdf_path": str(pdf_path)}
            ) from e

        # Get document title from first page or filename
        title = self._extract_title(reader, pdf_path)

        # If no structure detected, create a single root section
        if not sections:
            self.logger.debug(f"No structure detected in {pdf_path}, creating single root section")
            sections = [
                DocumentSection(
                    level=0,
                    title=title,
                    content=full_text.strip(),
                    page_num=1,
                    metadata={"source": str(pdf_path)}
                )
            ]
        else:
            self.logger.debug(f"Detected {len(sections)} sections in {pdf_path}")

        parsed_doc = ParsedDocument(
            source_path=str(pdf_path),
            title=title,
            sections=sections,
            full_text=full_text.strip(),
            metadata={
                "num_pages": len(reader.pages),
                "source": str(pdf_path)
            }
        )

        self.logger.info(f"Successfully parsed {pdf_path}: {len(reader.pages)} pages, {len(sections)} sections")
        return parsed_doc

    def _extract_sections_from_page(
        self, page_text: str, page_num: int
    ) -> list[DocumentSection]:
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
        sections: list[DocumentSection] = []
        lines = page_text.split("\n")

        current_section: dict[str, Any] | None = None
        current_content: list[str] = []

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
            title = reader.metadata.get("/Title")
            if isinstance(title, str):
                return title
            # Extract string from PDF metadata if it's a special object
            return str(title)

        # Fallback to filename
        return pdf_path.stem.replace("_", " ").title()

    def parse_multiple(self, pdf_paths: list[str | Path]) -> list[ParsedDocument]:
        """
        Parse multiple PDF documents.

        Args:
            pdf_paths: List of paths to PDF files

        Returns:
            List of ParsedDocument objects
        """
        documents = []
        errors = []

        for path in pdf_paths:
            try:
                doc = self.parse(path)
                documents.append(doc)
            except Exception as e:
                self.logger.error(f"Failed to parse {path}: {e}")
                errors.append({"path": str(path), "error": str(e)})

        if errors:
            self.logger.warning(f"Failed to parse {len(errors)} out of {len(pdf_paths)} documents")

        return documents
