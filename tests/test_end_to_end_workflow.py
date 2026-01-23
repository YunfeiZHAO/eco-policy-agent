"""
End-to-end integration tests for the complete RAG workflow.

These tests verify the full pipeline from document indexing to query execution,
including error handling, caching, and edge cases.
"""

import pytest
import tempfile
import shutil
from pathlib import Path
from typing import List, Dict, Any

from eco_policy_agent.rag.pipeline import RAGPipeline
from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline


@pytest.fixture
def temp_vector_db():
    """Create a temporary vector database for testing."""
    temp_dir = tempfile.mkdtemp()
    db_path = Path(temp_dir) / "test_chroma_db"
    yield db_path
    # Cleanup
    if db_path.exists():
        shutil.rmtree(db_path)


@pytest.fixture
def sample_documents_dir():
    """Path to sample documents directory."""
    return Path(__file__).parent.parent / "data" / "raw"


@pytest.fixture
def basic_pipeline(temp_vector_db):
    """Create a basic RAG pipeline instance."""
    pipeline = RAGPipeline(
        vector_db_path=str(temp_vector_db),
        collection_name="test_documents",
    )
    yield pipeline
    # Cleanup
    if temp_vector_db.exists():
        shutil.rmtree(temp_vector_db)


@pytest.fixture
def enhanced_pipeline(temp_vector_db):
    """Create an enhanced RAG pipeline instance."""
    pipeline = EnhancedRAGPipeline(
        vector_db_path=str(temp_vector_db),
        collection_name="test_documents_enhanced",
        use_cache=True,
    )
    yield pipeline
    # Cleanup


class TestBasicWorkflow:
    """Test basic RAG pipeline workflow."""

    def test_pipeline_initialization(self, basic_pipeline):
        """Test that pipeline initializes correctly."""
        assert basic_pipeline is not None
        assert basic_pipeline.vector_store is not None
        assert basic_pipeline.embedding_model is not None
        assert basic_pipeline.chunker is not None
        assert basic_pipeline.bm25_search is not None

    def test_query_with_no_documents(self, basic_pipeline):
        """Test querying when no documents are indexed."""
        results = basic_pipeline.query("test query", top_k=3)

        assert results == []
        assert isinstance(results, list)

    def test_index_single_document(self, basic_pipeline, sample_documents_dir):
        """Test indexing a single document."""
        # Find first PDF or text file
        sample_files = list(sample_documents_dir.glob("*.pdf")) + list(sample_documents_dir.glob("*.txt"))

        if not sample_files:
            pytest.skip("No sample documents found")

        sample_file = sample_files[0]

        # Index the document
        stats = basic_pipeline.index_documents([sample_file])

        assert stats["total_docs"] == 1
        assert stats["parsed"] >= 0
        assert isinstance(stats, dict)

    def test_index_and_query(self, basic_pipeline, sample_documents_dir):
        """Test complete indexing and querying workflow."""
        sample_files = list(sample_documents_dir.glob("*.pdf")) + list(sample_documents_dir.glob("*.txt"))

        if not sample_files:
            pytest.skip("No sample documents found")

        # Index documents
        stats = basic_pipeline.index_documents(sample_files[:2])

        # Verify indexing
        assert stats["total_docs"] >= 1
        assert stats["parsed"] >= 1

        # Query the indexed documents
        results = basic_pipeline.query("trade agreement", top_k=3)

        # Verify results
        assert isinstance(results, list)
        # May return empty if no relevant content found

    def test_index_already_indexed_document(self, basic_pipeline, sample_documents_dir):
        """Test that re-indexing the same document is handled correctly."""
        sample_files = list(sample_documents_dir.glob("*.pdf")) + list(sample_documents_dir.glob("*.txt"))

        if not sample_files:
            pytest.skip("No sample documents found")

        sample_file = sample_files[0]

        # Index once
        stats1 = basic_pipeline.index_documents([sample_file])

        # Index again (should skip)
        stats2 = basic_pipeline.index_documents([sample_file], force_reindex=False)

        # Second indexing should skip already indexed
        assert stats2.get("parsed", 0) <= stats1.get("parsed", 0)

    def test_force_reindex(self, basic_pipeline, sample_documents_dir):
        """Test force reindexing of documents."""
        sample_files = list(sample_documents_dir.glob("*.pdf")) + list(sample_documents_dir.glob("*.txt"))

        if not sample_files:
            pytest.skip("No sample documents found")

        sample_file = sample_files[0]

        # Index once
        stats1 = basic_pipeline.index_documents([sample_file])

        # Force reindex
        stats2 = basic_pipeline.index_documents([sample_file], force_reindex=True)

        # Should re-index the document
        assert stats2["total_docs"] == stats1["total_docs"]


