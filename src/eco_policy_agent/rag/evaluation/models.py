"""
Data models for evaluation.
"""

from typing import List, Dict, Any, Set
from dataclasses import dataclass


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
