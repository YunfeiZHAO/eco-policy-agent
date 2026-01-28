#!/usr/bin/env python3
"""
Tests for RAG evaluator module.

Tests the comprehensive evaluation functionality for RAG systems.
"""

from unittest.mock import Mock

import numpy as np
import pytest

from eco_policy_agent.rag.evaluation.evaluator import RAGEvaluator


class TestRAGEvaluatorInit:
    """Test RAGEvaluator initialization."""

    def test_initialization(self):
        """Test evaluator initialization."""
        evaluator = RAGEvaluator()

        assert evaluator.query_history == []
        assert evaluator.metrics_history == []


class TestEvaluateRetrieval:
    """Test evaluate_retrieval method."""

    def test_evaluate_retrieval_basic(self):
        """Test basic retrieval evaluation."""
        evaluator = RAGEvaluator()

        queries = ["query1", "query2"]
        retrieved_results = [["doc1", "doc2"], ["doc1", "doc3"]]
        relevant_docs = [{"doc1", "doc2"}, {"doc1"}]

        metrics = evaluator.evaluate_retrieval(queries, retrieved_results, relevant_docs)

        # Note: num_queries is not in the aggregated results, only in intermediate metrics
        assert "precision_at_k" in metrics
        assert "recall_at_k" in metrics
        assert "f1_at_k" in metrics
        assert "mrr" in metrics
        assert "map" in metrics

    def test_evaluate_retrieval_custom_k_values(self):
        """Test retrieval evaluation with custom k values."""
        evaluator = RAGEvaluator()

        queries = ["query1"]
        retrieved_results = [["doc1", "doc2", "doc3", "doc4", "doc5"]]
        relevant_docs = [{"doc1", "doc3", "doc5"}]

        metrics = evaluator.evaluate_retrieval(
            queries,
            retrieved_results,
            relevant_docs,
            k_values=[1, 5]
        )

        # k=5 should be in results since we have 5 retrieved docs
        assert 1 in metrics["precision_at_k"]
        assert 5 in metrics["precision_at_k"]

    def test_evaluate_retrieval_mismatched_lengths_raises_error(self):
        """Test that mismatched input lengths raise ValueError."""
        evaluator = RAGEvaluator()

        queries = ["query1", "query2"]
        retrieved_results = [["doc1"]]
        relevant_docs = [{"doc1"}]

        with pytest.raises(ValueError, match="Length.*must match"):
            evaluator.evaluate_retrieval(queries, retrieved_results, relevant_docs)

    def test_evaluate_retrieval_aggregates_metrics(self):
        """Test that metrics are properly aggregated."""
        evaluator = RAGEvaluator()

        queries = ["query1", "query2"]
        retrieved_results = [["doc1", "doc2"], ["doc1", "doc3"]]
        relevant_docs = [{"doc1"}, {"doc1"}]

        metrics = evaluator.evaluate_retrieval(queries, retrieved_results, relevant_docs)

        # Check that standard deviations are calculated
        assert "precision_at_k_std" in metrics
        assert "recall_at_k_std" in metrics
        assert "f1_at_k_std" in metrics

    def test_evaluate_retrieval_empty_results(self):
        """Test evaluation with empty retrieved results."""
        evaluator = RAGEvaluator()

        queries = ["query1"]
        retrieved_results = [[]]
        relevant_docs = [{"doc1"}]

        metrics = evaluator.evaluate_retrieval(queries, retrieved_results, relevant_docs)

        # With empty results, MRR should be 0
        assert metrics["mrr"] == 0.0


class TestEvaluateLatency:
    """Test evaluate_latency method."""

    def test_evaluate_latency_basic(self):
        """Test basic latency evaluation."""
        evaluator = RAGEvaluator()

        queries = ["query1", "query2"]
        retrieval_func = Mock(return_value=[{"id": "doc1"}])

        metrics = evaluator.evaluate_latency(queries, retrieval_func, num_runs=2)

        assert "mean_latency_ms" in metrics
        assert "median_latency_ms" in metrics
        assert "p95_latency_ms" in metrics
        assert "p99_latency_ms" in metrics
        assert "min_latency_ms" in metrics
        assert "max_latency_ms" in metrics
        assert "std_latency_ms" in metrics
        assert metrics["total_queries"] == 2
        assert metrics["total_runs"] == 4

    def test_evaluate_latency_custom_runs(self):
        """Test latency evaluation with custom num_runs."""
        evaluator = RAGEvaluator()

        queries = ["query1"]
        retrieval_func = Mock(return_value=[{"id": "doc1"}])

        metrics = evaluator.evaluate_latency(queries, retrieval_func, num_runs=5)

        assert metrics["total_runs"] == 5

    def test_evaluate_latency_empty_results(self):
        """Test latency evaluation with empty results."""
        evaluator = RAGEvaluator()

        queries = ["query1"]
        retrieval_func = Mock(return_value=[])

        metrics = evaluator.evaluate_latency(queries, retrieval_func, num_runs=2)

        # Should handle empty results
        assert metrics["total_runs"] == 2

    def test_evaluate_latency_calculates_statistics(self):
        """Test that latency statistics are calculated correctly."""
        evaluator = RAGEvaluator()

        queries = ["query1"]
        retrieval_func = Mock(return_value=["result"])

        metrics = evaluator.evaluate_latency(queries, retrieval_func, num_runs=3)

        # Check that statistics are in expected ranges
        assert metrics["min_latency_ms"] <= metrics["mean_latency_ms"]
        assert metrics["mean_latency_ms"] <= metrics["max_latency_ms"]


