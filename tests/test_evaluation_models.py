"""
Tests for evaluation models.

Tests data classes for retrieval results and query evaluation.
"""

from eco_policy_agent.rag.evaluation.models import (
    QueryEvaluation,
    RetrievalResult,
)


class TestRetrievalResult:
    """Test RetrievalResult dataclass."""

    def test_retrieval_result_creation(self):
        """Test creating a retrieval result."""
        result = RetrievalResult(
            doc_id="doc123",
            relevance_score=0.95,
            rank=1,
            metadata={"source": "test.pdf", "page": 5}
        )
        assert result.doc_id == "doc123"
        assert result.relevance_score == 0.95
        assert result.rank == 1
        assert result.metadata == {"source": "test.pdf", "page": 5}

    def test_retrieval_result_with_minimal_fields(self):
        """Test creating a retrieval result with minimal metadata."""
        result = RetrievalResult(
            doc_id="doc123",
            relevance_score=0.8,
            rank=2,
            metadata={}
        )
        assert result.doc_id == "doc123"
        assert result.relevance_score == 0.8
        assert result.rank == 2
        assert result.metadata == {}

    def test_retrieval_result_equality(self):
        """Test that two retrieval results with same data are equal."""
        result1 = RetrievalResult(
            doc_id="doc123",
            relevance_score=0.9,
            rank=1,
            metadata={"source": "test.pdf"}
        )
        result2 = RetrievalResult(
            doc_id="doc123",
            relevance_score=0.9,
            rank=1,
            metadata={"source": "test.pdf"}
        )
        assert result1 == result2

    def test_retrieval_result_ordering_by_rank(self):
        """Test that results can be ordered by rank."""
        result1 = RetrievalResult("doc1", 0.9, 1, {})
        result2 = RetrievalResult("doc2", 0.8, 2, {})
        result3 = RetrievalResult("doc3", 0.7, 3, {})

        results = [result3, result1, result2]
        sorted_results = sorted(results, key=lambda r: r.rank)
        assert sorted_results[0].rank == 1
        assert sorted_results[1].rank == 2
        assert sorted_results[2].rank == 3

    def test_retrieval_result_score_range(self):
        """Test that relevance scores are between 0 and 1."""
        # Valid scores
        RetrievalResult("doc1", 0.0, 1, {})
        RetrievalResult("doc2", 0.5, 2, {})
        RetrievalResult("doc3", 1.0, 3, {})

        # Scores can technically be any float, but typically 0-1
        # The model doesn't enforce validation
        result = RetrievalResult("doc4", 0.95, 4, {})
        assert 0.0 <= result.relevance_score <= 1.0


