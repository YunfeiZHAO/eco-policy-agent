"""
Automated evaluation metrics for RAG systems.

This package provides comprehensive metrics for evaluating retrieval
quality, system performance, and user satisfaction.
"""

from .evaluator import RAGEvaluator
from .metrics import RetrievalMetrics
from .models import QueryEvaluation, RetrievalResult
from .utils import quick_eval

__all__ = [
    "RetrievalResult",
    "QueryEvaluation",
    "RetrievalMetrics",
    "RAGEvaluator",
    "quick_eval",
]
