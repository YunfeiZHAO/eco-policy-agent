"""
Connection pooling and session management for ChromaDB.

Provides:
- Connection pooling for better concurrent performance
- Automatic reconnection on failure
- Health checks and monitoring
- Configurable pool size and timeouts
"""

import logging
import time
from dataclasses import dataclass, field
from threading import Lock, local
from typing import TYPE_CHECKING, Any

import chromadb
from chromadb.config import Settings

if TYPE_CHECKING:
    import chromadb.PersistentClient

logger = logging.getLogger(__name__)


@dataclass
class ConnectionStats:
    """Statistics for a connection."""
    created_at: float = field(default_factory=time.time)
    last_used: float = field(default_factory=time.time)
    use_count: int = 0
    error_count: int = 0
    is_healthy: bool = True

    @property
    def age(self) -> float:
        """Connection age in seconds."""
        return time.time() - self.created_at

    @property
    def idle_time(self) -> float:
        """Time since last use in seconds."""
        return time.time() - self.last_used


@dataclass
class PoolStats:
    """Statistics for the connection pool."""
    total_connections: int = 0
    active_connections: int = 0
    idle_connections: int = 0
    failed_connections: int = 0
    total_requests: int = 0
    total_errors: int = 0
    avg_request_time: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "total_connections": self.total_connections,
            "active_connections": self.active_connections,
            "idle_connections": self.idle_connections,
            "failed_connections": self.failed_connections,
            "total_requests": self.total_requests,
            "total_errors": self.total_errors,
            "avg_request_time": round(self.avg_request_time, 4),
        }