class TestEvaluateCacheEffectiveness:
    """Test evaluate_cache_effectiveness method."""

    def test_evaluate_cache_effectiveness_basic(self):
        """Test basic cache effectiveness evaluation."""
        evaluator = RAGEvaluator()

        queries = ["query1", "query2"]
        retrieval_func = Mock(return_value=["result"])
        cache_stats_func = Mock(return_value={
            "hit_rate": 0.75,
            "hits": 3,
            "misses": 1,
            "total_entries": 10
        })

        metrics = evaluator.evaluate_cache_effectiveness(
            queries,
            retrieval_func,
            cache_stats_func,
            num_repetitions=4
        )

        assert metrics["hit_rate"] == 0.75
        assert metrics["total_hits"] == 3
        assert metrics["total_misses"] == 1
        assert metrics["total_entries"] == 10
        assert metrics["effectiveness"] == 3.0  # 0.75 * 4

    def test_evaluate_cache_effectiveness_default_stats(self):
        """Test cache effectiveness with missing stats."""
        evaluator = RAGEvaluator()

        queries = ["query1"]
        retrieval_func = Mock(return_value=["result"])
        cache_stats_func = Mock(return_value={})

        metrics = evaluator.evaluate_cache_effectiveness(
            queries,
            retrieval_func,
            cache_stats_func,
            num_repetitions=2
        )

        # Should use defaults for missing stats
        assert metrics["hit_rate"] == 0.0
        assert metrics["total_hits"] == 0
        assert metrics["total_misses"] == 0
        assert metrics["total_entries"] == 0
        assert metrics["effectiveness"] == 0.0

    def test_evaluate_cache_effectiveness_multiple_repetitions(self):
        """Test that cache is hit multiple times."""
        evaluator = RAGEvaluator()

        queries = ["query1", "query2"]
        retrieval_func = Mock(return_value=["result"])

        evaluator.evaluate_cache_effectiveness(
            queries,
            retrieval_func,
            lambda: {},
            num_repetitions=5
        )

        # Should call retrieval function for each query * each repetition
        assert retrieval_func.call_count == 10  # 2 queries * 5 repetitions


class TestCompareStrategies:
    """Test compare_strategies method."""

    def test_compare_strategies_basic(self):
        """Test basic strategy comparison."""
        evaluator = RAGEvaluator()

        queries = ["query1"]
        strategies = {
            "strategy1": Mock(return_value=[{"id": "doc1"}]),
            "strategy2": Mock(return_value=[{"id": "doc2"}]),
        }
        relevant_docs = [{"doc1", "doc2"}]

        comparison = evaluator.compare_strategies(queries, strategies, relevant_docs)

        assert "strategy1" in comparison
        assert "strategy2" in comparison
        assert "precision_at_k" in comparison["strategy1"]
        assert "recall_at_k" in comparison["strategy2"]

    def test_compare_strategies_with_chunk_id(self):
        """Test strategy comparison with chunk_id in results."""
        evaluator = RAGEvaluator()

        queries = ["query1"]
        strategies = {
            "test_strategy": Mock(return_value=[{"chunk_id": "chunk1"}]),
        }
        relevant_docs = [{"chunk1"}]

        comparison = evaluator.compare_strategies(queries, strategies, relevant_docs)

        assert "test_strategy" in comparison

    def test_compare_strategies_multiple_queries(self):
        """Test strategy comparison with multiple queries."""
        evaluator = RAGEvaluator()

        queries = ["query1", "query2"]
        strategies = {
            "test": Mock(side_effect=[
                [{"id": "doc1"}],
                [{"id": "doc2"}]
            ])
        }
        relevant_docs = [{"doc1"}, {"doc2"}]

        comparison = evaluator.compare_strategies(queries, strategies, relevant_docs)

        # Check that strategy was evaluated
        assert "test" in comparison
        # Check that metrics exist
        assert "mrr" in comparison["test"]


