"""
Data models for evaluation.
"""

from dataclasses import dataclass
from typing import Any, Dict, List, Set


@dataclass
class RetrievalResult:
    """Represents a single retrieval result for evaluation."""
    doc_id: str
    relevance_score: float  # 0-1, human or automatic judgment
    rank: int
    metadata: dict[str, Any]


@dataclass
class QueryEvaluation:
    """Evaluation results for a single query."""
    query: str
    retrieved_results: list[RetrievalResult]
    relevant_docs: set[str]  # Set of relevant document IDs
    precision: float
    recall: float
    f1: float
    mrr: float  # Mean Reciprocal Rank
    ndcg: float  # Normalized DCG
    ap: float  # Average Precision