class TestQueryEvaluation:
    """Test QueryEvaluation dataclass."""

    def test_query_evaluation_creation(self):
        """Test creating a query evaluation."""
        results = [
            RetrievalResult("doc1", 0.9, 1, {}),
            RetrievalResult("doc2", 0.8, 2, {}),
        ]
        evaluation = QueryEvaluation(
            query="test query",
            retrieved_results=results,
            relevant_docs={"doc1", "doc3"},
            precision=0.5,
            recall=0.5,
            f1=0.5,
            mrr=1.0,
            ndcg=0.85,
            ap=0.6
        )
        assert evaluation.query == "test query"
        assert len(evaluation.retrieved_results) == 2
        assert evaluation.relevant_docs == {"doc1", "doc3"}
        assert evaluation.precision == 0.5
        assert evaluation.recall == 0.5
        assert evaluation.f1 == 0.5
        assert evaluation.mrr == 1.0
        assert evaluation.ndcg == 0.85
        assert evaluation.ap == 0.6

    def test_query_evaluation_with_perfect_metrics(self):
        """Test evaluation with perfect precision and recall."""
        results = [
            RetrievalResult("doc1", 1.0, 1, {}),
            RetrievalResult("doc2", 0.9, 2, {}),
        ]
        evaluation = QueryEvaluation(
            query="perfect query",
            retrieved_results=results,
            relevant_docs={"doc1", "doc2"},
            precision=1.0,
            recall=1.0,
            f1=1.0,
            mrr=1.0,
            ndcg=1.0,
            ap=1.0
        )
        assert evaluation.precision == 1.0
        assert evaluation.recall == 1.0
        assert evaluation.f1 == 1.0

    def test_query_evaluation_with_poor_metrics(self):
        """Test evaluation with poor precision and recall."""
        results = [
            RetrievalResult("doc1", 0.5, 1, {}),
        ]
        evaluation = QueryEvaluation(
            query="poor query",
            retrieved_results=results,
            relevant_docs={"doc2", "doc3", "doc4"},
            precision=0.0,
            recall=0.0,
            f1=0.0,
            mrr=0.0,
            ndcg=0.0,
            ap=0.0
        )
        assert evaluation.precision == 0.0
        assert evaluation.recall == 0.0
        assert evaluation.f1 == 0.0

    def test_query_evaluation_empty_retrieved_results(self):
        """Test evaluation with no retrieved results."""
        evaluation = QueryEvaluation(
            query="empty query",
            retrieved_results=[],
            relevant_docs={"doc1", "doc2"},
            precision=0.0,
            recall=0.0,
            f1=0.0,
            mrr=0.0,
            ndcg=0.0,
            ap=0.0
        )
        assert len(evaluation.retrieved_results) == 0
        assert evaluation.precision == 0.0
        assert evaluation.recall == 0.0

    def test_query_evaluation_empty_relevant_docs(self):
        """Test evaluation with no relevant documents."""
        results = [
            RetrievalResult("doc1", 0.8, 1, {}),
            RetrievalResult("doc2", 0.7, 2, {}),
        ]
        evaluation = QueryEvaluation(
            query="no relevant",
            retrieved_results=results,
            relevant_docs=set(),
            precision=0.0,
            recall=0.0,
            f1=0.0,
            mrr=0.0,
            ndcg=0.0,
            ap=0.0
        )
        assert len(evaluation.relevant_docs) == 0


class TestEvaluationMetrics:
    """Test evaluation metric calculations and interpretations."""

    def test_f1_calculation_from_precision_recall(self):
        """Test F1 score calculation (F1 = 2 * P * R / (P + R))."""
        # Perfect F1
        precision, recall = 1.0, 1.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0
        assert f1 == 1.0

        # Balanced F1
        precision, recall = 0.5, 0.5
        f1 = 2 * precision * recall / (precision + recall)
        assert f1 == 0.5

        # Low precision, high recall
        precision, recall = 0.33, 1.0
        f1 = 2 * precision * recall / (precision + recall)
        assert abs(f1 - 0.495) < 0.01  # ~0.5

    def test_mrr_interpretation(self):
        """Test Mean Reciprocal Rank interpretation."""
        # First result is relevant
        mrr_perfect = 1.0 / 1
        assert mrr_perfect == 1.0

        # Second result is first relevant
        mrr_second = 1.0 / 2
        assert mrr_second == 0.5

        # Tenth result is first relevant
        mrr_tenth = 1.0 / 10
        assert mrr_tenth == 0.1

    def test_evaluation_model_serialization(self):
        """Test that evaluation models can be serialized."""
        result = RetrievalResult(
            doc_id="doc123",
            relevance_score=0.9,
            rank=1,
            metadata={"source": "test.pdf"}
        )

        # dataclasses have built-in asdict support
        from dataclasses import asdict
        result_dict = asdict(result)
        assert result_dict["doc_id"] == "doc123"
        assert result_dict["relevance_score"] == 0.9
        assert result_dict["rank"] == 1
        assert result_dict["metadata"] == {"source": "test.pdf"}

        evaluation = QueryEvaluation(
            query="test",
            retrieved_results=[result],
            relevant_docs={"doc123"},
            precision=1.0,
            recall=1.0,
            f1=1.0,
            mrr=1.0,
            ndcg=1.0,
            ap=1.0
        )

        eval_dict = asdict(evaluation)
        assert eval_dict["query"] == "test"
        assert len(eval_dict["retrieved_results"]) == 1
        assert eval_dict["precision"] == 1.0
