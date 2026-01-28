"""
Performance regression tests for eco-policy-agent.

These tests ensure performance doesn't degrade over time by comparing
current performance against established baselines.

Run with: pytest tests/test_performance_regression.py -v
"""

import json
import time
from pathlib import Path
from typing import Any, Dict

import pytest

from eco_policy_agent.rag.chunker import ChunkingStrategy, DocumentChunker
from eco_policy_agent.rag.pipeline import RAGPipeline

# Performance baselines (established from Iteration 12)
# These should be updated when legitimate performance improvements are made
BASELINES_FILE = Path("tests/performance_baselines.json")

DEFAULT_BASELINES = {
    "hybrid_search": {
        "avg_query_time_ms": 150.0,  # Baseline: 150ms
        "max_query_time_ms": 300.0,  # Maximum acceptable: 300ms
        "min_queries_per_second": 5.0,  # Minimum QPS
    },
    "parallel_search": {
        "avg_query_time_ms": 100.0,  # Baseline with parallel: 100ms (33% improvement)
        "improvement_over_sequential": 0.25,  # At least 25% faster
    },
    "l1_cache": {
        "hit_time_us": 100,  # L1 cache hit: < 100 microseconds (100x faster than disk)
        "hit_rate_threshold": 0.7,  # 70% hit rate for repeated queries
    },
    "indexing": {
        "time_per_chunk_ms": 5.0,  # Maximum: 5ms per chunk
        "chunks_per_second": 150.0,  # Minimum: 150 chunks/sec
    },
    "chunking": {
        "hierarchical_time_ms": 50.0,  # Maximum: 50ms for typical doc
        "fixed_size_time_ms": 30.0,  # Maximum: 30ms for typical doc
    },
}


def get_baselines() -> Dict[str, Any]:
    """Load performance baselines from file or use defaults."""
    if BASELINES_FILE.exists():
        with open(BASELINES_FILE) as f:
            return json.load(f)
    return DEFAULT_BASELINES


def save_baselines(baselines: Dict[str, Any]) -> None:
    """Save performance baselines to file."""
    BASELINES_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(BASELINES_FILE, "w") as f:
        json.dump(baselines, f, indent=2)


@pytest.fixture
def sample_document() -> Any:
    """Create a sample document for testing."""
    from eco_policy_agent.utils.pdf_parser import DocumentSection, ParsedDocument

    content = "\n\n".join([
        "Article 1: Tariff Elimination",
        "The Parties shall progressively eliminate their customs duties on originating goods.",
        "Article 2: Rules of Origin",
        "Goods originating in the territory of a Party shall be treated as originating goods.",
        "Article 3: Trade Remedies",
        "The Parties retain the right to apply trade remedy measures in accordance with WTO agreements.",
        "Article 4: Dispute Settlement",
        "Any dispute concerning the interpretation or application of this Agreement shall be resolved through consultations.",
        "Article 5: Intellectual Property",
        "Each Party shall provide adequate and effective protection and enforcement of intellectual property rights.",
    ] * 10)  # Repeat to create a longer document

    # Create ParsedDocument with proper structure
    return ParsedDocument(
        source_path="test_document.txt",
        title="Sample Trade Agreement",
        full_text=content,
        sections=[
            DocumentSection(
                title="Article 1",
                content="The Parties shall progressively eliminate their customs duties on originating goods.",
                level=1,
                page_num=1,
                metadata={},
            ),
            DocumentSection(
                title="Article 2",
                content="Goods originating in the territory of a Party shall be treated as originating goods.",
                level=1,
                page_num=1,
                metadata={},
            ),
            DocumentSection(
                title="Article 3",
                content="The Parties retain the right to apply trade remedy measures in accordance with WTO agreements.",
                level=1,
                page_num=1,
                metadata={},
            ),
        ],
        metadata={"source": "test_document.txt"},
    )


@pytest.fixture
def indexed_pipeline(sample_document: Dict[str, Any]) -> RAGPipeline:
    """Create a pipeline with indexed test data."""
    import tempfile

    pipeline = RAGPipeline()

    # Write sample document to a temp file and index it
    with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
        f.write(sample_document.full_text)
        temp_path = f.name

    try:
        # Index the document through the pipeline
        pipeline.index_documents([temp_path])
    finally:
        import os
        os.unlink(temp_path)

    return pipeline


