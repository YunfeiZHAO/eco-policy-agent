"""
Database connection pooling and management.

Provides connection pooling for ChromaDB with automatic health checks,
reconnection, and performance monitoring.
"""

from .pool import (
    ChromaDBConnectionPool,
    ConnectionStats,
    PoolStats,
    close_global_pool,
    get_connection_pool,
)

__all__ = [
    "ChromaDBConnectionPool",
    "ConnectionStats",
    "PoolStats",
    "get_connection_pool",
    "close_global_pool",
]
