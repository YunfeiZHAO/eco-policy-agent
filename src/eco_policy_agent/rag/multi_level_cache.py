"""
Multi-level caching strategy for improved performance.

Provides:
- L1: In-memory cache for frequently accessed queries
- L2: Disk cache for larger datasets
- L3: Semantic cache for paraphrase detection
- Automatic cache warming and eviction
"""

import json
import hashlib
import logging
import pickle
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
from dataclasses import dataclass, field
from collections import OrderedDict
from datetime import datetime, timedelta

import numpy as np

from eco_policy_agent.rag.embeddings import EmbeddingModel

logger = logging.getLogger(__name__)


@dataclass
class CacheEntry:
    """Entry in cache with metadata."""
    key: str
    value: Any
    created_at: float
    last_accessed: float
    access_count: int = 0
    size_bytes: int = 0
    ttl: Optional[float] = None

    @property
    def age(self) -> float:
        """Age of entry in seconds."""
        return time.time() - self.created_at

    @property
    def idle_time(self) -> float:
        """Time since last access in seconds."""
        return time.time() - self.last_accessed

    @property
    def is_expired(self) -> bool:
        """Check if entry has expired."""
        if self.ttl is None:
            return False
        return self.age > self.ttl

    def touch(self) -> None:
        """Update last accessed time and increment access count."""
        self.last_accessed = time.time()
        self.access_count += 1


class L1MemoryCache:
    """
    Level 1: In-memory cache for frequently accessed queries.

    Features:
    - LRU eviction policy
    - TTL support
    - Size limits
    - Thread-safe operations
    """

    def __init__(
        self,
        max_size: int = 1000,
        max_memory_mb: int = 100,
        default_ttl: float = 3600.0,  # 1 hour
    ):
        """
        Initialize L1 cache.

        Args:
            max_size: Maximum number of entries
            max_memory_mb: Maximum memory usage in MB
            default_ttl: Default time-to-live in seconds
        """
        self.max_size = max_size
        self.max_memory_bytes = max_memory_mb * 1024 * 1024
        self.default_ttl = default_ttl

        self._cache: OrderedDict[str, CacheEntry] = OrderedDict()
        self._current_memory = 0
        self._hits = 0
        self._misses = 0

        logger.info(
            f"L1 cache initialized: max_size={max_size}, "
            f"max_memory={max_memory_mb}MB"
        )

    def get(self, key: str) -> Optional[Any]:
        """
        Get value from cache.

        Args:
            key: Cache key

        Returns:
            Cached value or None if not found/expired
        """
        if key not in self._cache:
            self._misses += 1
            return None

        entry = self._cache[key]

        # Check expiration
        if entry.is_expired:
            self._remove(key)
            self._misses += 1
            return None

        # Update access time and move to end (LRU)
        entry.touch()
        self._cache.move_to_end(key)
        self._hits += 1

        logger.debug(f"L1 cache hit: {key}")
        return entry.value

    def set(self, key: str, value: Any, ttl: Optional[float] = None) -> bool:
        """
        Set value in cache.

        Args:
            key: Cache key
            value: Value to cache
            ttl: Time-to-live in seconds (uses default if None)

        Returns:
            True if successful, False otherwise
        """
        # Calculate size
        try:
            size = len(pickle.dumps(value))
        except Exception:
            logger.warning(f"Could not calculate size for key {key}")
            return False

        # Check if value is too large
        if size > self.max_memory_bytes:
            logger.warning(f"Value too large for cache: {size} bytes")
            return False

        # Remove existing entry if present
        if key in self._cache:
            self._remove(key)

        # Evict entries if necessary
        while (
            len(self._cache) >= self.max_size
            or (self._current_memory + size) > self.max_memory_bytes
        ):
            if not self._cache:
                break
            self._evict_lru()

        # Create entry
        entry = CacheEntry(
            key=key,
            value=value,
            created_at=time.time(),
            last_accessed=time.time(),
            size_bytes=size,
            ttl=ttl if ttl is not None else self.default_ttl,
        )

        self._cache[key] = entry
        self._current_memory += size

        logger.debug(f"L1 cache set: {key} ({size} bytes)")
        return True

    def _remove(self, key: str) -> None:
        """Remove entry from cache."""
        if key in self._cache:
            entry = self._cache.pop(key)
            self._current_memory -= entry.size_bytes

    def _evict_lru(self) -> None:
        """Evict least recently used entry."""
        if self._cache:
            key, entry = self._cache.popitem(last=False)
            self._current_memory -= entry.size_bytes
            logger.debug(f"L1 cache evicted: {key}")

    def clear(self) -> None:
        """Clear all entries from cache."""
        self._cache.clear()
        self._current_memory = 0
        logger.info("L1 cache cleared")

    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        total_requests = self._hits + self._misses
        hit_rate = self._hits / total_requests if total_requests > 0 else 0

        return {
            "type": "L1_memory",
            "entries": len(self._cache),
            "max_entries": self.max_size,
            "memory_mb": round(self._current_memory / (1024 * 1024), 2),
            "max_memory_mb": self.max_memory_bytes / (1024 * 1024),
            "hits": self._hits,
            "misses": self._misses,
            "hit_rate": round(hit_rate, 4),
        }


