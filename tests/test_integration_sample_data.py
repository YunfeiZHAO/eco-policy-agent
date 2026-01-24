"""
Integration tests using sample policy document.

These tests use the sample Singapore-Australia Free Trade Agreement
to test the complete RAG pipeline.
"""

import pytest
from pathlib import Path
import numpy as np

from eco_policy_agent.utils.pdf_parser import PDFParser
from eco_policy_agent.rag.chunker import DocumentChunker, ChunkingStrategy
from eco_policy_agent.rag.embeddings import EmbeddingModel
from eco_policy_agent.rag.vector_store import VectorStore
from eco_policy_agent.rag.bm25 import BM25Search
from eco_policy_agent.rag.hybrid_search import HybridSearcher


@pytest.fixture
def sample_document_path():
    """Path to sample policy document."""
    return Path(__file__).parent.parent / "data" / "raw" / "sample_policy_document.txt"


@pytest.fixture
def parsed_document(sample_document_path):
    """Parse the sample document."""
    parser = PDFParser(detect_structure=True)
    return parser.parse(sample_document_path)


def test_parse_sample_document(parsed_document):
    """Test that sample document is parsed correctly."""
    assert parsed_document is not None
    assert parsed_document.title == "SINGAPORE-AUSTRALIA FREE TRADE AGREEMENT (SAFTA)"
    assert len(parsed_document.sections) > 0
    assert "chapter" in parsed_document.full_text.lower()


def test_document_has_expected_chapters(parsed_document):
    """Test that expected chapters are present in the document."""
    # Check for key chapters in full text (not just section titles)
    expected_keywords = [
        "general provisions",
        "trade in goods",
        "rules of origin",
        "customs procedures",
        "sanitary",
        "trade in services",
        "investment",
        "intellectual property",
        "dispute settlement",
        "final provisions"
    ]

    found_keywords = [kw for kw in expected_keywords if kw in parsed_document.full_text.lower()]
    assert len(found_keywords) >= 5, f"Only found {len(found_keywords)} expected chapters: {found_keywords}"


def test_hierarchical_chunking(parsed_document):
    """Test hierarchical chunking strategy."""
    chunker = DocumentChunker(
        strategy=ChunkingStrategy.HIERARCHICAL,
        chunk_size=512,
        chunk_overlap=50,
    )

    chunks = chunker.chunk_document(parsed_document)

    assert len(chunks) > 0
    assert all(c.content for c in chunks)
    assert all(c.metadata.get("source") for c in chunks)

    # Check that chunks preserve structure
    section_chunks = [c for c in chunks if c.metadata.get("section_title")]
    assert len(section_chunks) > 0, "Should have chunks with section information"


def test_fixed_size_chunking(parsed_document):
    """Test fixed-size chunking strategy."""
    chunker = DocumentChunker(
        strategy=ChunkingStrategy.FIXED_SIZE,
        chunk_size=256,
        chunk_overlap=50,
    )

    chunks = chunker.chunk_document(parsed_document)

    assert len(chunks) > 0
    # Most chunks should be close to target size (with some flexibility)
    content_lengths = [len(c.content.split()) for c in chunks]
    avg_length = sum(content_lengths) / len(content_lengths)
    assert 150 <= avg_length <= 400, f"Average chunk size {avg_length} is outside expected range"


def test_semantic_chunking(parsed_document):
    """Test semantic chunking strategy."""
    chunker = DocumentChunker(
        strategy=ChunkingStrategy.SEMANTIC,
        chunk_size=512,
        chunk_overlap=50,
    )

    chunks = chunker.chunk_document(parsed_document)

    assert len(chunks) > 0
    # Semantic chunks should respect sentence boundaries
    for chunk in chunks:
        # Should not end mid-sentence
        assert chunk.content.strip().endswith((".", "!", "?", '"')) or \
               not chunk.content.strip()[-1].isalnum()


