"""
Standard information retrieval metrics.

This module provides core IR metrics for evaluating retrieval quality.
"""

from typing import Dict, List, Set

import numpy as np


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
        retrieved: list[str],
        relevant: set[str],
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
        retrieved: list[str],
        relevant: set[str],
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
        retrieved: list[str],
        relevant: set[str],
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
        retrieved: list[str],
        relevant: set[str],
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
        retrieved: list[str],
        relevant: set[str],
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
        retrieved: list[str],
        relevance_scores: dict[str, float],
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
        retrieved: list[str],
        relevance_scores: dict[str, float],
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
