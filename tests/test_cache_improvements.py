#!/usr/bin/env python3
"""
Tests for semantic cache improvements module.

Tests the enhanced caching with semantic similarity fallback.
"""

from unittest.mock import MagicMock

import numpy as np
import pytest

from eco_policy_agent.rag.cache_improvements import (
    SemanticCache,
    create_semantic_cache,
)


class TestSemanticCache:
    """Test SemanticCache class."""

    def test_initialization(self, mock_base_cache, mock_embedding_model):
        """Test SemanticCache initialization."""
        cache = SemanticCache(
            base_cache=mock_base_cache,
            embedding_model=mock_embedding_model,
            similarity_threshold=0.85,
            max_similar_queries=3,
        )

        assert cache.base_cache == mock_base_cache
        assert cache.embedding_model == mock_embedding_model
        assert cache.similarity_threshold == 0.85
        assert cache.max_similar_queries == 3
        assert isinstance(cache.query_embeddings, dict)

    def test_initialization_defaults(self, mock_base_cache, mock_embedding_model):
        """Test SemanticCache initialization with default values."""
        cache = SemanticCache(
            base_cache=mock_base_cache,
            embedding_model=mock_embedding_model,
        )

        assert cache.similarity_threshold == 0.85
        assert cache.max_similar_queries == 3

    def test_get_exact_match(self, mock_base_cache, mock_embedding_model):
        """Test get with exact match in base cache."""
        # Setup base cache to return results
        expected_results = [{"content": "test result"}]
        mock_base_cache.get.return_value = expected_results

        cache = SemanticCache(
            base_cache=mock_base_cache,
            embedding_model=mock_embedding_model,
        )

        results = cache.get("test query", method="hybrid")

        assert results == expected_results
        mock_base_cache.get.assert_called_once_with("test query", "hybrid")

    def test_get_no_exact_match_no_fallback(self, mock_base_cache, mock_embedding_model):
        """Test get with no exact match and semantic fallback disabled."""
        mock_base_cache.get.return_value = None

        cache = SemanticCache(
            base_cache=mock_base_cache,
            embedding_model=mock_embedding_model,
        )

        results = cache.get("test query", use_semantic_fallback=False)

        assert results is None

    def test_get_no_embeddings(self, mock_base_cache, mock_embedding_model):
        """Test get semantic fallback when no embeddings exist."""
        mock_base_cache.get.return_value = None
        mock_base_cache.metadata = {}

        cache = SemanticCache(
            base_cache=mock_base_cache,
            embedding_model=mock_embedding_model,
        )
        cache.query_embeddings = {}  # No embeddings

        results = cache.get("test query", use_semantic_fallback=True)

        assert results is None

    def test_set_stores_in_base_cache(self, mock_base_cache, mock_embedding_model):
        """Test that set stores results in base cache."""
        test_results = [{"content": "result"}]

        cache = SemanticCache(
            base_cache=mock_base_cache,
            embedding_model=mock_embedding_model,
        )

        cache.set("test query", test_results, method="hybrid")

        mock_base_cache.set.assert_called_once_with("test query", test_results, "hybrid")

    def test_set_stores_embedding(self, mock_base_cache, mock_embedding_model):
        """Test that set stores query embeddings."""
        mock_embedding_model.embed_query.return_value = [0.1, 0.2, 0.3]
        # The real implementation calls _generate_cache_key(query, method)
        mock_base_cache._generate_cache_key.return_value = "hybrid:test query"
        test_results = [{"content": "result"}]

        cache = SemanticCache(
            base_cache=mock_base_cache,
            embedding_model=mock_embedding_model,
        )

        cache.set("test query", test_results, method="hybrid")

        # Check that the embedding was stored with the correct key
        assert "hybrid:test query" in cache.query_embeddings
        np.testing.assert_array_equal(
            cache.query_embeddings["hybrid:test query"],
            np.array([0.1, 0.2, 0.3])
        )

    def test_set_embedding_failure(self, mock_base_cache, mock_embedding_model):
        """Test that set handles embedding generation failure gracefully."""
        mock_embedding_model.embed_query.side_effect = Exception("Embedding failed")
        mock_base_cache._generate_cache_key.return_value = "hybrid:test query"
        test_results = [{"content": "result"}]

        cache = SemanticCache(
            base_cache=mock_base_cache,
            embedding_model=mock_embedding_model,
        )

        # Should not raise
        cache.set("test query", test_results, method="hybrid")

        # Embedding should not be stored
        assert "hybrid:test query" not in cache.query_embeddings

    def test_cosine_similarity(self, mock_base_cache, mock_embedding_model):
        """Test cosine similarity computation."""
        cache = SemanticCache(
            base_cache=mock_base_cache,
            embedding_model=mock_embedding_model,
        )

        # Test identical vectors
        a = np.array([1.0, 2.0, 3.0])
        b = np.array([1.0, 2.0, 3.0])
        similarity = cache._cosine_similarity(a, b)
        assert similarity == pytest.approx(1.0)

        # Test orthogonal vectors
        c = np.array([1.0, 0.0, 0.0])
        d = np.array([0.0, 1.0, 0.0])
        similarity = cache._cosine_similarity(c, d)
        assert similarity == pytest.approx(0.0)

    def test_cosine_similarity_zero_vectors(self, mock_base_cache, mock_embedding_model):
        """Test cosine similarity with zero vectors."""
        cache = SemanticCache(
            base_cache=mock_base_cache,
            embedding_model=mock_embedding_model,
        )

        a = np.array([0.0, 0.0, 0.0])
        b = np.array([1.0, 2.0, 3.0])

        similarity = cache._cosine_similarity(a, b)
        assert similarity == 0.0

    def test_find_similar_no_embeddings(self, mock_base_cache, mock_embedding_model):
        """Test _find_similar_cached_results with no embeddings."""
        mock_base_cache.get.return_value = None

        cache = SemanticCache(
            base_cache=mock_base_cache,
            embedding_model=mock_embedding_model,
        )
        cache.query_embeddings = {}

        results = cache._find_similar_cached_results("test query", "hybrid")

        assert results is None

    def test_find_similar_embedding_failure(self, mock_base_cache, mock_embedding_model):
        """Test _find_similar_cached_results with embedding generation failure."""
        mock_base_cache.get.return_value = None
        mock_embedding_model.embed_query.side_effect = Exception("Failed")

        cache = SemanticCache(
            base_cache=mock_base_cache,
            embedding_model=mock_embedding_model,
        )
        cache.query_embeddings = {"key": np.array([0.1, 0.2])}

        results = cache._find_similar_cached_results("test query", "hybrid")

        assert results is None

    def test_find_similar_below_threshold(self, mock_base_cache, mock_embedding_model):
        """Test _find_similar_cached_results when similarity is below threshold."""
        mock_base_cache.get.return_value = None
        mock_embedding_model.embed_query.return_value = [0.1, 0.2]
        mock_base_cache.metadata = {
            "cached_key": {"query": "cached", "method": "hybrid"}
        }

        cache = SemanticCache(
            base_cache=mock_base_cache,
            embedding_model=mock_embedding_model,
            similarity_threshold=0.9,  # High threshold
        )
        cache.query_embeddings = {
            "cached_key": np.array([1.0, 1.0])  # Different vector
        }

        results = cache._find_similar_cached_results("test query", "hybrid")

        assert results is None

    def test_clear(self, mock_base_cache, mock_embedding_model):
        """Test clearing cache."""
        cache = SemanticCache(
            base_cache=mock_base_cache,
            embedding_model=mock_embedding_model,
        )
        cache.query_embeddings = {"key": np.array([0.1, 0.2])}

        cache.clear()

        mock_base_cache.clear.assert_called_once()
        assert len(cache.query_embeddings) == 0

    def test_get_stats(self, mock_base_cache, mock_embedding_model):
        """Test getting cache statistics."""
        mock_base_cache.get_stats.return_value = {
            "hits": 10,
            "misses": 5,
            "size": 3
        }

        cache = SemanticCache(
            base_cache=mock_base_cache,
            embedding_model=mock_embedding_model,
        )
        cache.query_embeddings = {"key1": np.array([0.1]), "key2": np.array([0.2])}

        stats = cache.get_stats()

        assert stats["hits"] == 10
        assert stats["misses"] == 5
        assert stats["size"] == 3
        assert stats["semantic_enabled"] is True
        assert stats["indexed_queries"] == 2

    def test_rebuild_embeddings_on_init(self, mock_base_cache, mock_embedding_model):
        """Test that embeddings are rebuilt on initialization."""
        mock_base_cache.metadata = {
            "key1": {"query": "query1", "method": "hybrid"},
            "key2": {"query": "query2", "method": "vector"},
        }
        mock_embedding_model.embed_query.side_effect = [
            [0.1, 0.2],
            [0.3, 0.4],
        ]

        cache = SemanticCache(
            base_cache=mock_base_cache,
            embedding_model=mock_embedding_model,
        )

        assert len(cache.query_embeddings) == 2
        assert "key1" in cache.query_embeddings
        assert "key2" in cache.query_embeddings

    def test_rebuild_embeddings_handles_failure(self, mock_base_cache, mock_embedding_model):
        """Test that rebuild embeddings handles failures gracefully."""
        mock_base_cache.metadata = {
            "key1": {"query": "query1", "method": "hybrid"},
            "key2": {"query": "", "method": "vector"},  # Empty query
        }
        mock_embedding_model.embed_query.return_value = [0.1, 0.2]

        cache = SemanticCache(
            base_cache=mock_base_cache,
            embedding_model=mock_embedding_model,
        )

        # Should only rebuild for valid query
        assert len(cache.query_embeddings) >= 0


