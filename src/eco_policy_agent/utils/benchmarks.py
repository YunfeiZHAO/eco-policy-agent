"""
Performance benchmarking utilities for RAG systems.

This module provides tools to measure and analyze performance
of various RAG pipeline components.
"""

import json
import statistics
import time
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Dict, List, Optional
from collections.abc import Callable


@dataclass
class BenchmarkResult:
    """Results from a benchmark run."""
    name: str
    iterations: int
    total_time: float
    mean_time: float
    median_time: float
    min_time: float
    max_time: float
    std_dev: float
    throughput: float  # operations per second
    metadata: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "name": self.name,
            "iterations": self.iterations,
            "total_time": self.total_time,
            "mean_time": self.mean_time,
            "median_time": self.median_time,
            "min_time": self.min_time,
            "max_time": self.max_time,
            "std_dev": self.std_dev,
            "throughput": self.throughput,
            "metadata": self.metadata,
        }


class Benchmark:
    """
    Performance benchmarking tool.

    Measures execution time, throughput, and provides statistics.
    """

    def __init__(self, name: str, metadata: dict[str, Any] | None = None):
        """
        Initialize benchmark.

        Args:
            name: Name of the benchmark
            metadata: Optional metadata to attach to results
        """
        self.name = name
        self.metadata = metadata or {}
        self.times: list[float] = []

    @contextmanager
    def measure(self):
        """
        Context manager for measuring execution time.

        Usage:
            with benchmark.measure():
                result = some_function()
        """
        start = time.perf_counter()
        yield
        end = time.perf_counter()
        self.times.append(end - start)

    def run_function(
        self,
        func: Callable,
        iterations: int = 10,
        *args,
        **kwargs
    ) -> Any:
        """
        Run a function multiple times and measure performance.

        Args:
            func: Function to benchmark
            iterations: Number of times to run
            *args: Arguments to pass to func
            **kwargs: Keyword arguments to pass to func

        Returns:
            Last result from func
        """
        self.times = []

        result = None
        for _ in range(iterations):
            with self.measure():
                result = func(*args, **kwargs)

        return result

    def results(self) -> BenchmarkResult:
        """
        Get benchmark results.

        Returns:
            BenchmarkResult with statistics

        Raises:
            ValueError: If no measurements have been taken
        """
        if not self.times:
            raise ValueError("No measurements taken")

        total_time = sum(self.times)
        mean_time = statistics.mean(self.times)
        median_time = statistics.median(self.times)
        min_time = min(self.times)
        max_time = max(self.times)

        # Standard deviation (need at least 2 measurements)
        if len(self.times) > 1:
            std_dev = statistics.stdev(self.times)
        else:
            std_dev = 0.0

        # Throughput (operations per second)
        throughput = len(self.times) / total_time if total_time > 0 else 0.0

        return BenchmarkResult(
            name=self.name,
            iterations=len(self.times),
            total_time=total_time,
            mean_time=mean_time,
            median_time=median_time,
            min_time=min_time,
            max_time=max_time,
            std_dev=std_dev,
            throughput=throughput,
            metadata=self.metadata,
        )

    def reset(self):
        """Clear all measurements."""
        self.times = []


class BenchmarkSuite:
    """
    Suite of benchmarks for comprehensive performance testing.

    Runs multiple benchmarks and aggregates results.
    """

    def __init__(self, name: str):
        """
        Initialize benchmark suite.

        Args:
            name: Name of the suite
        """
        self.name = name
        self.benchmarks: list[BenchmarkResult] = []

    def add_result(self, result: BenchmarkResult):
        """
        Add a benchmark result to the suite.

        Args:
            result: BenchmarkResult to add
        """
        self.benchmarks.append(result)

    def summary(self) -> str:
        """
        Generate a summary report of all benchmarks.

        Returns:
            Formatted summary string
        """
        lines = []
        lines.append("=" * 80)
        lines.append(f"Benchmark Suite: {self.name}")
        lines.append("=" * 80)
        lines.append("")

        for result in self.benchmarks:
            lines.append(f"Benchmark: {result.name}")
            lines.append("-" * 80)
            lines.append(f"  Iterations:     {result.iterations:,}")
            lines.append(f"  Total time:     {result.total_time:.4f}s")
            lines.append(f"  Mean time:      {result.mean_time*1000:.2f}ms")
            lines.append(f"  Median time:    {result.median_time*1000:.2f}ms")
            lines.append(f"  Min time:       {result.min_time*1000:.2f}ms")
            lines.append(f"  Max time:       {result.max_time*1000:.2f}ms")
            lines.append(f"  Std dev:        {result.std_dev*1000:.2f}ms")
            lines.append(f"  Throughput:     {result.throughput:.2f} ops/sec")

            if result.metadata:
                lines.append(f"  Metadata:       {result.metadata}")

            lines.append("")

        lines.append("=" * 80)

        return "\n".join(lines)

    def to_json(self, filepath: str | None = None) -> str:
        """
        Export results to JSON.

        Args:
            filepath: Optional path to save JSON file

        Returns:
            JSON string
        """
        data = {
            "suite_name": self.name,
            "benchmarks": [b.to_dict() for b in self.benchmarks],
        }

        json_str = json.dumps(data, indent=2)

        if filepath:
            with open(filepath, "w") as f:
                f.write(json_str)

        return json_str

    def compare_benchmarks(
        self,
        benchmark1: str,
        benchmark2: str,
    ) -> dict[str, Any]:
        """
        Compare two benchmarks.

        Args:
            benchmark1: Name of first benchmark
            benchmark2: Name of second benchmark

        Returns:
            Comparison dictionary
        """
        b1 = next((b for b in self.benchmarks if b.name == benchmark1), None)
        b2 = next((b for b in self.benchmarks if b.name == benchmark2), None)

        if not b1 or not b2:
            raise ValueError(f"Benchmarks not found: {benchmark1}, {benchmark2}")

        speedup = b2.mean_time / b1.mean_time if b1.mean_time > 0 else 0.0

        return {
            "benchmark1": b1.name,
            "benchmark2": b2.name,
            "b1_mean_time_ms": b1.mean_time * 1000,
            "b2_mean_time_ms": b2.mean_time * 1000,
            "speedup": speedup,
            "percent_faster": ((b2.mean_time - b1.mean_time) / b2.mean_time * 100)
            if b2.mean_time > 0 else 0,
        }