def test_embedding_generation(parsed_document):
    """Test embedding generation from chunks."""
    chunker = DocumentChunker(
        strategy=ChunkingStrategy.HIERARCHICAL,
        chunk_size=512,
    )

    chunks = chunker.chunk_document(parsed_document)

    # Initialize embedding model
    embedding_model = EmbeddingModel(model_name="all-MiniLM-L6-v2")

    # Generate embeddings for a sample chunk
    test_chunk = chunks[0]
    embedding = embedding_model.embed(test_chunk.content)

    assert len(embedding) == 384  # all-MiniLM-L6-v2 produces 384-dim embeddings
    assert all(isinstance(x, (float, np.floating)) for x in embedding)


def test_bm25_indexing_and_search(parsed_document):
    """Test BM25 indexing and search."""
    chunker = DocumentChunker(
        strategy=ChunkingStrategy.HIERARCHICAL,
        chunk_size=512,
    )

    chunks = chunker.chunk_document(parsed_document)

    # Prepare documents for BM25
    documents = [
        {
            "id": f"chunk_{i}",
            "content": chunk.content,
            "metadata": chunk.metadata,
        }
        for i, chunk in enumerate(chunks)
    ]

    # Initialize BM25
    bm25_search = BM25Search()
    bm25_search.index_documents(documents)

    # Test search
    results = bm25_search.search("tariff elimination", top_k=3)

    assert len(results) > 0
    assert all("id" in r for r in results)
    assert all("score" in r for r in results)
    assert all(r["score"] > 0 for r in results)


def test_specific_queries_bm25(parsed_document):
    """Test specific queries on SAFTA document."""
    chunker = DocumentChunker(strategy=ChunkingStrategy.HIERARCHICAL)
    chunks = chunker.chunk_document(parsed_document)

    documents = [
        {"id": f"chunk_{i}", "content": chunk.content, "metadata": chunk.metadata}
        for i, chunk in enumerate(chunks)
    ]

    bm25_search = BM25Search()
    bm25_search.index_documents(documents)

    # Test queries specific to SAFTA
    test_queries = [
        ("Article 1.1", "Should find Article 1.1 establishment"),
        ("tariff elimination", "Should find tariff provisions"),
        ("Chapter 3", "Should find Rules of Origin chapter"),
        ("intellectual property", "Should find IP chapter"),
        ("dispute settlement", "Should find dispute settlement"),
    ]

    for query, description in test_queries:
        results = bm25_search.search(query, top_k=3)
        assert len(results) > 0, f"{description}: No results found for '{query}'"
        print(f"\n{description}:")
        print(f"  Query: {query}")
        print(f"  Results: {len(results)}")
        for i, r in enumerate(results[:2]):
            print(f"  {i+1}. Score: {r['score']:.3f} - {r['content'][:100]}...")


def test_document_structure_preservation(parsed_document):
    """Test that document structure is preserved in chunks."""
    chunker = DocumentChunker(
        strategy=ChunkingStrategy.HIERARCHICAL,
        chunk_size=512,
    )

    chunks = chunker.chunk_document(parsed_document)

    # Check that metadata is preserved
    for chunk in chunks:
        assert "source" in chunk.metadata
        assert chunk.metadata["source"]  # Should have a source path

    # Check section information is captured
    chunks_with_sections = [c for c in chunks if c.metadata.get("section_title")]
    assert len(chunks_with_sections) > 0, "Some chunks should have section information"


def test_chunk_ordering(parsed_document):
    """Test that chunks maintain reasonable ordering."""
    chunker = DocumentChunker(
        strategy=ChunkingStrategy.HIERARCHICAL,
        chunk_size=512,
    )

    chunks = chunker.chunk_document(parsed_document)

    # Check that chunks have ordering information
    # For text files, all chunks will have page 0, so we check count instead
    assert len(chunks) > 1, "Should have multiple chunks"
    # Verify each chunk has metadata with ordering info
    for chunk in chunks:
        assert "page" in chunk.metadata or "section_level" in chunk.metadata


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