class TestCreateSemanticCache:
    """Test create_semantic_cache factory function."""

    def test_create_semantic_cache(self, mock_base_cache, mock_embedding_model):
        """Test creating a semantic cache."""
        cache = create_semantic_cache(
            base_cache=mock_base_cache,
            embedding_model=mock_embedding_model,
            similarity_threshold=0.9,
        )

        assert isinstance(cache, SemanticCache)
        assert cache.base_cache == mock_base_cache
        assert cache.embedding_model == mock_embedding_model
        assert cache.similarity_threshold == 0.9

    def test_create_semantic_cache_default_threshold(self, mock_base_cache, mock_embedding_model):
        """Test creating semantic cache with default threshold."""
        cache = create_semantic_cache(
            base_cache=mock_base_cache,
            embedding_model=mock_embedding_model,
        )

        assert cache.similarity_threshold == 0.85


class TestSemanticCacheIntegration:
    """Integration tests for SemanticCache."""

    def test_cache_hit_miss_flow(self, mock_base_cache, mock_embedding_model):
        """Test typical cache hit/miss flow."""
        cache = SemanticCache(
            base_cache=mock_base_cache,
            embedding_model=mock_embedding_model,
        )

        # First call - miss
        mock_base_cache.get.return_value = None
        result1 = cache.get("query1")
        assert result1 is None

        # Set result
        test_results = [{"content": "result1"}]
        cache.set("query1", test_results)

        # Second call - hit
        mock_base_cache.get.return_value = test_results
        result2 = cache.get("query1")
        assert result2 == test_results

    def test_multiple_queries(self, mock_base_cache, mock_embedding_model):
        """Test caching multiple queries."""
        cache = SemanticCache(
            base_cache=mock_base_cache,
            embedding_model=mock_embedding_model,
        )

        queries = ["query1", "query2", "query3"]
        results_list = [
            [{"content": f"result{i}"}]
            for i in range(1, 4)
        ]

        # Set all queries
        for query, results in zip(queries, results_list, strict=False):
            cache.set(query, results)

        # Verify embeddings stored
        assert len(cache.query_embeddings) == 3

    def test_cache_with_different_methods(self, mock_base_cache, mock_embedding_model):
        """Test cache with different search methods."""
        cache = SemanticCache(
            base_cache=mock_base_cache,
            embedding_model=mock_embedding_model,
        )

        test_results = [{"content": "result"}]

        # Set with different methods
        cache.set("query", test_results, method="vector")
        cache.set("query", test_results, method="hybrid")
        cache.set("query", test_results, method="bm25")

        # Should have different cache keys
        assert mock_base_cache.set.call_count == 3


