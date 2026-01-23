"""
Monitoring module for eco-policy-agent.

Provides metrics collection, performance tracking, and system monitoring.
"""

from .metrics import (
    MetricsRegistry,
    Counter,
    Gauge,
    Histogram,
    Metric,
    get_registry,
    counter,
    gauge,
    histogram,
    track_time,
    export_metrics,
    save_metrics,
    SystemMetrics,
    initialize_default_metrics,
)
from .prometheus import (
    PrometheusMetrics,
    get_prometheus_metrics,
)
from .health import (
    HealthChecker,
    HealthStatus,
    HealthCheckResult,
    SystemHealth,
    create_health_checker,
)
from .middleware import (
    MonitoringMiddleware,
    RequestLoggingMiddleware,
    MetricsMiddleware,
    setup_monitoring_middleware,
)

__all__ = [
    # Metrics
    "MetricsRegistry",
    "Counter",
    "Gauge",
    "Histogram",
    "Metric",
    "get_registry",
    "counter",
    "gauge",
    "histogram",
    "track_time",
    "export_metrics",
    "save_metrics",
    "SystemMetrics",
    "initialize_default_metrics",
    # Prometheus
    "PrometheusMetrics",
    "get_prometheus_metrics",
    # Health
    "HealthChecker",
    "HealthStatus",
    "HealthCheckResult",
    "SystemHealth",
    "create_health_checker",
    # Middleware
    "MonitoringMiddleware",
    "RequestLoggingMiddleware",
    "MetricsMiddleware",
    "setup_monitoring_middleware",
]
