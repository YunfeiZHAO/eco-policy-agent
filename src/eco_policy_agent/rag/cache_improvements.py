"""
Enhanced caching with semantic similarity fallback.

This module extends the base cache with the ability to find semantically
similar cached queries when an exact match is not found.
"""

from typing import Any

import numpy as np


class SemanticCache:
    """
    Enhanced cache with semantic similarity matching.

    When an exact query match is not found, this cache can return
    results from semantically similar queries, improving cache hit rates.

    Features:
    - Exact match caching (inherits from ResultCache)
    - Semantic similarity fallback using embeddings
    - Configurable similarity threshold
    - Fallback only when similarity is high enough
    """

    def __init__(
        self,
        base_cache,  # ResultCache instance
        embedding_model,
        similarity_threshold: float = 0.85,
        max_similar_queries: int = 3,
    ):
        """
        Initialize semantic cache.

        Args:
            base_cache: Base ResultCache instance for exact matching
            embedding_model: Embedding model for computing similarity
            similarity_threshold: Minimum similarity to use cached results (0-1)
            max_similar_queries: Maximum number of similar queries to check
        """
        self.base_cache = base_cache
        self.embedding_model = embedding_model
        self.similarity_threshold = similarity_threshold
        self.max_similar_queries = max_similar_queries

        # Store query embeddings for similarity search
        self.query_embeddings: dict[str, np.ndarray] = {}
        self._rebuild_embeddings()

    def get(
        self,
        query: str,
        method: str = "hybrid",
        use_semantic_fallback: bool = True,
    ) -> list[dict[str, Any]] | None:
        """
        Retrieve cached results with semantic fallback.

        Args:
            query: Query string
            method: Search method used
            use_semantic_fallback: Whether to try semantic similarity if no exact match

        Returns:
            Cached results or None
        """
        # Try exact match first
        results: list[dict[str, Any]] | None = self.base_cache.get(query, method)
        if results is not None:
            return results

        # If no exact match and semantic fallback is enabled
        if not use_semantic_fallback:
            return None

        # Try to find semantically similar queries
        similar_results = self._find_similar_cached_results(query, method)
        return similar_results

    def set(
        self,
        query: str,
        results: list[dict[str, Any]],
        method: str = "hybrid",
    ) -> None:
        """
        Cache results for a query.

        Args:
            query: Query string
            results: Results to cache
            method: Search method used
        """
        # Store in base cache
        self.base_cache.set(query, results, method)

        # Update query embeddings
        cache_key = self.base_cache._generate_cache_key(query, method)
        try:
            embedding = self.embedding_model.embed_query(query)
            self.query_embeddings[cache_key] = np.array(embedding)
        except Exception:
            # Embedding generation failed, skip
            pass

    def _find_similar_cached_results(
        self,
        query: str,
        method: str,
    ) -> list[dict[str, Any]] | None:
        """
        Find results from semantically similar cached queries.

        Args:
            query: Query string
            method: Search method used

        Returns:
            Best matching cached results or None
        """
        if not self.query_embeddings:
            return None

        try:
            # Generate query embedding
            query_embedding = np.array(self.embedding_model.embed_query(query))

        except Exception:
            return None

        # Find similar queries
        best_match_key = None
        best_similarity = 0.0

        for cache_key, cached_embedding in self.query_embeddings.items():
            # Check method matches
            if cache_key in self.base_cache.metadata:
                entry = self.base_cache.metadata[cache_key]
                if entry.get("method") != method:
                    continue

            # Compute cosine similarity
            similarity = self._cosine_similarity(query_embedding, cached_embedding)

            if similarity > best_similarity and similarity >= self.similarity_threshold:
                best_similarity = similarity
                best_match_key = cache_key

        if best_match_key is None:
            return None

        # Load and return the cached results
        cache_file = self.base_cache.cache_dir / f"{best_match_key}.pkl"

        try:
            import pickle
            with open(cache_file, "rb") as f:
                loaded_results: list[dict[str, Any]] = pickle.load(f)

            # Update stats to indicate this was a semantic hit
            self.base_cache.stats["hits"] += 1

            return loaded_results

        except Exception:
            return None

    def _cosine_similarity(self, a: np.ndarray, b: np.ndarray) -> float:
        """
        Compute cosine similarity between two vectors.

        Args:
            a: First vector
            b: Second vector

        Returns:
            Similarity score between 0 and 1
        """
        dot_product = np.dot(a, b)
        norm_a = np.linalg.norm(a)
        norm_b = np.linalg.norm(b)

        if norm_a == 0 or norm_b == 0:
            return 0.0

        return float(dot_product / (norm_a * norm_b))

    def _rebuild_embeddings(self) -> None:
        """Rebuild query embeddings from existing cache metadata."""
        for cache_key, entry in self.base_cache.metadata.items():
            query = entry.get("query", "")
            if query:
                try:
                    embedding = self.embedding_model.embed_query(query)
                    self.query_embeddings[cache_key] = np.array(embedding)
                except Exception:
                    continue

    def clear(self) -> None:
        """Clear all cached entries."""
        self.base_cache.clear()
        self.query_embeddings.clear()

    def get_stats(self) -> dict[str, Any]:
        """Get cache statistics."""
        stats: dict[str, Any] = self.base_cache.get_stats()
        stats["semantic_enabled"] = True
        stats["indexed_queries"] = len(self.query_embeddings)
        return stats


def create_semantic_cache(
    base_cache,
    embedding_model,
    similarity_threshold: float = 0.85,
) -> SemanticCache:
    """
    Create a semantic cache from a base cache.

    Args:
        base_cache: Base ResultCache instance
        embedding_model: Embedding model
        similarity_threshold: Minimum similarity for semantic fallback

    Returns:
        SemanticCache instance
    """
    return SemanticCache(
        base_cache=base_cache,
        embedding_model=embedding_model,
        similarity_threshold=similarity_threshold,
    )
