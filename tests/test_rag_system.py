"""
Tests for the RAG system components.

Run with: pytest tests/test_rag_system.py -v
"""

import shutil
import tempfile
from pathlib import Path

import numpy as np
import pytest

from eco_policy_agent.exceptions import FileNotFoundError as EcoFileNotFoundError
from eco_policy_agent.rag.bm25 import BM25Search
from eco_policy_agent.rag.chunker import (
    ChunkingStrategy,
    DocumentChunk,
    DocumentChunker,
)
from eco_policy_agent.rag.embeddings import EmbeddingCache, EmbeddingModel
from eco_policy_agent.rag.hybrid_search import HybridSearcher
from eco_policy_agent.rag.pipeline import RAGPipeline
from eco_policy_agent.rag.vector_store import VectorStore
from eco_policy_agent.utils.pdf_parser import PDFParser


@pytest.fixture
def temp_dir():
    """Create a temporary directory for tests."""
    dir_path = tempfile.mkdtemp()
    yield dir_path
    shutil.rmtree(dir_path)


@pytest.fixture
def sample_pdf():
    """Path to sample PDF for testing."""
    # Check if we have a PDF in data/raw
    pdf_path = Path("data/raw/Agreement_between_the_United_States_and_Japan_concerning_Digital_Trade.pdf")
    if pdf_path.exists():
        return pdf_path
    return None


class TestPDFParser:
    """Tests for PDF parser."""

    def test_parser_initialization(self):
        """Test parser can be initialized."""
        parser = PDFParser()
        assert parser.detect_structure is True

    def test_parse_nonexistent_file(self):
        """Test parsing non-existent file raises error."""
        parser = PDFParser()
        with pytest.raises(EcoFileNotFoundError):
            parser.parse("nonexistent.pdf")


class TestDocumentChunker:
    """Tests for document chunker."""

    def test_chunker_initialization(self):
        """Test chunker can be initialized."""
        chunker = DocumentChunker()
        assert chunker.strategy == ChunkingStrategy.HIERARCHICAL
        assert chunker.chunk_size == 512
        assert chunker.chunk_overlap == 50

    def test_fixed_size_chunking(self, sample_pdf):
        """Test fixed-size chunking strategy."""
        if not sample_pdf:
            pytest.skip("No sample PDF available")

        # Parse document
        parser = PDFParser()
        document = parser.parse(sample_pdf)

        # Chunk with fixed size
        chunker = DocumentChunker(strategy=ChunkingStrategy.FIXED_SIZE)
        chunks = chunker.chunk_document(document)

        assert len(chunks) > 0
        assert all(isinstance(chunk, DocumentChunk) for chunk in chunks)
        assert all(chunk.content for chunk in chunks)


class TestEmbeddingModel:
    """Tests for embedding model."""

    def test_model_initialization(self):
        """Test model can be initialized."""
        model = EmbeddingModel()
        assert model.embedding_dim > 0
        assert model.model_name == "all-MiniLM-L6-v2"

    def test_embed_single_text(self):
        """Test embedding a single text."""
        model = EmbeddingModel()
        text = "This is a test document about trade agreements."
        embedding = model.embed(text)

        assert isinstance(embedding, np.ndarray)
        assert embedding.shape == (model.embedding_dim,)
        assert len(embedding) == model.embedding_dim

    def test_embed_multiple_texts(self):
        """Test embedding multiple texts."""
        model = EmbeddingModel()
        texts = [
            "Trade agreement article 1",
            "Digital commerce provisions",
            "Data protection regulations",
        ]
        embeddings = model.embed(texts)

        assert embeddings.shape[0] == len(texts)
        assert embeddings.shape[1] == model.embedding_dim

    def test_similarity_calculation(self):
        """Test cosine similarity calculation."""
        model = EmbeddingModel()

        text1 = "Trade agreement between countries"
        text2 = "International commerce pact"
        text3 = "Recipe for apple pie"

        emb1 = model.embed(text1)
        emb2 = model.embed(text2)
        emb3 = model.embed(text3)

        # Similarities
        sim12 = model.get_similarity(emb1, emb2.reshape(1, -1))[0]
        sim13 = model.get_similarity(emb1, emb3.reshape(1, -1))[0]

        # Related texts should have higher similarity
        assert sim12 > sim13


class TestEmbeddingCache:
    """Tests for embedding cache."""

    def test_cache_initialization(self, temp_dir):
        """Test cache can be initialized."""
        cache = EmbeddingCache(cache_dir=temp_dir)
        assert cache.cache_dir.exists()

    def test_cache_set_get(self, temp_dir):
        """Test setting and getting cache values."""
        cache = EmbeddingCache(cache_dir=temp_dir)
        model_name = "test-model"
        text = "Test document"
        embedding = [0.1, 0.2, 0.3]

        # Set
        cache.set(text, model_name, embedding)

        # Get
        cached = cache.get(text, model_name)
        assert cached is not None
        assert list(cached) == embedding

    def test_cache_miss(self, temp_dir):
        """Test cache miss returns None."""
        cache = EmbeddingCache(cache_dir=temp_dir)
        result = cache.get("nonexistent", "test-model")
        assert result is None


