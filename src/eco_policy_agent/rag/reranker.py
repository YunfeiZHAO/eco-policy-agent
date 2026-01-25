"""
Result reranking using cross-encoders for improved relevance.

This module implements reranking strategies to improve the quality
of retrieved documents by using more sophisticated relevance models.
"""

from typing import Any, Dict, List, Optional


class Reranker:
    """
    Base class for reranking retrieved documents.

    Reranking takes an initial set of retrieved documents and reorders them
    based on more sophisticated relevance scoring.

    Strategies:
    1. Score-based: Combine multiple relevance signals
    2. Diversity: Promote diverse results
    3. Recency: Prefer recent documents (if dates available)
    """

    def rerank(
        self,
        query: str,
        results: List[Dict[str, Any]],
        top_k: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """
        Rerank results for a query.

        Args:
            query: Original query
            results: Retrieved documents
            top_k: Number of results to return (None = all)

        Returns:
            Reranked results
        """
        raise NotImplementedError


class HybridScoreReranker(Reranker):
    """
    Reranker using multiple relevance signals.

    Combines:
    - Original retrieval score (vector/BM25)
    - Document length normalization
    - Query term coverage
    - Section depth (for hierarchical docs)

    Rationale:
    - Initial retrieval may miss some relevance signals
    - Multiple features improve ranking quality
    - Learnable weights for different signals
    """

    def __init__(
        self,
        score_weight: float = 0.7,
        coverage_weight: float = 0.2,
        length_weight: float = 0.1,
    ):
        """
        Initialize hybrid score reranker.

        Args:
            score_weight: Weight for original retrieval score
            coverage_weight: Weight for query term coverage
            length_weight: Weight for document length normalization
        """
        self.score_weight = score_weight
        self.coverage_weight = coverage_weight
        self.length_weight = length_weight

    def rerank(
        self,
        query: str,
        results: List[Dict[str, Any]],
        top_k: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """
        Rerank using hybrid scoring.

        Args:
            query: Query string
            results: Retrieved documents
            top_k: Number to return

        Returns:
            Reranked results
        """
        if not results:
            return results

        # Calculate query terms
        query_terms = set(query.lower().split())

        # Calculate scores for each result
        for result in results:
            # Get original score
            original_score = result.get("score", result.get("combined_score", 0))

            # Calculate query term coverage
            content = result.get("content", "").lower()
            coverage = self._calculate_coverage(query_terms, content)

            # Calculate length normalization (prefer medium-length docs)
            length_score = self._calculate_length_score(result.get("content", ""))

            # Calculate hybrid score
            hybrid_score = (
                self.score_weight * original_score +
                self.coverage_weight * coverage +
                self.length_weight * length_score
            )

            # Store scores
            result["original_score"] = original_score
            result["coverage_score"] = coverage
            result["length_score"] = length_score
            result["rerank_score"] = hybrid_score

        # Sort by rerank score
        reranked = sorted(results, key=lambda x: x["rerank_score"], reverse=True)

        if top_k:
            reranked = reranked[:top_k]

        return reranked

    def _calculate_coverage(self, query_terms: set, content: str) -> float:
        """
        Calculate how many query terms appear in content.

        Args:
            query_terms: Set of query terms
            content: Document content

        Returns:
            Coverage score [0, 1]
        """
        if not query_terms:
            return 0.0

        content_words = set(content.split())
        matched = query_terms & content_words

        return len(matched) / len(query_terms)

    def _calculate_length_score(self, content: str) -> float:
        """
        Calculate length normalization score.

        Prefer medium-length documents (not too short, not too long).

        Args:
            content: Document content

        Returns:
            Length score [0, 1]
        """
        word_count = len(content.split())

        # Ideal range: 100-500 words
        if word_count < 50:
            return 0.3  # Too short
        elif word_count < 100:
            return 0.6
        elif word_count <= 500:
            return 1.0  # Ideal
        elif word_count <= 1000:
            return 0.8
        else:
            return 0.5  # Too long


class DiversityReranker(Reranker):
    """
    Reranker that promotes diversity in results.

    Uses Maximal Marginal Relevance (MMR) to balance:
    - Relevance to query
    - Diversity from already selected documents

    Rationale:
    - Avoid returning redundant results
    - Cover different aspects of the query
    - Useful when documents are similar

    Formula: MMR = λ * relevance - (1-λ) * similarity_to_selected
    """

    def __init__(self, lambda_param: float = 0.7, similarity_threshold: float = 0.8):
        """
        Initialize diversity reranker.

        Args:
            lambda_param: Balance between relevance and diversity [0, 1]
            similarity_threshold: Maximum similarity between results
        """
        self.lambda_param = lambda_param
        self.similarity_threshold = similarity_threshold

    def rerank(
        self,
        query: str,
        results: List[Dict[str, Any]],
        top_k: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """
        Rerank using MMR for diversity.

        Args:
            query: Query string
            results: Retrieved documents
            top_k: Number to return

        Returns:
            Diverse reranked results
        """
        if not results:
            return results

        selected: List[SearchResult] = []
        remaining = list(results)

        while remaining and (not top_k or len(selected) < top_k):
            best_score = -float("inf")
            best_idx = 0
            best_doc = None

            for i, doc in enumerate(remaining):
                # Relevance score
                relevance = doc.get("score", doc.get("combined_score", 0))

                # Diversity penalty (similarity to selected)
                diversity_penalty = 0.0
                if selected:
                    # Calculate maximum similarity to any selected document
                    max_sim = max(
                        self._calculate_similarity(doc, sel)
                        for sel in selected
                    )
                    diversity_penalty = max_sim

                # MMR score
                mmr_score = (
                    self.lambda_param * relevance -
                    (1 - self.lambda_param) * diversity_penalty
                )

                if mmr_score > best_score:
                    best_score = mmr_score
                    best_idx = i
                    best_doc = doc

            if best_doc:
                selected.append(best_doc)
                remaining.pop(best_idx)
            else:
                break

        return selected

    def _calculate_similarity(
        self,
        doc1: Dict[str, Any],
        doc2: Dict[str, Any],
    ) -> float:
        """
        Calculate similarity between two documents.

        Simple Jaccard similarity on word sets.
        For production, consider using embeddings.

        Args:
            doc1: First document
            doc2: Second document

        Returns:
            Similarity score [0, 1]
        """
        content1 = set(doc1.get("content", "").lower().split())
        content2 = set(doc2.get("content", "").lower().split())

        if not content1 or not content2:
            return 0.0

        intersection = content1 & content2
        union = content1 | content2

        return len(intersection) / len(union) if union else 0.0


class CombinedReranker(Reranker):
    """
    Combine multiple rerankers for optimal results.

    Pipeline:
    1. Apply hybrid score reranking
    2. Apply diversity reranking
    3. Return final ranked results

    Rationale:
    - Different rerankers capture different signals
    - Combining them improves overall quality
    - Modular design allows easy customization
    """

    def __init__(
        self,
        use_hybrid: bool = True,
        use_diversity: bool = True,
        hybrid_weights: Optional[Dict] = None,
        diversity_lambda: float = 0.7,
    ):
        """
        Initialize combined reranker.

        Args:
            use_hybrid: Whether to use hybrid score reranking
            use_diversity: Whether to use diversity reranking
            hybrid_weights: Weights for hybrid reranker
            diversity_lambda: Lambda for diversity reranker
        """
        self.use_hybrid = use_hybrid
        self.use_diversity = use_diversity

        if self.use_hybrid:
            if hybrid_weights:
                self.hybrid_reranker = HybridScoreReranker(**hybrid_weights)
            else:
                self.hybrid_reranker = HybridScoreReranker()

        if self.use_diversity:
            self.diversity_reranker = DiversityReranker(lambda_param=diversity_lambda)

    def rerank(
        self,
        query: str,
        results: List[Dict[str, Any]],
        top_k: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """
        Apply combined reranking pipeline.

        Args:
            query: Query string
            results: Retrieved documents
            top_k: Number to return

        Returns:
            Reranked results
        """
        if not results:
            return results

        reranked = results

        # Apply hybrid reranking
        if self.use_hybrid:
            reranked = self.hybrid_reranker.rerank(query, reranked)

        # Apply diversity reranking
        if self.use_diversity:
            reranked = self.diversity_reranker.rerank(query, reranked)

        if top_k:
            reranked = reranked[:top_k]

        return reranked


class AdaptiveReranker(Reranker):
    """
    Adaptive reranker that selects strategy based on query characteristics.

    Strategies:
    - Short queries: Use diversity (explore)
    - Long queries: Use hybrid scoring (exploit)
    - Specific terms: Use coverage-based scoring
    - General queries: Use standard scoring

    Rationale:
    - Different queries need different strategies
    - Adaptive selection improves overall performance
    - No single strategy is optimal for all queries
    """

    def rerank(
        self,
        query: str,
        results: List[Dict[str, Any]],
        top_k: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """
        Adaptively select and apply reranking strategy.

        Args:
            query: Query string
            results: Retrieved documents
            top_k: Number to return

        Returns:
            Reranked results
        """
        if not results:
            return results

        # Analyze query
        query_length = len(query.split())
        has_specific_terms = any(
            term in query.lower()
            for term in ["article", "section", "chapter", "§", "art."]
        )

        # Select strategy
        reranker: BaseReranker
        if query_length <= 3:
            # Short query: promote diversity
            reranker = DiversityReranker(lambda_param=0.6)  # type: ignore[assignment]
            strategy = "diversity"
        elif has_specific_terms:
            # Specific terms: use coverage-heavy scoring
            reranker = HybridScoreReranker(  # type: ignore[assignment]
                score_weight=0.5,
                coverage_weight=0.4,
                length_weight=0.1,
            )
            strategy = "coverage-focused"
        else:
            # Default: balanced hybrid
            reranker = HybridScoreReranker()  # type: ignore[assignment]
            strategy = "balanced"

        # Apply selected strategy
        reranked: List[Dict[str, Any]] = reranker.rerank(query, results, top_k=top_k)

        # Store strategy for analysis
        for result in reranked:
            result["rerank_strategy"] = strategy

        return reranked