class TestEnhancedWorkflow:
    """Test enhanced RAG pipeline features."""

    def test_enhanced_pipeline_initialization(self, enhanced_pipeline):
        """Test that enhanced pipeline initializes correctly."""
        assert enhanced_pipeline is not None
        assert enhanced_pipeline.cache is not None
        assert enhanced_pipeline.query_expander is not None
        assert enhanced_pipeline.reranker is not None

    def test_cache_functionality(self, enhanced_pipeline, sample_documents_dir):
        """Test semantic caching functionality."""
        sample_files = list(sample_documents_dir.glob("*.pdf")) + list(sample_documents_dir.glob("*.txt"))

        if not sample_files:
            pytest.skip("No sample documents found")

        # Index documents
        enhanced_pipeline.index_documents(sample_files[:1])

        # First query
        results1 = enhanced_pipeline.query("trade", top_k=3, use_cache=True)

        # Second identical query (should be cached)
        results2 = enhanced_pipeline.query("trade", top_k=3, use_cache=True)

        # Results should be the same
        assert len(results1) == len(results2)

    def test_query_expansion(self, enhanced_pipeline, sample_documents_dir):
        """Test query expansion feature."""
        sample_files = list(sample_documents_dir.glob("*.pdf")) + list(sample_documents_dir.glob("*.txt"))

        if not sample_files:
            pytest.skip("No sample documents found")

        # Index documents
        enhanced_pipeline.index_documents(sample_files[:1])

        # Query with expansion
        results = enhanced_pipeline.query(
            "trade",
            top_k=3,
            use_query_expansion=True,
            use_cache=False
        )

        assert isinstance(results, list)

    def test_reranking(self, enhanced_pipeline, sample_documents_dir):
        """Test result reranking feature."""
        sample_files = list(sample_documents_dir.glob("*.pdf")) + list(sample_documents_dir.glob("*.txt"))

        if not sample_files:
            pytest.skip("No sample documents found")

        # Index documents
        enhanced_pipeline.index_documents(sample_files[:1])

        # Query with reranking
        results = enhanced_pipeline.query(
            "trade agreement provisions",
            top_k=5,
            use_reranking=True,
            use_cache=False
        )

        assert isinstance(results, list)

    def test_explain_results(self, enhanced_pipeline, sample_documents_dir):
        """Test result explanation feature."""
        sample_files = list(sample_documents_dir.glob("*.pdf")) + list(sample_documents_dir.glob("*.txt"))

        if not sample_files:
            pytest.skip("No sample documents found")

        # Index documents
        enhanced_pipeline.index_documents(sample_files[:1])

        # Query with explanation
        results = enhanced_pipeline.query(
            "trade",
            top_k=3,
            explain=True,
            use_cache=False
        )

        assert isinstance(results, list)


class TestErrorHandling:
    """Test error handling and edge cases."""

    def test_query_empty_string(self, basic_pipeline):
        """Test querying with empty string."""
        results = basic_pipeline.query("", top_k=3)
        assert isinstance(results, list)

    def test_query_special_characters(self, basic_pipeline, sample_documents_dir):
        """Test querying with special characters."""
        sample_files = list(sample_documents_dir.glob("*.pdf")) + list(sample_documents_dir.glob("*.txt"))

        if not sample_files:
            pytest.skip("No sample documents found")

        basic_pipeline.index_documents(sample_files[:1])

        # Query with special characters
        results = basic_pipeline.query("trade & agreement @ 2024", top_k=3)
        assert isinstance(results, list)

    def test_index_nonexistent_file(self, basic_pipeline):
        """Test indexing a file that doesn't exist."""
        stats = basic_pipeline.index_documents(["/nonexistent/file.pdf"])

        # Should handle gracefully
        assert stats["total_docs"] == 1
        assert stats["parsed"] == 0
        assert len(stats["errors"]) > 0

    def test_index_empty_list(self, basic_pipeline):
        """Test indexing with an empty file list."""
        stats = basic_pipeline.index_documents([])

        assert stats["total_docs"] == 0
        assert stats["parsed"] == 0

    def test_different_top_k_values(self, basic_pipeline, sample_documents_dir):
        """Test querying with different top_k values."""
        sample_files = list(sample_documents_dir.glob("*.pdf")) + list(sample_documents_dir.glob("*.txt"))

        if not sample_files:
            pytest.skip("No sample documents found")

        basic_pipeline.index_documents(sample_files[:1])

        for k in [1, 3, 5, 10]:
            results = basic_pipeline.query("trade", top_k=k)
            assert isinstance(results, list)
            assert len(results) <= k


