"""
Prometheus metrics exporter for eco-policy-agent.

This module provides Prometheus-compatible metrics export.
"""

from typing import Any, Dict, Optional

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    generate_latest,
)
from prometheus_client import (
    Counter as PrometheusCounter,
)
from prometheus_client import (
    Gauge as PrometheusGauge,
)
from prometheus_client import (
    Histogram as PrometheusHistogram,
)
from prometheus_client import (
    Summary as PrometheusSummary,
)


class PrometheusMetrics:
    """
    Prometheus metrics collection and export.

    Provides:
    - Query metrics (count, duration, latency)
    - Cache metrics (hits, misses, hit rate)
    - Document metrics (indexed, chunks)
    - System metrics (memory, disk, uptime)
    """

    def __init__(self):
        """Initialize Prometheus metrics."""
        self.registry = CollectorRegistry()

        # Query metrics
        self.query_count = PrometheusCounter(
            'rag_query_total',
            'Total number of queries',
            ['method', 'status'],
            registry=self.registry,
        )

        self.query_duration = PrometheusHistogram(
            'rag_query_duration_seconds',
            'Query duration in seconds',
            ['method'],
            buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
            registry=self.registry,
        )

        self.query_latency = PrometheusSummary(
            'rag_query_latency_seconds',
            'Query latency summary',
            ['method'],
            registry=self.registry,
        )

        # Cache metrics
        self.cache_hits = PrometheusCounter(
            'rag_cache_hits_total',
            'Total cache hits',
            registry=self.registry,
        )

        self.cache_misses = PrometheusCounter(
            'rag_cache_misses_total',
            'Total cache misses',
            registry=self.registry,
        )

        self.cache_hit_rate = PrometheusGauge(
            'rag_cache_hit_rate',
            'Cache hit rate',
            registry=self.registry,
        )

        self.cache_size = PrometheusGauge(
            'rag_cache_size',
            'Current cache size',
            registry=self.registry,
        )

        # Document metrics
        self.documents_indexed = PrometheusGauge(
            'rag_documents_indexed',
            'Number of documents indexed',
            registry=self.registry,
        )

        self.chunks_indexed = PrometheusGauge(
            'rag_chunks_indexed',
            'Number of chunks indexed',
            registry=self.registry,
        )

        self.chunks_created_total = PrometheusCounter(
            'rag_chunks_created_total',
            'Total chunks created',
            registry=self.registry,
        )

        # Vector store metrics
        self.vector_store_size = PrometheusGauge(
            'rag_vector_store_size',
            'Number of vectors in store',
            registry=self.registry,
        )

        self.embedding_dimension = PrometheusGauge(
            'rag_embedding_dimension',
            'Embedding vector dimension',
            registry=self.registry,
        )

        # System metrics
        self.system_uptime = PrometheusGauge(
            'rag_system_uptime_seconds',
            'System uptime in seconds',
            registry=self.registry,
        )

        self.system_memory_usage = PrometheusGauge(
            'rag_system_memory_bytes',
            'Memory usage in bytes',
            registry=self.registry,
        )

        self.system_disk_usage = PrometheusGauge(
            'rag_system_disk_usage_percent',
            'Disk usage percentage',
            registry=self.registry,
        )

        # Error metrics
        self.errors_total = PrometheusCounter(
            'rag_errors_total',
            'Total errors',
            ['error_type', 'component'],
            registry=self.registry,
        )

    def record_query(
        self,
        method: str,
        duration: float,
        success: bool = True,
    ) -> None:
        """
        Record a query metric.

        Args:
            method: Search method used
            duration: Query duration in seconds
            success: Whether query succeeded
        """
        status = "success" if success else "error"
        self.query_count.labels(method=method, status=status).inc()
        self.query_duration.labels(method=method).observe(duration)
        self.query_latency.labels(method=method).observe(duration)

    def record_cache_hit(self) -> None:
        """Record a cache hit."""
        self.cache_hits.inc()
        self._update_hit_rate()

    def record_cache_miss(self) -> None:
        """Record a cache miss."""
        self.cache_misses.inc()
        self._update_hit_rate()

    def _update_hit_rate(self) -> None:
        """Update cache hit rate gauge."""
        hits = self.cache_hits._value.get()
        misses = self.cache_misses._value.get()
        total = hits + misses
        if total > 0:
            rate = hits / total
            self.cache_hit_rate.set(rate)

    def set_cache_size(self, size: int) -> None:
        """Set current cache size."""
        self.cache_size.set(size)

    def set_documents_indexed(self, count: int) -> None:
        """Set number of documents indexed."""
        self.documents_indexed.set(count)

    def set_chunks_indexed(self, count: int) -> None:
        """Set number of chunks indexed."""
        self.chunks_indexed.set(count)

    def record_chunks_created(self, count: int) -> None:
        """Record chunks created."""
        self.chunks_created_total.inc(count)

    def set_vector_store_size(self, size: int) -> None:
        """Set vector store size."""
        self.vector_store_size.set(size)

    def set_embedding_dimension(self, dimension: int) -> None:
        """Set embedding dimension."""
        self.embedding_dimension.set(dimension)

    def set_system_uptime(self, uptime: float) -> None:
        """Set system uptime."""
        self.system_uptime.set(uptime)

    def set_memory_usage(self, bytes: int) -> None:
        """Set memory usage."""
        self.system_memory_usage.set(bytes)

    def set_disk_usage(self, percent: float) -> None:
        """Set disk usage percentage."""
        self.system_disk_usage.set(percent)

    def record_error(
        self,
        error_type: str,
        component: str,
        count: int = 1,
    ) -> None:
        """
        Record an error.

        Args:
            error_type: Type of error
            component: Component where error occurred
            count: Number of errors (default: 1)
        """
        self.errors_total.labels(
            error_type=error_type,
            component=component,
        ).inc(count)

    def export_metrics(self) -> bytes:
        """
        Export metrics in Prometheus format.

        Returns:
            Metrics in Prometheus text format
        """
        return generate_latest(self.registry)

    def get_content_type(self) -> str:
        """
        Get content type for metrics export.

        Returns:
            Content type string
        """
        return CONTENT_TYPE_LATEST

    def get_metrics_dict(self) -> Dict[str, Any]:
        """
        Get metrics as dictionary.

        Returns:
            Dictionary of metric names to values
        """
        return {
            "query_count": self.query_count._value.get(),
            "cache_hits": self.cache_hits._value.get(),
            "cache_misses": self.cache_misses._value.get(),
            "cache_hit_rate": self.cache_hit_rate._value.get(),
            "documents_indexed": self.documents_indexed._value.get(),
            "chunks_indexed": self.chunks_indexed._value.get(),
            "vector_store_size": self.vector_store_size._value.get(),
            "system_uptime": self.system_uptime._value.get(),
        }


# Global metrics instance
_prometheus_metrics: Optional[PrometheusMetrics] = None


def get_prometheus_metrics() -> PrometheusMetrics:
    """
    Get global Prometheus metrics instance.

    Returns:
        PrometheusMetrics instance
    """
    global _prometheus_metrics

    if _prometheus_metrics is None:
        _prometheus_metrics = PrometheusMetrics()

    return _prometheus_metrics
