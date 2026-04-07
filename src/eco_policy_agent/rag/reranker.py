"""
LangChain-native document rerankers implementing BaseDocumentCompressor.

Rerankers plug directly into LangChain ContextualCompressionRetriever:

    from langchain.retrievers import ContextualCompressionRetriever
    retriever = ContextualCompressionRetriever(
        base_compressor=AdaptiveReranker(top_k=5),
        base_retriever=base_retriever,
    )
"""

from typing import List, Optional, Sequence

from langchain_core.documents import Document
from langchain_core.documents.compressor import BaseDocumentCompressor
from langchain_core.callbacks.manager import Callbacks


class HybridScoreReranker(BaseDocumentCompressor):
    """Rerank using a weighted blend of relevance score, keyword coverage, and length."""

    score_weight: float = 0.7
    coverage_weight: float = 0.2
    length_weight: float = 0.1
    top_k: int = 5

    def compress_documents(
        self,
        documents: Sequence[Document],
        query: str,
        callbacks: Optional[Callbacks] = None,
    ) -> Sequence[Document]:
        if not documents:
            return []

        query_terms = set(query.lower().split())
        scored: List[tuple] = []

        for doc in documents:
            original_score = float(doc.metadata.get("relevance_score", 0.5))
            content_words = set(doc.page_content.lower().split())
            coverage = len(query_terms & content_words) / len(query_terms) if query_terms else 0.0
            length_score = self._length_score(len(doc.page_content.split()))
            hybrid_score = (
                self.score_weight * original_score
                + self.coverage_weight * coverage
                + self.length_weight * length_score
            )
            new_meta = {
                **doc.metadata,
                "rerank_score": hybrid_score,
                "original_score": original_score,
                "coverage_score": coverage,
                "length_score": length_score,
            }
            scored.append(
                (Document(page_content=doc.page_content, metadata=new_meta), hybrid_score)
            )

        scored.sort(key=lambda x: x[1], reverse=True)
        return [doc for doc, _ in scored[: self.top_k]]

    @staticmethod
    def _length_score(word_count: int) -> float:
        if word_count < 50:
            return 0.3
        if word_count < 100:
            return 0.6
        if word_count <= 500:
            return 1.0
        if word_count <= 1000:
            return 0.8
        return 0.5


class DiversityReranker(BaseDocumentCompressor):
    """MMR (Maximal Marginal Relevance) reranker promoting result diversity."""

    lambda_param: float = 0.7
    top_k: int = 5

    def compress_documents(
        self,
        documents: Sequence[Document],
        query: str,
        callbacks: Optional[Callbacks] = None,
    ) -> Sequence[Document]:
        if not documents:
            return []

        selected: List[Document] = []
        remaining = list(documents)

        while remaining and len(selected) < self.top_k:
            best_score = -float("inf")
            best_idx = 0

            for i, doc in enumerate(remaining):
                relevance = float(doc.metadata.get("relevance_score", 0.5))
                diversity_penalty = (
                    max(self._jaccard(doc, sel) for sel in selected) if selected else 0.0
                )
                mmr = self.lambda_param * relevance - (1 - self.lambda_param) * diversity_penalty
                if mmr > best_score:
                    best_score = mmr
                    best_idx = i

            selected.append(remaining.pop(best_idx))

        return selected

    @staticmethod
    def _jaccard(doc1: Document, doc2: Document) -> float:
        w1 = set(doc1.page_content.lower().split())
        w2 = set(doc2.page_content.lower().split())
        union = w1 | w2
        return len(w1 & w2) / len(union) if union else 0.0


class CombinedReranker(BaseDocumentCompressor):
    """Apply HybridScore reranking followed by Diversity reranking."""

    score_weight: float = 0.7
    coverage_weight: float = 0.2
    length_weight: float = 0.1
    diversity_lambda: float = 0.7
    top_k: int = 5

    def compress_documents(
        self,
        documents: Sequence[Document],
        query: str,
        callbacks: Optional[Callbacks] = None,
    ) -> Sequence[Document]:
        if not documents:
            return []

        hybrid = HybridScoreReranker(
            score_weight=self.score_weight,
            coverage_weight=self.coverage_weight,
            length_weight=self.length_weight,
            top_k=len(documents),
        )
        after_hybrid = hybrid.compress_documents(documents, query)

        diversity = DiversityReranker(lambda_param=self.diversity_lambda, top_k=self.top_k)
        return diversity.compress_documents(after_hybrid, query)


class AdaptiveReranker(BaseDocumentCompressor):
    """Select the reranking strategy automatically based on query characteristics."""

    top_k: int = 5

    def compress_documents(
        self,
        documents: Sequence[Document],
        query: str,
        callbacks: Optional[Callbacks] = None,
    ) -> Sequence[Document]:
        if not documents:
            return []

        words = query.split()
        has_specific = any(
            t in query.lower() for t in ["article", "section", "chapter", "§", "art."]
        )

        if len(words) <= 3:
            reranker: BaseDocumentCompressor = DiversityReranker(
                lambda_param=0.6, top_k=self.top_k
            )
            strategy = "diversity"
        elif has_specific:
            reranker = HybridScoreReranker(
                score_weight=0.5, coverage_weight=0.4, length_weight=0.1, top_k=self.top_k
            )
            strategy = "coverage-focused"
        else:
            reranker = HybridScoreReranker(top_k=self.top_k)
            strategy = "balanced"

        reranked = reranker.compress_documents(documents, query)
        return [
            Document(
                page_content=d.page_content,
                metadata={**d.metadata, "rerank_strategy": strategy},
            )
            for d in reranked
        ]