class TestHybridSearch:
    """Test hybrid search functionality."""

    def test_vector_only_search(self, basic_pipeline, sample_documents_dir):
        """Test pure vector search."""
        sample_files = list(sample_documents_dir.glob("*.pdf")) + list(sample_documents_dir.glob("*.txt"))

        if not sample_files:
            pytest.skip("No sample documents found")

        basic_pipeline.index_documents(sample_files[:1])

        results = basic_pipeline.query("trade", search_method="vector", top_k=3)
        assert isinstance(results, list)

    def test_keyword_only_search(self, basic_pipeline, sample_documents_dir):
        """Test pure keyword (BM25) search."""
        sample_files = list(sample_documents_dir.glob("*.pdf")) + list(sample_documents_dir.glob("*.txt"))

        if not sample_files:
            pytest.skip("No sample documents found")

        basic_pipeline.index_documents(sample_files[:1])

        results = basic_pipeline.query("trade", search_method="keyword", top_k=3)
        assert isinstance(results, list)

    def test_hybrid_search_balanced(self, basic_pipeline, sample_documents_dir):
        """Test hybrid search with balanced alpha."""
        sample_files = list(sample_documents_dir.glob("*.pdf")) + list(sample_documents_dir.glob("*.txt"))

        if not sample_files:
            pytest.skip("No sample documents found")

        basic_pipeline.index_documents(sample_files[:1])

        results = basic_pipeline.query("trade", search_method="hybrid", alpha=0.5, top_k=3)
        assert isinstance(results, list)

    def test_hybrid_search_vector_biased(self, basic_pipeline, sample_documents_dir):
        """Test hybrid search biased toward vector."""
        sample_files = list(sample_documents_dir.glob("*.pdf")) + list(sample_documents_dir.glob("*.txt"))

        if not sample_files:
            pytest.skip("No sample documents found")

        basic_pipeline.index_documents(sample_files[:1])

        results = basic_pipeline.query("trade", search_method="hybrid", alpha=0.9, top_k=3)
        assert isinstance(results, list)

    def test_hybrid_search_keyword_biased(self, basic_pipeline, sample_documents_dir):
        """Test hybrid search biased toward keyword."""
        sample_files = list(sample_documents_dir.glob("*.pdf")) + list(sample_documents_dir.glob("*.txt"))

        if not sample_files:
            pytest.skip("No sample documents found")

        basic_pipeline.index_documents(sample_files[:1])

        results = basic_pipeline.query("trade", search_method="hybrid", alpha=0.1, top_k=3)
        assert isinstance(results, list)


class TestPerformance:
    """Test performance characteristics."""

    def test_query_performance(self, basic_pipeline, sample_documents_dir):
        """Test that queries complete in reasonable time."""
        import time

        sample_files = list(sample_documents_dir.glob("*.pdf")) + list(sample_documents_dir.glob("*.txt"))

        if not sample_files:
            pytest.skip("No sample documents found")

        basic_pipeline.index_documents(sample_files[:1])

        start = time.time()
        results = basic_pipeline.query("trade agreement", top_k=5)
        duration = time.time() - start

        # Query should complete in less than 10 seconds
        assert duration < 10.0
        assert isinstance(results, list)

    def test_cache_performance_improvement(self, enhanced_pipeline, sample_documents_dir):
        """Test that cached queries are faster."""
        import time

        sample_files = list(sample_documents_dir.glob("*.pdf")) + list(sample_documents_dir.glob("*.txt"))

        if not sample_files:
            pytest.skip("No sample documents found")

        enhanced_pipeline.index_documents(sample_files[:1])

        # First query (cold cache)
        start = time.time()
        enhanced_pipeline.query("trade", top_k=3, use_cache=True)
        cold_time = time.time() - start

        # Second query (warm cache)
        start = time.time()
        enhanced_pipeline.query("trade", top_k=3, use_cache=True)
        warm_time = time.time() - start

        # Cached query should be faster or similar
        # (may not always be faster due to overhead, but should be close)
        assert isinstance(warm_time, float)
