"""
Comprehensive RAG system evaluator.

This module provides evaluation functionality for RAG systems including
retrieval quality, system performance, cache effectiveness, and strategy comparison.
"""

import time
from collections.abc import Callable
from typing import Any

import numpy as np

from .metrics import RetrievalMetrics
from .models import QueryEvaluation


class RAGEvaluator:
    """
    Comprehensive RAG system evaluator.

    Evaluates:
    - Retrieval quality (precision, recall, F1, MRR, NDCG)
    - System performance (latency, throughput)
    - Cache effectiveness
    - Feature usage statistics
    """

    def __init__(self):
        """Initialize RAG evaluator."""
        self.query_history = []
        self.metrics_history = []

    def evaluate_retrieval(
        self,
        queries: list[str],
        retrieved_results: list[list[str]],  # List of retrieved doc IDs per query
        relevant_docs: list[set[str]],  # List of relevant doc IDs per query
        k_values: list[int] | None = None,
    ) -> dict[str, Any]:
        """
        Evaluate retrieval quality across multiple queries.

        Args:
            queries: List of query strings
            retrieved_results: List of retrieved doc IDs for each query
            relevant_docs: List of relevant doc IDs for each query
            k_values: Cut-off values to evaluate

        Returns:
            Dictionary of evaluation metrics
        """
        if k_values is None:
            k_values = [1, 3, 5, 10]
        if len(queries) != len(retrieved_results) or len(queries) != len(relevant_docs):
            raise ValueError("Length of queries, retrieved_results, and relevant_docs must match")

        metrics: dict[str, Any] = {
            "num_queries": len(queries),
            "precision_at_k": {},
            "recall_at_k": {},
            "f1_at_k": {},
            "mrr": [],
            "map": [],
            "ndcg": {},
        }

        # Calculate per-query metrics
        query_evaluations = []

        for query, retrieved, relevant in zip(queries, retrieved_results, relevant_docs, strict=False):
            # Precision, Recall, F1 at various k
            p = r = f1 = 0.0
            for k in k_values:
                if k <= len(retrieved):
                    p = RetrievalMetrics.precision_at_k(retrieved, relevant, k)
                    r = RetrievalMetrics.recall_at_k(retrieved, relevant, k)
                    f1 = RetrievalMetrics.f1_at_k(retrieved, relevant, k)

                    metrics["precision_at_k"].setdefault(k, []).append(p)
                    metrics["recall_at_k"].setdefault(k, []).append(r)
                    metrics["f1_at_k"].setdefault(k, []).append(f1)

            # MRR and MAP
            mrr = RetrievalMetrics.reciprocal_rank(retrieved, relevant)
            ap = RetrievalMetrics.average_precision(retrieved, relevant)

            metrics["mrr"].append(mrr)
            metrics["map"].append(ap)

            query_evaluations.append(QueryEvaluation(
                query=query,
                retrieved_results=[],
                relevant_docs=relevant,
                precision=p,
                recall=r,
                f1=f1,
                mrr=mrr,
                ndcg=0.0,
                ap=ap,
            ))

        # Aggregate metrics
        aggregated = {
            "precision_at_k": {
                k: np.mean(values) for k, values in metrics["precision_at_k"].items()
            },
            "recall_at_k": {
                k: np.mean(values) for k, values in metrics["recall_at_k"].items()
            },
            "f1_at_k": {
                k: np.mean(values) for k, values in metrics["f1_at_k"].items()
            },
            "mrr": np.mean(metrics["mrr"]),
            "map": np.mean(metrics["map"]),
        }

        # Add standard deviations
        aggregated["precision_at_k_std"] = {
            k: np.std(values) for k, values in metrics["precision_at_k"].items()
        }
        aggregated["recall_at_k_std"] = {
            k: np.std(values) for k, values in metrics["recall_at_k"].items()
        }
        aggregated["f1_at_k_std"] = {
            k: np.std(values) for k, values in metrics["f1_at_k"].items()
        }

        return aggregated

    def evaluate_latency(
        self,
        queries: list[str],
        retrieval_func: Callable[[str], Any],
        num_runs: int = 3,
    ) -> dict[str, Any]:
        """
        Evaluate system latency and throughput.

        Args:
            queries: List of queries to test
            retrieval_func: Function that executes retrieval
            num_runs: Number of times to run each query

        Returns:
            Latency statistics
        """
        latencies = []

        for query in queries:
            for _ in range(num_runs):
                start = time.time()
                results = retrieval_func(query)
                end = time.time()

                latencies.append({
                    "query": query,
                    "latency_ms": (end - start) * 1000,
                    "num_results": len(results) if results else 0,
                })

        # Calculate statistics
        latency_values: list[float] = [
            float(latency_entry["latency_ms"]) for latency_entry in latencies  # type: ignore[arg-type]
        ]

        return {
            "mean_latency_ms": np.mean(latency_values),
            "median_latency_ms": np.median(latency_values),
            "p95_latency_ms": np.percentile(latency_values, 95),
            "p99_latency_ms": np.percentile(latency_values, 99),
            "min_latency_ms": np.min(latency_values),
            "max_latency_ms": np.max(latency_values),
            "std_latency_ms": np.std(latency_values),
            "total_queries": len(queries),
            "total_runs": len(latencies),
        }

    def evaluate_cache_effectiveness(
        self,
        queries: list[str],
        retrieval_func_with_cache: Callable[[str], Any],
        cache_stats_func: Callable[[], dict[str, Any]],
        num_repetitions: int = 5,
    ) -> dict[str, Any]:
        """
        Evaluate cache effectiveness.

        Args:
            queries: List of queries
            retrieval_func_with_cache: Retrieval function that uses cache
            cache_stats_func: Function that returns cache statistics
            num_repetitions: Number of times to repeat each query

        Returns:
            Cache effectiveness metrics
        """
        # Run queries multiple times to measure cache hits
        for _ in range(num_repetitions):
            for query in queries:
                retrieval_func_with_cache(query)

        # Get cache statistics
        stats = cache_stats_func()

        return {
            "hit_rate": stats.get("hit_rate", 0.0),
            "total_hits": stats.get("hits", 0),
            "total_misses": stats.get("misses", 0),
            "total_entries": stats.get("total_entries", 0),
            "effectiveness": stats.get("hit_rate", 0.0) * num_repetitions,
        }

    def compare_strategies(
        self,
        queries: list[str],
        strategies: dict[str, Callable[[str], Any]],
        relevant_docs: list[set[str]],
    ) -> dict[str, Any]:
        """
        Compare different retrieval strategies.

        Args:
            queries: List of queries
            strategies: Dict mapping strategy name to retrieval function
            relevant_docs: Relevant documents for each query

        Returns:
            Comparison of strategies
        """
        comparison = {}

        for strategy_name, retrieval_func in strategies.items():
            # Get results for this strategy
            all_retrieved = []
            for query in queries:
                results = retrieval_func(query)
                doc_ids = [r.get("id", r.get("chunk_id")) for r in results]
                all_retrieved.append(doc_ids)

            # Evaluate
            metrics = self.evaluate_retrieval(
                queries,
                all_retrieved,
                relevant_docs,
                k_values=[1, 3, 5],
            )

            comparison[strategy_name] = metrics

        return comparison

    def generate_report(
        self,
        metrics: dict[str, Any],
        strategy_name: str = "RAG System",
    ) -> str:
        """
        Generate human-readable evaluation report.

        Args:
            metrics: Metrics dictionary
            strategy_name: Name of the strategy being evaluated

        Returns:
            Formatted report string
        """
        report = []
        report.append("=" * 80)
        report.append(f"RAG System Evaluation Report: {strategy_name}")
        report.append("=" * 80)
        report.append("")

        # Retrieval Quality
        report.append("Retrieval Quality:")
        report.append("-" * 80)

        if "precision_at_k" in metrics:
            report.append("\nPrecision@k:")
            for k, p in sorted(metrics["precision_at_k"].items()):
                std = metrics.get("precision_at_k_std", {}).get(k, 0)
                report.append(f"  P@{k}: {p:.3f} (±{std:.3f})")

        if "recall_at_k" in metrics:
            report.append("\nRecall@k:")
            for k, r in sorted(metrics["recall_at_k"].items()):
                std = metrics.get("recall_at_k_std", {}).get(k, 0)
                report.append(f"  R@{k}: {r:.3f} (±{std:.3f})")

        if "f1_at_k" in metrics:
            report.append("\nF1@k:")
            for k, f in sorted(metrics["f1_at_k"].items()):
                std = metrics.get("f1_at_k_std", {}).get(k, 0)
                report.append(f"  F1@{k}: {f:.3f} (±{std:.3f})")

        if "mrr" in metrics:
            report.append(f"\nMean Reciprocal Rank: {metrics['mrr']:.3f}")

        if "map" in metrics:
            report.append(f"Mean Average Precision: {metrics['map']:.3f}")

        # Performance
        if "mean_latency_ms" in metrics:
            report.append("\n" + "-" * 80)
            report.append("Performance:")
            report.append(f"  Mean latency: {metrics['mean_latency_ms']:.2f}ms")
            report.append(f"  Median latency: {metrics['median_latency_ms']:.2f}ms")
            report.append(f"  P95 latency: {metrics['p95_latency_ms']:.2f}ms")
            report.append(f"  P99 latency: {metrics['p99_latency_ms']:.2f}ms")

        # Cache
        if "hit_rate" in metrics:
            report.append("\n" + "-" * 80)
            report.append("Cache Effectiveness:")
            report.append(f"  Hit rate: {metrics['hit_rate']:.1%}")
            report.append(f"  Total hits: {metrics['total_hits']}")
            report.append(f"  Total misses: {metrics['total_misses']}")

        report.append("\n" + "=" * 80)

        return "\n".join(report)

    def save_metrics(
        self,
        metrics: dict[str, Any],
        filepath: str,
    ) -> None:
        """
        Save metrics to file.

        Args:
            metrics: Metrics dictionary
            filepath: Path to save metrics
        """
        import json

        # Convert non-serializable types
        serializable_metrics = self._make_serializable(metrics)

        with open(filepath, "w") as f:
            json.dump(serializable_metrics, f, indent=2)

    def _make_serializable(self, obj):
        """Convert non-serializable types to JSON-compatible format."""
        if isinstance(obj, dict):
            return {k: self._make_serializable(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [self._make_serializable(item) for item in obj]
        elif isinstance(obj, (np.integer, np.floating)):
            return float(obj)
        elif isinstance(obj, np.ndarray):
            return self._make_serializable(obj.tolist())
        else:
            return obj
