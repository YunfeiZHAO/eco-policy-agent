"""
Query result caching for improved performance.

This module implements caching of query results to avoid redundant
retrieval operations for repeated queries.
"""

import hashlib
import json
import logging
import time
from pathlib import Path
from typing import Any
from datetime import datetime, timedelta
import pickle

logger = logging.getLogger(__name__)


class ResultCache:
    """
    Cache for query results with TTL support.

    Features:
    - Disk-based persistence
    - Time-to-live (TTL) expiration
    - Automatic cleanup of expired entries
    - Cache statistics and monitoring

    Rationale:
    - Users often ask similar questions
    - Retrieval is expensive (embedding generation, vector search)
    - Caching improves response time
    - Reduces load on vector database
    """

    def __init__(
        self,
        cache_dir: str = "data/query_cache",
        ttl_hours: int = 24,
        max_size: int = 1000,
    ):
        """
        Initialize the result cache.

        Args:
            cache_dir: Directory to store cache files
            ttl_hours: Time-to-live for cache entries in hours
            max_size: Maximum number of cached entries
        """
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

        self.ttl = timedelta(hours=ttl_hours)
        self.max_size = max_size

        # Statistics
        self.stats = {
            "hits": 0,
            "misses": 0,
            "evictions": 0,
            "expirations": 0,
        }

        # Load existing metadata
        self.metadata = self._load_metadata()

    def get(self, query: str, method: str = "hybrid", top_k: int = 5, hybrid_alpha: float = 0.5) -> list[dict[str, Any]] | None:
        """
        Retrieve cached results for a query.

        Args:
            query: Query string
            method: Search method used
            top_k: Number of results to return
            hybrid_alpha: Weight for vector search in hybrid method (0-1)

        Returns:
            Cached results or None if not found/expired
        """
        cache_key = self._generate_cache_key(query, method, top_k, hybrid_alpha)

        if cache_key not in self.metadata:
            self.stats["misses"] += 1
            return None

        entry = self.metadata[cache_key]

        # Check if expired
        if self._is_expired(entry):
            self._remove_entry(cache_key)
            self.stats["expirations"] += 1
            self.stats["misses"] += 1
            return None

        # Load cached results
        cache_file = self.cache_dir / f"{cache_key}.pkl"

        try:
            with open(cache_file, "rb") as f:
                results = pickle.load(f)

            # Update access time
            entry["last_accessed"] = datetime.now().isoformat()
            entry["access_count"] += 1
            self._save_metadata()

            self.stats["hits"] += 1
            return results

        except Exception as e:
            # Cache corrupted, remove it
            self._remove_entry(cache_key)
            self.stats["misses"] += 1
            return None

    def set(
        self,
        query: str,
        results: list[dict[str, Any]],
        method: str = "hybrid",
        top_k: int = 5,
        hybrid_alpha: float = 0.5,
    ) -> None:
        """
        Cache results for a query.

        Args:
            query: Query string
            results: Results to cache
            method: Search method used
            top_k: Number of results to return
            hybrid_alpha: Weight for vector search in hybrid method (0-1)
        """
        # Enforce max size by evicting oldest entries
        if len(self.metadata) >= self.max_size:
            self._evict_oldest()

        cache_key = self._generate_cache_key(query, method, top_k, hybrid_alpha)

        # Save results to disk
        cache_file = self.cache_dir / f"{cache_key}.pkl"

        try:
            with open(cache_file, "wb") as f:
                pickle.dump(results, f)

            # Update metadata
            now = datetime.now()
            self.metadata[cache_key] = {
                "query": query,
                "method": method,
                "created": now.isoformat(),
                "last_accessed": now.isoformat(),
                "access_count": 0,
                "result_count": len(results),
                "expires": (now + self.ttl).isoformat(),
            }

            self._save_metadata()

        except Exception as e:
            # Failed to cache, continue without caching
            logger.warning("Failed to cache results: %s", e)

    def clear(self) -> None:
        """Clear all cached entries."""
        # Remove all cache files
        for cache_file in self.cache_dir.glob("*.pkl"):
            cache_file.unlink()

        # Clear metadata
        self.metadata = {}
        self._save_metadata()

        # Reset stats
        self.stats = {k: 0 for k in self.stats}

    def cleanup_expired(self) -> int:
        """
        Remove all expired entries from cache.

        Returns:
            Number of entries removed
        """
        expired_keys = []

        for cache_key, entry in self.metadata.items():
            if self._is_expired(entry):
                expired_keys.append(cache_key)

        for cache_key in expired_keys:
            self._remove_entry(cache_key)
            self.stats["expirations"] += 1

        return len(expired_keys)

    def get_stats(self) -> dict[str, Any]:
        """
        Get cache statistics.

        Returns:
            dictionary with cache statistics
        """
        total_requests = self.stats["hits"] + self.stats["misses"]
        hit_rate = self.stats["hits"] / total_requests if total_requests > 0 else 0

        return {
            **self.stats,
            "total_entries": len(self.metadata),
            "hit_rate": hit_rate,
            "ttl_hours": self.ttl.total_seconds() / 3600,
            "max_size": self.max_size,
        }

    def _generate_cache_key(self, query: str, method: str, top_k: int = 5, hybrid_alpha: float = 0.5) -> str:
        """Generate a cache key from query, method, top_k and hybrid_alpha."""
        content = f"{method}:{top_k}:{hybrid_alpha}:{query.lower().strip()}"
        return hashlib.md5(content.encode()).hexdigest()

    def _is_expired(self, entry: dict) -> bool:
        """Check if a cache entry is expired."""
        expires = datetime.fromisoformat(entry["expires"])
        return datetime.now() > expires

    def _remove_entry(self, cache_key: str) -> None:
        """Remove a cache entry."""
        # Remove cache file
        cache_file = self.cache_dir / f"{cache_key}.pkl"
        cache_file.unlink(missing_ok=True)

        # Remove from metadata
        self.metadata.pop(cache_key, None)
        self._save_metadata()

    def _evict_oldest(self) -> None:
        """Evict the oldest entry (least recently used)."""
        if not self.metadata:
            return

        # Find least recently accessed entry
        oldest_key = min(
            self.metadata.keys(),
            key=lambda k: self.metadata[k]["last_accessed"]
        )

        self._remove_entry(oldest_key)
        self.stats["evictions"] += 1

    def _load_metadata(self) -> dict:
        """Load cache metadata from disk."""
        metadata_file = self.cache_dir / "metadata.json"

        if metadata_file.exists():
            try:
                with open(metadata_file) as f:
                    return json.load(f)
            except Exception:
                return {}

        return {}

    def _save_metadata(self) -> None:
        """Save cache metadata to disk."""
        metadata_file = self.cache_dir / "metadata.json"

        try:
            with open(metadata_file, "w") as f:
                json.dump(self.metadata, f, indent=2)
        except Exception as e:
            logger.warning("Failed to save cache metadata: %s", e)


