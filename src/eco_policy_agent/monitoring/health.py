"""
Comprehensive health check system for eco-policy-agent.

This module provides health checks for all system components.
"""

import time
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from collections.abc import Callable


class HealthStatus(Enum):
    """Health check status levels."""
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"


@dataclass
class HealthCheckResult:
    """Result of a single health check."""

    name: str
    status: HealthStatus
    message: str
    duration_ms: float
    timestamp: datetime = field(default_factory=datetime.now)
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "name": self.name,
            "status": self.status.value,
            "message": self.message,
            "duration_ms": self.duration_ms,
            "timestamp": self.timestamp.isoformat(),
            "details": self.details,
        }


@dataclass
class SystemHealth:
    """Overall system health status."""

    status: HealthStatus
    uptime_seconds: float
    total_checks: int
    passed_checks: int
    failed_checks: int
    checks: list[HealthCheckResult]
    timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "status": self.status.value,
            "uptime_seconds": self.uptime_seconds,
            "total_checks": self.total_checks,
            "passed_checks": self.passed_checks,
            "failed_checks": self.failed_checks,
            "timestamp": self.timestamp.isoformat(),
            "checks": [check.to_dict() for check in self.checks],
        }


class HealthChecker:
    """
    Health checker for system components.

    Provides health checks for:
    - Vector store connectivity
    - Cache functionality
    - Embedding model availability
    - Disk space
    - Memory usage
    - API endpoints
    """

    def __init__(self, start_time: float | None = None):
        """
        Initialize health checker.

        Args:
            start_time: System start time (for uptime calculation)
        """
        self.start_time = start_time or time.time()
        self.checks: dict[str, Callable[[], HealthCheckResult]] = {}

    def register_check(
        self,
        name: str,
        check_func: Callable[[], HealthCheckResult],
    ) -> None:
        """
        Register a health check.

        Args:
            name: Name of the health check
            check_func: Function that performs the check
        """
        self.checks[name] = check_func

    def check_vector_store(
        self,
        vector_store,
    ) -> HealthCheckResult:
        """
        Check vector store health.

        Args:
            vector_store: Vector store instance

        Returns:
            Health check result
        """
        start = time.time()

        try:
            # Check if we can connect
            count = vector_store.count()

            duration = (time.time() - start) * 1000

            if count >= 0:
                return HealthCheckResult(
                    name="vector_store",
                    status=HealthStatus.HEALTHY,
                    message=f"Vector store operational, {count} chunks indexed",
                    duration_ms=duration,
                    details={"chunk_count": count},
                )
            else:
                return HealthCheckResult(
                    name="vector_store",
                    status=HealthStatus.DEGRADED,
                    message="Vector store accessible but returned unexpected count",
                    duration_ms=duration,
                )

        except Exception as e:
            duration = (time.time() - start) * 1000
            return HealthCheckResult(
                name="vector_store",
                status=HealthStatus.UNHEALTHY,
                message=f"Vector store error: {str(e)}",
                duration_ms=duration,
            )

    def check_cache(
        self,
        cache,
    ) -> HealthCheckResult:
        """
        Check cache health.

        Args:
            cache: Cache instance

        Returns:
            Health check result
        """
        start = time.time()

        try:
            # Get cache stats
            stats = cache.get_stats()

            duration = (time.time() - start) * 1000

            total_requests = stats.get("hits", 0) + stats.get("misses", 0)
            hit_rate = stats.get("hit_rate", 0.0)

            if total_requests == 0:
                return HealthCheckResult(
                    name="cache",
                    status=HealthStatus.HEALTHY,
                    message="Cache operational, no requests yet",
                    duration_ms=duration,
                    details=stats,
                )

            if hit_rate > 0.3:
                return HealthCheckResult(
                    name="cache",
                    status=HealthStatus.HEALTHY,
                    message=f"Cache operational, hit rate: {hit_rate:.1%}",
                    duration_ms=duration,
                    details=stats,
                )
            else:
                return HealthCheckResult(
                    name="cache",
                    status=HealthStatus.DEGRADED,
                    message=f"Cache operational but low hit rate: {hit_rate:.1%}",
                    duration_ms=duration,
                    details=stats,
                )

        except Exception as e:
            duration = (time.time() - start) * 1000
            return HealthCheckResult(
                name="cache",
                status=HealthStatus.UNHEALTHY,
                message=f"Cache error: {str(e)}",
                duration_ms=duration,
            )

    def check_embedding_model(
        self,
        embedding_model,
    ) -> HealthCheckResult:
        """
        Check embedding model health.

        Args:
            embedding_model: Embedding model instance

        Returns:
            Health check result
        """
        start = time.time()

        try:
            # Test embedding generation
            test_embedding = embedding_model.embed_query("test")

            duration = (time.time() - start) * 1000

            if test_embedding and len(test_embedding) > 0:
                return HealthCheckResult(
                    name="embedding_model",
                    status=HealthStatus.HEALTHY,
                    message=f"Embedding model operational, dimension: {len(test_embedding)}",
                    duration_ms=duration,
                    details={"embedding_dimension": len(test_embedding)},
                )
            else:
                return HealthCheckResult(
                    name="embedding_model",
                    status=HealthStatus.UNHEALTHY,
                    message="Embedding model returned empty result",
                    duration_ms=duration,
                )

        except Exception as e:
            duration = (time.time() - start) * 1000
            return HealthCheckResult(
                name="embedding_model",
                status=HealthStatus.UNHEALTHY,
                message=f"Embedding model error: {str(e)}",
                duration_ms=duration,
            )

    def check_disk_space(
        self,
        path: str = ".",
        threshold_gb: float = 1.0,
    ) -> HealthCheckResult:
        """
        Check available disk space.

        Args:
            path: Path to check
            threshold_gb: Minimum required disk space in GB

        Returns:
            Health check result
        """
        start = time.time()

        try:
            import shutil

            usage = shutil.disk_usage(path)

            total_gb = usage.total / (1024**3)
            free_gb = usage.free / (1024**3)
            used_percent = (usage.used / usage.total) * 100

            duration = (time.time() - start) * 1000

            if free_gb < threshold_gb:
                return HealthCheckResult(
                    name="disk_space",
                    status=HealthStatus.UNHEALTHY,
                    message=f"Low disk space: {free_gb:.2f}GB free",
                    duration_ms=duration,
                    details={
                        "total_gb": total_gb,
                        "free_gb": free_gb,
                        "used_percent": used_percent,
                        "threshold_gb": threshold_gb,
                    },
                )
            elif free_gb < threshold_gb * 5:
                return HealthCheckResult(
                    name="disk_space",
                    status=HealthStatus.DEGRADED,
                    message=f"Disk space getting low: {free_gb:.2f}GB free",
                    duration_ms=duration,
                    details={
                        "total_gb": total_gb,
                        "free_gb": free_gb,
                        "used_percent": used_percent,
                    },
                )
            else:
                return HealthCheckResult(
                    name="disk_space",
                    status=HealthStatus.HEALTHY,
                    message=f"Disk space OK: {free_gb:.2f}GB free",
                    duration_ms=duration,
                    details={
                        "total_gb": total_gb,
                        "free_gb": free_gb,
                        "used_percent": used_percent,
                    },
                )

        except Exception as e:
            duration = (time.time() - start) * 1000
            return HealthCheckResult(
                name="disk_space",
                status=HealthStatus.UNKNOWN,
                message=f"Could not check disk space: {str(e)}",
                duration_ms=duration,
            )

    def check_memory_usage(
        self,
        threshold_percent: float = 90.0,
    ) -> HealthCheckResult:
        """
        Check memory usage.

        Args:
            threshold_percent: Memory usage threshold

        Returns:
            Health check result
        """
        start = time.time()

        try:
            import psutil

            memory = psutil.virtual_memory()

            duration = (time.time() - start) * 1000

            used_percent = memory.percent
            total_gb = memory.total / (1024**3)
            available_gb = memory.available / (1024**3)

            if used_percent > threshold_percent:
                return HealthCheckResult(
                    name="memory",
                    status=HealthStatus.UNHEALTHY,
                    message=f"High memory usage: {used_percent:.1f}%",
                    duration_ms=duration,
                    details={
                        "total_gb": total_gb,
                        "available_gb": available_gb,
                        "used_percent": used_percent,
                        "threshold_percent": threshold_percent,
                    },
                )
            elif used_percent > threshold_percent * 0.8:
                return HealthCheckResult(
                    name="memory",
                    status=HealthStatus.DEGRADED,
                    message=f"Elevated memory usage: {used_percent:.1f}%",
                    duration_ms=duration,
                    details={
                        "total_gb": total_gb,
                        "available_gb": available_gb,
                        "used_percent": used_percent,
                    },
                )
            else:
                return HealthCheckResult(
                    name="memory",
                    status=HealthStatus.HEALTHY,
                    message=f"Memory usage OK: {used_percent:.1f}%",
                    duration_ms=duration,
                    details={
                        "total_gb": total_gb,
                        "available_gb": available_gb,
                        "used_percent": used_percent,
                    },
                )

        except ImportError:
            duration = (time.time() - start) * 1000
            return HealthCheckResult(
                name="memory",
                status=HealthStatus.UNKNOWN,
                message="psutil not installed, cannot check memory",
                duration_ms=duration,
            )
        except Exception as e:
            duration = (time.time() - start) * 1000
            return HealthCheckResult(
                name="memory",
                status=HealthStatus.UNKNOWN,
                message=f"Could not check memory: {str(e)}",
                duration_ms=duration,
            )

    def run_all_checks(
        self,
        components: dict[str, Any] | None = None,
    ) -> SystemHealth:
        """
        Run all health checks.

        Args:
            components: Dictionary of component instances to check
                (vector_store, cache, embedding_model, etc.)

        Returns:
            Overall system health
        """
        components = components or {}
        results: list[HealthCheckResult] = []

        # Run component-specific checks
        if "vector_store" in components:
            results.append(
                self.check_vector_store(components["vector_store"])
            )

        if "cache" in components:
            results.append(self.check_cache(components["cache"]))

        if "embedding_model" in components:
            results.append(
                self.check_embedding_model(components["embedding_model"])
            )

        # Run system checks
        results.append(self.check_disk_space())
        results.append(self.check_memory_usage())

        # Run registered checks
        for name, check_func in self.checks.items():
            try:
                results.append(check_func())
            except Exception as e:
                results.append(
                    HealthCheckResult(
                        name=name,
                        status=HealthStatus.UNHEALTHY,
                        message=f"Check failed: {str(e)}",
                        duration_ms=0,
                    )
                )

        # Calculate overall status
        uptime = time.time() - self.start_time
        total = len(results)
        passed = sum(1 for r in results if r.status == HealthStatus.HEALTHY)
        failed = sum(1 for r in results if r.status == HealthStatus.UNHEALTHY)

        # Determine overall status
        if failed > 0:
            overall_status = HealthStatus.UNHEALTHY
        elif any(r.status == HealthStatus.DEGRADED for r in results):
            overall_status = HealthStatus.DEGRADED
        else:
            overall_status = HealthStatus.HEALTHY

        return SystemHealth(
            status=overall_status,
            uptime_seconds=uptime,
            total_checks=total,
            passed_checks=passed,
            failed_checks=failed,
            checks=results,
        )


def create_health_checker(start_time: float | None = None) -> HealthChecker:
    """
    Create a health checker instance.

    Args:
        start_time: System start time

    Returns:
        HealthChecker instance
    """
    return HealthChecker(start_time=start_time)
