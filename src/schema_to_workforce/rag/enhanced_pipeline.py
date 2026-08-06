"""
Enhanced RAG pipeline with query expansion, reranking, and response caching.

::

    pipeline = EnhancedRAGPipeline(...)

    # str - list[Document]  (expansion - retrieval - reranking - cache)
    chain = pipeline.retrieval_chain(method="hybrid", top_k=5)

    # str - str  (full RAG with any LangChain LLM)
    rag = pipeline.build_rag_chain(llm)
    answer = rag.invoke("What are the digital trade provisions?")
"""

import logging
from typing import Any

from langchain_core.documents import Document
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import (
    Runnable,
    RunnableLambda,
    RunnableParallel,
    RunnablePassthrough,
    chain,
)

from schema_to_workforce.rag.cache import ResultCache, SemanticCache
from schema_to_workforce.rag.pipeline import _DEFAULT_RAG_PROMPT, RAGPipeline, _format_docs
from schema_to_workforce.rag.query_expansion import MultiQueryRetriever, QueryExpander
from schema_to_workforce.rag.reranker import (
    AdaptiveReranker,
    CombinedReranker,
    DiversityReranker,
    HybridScoreReranker,
)

logger = logging.getLogger(__name__)


class EnhancedRAGPipeline(RAGPipeline):
    """RAGPipeline extended with query expansion, reranking, and result caching.

    All three features are optional and can be toggled per-query.
    """

    def __init__(
        self,
        *args,
        use_query_expansion: bool = True,
        use_multi_query: bool = False,
        use_reranking: bool = True,
        reranking_strategy: str = "adaptive",
        reranker_kwargs: dict | None = None,
        use_cache: bool = True,
        cache_type: str = "semantic",
        cache_ttl_hours: int = 24,
        top_k: int = 5,
        query_expansion_method: str = "combined",
        max_expansions: int = 3,
        **kwargs,
    ) -> None:
        super().__init__(*args, **kwargs)

        self.use_query_expansion = use_query_expansion
        self.use_multi_query = use_multi_query
        self.use_reranking = use_reranking
        self.use_cache = use_cache
        self.reranking_strategy = reranking_strategy
        self.cache_type = cache_type
        self._default_top_k = top_k
        self.query_expansion_method = query_expansion_method
        self.max_expansions = max_expansions

        _reranker_map = {
            "hybrid": HybridScoreReranker,
            "diversity": DiversityReranker,
            "combined": CombinedReranker,
            "adaptive": AdaptiveReranker,
        }

        self._query_expander = QueryExpander()
        self._multi_query_retriever = MultiQueryRetriever(self._query_expander)

        reranker_kwargs = reranker_kwargs or {}
        self._reranker = _reranker_map.get(reranking_strategy, AdaptiveReranker)(top_k=top_k, **reranker_kwargs)

        self._cache: ResultCache | None = (
            (SemanticCache(ttl_hours=cache_ttl_hours)
             if cache_type == "semantic"
             else ResultCache(ttl_hours=cache_ttl_hours))
            if use_cache else None
        )

    def retrieval_chain(self, method: str = "hybrid", top_k: int | None = None, bypass_cache: bool = False) -> Runnable:
        """LCEL Runnable: str - list[Document].

        Transparently applies: cache read - query expansion / multi-query -
        retrieval - reranking - cache write.
        """
        _top_k = top_k or self._default_top_k

        # Capture refs so the @chain closure is self-contained
        pipeline = self
        cache = self._cache
        reranker = self._reranker if self.use_reranking else None
        _bypass = bypass_cache

        @chain
        def enhanced_retrieve(query: str) -> list[Document]:
            import logging as _log
            _logger = _log.getLogger(__name__)

            # 1. Cache read (early return)
            if cache and not _bypass:
                try:
                    cached = cache.get(query, method, _top_k, hybrid_alpha=pipeline.hybrid_alpha)
                    if cached is not None:
                        _logger.info("[cache hit]")
                        return pipeline.results_to_docs(cached[:_top_k])
                except Exception as _ce:
                    _logger.warning("Cache read failed (skipping cache): %s", _ce)

            # 2. Retrieve with optional expansion
            pipeline.ensure_retrievers()
            pipeline.configure_retriever_k(_top_k)
            base_ret = pipeline.as_langchain_retriever(method)
            if pipeline.use_multi_query:
                def _fn(q: str, n_results: int) -> list[dict[str, Any]]:
                    return pipeline.docs_to_results(base_ret.invoke(q), n_results)

                raw = pipeline._multi_query_retriever.retrieve(
                    query, _fn, num_queries=3, top_k_per_query=_top_k * 2)
                docs = pipeline.results_to_docs(raw[:_top_k * 2])
            elif pipeline.use_query_expansion:
                expanded = pipeline._query_expander.expand_query(query, method=pipeline.query_expansion_method, max_expansions=pipeline.max_expansions)
                _logger.info("[query expansion] %d variants", len(expanded))
                seen: set = set()
                docs = []
                for eq in expanded:
                    for d in base_ret.invoke(eq):
                        cid = d.metadata.get("chunk_id", d.page_content[:50])
                        if cid not in seen:
                            seen.add(cid); docs.append(d)
                docs = docs[:_top_k * 2]
            else:
                docs = base_ret.invoke(query)[:_top_k * 2]

            # 3. Rerank the already-retrieved docs (no second retrieval)
            if reranker and docs:
                reranker.top_k = _top_k
                docs = list(reranker.compress_documents(docs, query))[:_top_k]
            else:
                docs = docs[:_top_k]

            # 4. Cache write
            if cache and not _bypass:
                try:
                    cache.set(query, pipeline.docs_to_results(docs, _top_k), method, _top_k, pipeline.hybrid_alpha)
                except Exception as _ce:
                    _logger.warning("Cache write failed (ignoring): %s", _ce)

            return docs

        return enhanced_retrieve

    def context_chain(
        self, method: str = "hybrid", top_k: int = 5, max_length: int = 2000
    ) -> Runnable:
        """LCEL chain: str → formatted context string (uses enhanced retrieval)."""
        return self.retrieval_chain(method=method, top_k=top_k) | RunnableLambda(
            lambda docs: _format_docs(docs, max_length), name="FormatContext"
        )

    def build_rag_chain(
        self,
        llm: Runnable,
        method: str = "hybrid",
        top_k: int = 5,
        prompt: ChatPromptTemplate | None = None,
        max_context_length: int = 4000,
    ) -> Runnable:
        """str - str using enhanced retrieval + LLM.

        ::

            chain = pipeline.build_rag_chain(ChatOpenAI(model="gpt-4o"))
            answer = chain.invoke("question")
        """
        _fmt = RunnableLambda(
            lambda docs: _format_docs(docs[:top_k], max_context_length),
            name="FormatContext",
        )
        return (
            RunnableParallel(
                context=self.retrieval_chain(method=method, top_k=top_k) | _fmt,
                question=RunnablePassthrough(),
            )
            | (prompt or _DEFAULT_RAG_PROMPT)
            | llm
            | StrOutputParser()
        )

    def query(
        self,
        query_text: str,
        top_k: int = 5,
        method: str = "hybrid",
        use_expansion: bool | None = None,
        use_rerank: bool | None = None,
        bypass_cache: bool = False,
        hybrid_alpha: float | None = None,
    ) -> list[dict[str, Any]]:
        saved_exp, saved_rrk = self.use_query_expansion, self.use_reranking
        if use_expansion is not None:
            self.use_query_expansion = use_expansion
            self.use_multi_query = use_expansion and self.use_multi_query
        if use_rerank is not None:
            self.use_reranking = use_rerank
        if hybrid_alpha is not None:
            self.set_hybrid_alpha(hybrid_alpha)
        try:
            docs = self.retrieval_chain(method=method, top_k=top_k, bypass_cache=bypass_cache).invoke(query_text)
        finally:
            self.use_query_expansion, self.use_reranking = saved_exp, saved_rrk
        return self.docs_to_results(docs, top_k)

    # ── Explanation / comparison helpers ──────────────────────────────────────

    def query_with_explanation(
        self, query_text: str, top_k: int = 3, method: str = "hybrid"
    ) -> dict[str, Any]:
        info: dict[str, Any] = {
            "query": query_text,
            "method": method,
            "features_used": [],
        }
        if self.use_query_expansion:
            expanded = self._query_expander.expand_query(query_text)
            info["features_used"].append("query_expansion")
            info["expanded_queries"] = expanded
            info["num_expanded"] = len(expanded) - 1
        if self.use_reranking:
            info["features_used"].append("reranking")
        if self._cache:
            info["features_used"].append("caching")

        results = self.query(query_text, top_k=top_k, method=method)
        info["results"] = [
            {
                "rank": i,
                "id": r.get("id", "unknown"),
                "score": r.get("rerank_score", r.get("score", 0)),
                "section": r.get("metadata", {}).get("section_title", "Unknown"),
            }
            for i, r in enumerate(results, 1)
        ]
        return info

    def compare_strategies(self, query: str, top_k: int = 5) -> dict[str, Any]:
        comparison: dict[str, Any] = {"query": query, "strategies": {}}
        strategies = [
            ("baseline", False, False, False),
            ("expansion_only", True, False, False),
            ("rerank_only", False, False, True),
            ("expansion_rerank", True, False, True),
            ("multi_query_rerank", True, True, True),
        ]
        for name, exp, multi, rrk in strategies:
            saved = (self.use_query_expansion, self.use_multi_query, self.use_reranking)
            self.use_query_expansion, self.use_multi_query, self.use_reranking = exp, multi, rrk
            if self._cache:
                self._cache.clear()
            try:
                results = self.query(query, top_k=top_k)
            finally:
                self.use_query_expansion, self.use_multi_query, self.use_reranking = saved
            comparison["strategies"][name] = {
                "num_results": len(results),
                "top_ids": [r.get("id", "unknown") for r in results[:3]],
                "avg_score": (
                    sum(r.get("rerank_score", r.get("score", 0)) for r in results) / len(results)
                    if results else 0
                ),
            }
        return comparison

    def clear_cache(self) -> None:
        if self._cache:
            self._cache.clear()
            logger.info("Cache cleared")
        else:
            logger.warning("Caching not enabled")

    # ── Stats ─────────────────────────────────────────────────────────────────

    def get_enhanced_stats(self) -> dict[str, Any]:
        stats = super().get_stats()
        stats["features"] = {
            "query_expansion": self.use_query_expansion,
            "multi_query": self.use_multi_query,
            "reranking": self.use_reranking,
            "reranking_strategy": self.reranking_strategy,
            "caching": self.use_cache,
            "cache_type": self.cache_type,
        }
        if self._cache:
            stats["cache"] = self._cache.get_stats()
        return stats

    # ── Private helpers ───────────────────────────────────────────────────────

    @staticmethod
    def results_to_docs(results: list[dict[str, Any]]) -> list[Document]:
        """Convert result dicts back to LangChain Document objects."""
        return [
            Document(
                page_content=r.get("content", ""),
                metadata={
                    **r.get("metadata", {}),
                    "chunk_id": r.get("id"),
                    "relevance_score": r.get("score", r.get("rerank_score", 0)),
                },
            )
            for r in results
        ]