class SemanticCache(ResultCache):
    """
    Semantic cache that matches similar queries.

    Unlike standard cache that requires exact query match,
    semantic cache uses embeddings to find similar queries.

    Rationale:
    - Users may phrase similar queries differently
    - "data protection" and "privacy rules" are semantically similar
    - Increases cache hit rate for paraphrased queries
    """

    def __init__(
        self,
        cache_dir: str = "data/semantic_cache",
        ttl_hours: int = 24,
        max_size: int = 1000,
        similarity_threshold: float = 0.85,
    ):
        """
        Initialize semantic cache.

        Args:
            cache_dir: Directory to store cache files
            ttl_hours: Time-to-live for cache entries
            max_size: Maximum number of cached entries
            similarity_threshold: Minimum similarity for cache match [0, 1]
        """
        super().__init__(cache_dir, ttl_hours, max_size)
        self.similarity_threshold = similarity_threshold

        # Lazy load embedding model
        self.embedding_model = None

    def get(self, query: str, method: str = "hybrid", top_k: int = 5, hybrid_alpha: float = 0.5) -> list[dict[str, Any]] | None:
        """
        Retrieve cached results using semantic matching.

        Args:
            query: Query string
            method: Search method
            top_k: Number of results to return
            hybrid_alpha: Weight for vector search in hybrid method (0-1)

        Returns:
            Cached results from semantically similar query
        """
        # Import here to avoid circular dependency
        from schema_to_workforce.rag.embeddings import EmbeddingModel

        # Lazy load embedding model
        if self.embedding_model is None:
            self.embedding_model = EmbeddingModel()

        # Generate query embedding
        query_emb = self.embedding_model.embed(query)

        # Find semantically similar cached queries
        for cache_key, entry in self.metadata.items():
            if entry["method"] != method:
                continue

            if entry.get("top_k", 5) != top_k:
                continue

            if entry.get("hybrid_alpha", 0.5) != hybrid_alpha:
                continue

            if self._is_expired(entry):
                continue

            # Calculate similarity
            cached_query = entry["query"]
            cached_emb = entry.get("embedding")

            if cached_emb is None:
                # Generate embedding for cached query
                cached_emb = self.embedding_model.embed(cached_query)
                entry["embedding"] = cached_emb.tolist()
                self._save_metadata()

            # Cosine similarity
            similarity = self._cosine_similarity(query_emb, cached_emb)

            if similarity >= self.similarity_threshold:
                # Found semantically similar query
                cache_file = self.cache_dir / f"{cache_key}.pkl"

                try:
                    with open(cache_file, "rb") as f:
                        results = pickle.load(f)

                    # Update metadata
                    entry["last_accessed"] = datetime.now().isoformat()
                    entry["access_count"] += 1
                    self._save_metadata()

                    self.stats["hits"] += 1
                    return results

                except Exception:
                    continue

        # No semantically similar query found
        self.stats["misses"] += 1
        return None

    def set(
        self,
        query: str,
        results: list[dict[str, Any]],
        method: str = "hybrid",
        top_k: int = 5,
        hybrid_alpha: float = 0.5,
    ) -> None:
        """
        Cache results with query embedding.

        Args:
            query: Query string
            results: Results to cache
            method: Search method
            top_k: Number of results to return
            hybrid_alpha: Weight for vector search in hybrid method (0-1)
        """
        # Generate query embedding for semantic matching
        if self.embedding_model is None:
            from schema_to_workforce.rag.embeddings import EmbeddingModel
            self.embedding_model = EmbeddingModel()

        query_emb = self.embedding_model.embed(query).tolist()

        # Call parent set
        super().set(query, results, method, top_k, hybrid_alpha)

        # Add embedding and alpha to metadata
        cache_key = self._generate_cache_key(query, method, top_k, hybrid_alpha)
        if cache_key in self.metadata:
            self.metadata[cache_key]["embedding"] = query_emb
            self.metadata[cache_key]["top_k"] = top_k
            self.metadata[cache_key]["hybrid_alpha"] = hybrid_alpha
            self._save_metadata()

    def _cosine_similarity(self, vec1, vec2) -> float:
        """Calculate cosine similarity between two vectors."""
        import numpy as np

        a = np.array(vec1)
        b = np.array(vec2)

        return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))


def get_cache_stats(cache: ResultCache) -> str:
    """
    Get formatted cache statistics.

    Args:
        cache: Cache instance

    Returns:
        Formatted statistics string
    """
    stats = cache.get_stats()

    output = "\n=== Cache Statistics ===\n"
    output += f"Total entries: {stats['total_entries']}/{stats['max_size']}\n"
    output += f"Cache hits: {stats['hits']}\n"
    output += f"Cache misses: {stats['misses']}\n"
    output += f"Hit rate: {stats['hit_rate']:.1%}\n"
    output += f"Evictions: {stats['evictions']}\n"
    output += f"Expirations: {stats['expirations']}\n"
    output += f"TTL: {stats['ttl_hours']} hours\n"

    return output
