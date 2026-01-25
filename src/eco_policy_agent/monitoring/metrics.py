"""
Monitoring and metrics collection system for eco-policy-agent.

This module provides comprehensive monitoring capabilities:
- Performance metrics (latency, throughput, memory)
- Business metrics (queries, documents, cache hits)
- Health status indicators
- Metrics export (JSON, Prometheus format)
"""

import json
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from functools import wraps
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class Metric:
    """A single metric data point."""
    name: str
    value: float
    timestamp: str
    tags: dict[str, str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Counter:
    """A counter metric that only increases."""
    name: str
    value: int = 0
    tags: dict[str, str] = None

    def __post_init__(self):
        if self.tags is None:
            self.tags = {}

    def inc(self, delta: int = 1):
        """Increment the counter."""
        self.value += delta

    def to_metric(self) -> Metric:
        """Convert to Metric."""
        return Metric(
            name=self.name,
            value=float(self.value),
            timestamp=datetime.now().isoformat(),
            tags=self.tags,
        )


@dataclass
class Gauge:
    """A gauge metric that can go up or down."""
    name: str
    value: float = 0.0
    tags: dict[str, str] = None

    def __post_init__(self):
        if self.tags is None:
            self.tags = {}

    def set(self, value: float):
        """Set the gauge value."""
        self.value = value

    def inc(self, delta: float = 1.0):
        """Increment the gauge."""
        self.value += delta

    def dec(self, delta: float = 1.0):
        """Decrement the gauge."""
        self.value -= delta

    def to_metric(self) -> Metric:
        """Convert to Metric."""
        return Metric(
            name=self.name,
            value=self.value,
            timestamp=datetime.now().isoformat(),
            tags=self.tags,
        )


@dataclass
class Histogram:
    """A histogram metric that tracks distributions."""
    name: str
    values: list[float] = None
    tags: dict[str, str] = None
    max_samples: int = 1000

    def __post_init__(self):
        if self.values is None:
            self.values = []
        if self.tags is None:
            self.tags = {}

    def observe(self, value: float):
        """Observe a value."""
        self.values.append(value)
        # Keep only recent values
        if len(self.values) > self.max_samples:
            self.values = self.values[-self.max_samples:]

    def count(self) -> int:
        """Get count of observations."""
        return len(self.values)

    def sum(self) -> float:
        """Get sum of observations."""
        return sum(self.values)

    def avg(self) -> float:
        """Get average of observations."""
        if not self.values:
            return 0.0
        return self.sum() / len(self.values)

    def min(self) -> float:
        """Get minimum observation."""
        if not self.values:
            return 0.0
        return min(self.values)

    def max(self) -> float:
        """Get maximum observation."""
        if not self.values:
            return 0.0
        return max(self.values)

    def p50(self) -> float:
        """Get 50th percentile."""
        if not self.values:
            return 0.0
        sorted_values = sorted(self.values)
        return sorted_values[len(sorted_values) // 2]

    def p95(self) -> float:
        """Get 95th percentile."""
        if not self.values:
            return 0.0
        sorted_values = sorted(self.values)
        idx = int(len(sorted_values) * 0.95)
        return sorted_values[min(idx, len(sorted_values) - 1)]

    def p99(self) -> float:
        """Get 99th percentile."""
        if not self.values:
            return 0.0
        sorted_values = sorted(self.values)
        idx = int(len(sorted_values) * 0.99)
        return sorted_values[min(idx, len(sorted_values) - 1)]

    def to_metrics(self) -> list[Metric]:
        """Convert to multiple metrics."""
        tags = self.tags
        now = datetime.now().isoformat()

        return [
            Metric(name=f"{self.name}_count", value=float(self.count()), timestamp=now, tags=tags),
            Metric(name=f"{self.name}_sum", value=self.sum(), timestamp=now, tags=tags),
            Metric(name=f"{self.name}_avg", value=self.avg(), timestamp=now, tags=tags),
            Metric(name=f"{self.name}_min", value=self.min(), timestamp=now, tags=tags),
            Metric(name=f"{self.name}_max", value=self.max(), timestamp=now, tags=tags),
            Metric(name=f"{self.name}_p50", value=self.p50(), timestamp=now, tags=tags),
            Metric(name=f"{self.name}_p95", value=self.p95(), timestamp=now, tags=tags),
            Metric(name=f"{self.name}_p99", value=self.p99(), timestamp=now, tags=tags),
        ]


class MetricsRegistry:
    """Central registry for all metrics."""

    def __init__(self):
        self._counters: dict[str, Counter] = {}
        self._gauges: dict[str, Gauge] = {}
        self._histograms: dict[str, Histogram] = {}
        self._lock = threading.Lock()

    def counter(self, name: str, tags: dict[str, str] | None = None) -> Counter:
        """Get or create a counter."""
        key = f"{name}_{sorted(tags.items()) if tags else ''}"
        with self._lock:
            if key not in self._counters:
                self._counters[key] = Counter(name=name, tags=tags or {})
            return self._counters[key]

    def gauge(self, name: str, tags: dict[str, str] | None = None) -> Gauge:
        """Get or create a gauge."""
        key = f"{name}_{sorted(tags.items()) if tags else ''}"
        with self._lock:
            if key not in self._gauges:
                self._gauges[key] = Gauge(name=name, tags=tags or {})
            return self._gauges[key]

    def histogram(self, name: str, tags: dict[str, str] | None = None) -> Histogram:
        """Get or create a histogram."""
        key = f"{name}_{sorted(tags.items()) if tags else ''}"
        with self._lock:
            if key not in self._histograms:
                self._histograms[key] = Histogram(name=name, tags=tags or {})
            return self._histograms[key]

    def get_all_metrics(self) -> list[Metric]:
        """Get all current metrics."""
        metrics = []

        with self._lock:
            # Add counters
            for counter in self._counters.values():
                metrics.append(counter.to_metric())

            # Add gauges
            for gauge in self._gauges.values():
                metrics.append(gauge.to_metric())

            # Add histograms
            for histogram in self._histograms.values():
                metrics.extend(histogram.to_metrics())

        return metrics

    def reset(self):
        """Reset all metrics."""
        with self._lock:
            self._counters.clear()
            self._gauges.clear()
            self._histograms.clear()

    def to_json(self) -> str:
        """Export metrics as JSON."""
        metrics = self.get_all_metrics()
        return json.dumps([m.to_dict() for m in metrics], indent=2)

    def to_prometheus(self) -> str:
        """Export metrics in Prometheus format."""
        lines = []

        with self._lock:
            # Counters
            for counter in self._counters.values():
                tags_str = ",".join([f'{k}="{v}"' for k, v in counter.tags.items()])
                if tags_str:
                    tags_str = "{" + tags_str + "}"
                lines.append(f"# TYPE {counter.name} counter")
                lines.append(f"{counter.name}{tags_str} {counter.value}")

            # Gauges
            for gauge in self._gauges.values():
                tags_str = ",".join([f'{k}="{v}"' for k, v in gauge.tags.items()])
                if tags_str:
                    tags_str = "{" + tags_str + "}"
                lines.append(f"# TYPE {gauge.name} gauge")
                lines.append(f"{gauge.name}{tags_str} {gauge.value}")

            # Histograms
            for histogram in self._histograms.values():
                tags_str = ",".join([f'{k}="{v}"' for k, v in histogram.tags.items()])
                if tags_str:
                    tags_str = "{" + tags_str + "}"
                lines.append(f"# TYPE {histogram.name} histogram")
                lines.append(f"{histogram.name}_count{tags_str} {histogram.count()}")
                lines.append(f"{histogram.name}_sum{tags_str} {histogram.sum()}")
                lines.append(f"{histogram.name}_avg{tags_str} {histogram.avg()}")

        return "\n".join(lines)


# Global registry
_registry = MetricsRegistry()


def get_registry() -> MetricsRegistry:
    """Get the global metrics registry."""
    return _registry


def counter(name: str, tags: dict[str, str] | None = None) -> Counter:
    """Get or create a counter."""
    return _registry.counter(name, tags)


def gauge(name: str, tags: dict[str, str] | None = None) -> Gauge:
    """Get or create a gauge."""
    return _registry.gauge(name, tags)


def histogram(name: str, tags: dict[str, str] | None = None) -> Histogram:
    """Get or create a histogram."""
    return _registry.histogram(name, tags)


def track_time(histogram_name: str, tags: dict[str, str] | None = None):
    """Decorator to track function execution time."""
    hist = histogram(histogram_name, tags)

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            start = time.time()
            try:
                result = func(*args, **kwargs)
                return result
            finally:
                elapsed = time.time() - start
                hist.observe(elapsed)

        return wrapper

    return decorator


def export_metrics(format: str = "json") -> str:
    """Export metrics in specified format."""
    if format == "json":
        return _registry.to_json()
    elif format == "prometheus":
        return _registry.to_prometheus()
    else:
        raise ValueError(f"Unknown format: {format}")


def save_metrics(output_path: Path, format: str = "json"):
    """Save metrics to file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w") as f:
        f.write(export_metrics(format))


class SystemMetrics:
    """System-level metrics collector."""

    def __init__(self, registry: MetricsRegistry | None = None):
        self.registry = registry or _registry
        self._running = False

    def start(self, interval: int = 60):
        """Start collecting system metrics periodically."""
        import psutil

        self._running = True

        def collect():
            while self._running:
                # Memory
                mem = psutil.virtual_memory()
                self.registry.gauge("system_memory_total_bytes", {}).set(mem.total)
                self.registry.gauge("system_memory_available_bytes", {}).set(mem.available)
                self.registry.gauge("system_memory_used_bytes", {}).set(mem.used)
                self.registry.gauge("system_memory_percent", {}).set(mem.percent)

                # CPU
                cpu_percent = psutil.cpu_percent(interval=1)
                self.registry.gauge("system_cpu_percent", {}).set(cpu_percent)

                # Disk
                disk = psutil.disk_usage("/")
                self.registry.gauge("system_disk_total_bytes", {}).set(disk.total)
                self.registry.gauge("system_disk_used_bytes", {}).set(disk.used)
                self.registry.gauge("system_disk_free_bytes", {}).set(disk.free)
                self.registry.gauge("system_disk_percent", {}).set(disk.percent)

                time.sleep(interval)

        thread = threading.Thread(target=collect, daemon=True)
        thread.start()

    def stop(self):
        """Stop collecting system metrics."""
        self._running = False


def initialize_default_metrics():
    """Initialize default metrics for eco-policy-agent."""
    # Query metrics
    counter("queries_total", {"status": "success"})
    counter("queries_total", {"status": "error"})
    histogram("query_duration_seconds")

    # Document metrics
    counter("documents_indexed_total")
    gauge("documents_indexed")
    gauge("chunks_indexed")

    # Cache metrics
    counter("cache_hits_total")
    counter("cache_misses_total")
    gauge("cache_hit_rate")

    # Search metrics
    histogram("search_duration_seconds", {"method": "vector"})
    histogram("search_duration_seconds", {"method": "bm25"})
    histogram("search_duration_seconds", {"method": "hybrid"})

    # Indexing metrics
    histogram("indexing_duration_seconds")
    histogram("chunking_duration_seconds")
    histogram("embedding_duration_seconds")