def benchmark_query_function(
    pipeline,
    queries: list[str],
    benchmark_name: str = "query_benchmark",
    iterations: int = 3,
) -> BenchmarkResult:
    """
    Benchmark a pipeline's query function.

    Args:
        pipeline: RAG pipeline instance
        queries: List of queries to test
        benchmark_name: Name for the benchmark
        iterations: Number of iterations per query

    Returns:
        BenchmarkResult with statistics
    """
    benchmark = Benchmark(
        name=benchmark_name,
        metadata={
            "num_queries": len(queries),
            "query_examples": queries[:3],
        }
    )

    for query in queries:
        benchmark.run_function(
            pipeline.query,
            iterations=iterations,
            query_text=query,
            top_k=5,
        )

    return benchmark.results()


def benchmark_indexing_function(
    pipeline,
    file_paths: list[str],
    benchmark_name: str = "indexing_benchmark",
) -> BenchmarkResult:
    """
    Benchmark a pipeline's indexing function.

    Args:
        pipeline: RAG pipeline instance
        file_paths: List of files to index
        benchmark_name: Name for the benchmark

    Returns:
        BenchmarkResult with statistics
    """
    benchmark = Benchmark(
        name=benchmark_name,
        metadata={
            "num_files": len(file_paths),
        }
    )

    # Only run once for indexing (not repeatable)
    with benchmark.measure():
        pipeline.index_documents(file_paths)

    return benchmark.results()


def benchmark_cache_effectiveness(
    pipeline,
    queries: list[str],
    benchmark_name: str = "cache_benchmark",
    repetitions: int = 5,
) -> dict[str, BenchmarkResult]:
    """
    Benchmark cache effectiveness.

    Args:
        pipeline: Enhanced RAG pipeline with cache
        queries: List of queries to test
        benchmark_name: Name for the benchmark
        repetitions: Number of repetitions per query

    Returns:
        Dictionary with 'cold' and 'warm' benchmark results
    """
    results = {}

    # Cold cache (first run)
    cold_benchmark = Benchmark(
        name=f"{benchmark_name}_cold",
        metadata={"cache_state": "cold"}
    )

    for query in queries:
        cold_benchmark.run_function(
            pipeline.query,
            iterations=1,
            query_text=query,
            top_k=5,
            use_cache=True,
        )

    results["cold"] = cold_benchmark.results()

    # Warm cache (subsequent runs)
    warm_benchmark = Benchmark(
        name=f"{benchmark_name}_warm",
        metadata={"cache_state": "warm", "repetitions": repetitions}
    )

    for query in queries:
        for _ in range(repetitions):
            with warm_benchmark.measure():
                pipeline.query(query, top_k=5, use_cache=True)

    results["warm"] = warm_benchmark.results()

    return results


class PerformanceProfiler:
    """
    Profile memory and time usage of RAG operations.

    Provides detailed profiling information for optimization.
    """

    def __init__(self):
        """Initialize profiler."""
        self.measurements: list[dict[str, Any]] = []

    @contextmanager
    def profile_operation(self, operation_name: str):
        """
        Context manager for profiling an operation.

        Args:
            operation_name: Name of the operation

        Usage:
            with profiler.profile_operation("embedding_generation"):
                embeddings = model.embed_batch(texts)
        """
        import time
        import tracemalloc

        tracemalloc.start()
        start_time = time.perf_counter()

        yield

        end_time = time.perf_counter()
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        self.measurements.append({
            "operation": operation_name,
            "duration_ms": (end_time - start_time) * 1000,
            "memory_current_mb": current / 1024 / 1024,
            "memory_peak_mb": peak / 1024 / 1024,
        })

    def summary(self) -> str:
        """
        Generate profiling summary.

        Returns:
            Formatted summary string
        """
        lines = []
        lines.append("Performance Profile")
        lines.append("=" * 80)

        for m in self.measurements:
            lines.append(f"\nOperation: {m['operation']}")
            lines.append(f"  Duration:       {m['duration_ms']:.2f}ms")
            lines.append(f"  Memory (peak):   {m['memory_peak_mb']:.2f} MB")
            lines.append(f"  Memory (final): {m['memory_current_mb']:.2f} MB")

        lines.append("\n" + "=" * 80)

        return "\n".join(lines)

    def reset(self):
        """Clear all measurements."""
        self.measurements = []
