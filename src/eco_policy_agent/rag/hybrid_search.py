"""
Hybrid search combining vector similarity and BM25 keyword matching.

This module implements a hybrid retrieval system that combines semantic search
(vector embeddings) with keyword search (BM25) for improved retrieval performance.
"""

from typing import Any, Dict, List, Optional

import numpy as np

from eco_policy_agent.rag.bm25 import BM25Search
from eco_policy_agent.rag.vector_store import VectorStore


class HybridSearcher:
    """
    Hybrid search combining vector similarity and BM25.

    Strategy:
    - Vector search: Captures semantic similarity
    - BM25 search: Captures exact keyword matches
    - Score fusion: Combines both approaches with configurable weights

    Fusion parameters (with rationale):
    - alpha: 0.5 (default)
      * Weight for vector search (0-1)
      * 1-alpha is weight for BM25
      * 0.5 gives equal importance to both
      * Can be tuned based on use case

    Rationale for hybrid approach:
    - Vector search good for semantic queries ("data protection rules")
    - BM25 good for specific terms ("Article 15", "GDPR")
    - Combining both improves overall recall and precision
    - More robust to different query types

    Score normalization:
    - Both scores normalized to [0, 1]
    - Min-max normalization per query
    - Prevents one method from dominating
    """

    def __init__(
        self,
        vector_store: VectorStore,
        bm25_search: BM25Search,
        alpha: float = 0.5,
    ):
        """
        Initialize hybrid searcher.

        Args:
            vector_store: Vector database for semantic search
            bm25_search: BM25 searcher for keyword search
            alpha: Weight for vector search (0-1)
        """
        self.vector_store = vector_store
        self.bm25_search = bm25_search
        self.alpha = alpha

        if not 0 <= alpha <= 1:
            raise ValueError("alpha must be between 0 and 1")

        print(f"Hybrid search initialized with alpha={alpha}")

    def search(
        self,
        query: str,
        top_k: int = 5,
        vector_k: Optional[int] = None,
        bm25_k: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """
        Perform hybrid search combining vector and BM25 results.

        Args:
            query: Search query string
            top_k: Number of final results to return
            vector_k: Number of vector results to retrieve (default: top_k * 2)
            bm25_k: Number of BM25 results to retrieve (default: top_k * 2)

        Returns:
            List of combined and ranked results
        """
        # Set default retrieval counts
        if vector_k is None:
            vector_k = top_k * 2
        if bm25_k is None:
            bm25_k = top_k * 2

        # Get vector search results
        vector_results = self.vector_store.query(query, n_results=vector_k)

        # Get BM25 search results
        bm25_results = self.bm25_search.search(query, top_k=bm25_k)

        # Combine results
        combined = self._merge_results(
            vector_results,
            bm25_results,
            query,
        )

        # Sort by combined score and return top-k
        combined.sort(key=lambda x: x["combined_score"], reverse=True)

        return combined[:top_k]

    def _merge_results(
        self,
        vector_results: List[Dict[str, Any]],
        bm25_results: List[Dict[str, Any]],
        query: str,
    ) -> List[Dict[str, Any]]:
        """
        Merge and score results from both search methods.

        Args:
            vector_results: Results from vector search
            bm25_results: Results from BM25 search
            query: Original query string

        Returns:
            Merged results with combined scores
        """
        # Normalize scores
        vector_scores = self._normalize_scores([r["score"] for r in vector_results])
        bm25_scores = self._normalize_scores([r["score"] for r in bm25_results])

        # Create lookup dictionaries
        vector_lookup = {
            r["id"]: {
                "content": r["content"],
                "metadata": r["metadata"],
                "vector_score": vector_scores[i],
                "vector_rank": i + 1,
            }
            for i, r in enumerate(vector_results)
        }

        bm25_lookup = {
            r["id"]: {
                "content": r["content"],
                "metadata": r["metadata"],
                "bm25_score": bm25_scores[i],
                "bm25_rank": i + 1,
            }
            for i, r in enumerate(bm25_results)
        }

        # Get all unique document IDs
        all_ids = set(vector_lookup.keys()) | set(bm25_lookup.keys())

        # Combine scores
        combined = []
        for doc_id in all_ids:
            # Get scores (use 0 if not found)
            vector_score = vector_lookup.get(doc_id, {}).get("vector_score", 0)
            bm25_score = bm25_lookup.get(doc_id, {}).get("bm25_score", 0)

            # Calculate combined score
            combined_score = (
                self.alpha * vector_score +
                (1 - self.alpha) * bm25_score
            )

            # Get document data (prefer vector lookup for metadata)
            doc_data = vector_lookup.get(doc_id, bm25_lookup.get(doc_id, {}))

            result = {
                "id": doc_id,
                "content": doc_data.get("content", ""),
                "metadata": doc_data.get("metadata", {}),
                "vector_score": vector_score,
                "bm25_score": bm25_score,
                "combined_score": combined_score,
                "vector_rank": doc_data.get("vector_rank", float("inf")),
                "bm25_rank": doc_data.get("bm25_rank", float("inf")),
            }

            combined.append(result)

        return combined

    def _normalize_scores(self, scores: List[float]) -> List[float]:
        """
        Normalize scores to [0, 1] range using min-max normalization.

        Args:
            scores: List of raw scores

        Returns:
            Normalized scores
        """
        if not scores:
            return []

        scores = np.array(scores)

        # Handle edge case where all scores are the same
        if np.all(scores == scores[0]):
            return [1.0] * len(scores)

        # Min-max normalization
        min_score = scores.min()
        max_score = scores.max()

        if max_score == min_score:
            return [1.0] * len(scores)

        normalized = (scores - min_score) / (max_score - min_score)

        return normalized.tolist()

    def search_with_reranking(
        self,
        query: str,
        top_k: int = 5,
        rerank_factor: int = 2,
    ) -> List[Dict[str, Any]]:
        """
        Perform hybrid search with reranking for better results.

        Strategy:
        1. Retrieve top_k * rerank_factor results
        2. Score all results with both methods
        3. Re-rank based on combined scores
        4. Return top_k final results

        This ensures we don't miss documents that rank well in one method
        but poorly in the other.

        Args:
            query: Search query string
            top_k: Number of final results to return
            rerank_factor: Multiplier for initial retrieval

        Returns:
            List of re-ranked results
        """
        return self.search(
            query,
            top_k=top_k,
            vector_k=top_k * rerank_factor,
            bm25_k=top_k * rerank_factor,
        )

    def get_alpha(self) -> float:
        """Return the current alpha value."""
        return self.alpha

    def set_alpha(self, alpha: float) -> None:
        """
        Set a new alpha value.

        Args:
            alpha: New weight for vector search (0-1)
        """
        if not 0 <= alpha <= 1:
            raise ValueError("alpha must be between 0 and 1")

        self.alpha = alpha
        print(f"Alpha updated to {alpha}")

    def explain_result(self, result: Dict[str, Any]) -> str:
        """
        Generate an explanation for a search result.

        Args:
            result: Search result dictionary

        Returns:
            Explanation string
        """
        vector_contrib = result["vector_score"] * self.alpha * 100
        bm25_contrib = result["bm25_score"] * (1 - self.alpha) * 100

        explanation = f"""
Document ID: {result['id']}
Combined Score: {result['combined_score']:.3f}

Score Breakdown:
- Vector Search ({self.alpha * 100:.0f}% weight): {result['vector_score']:.3f} → {vector_contrib:.1f} points
- BM25 Search ({(1 - self.alpha) * 100:.0f}% weight): {result['bm25_score']:.3f} → {bm25_contrib:.1f} points

Ranks:
- Vector Search: #{result['vector_rank']}
- BM25 Search: #{result['bm25_rank']}
"""
        return explanation.strip()