class TestBM25Search:
    """Tests for BM25 search."""

    def test_bm25_initialization(self):
        """Test BM25 can be initialized."""
        bm25 = BM25Search()
        assert bm25.k1 == 1.5
        assert bm25.b == 0.75

    def test_index_and_search(self):
        """Test indexing and searching documents."""
        bm25 = BM25Search()

        documents = [
            {"id": "1", "content": "Trade agreements promote economic growth."},
            {"id": "2", "content": "Digital trade includes e-commerce and digital services."},
            {"id": "3", "content": "Data protection is important for privacy."},
        ]

        # Index
        bm25.index_documents(documents)

        # Search
        results = bm25.search("digital commerce", top_k=2)

        assert len(results) > 0
        assert results[0]["id"] in ["1", "2", "3"]

    def test_empty_search(self):
        """Test search with no results."""
        bm25 = BM25Search()

        documents = [
            {"id": "1", "content": "Trade agreements."}
        ]

        bm25.index_documents(documents)
        results = bm25.search("quantum physics")

        # Should return empty list if no matches
        assert len(results) == 0


class TestVectorStore:
    """Tests for vector store."""

    def test_vector_store_initialization(self, temp_dir):
        """Test vector store can be initialized."""
        model = EmbeddingModel()
        store = VectorStore(
            persist_directory=temp_dir,
            embedding_model=model,
        )

        assert store.count() == 0

    def test_add_and_query(self, temp_dir):
        """Test adding and querying documents."""
        model = EmbeddingModel()
        store = VectorStore(
            persist_directory=temp_dir,
            embedding_model=model,
        )

        # Create chunks
        chunks = [
            DocumentChunk(
                chunk_id="test1",
                content="Trade agreements help countries",
                metadata={"source": "test.pdf"},
                section_path=["Root"],
                parent_section="Root"
            ),
            DocumentChunk(
                chunk_id="test2",
                content="Digital trade is growing rapidly",
                metadata={"source": "test.pdf"},
                section_path=["Root"],
                parent_section="Root"
            ),
        ]

        # Add chunks
        store.add_chunks(chunks)

        assert store.count() == 2

        # Query
        results = store.query("trade agreements", n_results=1)

        assert len(results) == 1
        assert "content" in results[0]


class TestHybridSearch:
    """Tests for hybrid search."""

    def test_hybrid_search_initialization(self, temp_dir):
        """Test hybrid searcher can be initialized."""
        model = EmbeddingModel()
        vector_store = VectorStore(
            persist_directory=temp_dir,
            embedding_model=model,
        )
        bm25 = BM25Search()

        hybrid = HybridSearcher(
            vector_store=vector_store,
            bm25_search=bm25,
            alpha=0.5,
        )

        assert hybrid.alpha == 0.5

    def test_alpha_validation(self, temp_dir):
        """Test alpha validation."""
        model = EmbeddingModel()
        vector_store = VectorStore(
            persist_directory=temp_dir,
            embedding_model=model,
        )
        bm25 = BM25Search()

        with pytest.raises(ValueError):
            HybridSearcher(
                vector_store=vector_store,
                bm25_search=bm25,
                alpha=1.5,  # Invalid
            )


class TestRAGPipeline:
    """Tests for RAG pipeline."""

    def test_pipeline_initialization(self, temp_dir):
        """Test pipeline can be initialized."""
        pipeline = RAGPipeline(
            vector_db_path=temp_dir,
        )

        stats = pipeline.get_stats()
        assert "vector_store" in stats
        assert "bm25_index" in stats

    def test_index_and_query(self, temp_dir, sample_pdf):
        """Test indexing and querying documents."""
        if not sample_pdf:
            pytest.skip("No sample PDF available")

        pipeline = RAGPipeline(
            vector_db_path=temp_dir,
        )

        # Index
        stats = pipeline.index_documents([sample_pdf])

        assert stats["parsed"] == 1
        assert stats["chunked"] > 0

        # Query
        results = pipeline.query("trade", top_k=2)

        assert len(results) > 0


def test_end_to_end(temp_dir, sample_pdf):
    """End-to-end test of the entire RAG system."""
    if not sample_pdf:
        pytest.skip("No sample PDF available")

    # Initialize pipeline
    pipeline = RAGPipeline(
        vector_db_path=temp_dir,
        chunk_size=256,  # Smaller for faster testing
    )

    # Index documents
    stats = pipeline.index_documents([sample_pdf])
    assert stats["parsed"] > 0

    # Query with different methods
    for method in ["hybrid", "vector", "bm25"]:
        results = pipeline.query("agreement", top_k=2, method=method)
        assert len(results) >= 0  # Should not error

    print("\nEnd-to-end test passed!")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
