"""
Automated evaluation metrics for RAG systems.

This module provides comprehensive metrics for evaluating retrieval
quality, system performance, and user satisfaction.
"""

from typing import List, Dict, Any, Optional, Tuple, Set
import time
import numpy as np
from dataclasses import dataclass
from collections import defaultdict
from datetime import datetime


@dataclass
class RetrievalResult:
    """Represents a single retrieval result for evaluation."""
    doc_id: str
    relevance_score: float  # 0-1, human or automatic judgment
    rank: int
    metadata: Dict[str, Any]


@dataclass
class QueryEvaluation:
    """Evaluation results for a single query."""
    query: str
    retrieved_results: List[RetrievalResult]
    relevant_docs: Set[str]  # Set of relevant document IDs
    precision: float
    recall: float
    f1: float
    mrr: float  # Mean Reciprocal Rank
    ndcg: float  # Normalized DCG
    ap: float  # Average Precision


class RetrievalMetrics:
    """
    Calculate standard information retrieval metrics.

    Metrics:
    - Precision: Fraction of retrieved docs that are relevant
    - Recall: Fraction of relevant docs that are retrieved
    - F1: Harmonic mean of precision and recall
    - MRR: Mean Reciprocal Rank (rank of first relevant)
    - MAP: Mean Average Precision
    - NDCG: Normalized Discounted Cumulative Gain
    """

    @staticmethod
    def precision_at_k(
        retrieved: List[str],
        relevant: Set[str],
        k: int,
    ) -> float:
        """
        Calculate precision@k.

        Args:
            retrieved: List of retrieved document IDs (ranked)
            relevant: Set of relevant document IDs
            k: Cut-off rank

        Returns:
            Precision@k score
        """
        retrieved_at_k = retrieved[:k]
        relevant_retrieved = set(retrieved_at_k) & relevant

        return len(relevant_retrieved) / k if k > 0 else 0.0

    @staticmethod
    def recall_at_k(
        retrieved: List[str],
        relevant: Set[str],
        k: int,
    ) -> float:
        """
        Calculate recall@k.

        Args:
            retrieved: List of retrieved document IDs (ranked)
            relevant: Set of relevant document IDs
            k: Cut-off rank

        Returns:
            Recall@k score
        """
        if not relevant:
            return 0.0

        retrieved_at_k = retrieved[:k]
        relevant_retrieved = set(retrieved_at_k) & relevant

        return len(relevant_retrieved) / len(relevant)

    @staticmethod
    def f1_at_k(
        retrieved: List[str],
        relevant: Set[str],
        k: int,
    ) -> float:
        """
        Calculate F1@k.

        Args:
            retrieved: List of retrieved document IDs (ranked)
            relevant: Set of relevant document IDs
            k: Cut-off rank

        Returns:
            F1@k score
        """
        precision = RetrievalMetrics.precision_at_k(retrieved, relevant, k)
        recall = RetrievalMetrics.recall_at_k(retrieved, relevant, k)

        if precision + recall == 0:
            return 0.0

        return 2 * (precision * recall) / (precision + recall)

    @staticmethod
    def reciprocal_rank(
        retrieved: List[str],
        relevant: Set[str],
    ) -> float:
        """
        Calculate Reciprocal Rank (1/rank of first relevant).

        Args:
            retrieved: List of retrieved document IDs (ranked)
            relevant: Set of relevant document IDs

        Returns:
            Reciprocal Rank score
        """
        for rank, doc_id in enumerate(retrieved, start=1):
            if doc_id in relevant:
                return 1.0 / rank

        return 0.0

    @staticmethod
    def average_precision(
        retrieved: List[str],
        relevant: Set[str],
    ) -> float:
        """
        Calculate Average Precision.

        Args:
            retrieved: List of retrieved document IDs (ranked)
            relevant: Set of relevant document IDs

        Returns:
            Average Precision score
        """
        if not relevant:
            return 0.0

        precision_scores = []
        num_relevant_found = 0

        for rank, doc_id in enumerate(retrieved, start=1):
            if doc_id in relevant:
                num_relevant_found += 1
                precision = num_relevant_found / rank
                precision_scores.append(precision)

        if not precision_scores:
            return 0.0

        return sum(precision_scores) / len(relevant)

    @staticmethod
    def dcg(
        retrieved: List[str],
        relevance_scores: Dict[str, float],
        k: int,
    ) -> float:
        """
        Calculate Discounted Cumulative Gain.

        Args:
            retrieved: List of retrieved document IDs (ranked)
            relevance_scores: Dict mapping doc_id to relevance score
            k: Cut-off rank

        Returns:
            DCG score
        """
        dcg = 0.0

        for rank, doc_id in enumerate(retrieved[:k], start=1):
            relevance = relevance_scores.get(doc_id, 0.0)
            # DCG = rel_i / log2(i+1)
            dcg += relevance / np.log2(rank + 1)

        return dcg

    @staticmethod
    def ndcg(
        retrieved: List[str],
        relevance_scores: Dict[str, float],
        k: int,
    ) -> float:
        """
        Calculate Normalized DCG.

        Args:
            retrieved: List of retrieved document IDs (ranked)
            relevance_scores: Dict mapping doc_id to relevance score
            k: Cut-off rank

        Returns:
            NDCG score [0, 1]
        """
        # Calculate DCG
        dcg = RetrievalMetrics.dcg(retrieved, relevance_scores, k)

        # Calculate ideal DCG (sorted by relevance)
        ideal_ranking = sorted(
            relevance_scores.keys(),
            key=lambda x: relevance_scores[x],
            reverse=True,
        )[:k]
        idcg = RetrievalMetrics.dcg(ideal_ranking, relevance_scores, k)

        if idcg == 0:
            return 0.0

        return dcg / idcg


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
        queries: List[str],
        retrieved_results: List[List[str]],  # List of retrieved doc IDs per query
        relevant_docs: List[Set[str]],  # List of relevant doc IDs per query
        k_values: List[int] = [1, 3, 5, 10],
    ) -> Dict[str, Any]:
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
        if len(queries) != len(retrieved_results) or len(queries) != len(relevant_docs):
            raise ValueError("Length of queries, retrieved_results, and relevant_docs must match")

        metrics = {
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

        for query, retrieved, relevant in zip(queries, retrieved_results, relevant_docs):
            # Precision, Recall, F1 at various k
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
        queries: List[str],
        retrieval_func: callable,
        num_runs: int = 3,
    ) -> Dict[str, Any]:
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
        latency_values = [l["latency_ms"] for l in latencies]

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
        queries: List[str],
        retrieval_func_with_cache: callable,
        cache_stats_func: callable,
        num_repetitions: int = 5,
    ) -> Dict[str, Any]:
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
        queries: List[str],
        strategies: Dict[str, callable],
        relevant_docs: List[Set[str]],
    ) -> Dict[str, Any]:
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
        metrics: Dict[str, Any],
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
        metrics: Dict[str, Any],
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


# Convenience functions

def quick_eval(
    pipeline,
    queries_with_relevant: List[Tuple[str, List[str]]],
) -> Dict[str, Any]:
    """
    Quick evaluation of a pipeline.

    Args:
        pipeline: RAG pipeline instance
        queries_with_relevant: List of (query, relevant_doc_ids) tuples

    Returns:
        Evaluation metrics
    """
    evaluator = RAGEvaluator()

    queries = [q for q, _ in queries_with_relevant]
    relevant_docs = [set(docs) for _, docs in queries_with_relevant]

    # Retrieve results
    retrieved_results = []
    for query, _ in queries_with_relevant:
        results = pipeline.query(query, top_k=10)
        doc_ids = [r.get("id", r.get("chunk_id")) for r in results]
        retrieved_results.append(doc_ids)

    # Evaluate
    return evaluator.evaluate_retrieval(
        queries,
        retrieved_results,
        relevant_docs,
    )
