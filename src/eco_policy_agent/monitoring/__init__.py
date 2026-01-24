"""
Monitoring module for eco-policy-agent.

Provides metrics collection, performance tracking, and system monitoring.
"""

from .health import (
    HealthChecker,
    HealthCheckResult,
    HealthStatus,
    SystemHealth,
    create_health_checker,
)
from .metrics import (
    Counter,
    Gauge,
    Histogram,
    Metric,
    MetricsRegistry,
    SystemMetrics,
    counter,
    export_metrics,
    gauge,
    get_registry,
    histogram,
    initialize_default_metrics,
    save_metrics,
    track_time,
)
from .middleware import (
    MetricsMiddleware,
    MonitoringMiddleware,
    RequestLoggingMiddleware,
    setup_monitoring_middleware,
)
from .prometheus import (
    PrometheusMetrics,
    get_prometheus_metrics,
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