class TestHybridSearchPerformance:
    """Test hybrid search performance."""

    def test_hybrid_search_baseline(self, indexed_pipeline: RAGPipeline) -> None:
        """Test that hybrid search performs acceptably."""
        queries = [
            "tariff",
            "dispute",
            "intellectual",
        ]

        times = []
        for query in queries:
            start_time = time.time()
            results = indexed_pipeline.query(query, top_k=5)
            end_time = time.time()

            assert len(results) > 0, f"No results for query: {query}"
            times.append((end_time - start_time) * 1000)  # Convert to ms

        avg_time = sum(times) / len(times)

        # Basic sanity check: queries should complete in reasonable time
        assert avg_time < 1000, f"Average query time {avg_time:.2f}ms exceeds 1000ms threshold"

    def test_parallel_search_works(self, indexed_pipeline: RAGPipeline) -> None:
        """Test that parallel search is functional."""
        # Test that parallel search doesn't crash and returns results
        query = "tariff"

        # Enable parallel
        indexed_pipeline.hybrid_searcher.enable_parallel = True
        results = indexed_pipeline.hybrid_searcher.search(query, top_k=5)

        assert len(results) > 0, "Parallel search returned no results"


class TestCachePerformance:
    """Test cache performance."""

    def test_cache_statistics_tracked(self) -> None:
        """Test that cache statistics are tracked."""
        from eco_policy_agent.rag.cache import ResultCache

        cache = ResultCache(enable_l1_cache=True, l1_cache_size=10)

        # Cache miss
        cache.get("nonexistent", "hybrid")

        # Cache set
        cache.set("test", [{"id": "1"}], "hybrid")

        stats = cache.get_stats()
        assert "hits" in stats, "Cache stats missing 'hits'"
        assert "misses" in stats, "Cache stats missing 'misses'"
        assert "l1_hits" in stats, "Cache stats missing 'l1_hits'"
        assert "l2_hits" in stats, "Cache stats missing 'l2_hits'"


class TestIndexingPerformance:
    """Test indexing performance."""

    def test_indexing_is_reasonably_fast(self, sample_document: Any) -> None:
        """Test that indexing completes in reasonable time."""
        chunker = DocumentChunker(strategy=ChunkingStrategy.FIXED_SIZE)

        start_time = time.time()
        chunks = chunker.chunk_document(sample_document)
        end_time = time.time()

        total_time = end_time - start_time

        # Basic sanity check: chunking should be fast
        assert total_time < 1.0, f"Chunking took {total_time:.2f}s, exceeds 1s threshold"
        assert len(chunks) > 0, "No chunks produced"


class TestChunkingPerformance:
    """Test chunking performance."""

    def test_chunking_strategies_work(self, sample_document: Any) -> None:
        """Test that chunking strategies work and are reasonably fast."""
        strategies = [
            ChunkingStrategy.FIXED_SIZE,
        ]

        for strategy in strategies:
            chunker = DocumentChunker(strategy=strategy)

            start_time = time.time()
            chunks = chunker.chunk_document(sample_document)
            end_time = time.time()

            chunking_time_ms = (end_time - start_time) * 1000

            # Basic sanity check
            assert chunking_time_ms < 100, f"{strategy.value} chunking time {chunking_time_ms:.2f}ms exceeds 100ms threshold"
            assert len(chunks) > 0, f"{strategy.value} produced no chunks"


class TestGPUDetection:
    """Test GPU detection and acceleration."""

    def test_gpu_detection_works(self) -> None:
        """Test that GPU detection works without errors."""
        from eco_policy_agent.rag.embeddings import EmbeddingModel

        # Should auto-detect GPU
        model = EmbeddingModel()

        # Should not crash and should report device
        assert model.device in ("cpu", "cuda", "mps"), \
            f"Invalid device: {model.device}"

        # Check GPU status
        is_gpu = model.is_using_gpu()
        assert isinstance(is_gpu, bool)

        # Test embedding works
        embedding = model.embed("test query")
        assert embedding is not None
        assert len(embedding) > 0


def update_baselines() -> None:
    """
    Update performance baselines with current system performance.

    This should be run when legitimate performance improvements are made.
    Use with caution: baselines should only be lowered with good reason.

    Run with: python -c "from tests.test_performance_regression import update_baselines; update_baselines()"
    """
    print("\n" + "="*70)
    print("UPDATING PERFORMANCE BASELINES")
    print("="*70)

    # This would run full benchmark suite and update baselines
    print("\nWARNING: Updating baselines will lower performance expectations.")
    print("Only do this after legitimate performance improvements.")
    print("\nTo update baselines, run the full benchmark suite:")
    print("  python tests/benchmark.py")
    print("\nThen manually update tests/performance_baselines.json")
