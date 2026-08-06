from langchain_core.documents import Document

from schema_to_workforce.rag.bm25 import BM25Search
from schema_to_workforce.rag.chunker import ChunkingStrategy, DocumentChunker
from schema_to_workforce.utils.pdf_parser import PDFParser


def test_bm25_tokenizer_preserves_policy_terms():
    bm25 = BM25Search()

    tokens = bm25._tokenize("Article 4.2 covers e-commerce and cross-border data flows.")

    assert "4.2" in tokens
    assert "42" in tokens
    assert "e-commerce" in tokens
    assert "ecommerce" in tokens
    assert "cross-border" in tokens
    assert "crossborder" in tokens


def test_hierarchical_chunking_keeps_short_sections():
    docs = [
        Document(
            page_content="CHAPTER 6 ELECTRONIC COMMERCE",
            metadata={"source": "agreement.pdf", "section_title": "Chapter 6"},
        )
    ]
    chunker = DocumentChunker(strategy=ChunkingStrategy.HIERARCHICAL)

    chunks = chunker.chunk_document(docs)

    assert len(chunks) == 1
    assert chunks[0].content == "CHAPTER 6 ELECTRONIC COMMERCE"


def test_chunk_content_includes_section_title_for_retrieval():
    docs = [
        Document(
            page_content="Each Party shall adopt or maintain a legal framework.",
            metadata={
                "source": "agreement.pdf",
                "section_title": "Article 15 Personal Information Protection",
            },
        )
    ]
    chunker = DocumentChunker(strategy=ChunkingStrategy.HIERARCHICAL)

    chunks = chunker.chunk_document(docs)

    assert chunks[0].content.startswith("Article 15 Personal Information Protection")
    assert "Each Party shall adopt or maintain" in chunks[0].content


def test_hierarchical_chunks_have_word_overlap_within_section():
    docs = [
        Document(
            page_content=(
                "1. one two three four five six seven eight nine ten. "
                "2. eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty. "
                "3. twentyone twentytwo twentythree twentyfour twentyfive twentysix."
            ),
            metadata={
                "source": "agreement.pdf",
                "section_title": "ARTICLE 6 Non-Discriminatory Treatment of Digital Products",
            },
        )
    ]
    chunker = DocumentChunker(
        strategy=ChunkingStrategy.HIERARCHICAL,
        chunk_size=80,
        chunk_overlap=5,
    )

    chunks = chunker.chunk_document(docs)

    assert len(chunks) > 1
    assert chunks[1].metadata["overlap_word_count"] == 5
    first_tail = " ".join(chunks[0].content.split()[-5:])
    assert first_tail in chunks[1].content


def test_pdf_heading_patterns_cover_numbered_articles_and_annexes():
    parser = PDFParser()

    assert parser._heading_level("ARTICLE 6 Non-Discriminatory Treatment") == 1
    assert parser._heading_level("Article 4.2: Personal Information Protection") == 1
    assert parser._heading_level("ANNEX A Digital Economy") == 1
    assert parser._heading_level("CHAPTER 14 DIGITAL ECONOMY") == 1


def test_numbered_paragraphs_are_not_section_headings():
    parser = PDFParser()

    assert parser._heading_level("1. Each Party shall adopt or maintain a legal framework.") is None
    assert parser._heading_level("2. Neither Party shall require a covered person to use") is None


def test_article_title_after_article_heading_becomes_metadata():
    parser = PDFParser()
    docs = parser._extract_section_docs(
        "\n".join(
            [
                "ARTICLE 17",
                "Personal Information Protection",
                "1. Each Party shall adopt or maintain a legal framework.",
            ]
        ),
        page_num=20,
        source="agreement.pdf",
        doc_title="Agreement",
    )

    assert len(docs) == 1
    assert docs[0].metadata["section_title"] == "ARTICLE 17 Personal Information Protection"
    assert docs[0].metadata["article_heading"] == "ARTICLE 17"
    assert docs[0].metadata["article_title"] == "Personal Information Protection"
    assert docs[0].page_content.startswith("1. Each Party shall adopt")