class TestGenerateReport:
    """Test generate_report method."""

    def test_generate_report_basic(self):
        """Test basic report generation."""
        evaluator = RAGEvaluator()

        metrics = {
            "precision_at_k": {1: 0.8, 3: 0.6},
            "recall_at_k": {1: 0.5, 3: 0.7},
            "f1_at_k": {1: 0.6},
            "mrr": 0.75,
            "map": 0.65,
        }

        report = evaluator.generate_report(metrics, "Test Strategy")

        assert "RAG System Evaluation Report: Test Strategy" in report
        assert "Retrieval Quality:" in report
        assert "Precision@k:" in report
        assert "P@1: 0.800" in report
        assert "P@3: 0.600" in report
        assert "Recall@k:" in report
        assert "F1@k:" in report
        assert "Mean Reciprocal Rank: 0.750" in report
        assert "Mean Average Precision: 0.650" in report

    def test_generate_report_with_latency(self):
        """Test report generation with latency metrics."""
        evaluator = RAGEvaluator()

        metrics = {
            "mean_latency_ms": 150.5,
            "median_latency_ms": 140.0,
            "p95_latency_ms": 200.0,
            "p99_latency_ms": 250.0,
        }

        report = evaluator.generate_report(metrics, "Test")

        assert "Performance:" in report
        assert "Mean latency: 150.50ms" in report
        assert "Median latency: 140.00ms" in report
        assert "P95 latency: 200.00ms" in report
        assert "P99 latency: 250.00ms" in report

    def test_generate_report_with_cache(self):
        """Test report generation with cache metrics."""
        evaluator = RAGEvaluator()

        metrics = {
            "hit_rate": 0.75,
            "total_hits": 150,
            "total_misses": 50,
        }

        report = evaluator.generate_report(metrics, "Test")

        assert "Cache Effectiveness:" in report
        assert "Hit rate: 75.0%" in report
        assert "Total hits: 150" in report
        assert "Total misses: 50" in report

    def test_generate_report_with_standard_deviations(self):
        """Test report includes standard deviations."""
        evaluator = RAGEvaluator()

        metrics = {
            "precision_at_k": {1: 0.8, 3: 0.6},
            "precision_at_k_std": {1: 0.1, 3: 0.15},
        }

        report = evaluator.generate_report(metrics, "Test")

        # Check that standard deviations are included
        assert "(±0.100)" in report or "(±0.150)" in report


class TestSaveMetrics:
    """Test save_metrics method."""

    def test_save_metrics_basic(self, tmp_path):
        """Test basic metrics saving."""
        evaluator = RAGEvaluator()

        metrics = {
            "precision": 0.8,
            "recall": 0.7,
            "nested": {"value": 0.9},
        }

        filepath = tmp_path / "metrics.json"
        evaluator.save_metrics(metrics, str(filepath))

        # Check file was created
        assert filepath.exists()

        # Load and verify content
        import json
        with open(filepath) as f:
            loaded = json.load(f)

        assert loaded["precision"] == 0.8
        assert loaded["recall"] == 0.7
        assert loaded["nested"]["value"] == 0.9

    def test_save_metrics_with_numpy_types(self, tmp_path):
        """Test saving metrics with numpy types."""
        evaluator = RAGEvaluator()

        metrics = {
            "numpy_int": np.int64(42),
            "numpy_float": np.float64(0.85),
            "numpy_array": np.array([1.0, 2.0, 3.0]),
        }

        filepath = tmp_path / "metrics.json"
        evaluator.save_metrics(metrics, str(filepath))

        import json
        with open(filepath) as f:
            loaded = json.load(f)

        # Numpy types should be converted to Python types
        assert isinstance(loaded["numpy_int"], (int, float))
        assert isinstance(loaded["numpy_float"], (int, float))
        assert isinstance(loaded["numpy_array"], list)

    def test_save_metrics_nested_structure(self, tmp_path):
        """Test saving metrics with nested structures."""
        evaluator = RAGEvaluator()

        metrics = {
            "level1": {
                "level2": {
                    "level3": np.float64(0.9),
                    "list": [np.int64(1), np.int64(2)]
                }
            }
        }

        filepath = tmp_path / "metrics.json"
        evaluator.save_metrics(metrics, str(filepath))

        import json
        with open(filepath) as f:
            loaded = json.load(f)

        assert loaded["level1"]["level2"]["level3"] == 0.9


class TestMakeSerializable:
    """Test _make_serializable helper method."""

    def test_make_serializable_dict(self):
        """Test making dictionary serializable."""
        evaluator = RAGEvaluator()

        obj = {"key": np.float64(0.9)}
        result = evaluator._make_serializable(obj)

        assert result["key"] == 0.9
        assert isinstance(result["key"], float)

    def test_make_serializable_list(self):
        """Test making list serializable."""
        evaluator = RAGEvaluator()

        obj = [np.int64(1), np.int64(2)]
        result = evaluator._make_serializable(obj)

        assert result == [1, 2]
        assert all(isinstance(x, (int, float)) for x in result)

    def test_make_serializable_numpy_array(self):
        """Test making numpy array serializable."""
        evaluator = RAGEvaluator()

        obj = np.array([1.0, 2.0, 3.0])
        result = evaluator._make_serializable(obj)

        assert result == [1.0, 2.0, 3.0]

    def test_make_serializable_primitive_types(self):
        """Test that primitive types are unchanged."""
        evaluator = RAGEvaluator()

        assert evaluator._make_serializable("string") == "string"
        assert evaluator._make_serializable(42) == 42
        assert evaluator._make_serializable(3.14) == 3.14
        assert evaluator._make_serializable(True) is True
        assert evaluator._make_serializable(None) is None