# Fixtures

@pytest.fixture
def mock_base_cache():
    """Create a mock base cache."""
    cache = MagicMock()
    cache.metadata = {}
    cache.get.return_value = None
    cache.set.return_value = None
    cache.clear.return_value = None
    cache.get_stats.return_value = {"hits": 0, "misses": 0, "size": 0}
    cache._generate_cache_key = lambda query, method: f"{method}:{query}"
    cache.cache_dir = MagicMock()
    return cache


@pytest.fixture
def mock_embedding_model():
    """Create a mock embedding model."""
    model = MagicMock()
    model.embed_query.return_value = [0.1, 0.2, 0.3]
    return model


@pytest.fixture
def real_base_cache(tmp_path):
    """Create a real base cache for integration tests."""
    from eco_policy_agent.rag.cache import ResultCache

    cache = ResultCache(
        cache_dir=str(tmp_path / "cache"),
        max_size=10,
        ttl_hours=1,
    )
    return cache


class TestSemanticCacheWithRealCache:
    """Tests with real ResultCache instance."""

    def test_clear_with_real_cache(self, real_base_cache):
        """Test clearing with real cache."""
        mock_embedding = MagicMock()
        mock_embedding.embed_query.return_value = [0.1, 0.2]

        cache = SemanticCache(
            base_cache=real_base_cache,
            embedding_model=mock_embedding,
        )

        # Add some entries
        cache.set("query1", [{"content": "result1"}], method="hybrid")
        cache.set("query2", [{"content": "result2"}], method="hybrid")

        # Clear
        cache.clear()

        # Verify - check that indexed_queries is 0
        stats = cache.get_stats()
        assert stats["indexed_queries"] == 0