class ChromaDBConnectionPool:
    """
    Connection pool for ChromaDB clients.

    Features:
    - Connection pooling with configurable limits
    - Automatic health checks
    - Connection recycling
    - Thread-safe operations
    - Performance monitoring
    """

    def __init__(
        self,
        persist_directory: str = "data/chroma_db",
        max_connections: int = 10,
        min_connections: int = 2,
        connection_timeout: float = 30.0,
        max_connection_age: float = 3600.0,  # 1 hour
        max_idle_time: float = 600.0,  # 10 minutes
        health_check_interval: float = 60.0,  # 1 minute
    ):
        """
        Initialize the connection pool.

        Args:
            persist_directory: Directory for ChromaDB persistence
            max_connections: Maximum number of connections in pool
            min_connections: Minimum number of connections to maintain
            connection_timeout: Timeout for connection creation in seconds
            max_connection_age: Maximum age of connection before recycling
            max_idle_time: Maximum idle time before connection is closed
            health_check_interval: Interval between health checks
        """
        self.persist_directory = persist_directory
        self.max_connections = max_connections
        self.min_connections = min_connections
        self.connection_timeout = connection_timeout
        self.max_connection_age = max_connection_age
        self.max_idle_time = max_idle_time
        self.health_check_interval = health_check_interval

        # Connection storage
        self._connections: dict[str, tuple] = {}  # connection_id -> (client, stats)
        self._available: list[str] = []  # Available connection IDs
        self._in_use: dict[str, str] = {}  # thread_id -> connection_id

        # Thread safety
        self._lock = Lock()
        self._local = local()

        # Statistics
        self._stats = PoolStats()
        self._last_health_check = 0.0

        # Initialize minimum connections
        self._initialize_pool()

        logger.info(
            f"ChromaDB connection pool initialized: "
            f"max={max_connections}, min={min_connections}"
        )

    def _initialize_pool(self) -> None:
        """Initialize the pool with minimum connections."""
        logger.info(f"Initializing pool with {self.min_connections} connections...")
        for _ in range(self.min_connections):
            try:
                conn_id = self._create_connection()
                if conn_id:
                    self._available.append(conn_id)
            except Exception as e:
                logger.error(f"Failed to initialize connection: {e}")

        logger.info(f"Pool initialized with {len(self._available)} connections")

    def _create_connection(self) -> str | None:
        """
        Create a new ChromaDB connection.

        Returns:
            Connection ID or None if creation failed
        """
        try:
            client = chromadb.PersistentClient(
                path=self.persist_directory,
                settings=Settings(
                    anonymized_telemetry=False,
                    allow_reset=True,
                ),
            )

            # Test connection
            client.heartbeat()

            conn_id = f"conn_{time.time()}_{id(client)}"
            stats = ConnectionStats()

            with self._lock:
                self._connections[conn_id] = (client, stats)
                self._stats.total_connections += 1

            logger.debug(f"Created connection {conn_id}")
            return conn_id

        except Exception as e:
            logger.error(f"Failed to create connection: {e}")
            self._stats.failed_connections += 1
            return None

    def _health_check(self, conn_id: str) -> bool:
        """
        Check if a connection is healthy.

        Args:
            conn_id: Connection ID to check

        Returns:
            True if connection is healthy, False otherwise
        """
        if conn_id not in self._connections:
            return False

        client, stats = self._connections[conn_id]

        try:
            # Check connection age
            if stats.age > self.max_connection_age:
                logger.debug(f"Connection {conn_id} too old ({stats.age:.0f}s)")
                return False

            # Check idle time
            if stats.idle_time > self.max_idle_time:
                logger.debug(f"Connection {conn_id} idle too long ({stats.idle_time:.0f}s)")
                return False

            # Test heartbeat
            client.heartbeat()

            stats.is_healthy = True
            return True

        except Exception as e:
            logger.warning(f"Health check failed for {conn_id}: {e}")
            stats.is_healthy = False
            stats.error_count += 1
            return False

    def _close_connection(self, conn_id: str) -> None:
        """
        Close and remove a connection.

        Args:
            conn_id: Connection ID to close
        """
        if conn_id in self._connections:
            try:
                client, _ = self._connections[conn_id]
                # ChromaDB doesn't have explicit close, just remove reference
                del self._connections[conn_id]
                logger.debug(f"Closed connection {conn_id}")
            except Exception as e:
                logger.error(f"Error closing connection {conn_id}: {e}")

    def get_connection(self) -> Any | None:
        """
        Get a connection from the pool.

        Returns:
            ChromaDB client or None if no connection available
        """
        thread_id = str(id(self._local))

        # Check if thread already has a connection
        if thread_id in self._in_use:
            conn_id = self._in_use[thread_id]
            if conn_id in self._connections:
                client, stats = self._connections[conn_id]
                stats.last_used = time.time()
                stats.use_count += 1
                logger.debug(f"Reusing existing connection {conn_id}")
                return client

        with self._lock:
            # Periodic health check
            now = time.time()
            if now - self._last_health_check > self.health_check_interval:
                self._perform_health_checks()
                self._last_health_check = now

            # Try to get available connection
            while self._available:
                conn_id = self._available.pop(0)

                if self._health_check(conn_id):
                    self._in_use[thread_id] = conn_id
                    client, stats = self._connections[conn_id]
                    stats.last_used = time.time()
                    stats.use_count += 1
                    self._stats.active_connections += 1
                    self._stats.total_requests += 1
                    logger.debug(f"Assigned connection {conn_id}")
                    return client
                else:
                    # Remove unhealthy connection
                    self._close_connection(conn_id)

            # Create new connection if under limit
            if len(self._connections) < self.max_connections:
                conn_id_or_none = self._create_connection()
                if conn_id_or_none and self._health_check(conn_id_or_none):
                    conn_id = conn_id_or_none
                    self._in_use[thread_id] = conn_id
                    client, stats = self._connections[conn_id]
                    stats.last_used = time.time()
                    stats.use_count += 1
                    self._stats.active_connections += 1
                    self._stats.total_requests += 1
                    logger.debug(f"Created and assigned connection {conn_id}")
                    return client

            logger.warning("No available connections in pool")
            return None

    def return_connection(self, client: Any) -> None:
        """
        Return a connection to the pool.

        Args:
            client: ChromaDB client to return
        """
        thread_id = str(id(self._local))

        with self._lock:
            if thread_id in self._in_use:
                conn_id = self._in_use.pop(thread_id)

                # Verify it's the right connection
                if conn_id in self._connections:
                    stored_client, stats = self._connections[conn_id]
                    if stored_client is client:
                        self._available.append(conn_id)
                        self._stats.active_connections -= 1
                        logger.debug(f"Returned connection {conn_id}")
                        return

            logger.warning("Attempted to return unknown connection")

    def _perform_health_checks(self) -> None:
        """Perform health checks on all available connections."""
        logger.debug("Performing health checks...")

        # Remove unhealthy connections
        healthy = []
        for conn_id in self._available:
            if self._health_check(conn_id):
                healthy.append(conn_id)
            else:
                self._close_connection(conn_id)

        self._available = healthy

        # Update idle count
        self._stats.idle_connections = len(self._available)

        logger.debug(f"Health checks complete: {len(self._available)} healthy connections")

    def cleanup_idle_connections(self) -> int:
        """
        Close idle connections exceeding max_idle_time.

        Returns:
            Number of connections closed
        """
        closed = 0

        with self._lock:
            active = []
            for conn_id in self._available:
                _, stats = self._connections[conn_id]
                if stats.idle_time > self.max_idle_time:
                    self._close_connection(conn_id)
                    closed += 1
                else:
                    active.append(conn_id)

            self._available = active

        if closed > 0:
            logger.info(f"Cleaned up {closed} idle connections")

        return closed

    def get_stats(self) -> PoolStats:
        """Get pool statistics."""
        with self._lock:
            self._stats.total_connections = len(self._connections)
            self._stats.idle_connections = len(self._available)

        return self._stats

    def close_all(self) -> None:
        """Close all connections in the pool."""
        with self._lock:
            for conn_id in list(self._connections.keys()):
                self._close_connection(conn_id)

            self._connections.clear()
            self._available.clear()
            self._in_use.clear()

        logger.info("Closed all connections in pool")


# Global connection pool instance
_global_pool: ChromaDBConnectionPool | None = None
_pool_lock = Lock()


def get_connection_pool(
    persist_directory: str = "data/chroma_db",
    **kwargs
) -> ChromaDBConnectionPool:
    """
    Get or create the global connection pool.

    Args:
        persist_directory: Directory for ChromaDB persistence
        **kwargs: Additional arguments for pool initialization

    Returns:
        ChromaDBConnectionPool instance
    """
    global _global_pool

    with _pool_lock:
        if _global_pool is None:
            _global_pool = ChromaDBConnectionPool(
                persist_directory=persist_directory,
                **kwargs
            )

        return _global_pool


def close_global_pool() -> None:
    """Close the global connection pool."""
    global _global_pool

    with _pool_lock:
        if _global_pool is not None:
            _global_pool.close_all()
            _global_pool = None