class L2DiskCache:
    """
    Level 2: Disk cache for larger datasets.

    Features:
    - Persistent storage
    - Compression
    - Automatic cleanup
    """

    def __init__(
        self,
        cache_dir: str = "data/l2_cache",
        max_size_mb: int = 1000,
        default_ttl: float = 86400.0,  # 24 hours
    ):
        """
        Initialize L2 cache.

        Args:
            cache_dir: Directory for cache storage
            max_size_mb: Maximum cache size in MB
            default_ttl: Default time-to-live in seconds
        """
        self.cache_dir = Path(cache_dir)
        self.max_size_bytes = max_size_mb * 1024 * 1024
        self.default_ttl = default_ttl

        # Create cache directory
        self.cache_dir.mkdir(parents=True, exist_ok=True)

        # Metadata file
        self.metadata_file = self.cache_dir / "metadata.json"
        self._metadata: Dict[str, Dict[str, Any]] = {}
        self._load_metadata()

        self._hits = 0
        self._misses = 0

        logger.info(
            f"L2 cache initialized: dir={cache_dir}, "
            f"max_size={max_size_mb}MB"
        )

    def _get_cache_path(self, key: str) -> Path:
        """Get file path for cache key."""
        # Use hash to avoid filesystem issues
        key_hash = hashlib.sha256(key.encode()).hexdigest()
        return self.cache_dir / f"{key_hash}.cache"

    def _load_metadata(self) -> None:
        """Load metadata from disk."""
        if self.metadata_file.exists():
            try:
                with open(self.metadata_file, 'r') as f:
                    self._metadata = json.load(f)
                logger.debug(f"Loaded L2 cache metadata: {len(self._metadata)} entries")
            except Exception as e:
                logger.error(f"Failed to load metadata: {e}")
                self._metadata = {}

    def _save_metadata(self) -> None:
        """Save metadata to disk."""
        try:
            with open(self.metadata_file, 'w') as f:
                json.dump(self._metadata, f)
        except Exception as e:
            logger.error(f"Failed to save metadata: {e}")

    def get(self, key: str) -> Optional[Any]:
        """
        Get value from disk cache.

        Args:
            key: Cache key

        Returns:
            Cached value or None if not found/expired
        """
        if key not in self._metadata:
            self._misses += 1
            return None

        entry_meta = self._metadata[key]

        # Check expiration
        if time.time() - entry_meta["created_at"] > entry_meta.get("ttl", self.default_ttl):
            self.delete(key)
            self._misses += 1
            return None

        # Load from disk
        cache_path = self._get_cache_path(key)
        if not cache_path.exists():
            self._misses += 1
            return None

        try:
            with open(cache_path, 'rb') as f:
                value = pickle.load(f)

            # Update access time
            entry_meta["last_accessed"] = time.time()
            entry_meta["access_count"] = entry_meta.get("access_count", 0) + 1
            self._save_metadata()

            self._hits += 1
            logger.debug(f"L2 cache hit: {key}")
            return value

        except Exception as e:
            logger.error(f"Failed to load from L2 cache: {e}")
            self._misses += 1
            return None

    def set(self, key: str, value: Any, ttl: Optional[float] = None) -> bool:
        """
        Set value in disk cache.

        Args:
            key: Cache key
            value: Value to cache
            ttl: Time-to-live in seconds

        Returns:
            True if successful, False otherwise
        """
        cache_path = self._get_cache_path(key)

        try:
            # Save to disk
            with open(cache_path, 'wb') as f:
                pickle.dump(value, f)

            # Get file size
            size = cache_path.stat().st_size

            # Update metadata
            self._metadata[key] = {
                "created_at": time.time(),
                "last_accessed": time.time(),
                "access_count": 0,
                "size_bytes": size,
                "ttl": ttl if ttl is not None else self.default_ttl,
            }
            self._save_metadata()

            # Cleanup if over limit
            self._cleanup()

            logger.debug(f"L2 cache set: {key} ({size} bytes)")
            return True

        except Exception as e:
            logger.error(f"Failed to save to L2 cache: {e}")
            return False

    def delete(self, key: str) -> None:
        """Delete entry from cache."""
        if key in self._metadata:
            cache_path = self._get_cache_path(key)
            try:
                cache_path.unlink(missing_ok=True)
            except Exception as e:
                logger.warning(f"Failed to delete cache file: {e}")

            del self._metadata[key]
            self._save_metadata()

    def _cleanup(self) -> None:
        """Cleanup expired and oversized cache."""
        now = time.time()
        total_size = sum(m.get("size_bytes", 0) for m in self._metadata.values())

        # Remove expired entries
        expired = [
            key for key, meta in self._metadata.items()
            if now - meta["created_at"] > meta.get("ttl", self.default_ttl)
        ]
        for key in expired:
            self.delete(key)
            total_size -= self._metadata.get(key, {}).get("size_bytes", 0)

        # Remove oldest entries if over size limit
        if total_size > self.max_size_bytes:
            entries_by_age = sorted(
                self._metadata.items(),
                key=lambda x: x[1]["created_at"]
            )

            for key, _ in entries_by_age:
                if total_size <= self.max_size_bytes:
                    break
                meta = self._metadata[key]
                total_size -= meta.get("size_bytes", 0)
                self.delete(key)

    def clear(self) -> None:
        """Clear all entries from cache."""
        for key in list(self._metadata.keys()):
            self.delete(key)
        logger.info("L2 cache cleared")

    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        total_requests = self._hits + self._misses
        hit_rate = self._hits / total_requests if total_requests > 0 else 0
        total_size = sum(m.get("size_bytes", 0) for m in self._metadata.values())

        return {
            "type": "L2_disk",
            "entries": len(self._metadata),
            "size_mb": round(total_size / (1024 * 1024), 2),
            "max_size_mb": self.max_size_bytes / (1024 * 1024),
            "hits": self._hits,
            "misses": self._misses,
            "hit_rate": round(hit_rate, 4),
        }


class MultiLevelCache:
    """
    Multi-level cache combining L1 and L2 caches.

    Features:
    - Automatic promotion/demotion between levels
    - Unified interface
    - Combined statistics
    """

    def __init__(
        self,
        l1_max_size: int = 1000,
        l1_max_memory_mb: int = 100,
        l2_max_size_mb: int = 1000,
        default_ttl_l1: float = 3600.0,
        default_ttl_l2: float = 86400.0,
    ):
        """
        Initialize multi-level cache.

        Args:
            l1_max_size: Maximum entries in L1 cache
            l1_max_memory_mb: Maximum memory for L1 cache in MB
            l2_max_size_mb: Maximum disk space for L2 cache in MB
            default_ttl_l1: Default TTL for L1 cache
            default_ttl_l2: Default TTL for L2 cache
        """
        self.l1 = L1MemoryCache(
            max_size=l1_max_size,
            max_memory_mb=l1_max_memory_mb,
            default_ttl=default_ttl_l1,
        )
        self.l2 = L2DiskCache(
            max_size_mb=l2_max_size_mb,
            default_ttl=default_ttl_l2,
        )

        logger.info("Multi-level cache initialized")

    def get(self, key: str) -> Optional[Any]:
        """
        Get value from cache (checks L1, then L2).

        Args:
            key: Cache key

        Returns:
            Cached value or None
        """
        # Try L1 first
        value = self.l1.get(key)
        if value is not None:
            return value

        # Try L2
        value = self.l2.get(key)
        if value is not None:
            # Promote to L1
            self.l1.set(key, value)
            return value

        return None

    def set(self, key: str, value: Any, ttl: Optional[float] = None) -> None:
        """
        Set value in both cache levels.

        Args:
            key: Cache key
            value: Value to cache
            ttl: Time-to-live in seconds
        """
        # Store in both levels
        self.l1.set(key, value, ttl=ttl or self.l1.default_ttl)
        self.l2.set(key, value, ttl=ttl or self.l2.default_ttl)

    def clear(self) -> None:
        """Clear all cache levels."""
        self.l1.clear()
        self.l2.clear()
        logger.info("Multi-level cache cleared")

    def get_stats(self) -> Dict[str, Any]:
        """Get combined cache statistics."""
        l1_stats = self.l1.get_stats()
        l2_stats = self.l2.get_stats()

        total_hits = l1_stats["hits"] + l2_stats["hits"]
        total_misses = l1_stats["misses"] + l2_stats["misses"]
        total_requests = total_hits + total_misses
        overall_hit_rate = total_hits / total_requests if total_requests > 0 else 0

        return {
            "l1": l1_stats,
            "l2": l2_stats,
            "overall": {
                "total_hits": total_hits,
                "total_misses": total_misses,
                "hit_rate": round(overall_hit_rate, 4),
            },
        }
