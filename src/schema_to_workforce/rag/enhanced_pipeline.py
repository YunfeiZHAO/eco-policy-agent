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
from schema_to_workforce.rag.judge_agent import JudgeAgent
from schema_to_workforce.rag.pipeline import RAGPipeline, _DEFAULT_RAG_PROMPT, _format_docs
from schema_to_workforce.rag.query_expansion import MultiQueryRetriever, QueryExpander
from schema_to_workforce.rag.reranker import (
    AdaptiveReranker,
    CombinedReranker,
    DiversityReranker,
    HybridScoreReranker,
)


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
        use_cache: bool = True,
        cache_type: str = "semantic",
        cache_ttl_hours: int = 24,
        top_k: int = 5,
        use_judge_agent: bool = False,
        max_judge_rounds: int = 3,
        min_relevant_chunks: int = 1,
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
        self.use_judge_agent = use_judge_agent
        self.max_judge_rounds = max_judge_rounds
        self.min_relevant_chunks = min_relevant_chunks

        _reranker_map = {
            "hybrid": HybridScoreReranker,
            "diversity": DiversityReranker,
            "combined": CombinedReranker,
            "adaptive": AdaptiveReranker,
        }

        self._query_expander = QueryExpander()
        self._multi_query_retriever = MultiQueryRetriever(self._query_expander)
        self._reranker = _reranker_map.get(reranking_strategy, AdaptiveReranker)(top_k=top_k)
        self._judge_agent = JudgeAgent(min_relevant_chunks=min_relevant_chunks)

        self._cache: ResultCache | None = (
            (SemanticCache(ttl_hours=cache_ttl_hours)
             if cache_type == "semantic"
             else ResultCache(ttl_hours=cache_ttl_hours))
            if use_cache else None
        )

    def retrieval_chain(
        self,
        method: str = "hybrid",
        top_k: int | None = None,
        bypass_cache: bool = False,
        use_judge_agent: bool | None = None,
        max_judge_rounds: int | None = None,
        min_relevant_chunks: int | None = None,
        semantic_explanation: str | None = None,
    ) -> Runnable:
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
        judge_enabled = self.use_judge_agent if use_judge_agent is None else use_judge_agent
        judge_rounds = max_judge_rounds or self.max_judge_rounds
        judge_min_chunks = min_relevant_chunks or self.min_relevant_chunks

        @chain
        def enhanced_retrieve(query: str) -> list[Document]:
            if judge_enabled:
                return pipeline._judge_guided_retrieve(
                    query=query,
                    method=method,
                    top_k=_top_k,
                    reranker=reranker,
                    max_rounds=judge_rounds,
                    min_relevant_chunks=judge_min_chunks,
                    semantic_explanation=semantic_explanation,
                )

            # 1. Cache read (early return)
            if cache and not _bypass:
                cached = cache.get(query, method, _top_k, hybrid_alpha=pipeline.hybrid_alpha)
                if cached is not None:
                    print("[cache hit]")
                    return pipeline._results_to_docs(cached[:_top_k])

            # 2. Retrieve with optional expansion
            pipeline._ensure_retrievers()
            base_ret = pipeline.as_langchain_retriever(method)
            if pipeline.use_multi_query:
                def _fn(q, n): return pipeline._docs_to_results(base_ret.invoke(q), n)
                raw = pipeline._multi_query_retriever.retrieve(
                    query, _fn, num_queries=3, top_k_per_query=_top_k * 2)
                docs = pipeline._results_to_docs(raw[:_top_k * 2])
            elif pipeline.use_query_expansion:
                expanded = pipeline._query_expander.expand_query(query, max_expansions=3)
                print(f"[query expansion] {len(expanded)} variants")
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
                cache.set(query, pipeline._docs_to_results(docs, _top_k), method, _top_k, pipeline.hybrid_alpha)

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
        use_judge_agent: bool | None = None,
        max_judge_rounds: int | None = None,
        min_relevant_chunks: int | None = None,
        semantic_explanation: str | None = None,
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
            docs = self.retrieval_chain(
                method=method,
                top_k=top_k,
                bypass_cache=bypass_cache,
                use_judge_agent=use_judge_agent,
                max_judge_rounds=max_judge_rounds,
                min_relevant_chunks=min_relevant_chunks,
                semantic_explanation=semantic_explanation,
            ).invoke(query_text)
        finally:
            self.use_query_expansion, self.use_reranking = saved_exp, saved_rrk
        return self._docs_to_results(docs, top_k)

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
        if self.use_judge_agent:
            info["features_used"].append("judge_agent")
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
            print("Cache cleared")
        else:
            print("Caching not enabled")

    # ── Stats ─────────────────────────────────────────────────────────────────

    def get_enhanced_stats(self) -> dict[str, Any]:
        stats = super().get_stats()
        stats["features"] = {
            "query_expansion": self.use_query_expansion,
            "multi_query": self.use_multi_query,
            "reranking": self.use_reranking,
            "reranking_strategy": self.reranking_strategy,
            "judge_agent": self.use_judge_agent,
            "max_judge_rounds": self.max_judge_rounds,
            "min_relevant_chunks": self.min_relevant_chunks,
            "caching": self.use_cache,
            "cache_type": self.cache_type,
        }
        if self._cache:
            stats["cache"] = self._cache.get_stats()
        return stats

    # ── Private helpers ───────────────────────────────────────────────────────

    @staticmethod
    def _results_to_docs(results: list[dict[str, Any]]) -> list[Document]:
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

    def _judge_guided_retrieve(
        self,
        query: str,
        method: str,
        top_k: int,
        reranker,
        max_rounds: int,
        min_relevant_chunks: int,
        semantic_explanation: str | None = None,
    ) -> list[Document]:
        original_alpha = self.hybrid_alpha
        best_docs: list[Document] = []
        best_score = -1.0

        self._judge_agent.min_relevant_chunks = min_relevant_chunks

        try:
            for round_idx, alpha in enumerate(self._build_alpha_schedule(original_alpha, max_rounds), start=1):
                if method == "hybrid":
                    self.set_hybrid_alpha(alpha)

                base_ret = self.as_langchain_retriever(method)
                candidate_queries = self._build_round_queries(query, round_idx)
                docs = self._retrieve_across_queries(base_ret, candidate_queries, top_k)

                if reranker and docs:
                    reranker.top_k = top_k * 2
                    docs = list(reranker.compress_documents(docs, query))[: top_k * 2]

                judged = self._judge_agent.judge(query, docs, semantic_explanation=semantic_explanation)
                annotated_docs = self._annotate_judged_docs(
                    docs=judged.relevant_docs or docs[:top_k],
                    passed_docs=judged.relevant_docs,
                    round_idx=round_idx,
                    alpha=alpha,
                )

                if judged.best_score > best_score:
                    best_score = judged.best_score
                    best_docs = annotated_docs[:top_k]

                if judged.is_sufficient:
                    return annotated_docs[:top_k]

            return best_docs[:top_k]
        finally:
            if method == "hybrid":
                self.set_hybrid_alpha(original_alpha)

    @staticmethod
    def _annotate_judged_docs(
        docs: list[Document],
        passed_docs: list[Document],
        round_idx: int,
        alpha: float,
    ) -> list[Document]:
        passed_ids = {
            str((doc.metadata or {}).get("chunk_id", doc.page_content[:80]))
            for doc in passed_docs
        }
        annotated: list[Document] = []
        for doc in docs:
            meta = dict(doc.metadata or {})
            key = str(meta.get("chunk_id", doc.page_content[:80]))
            meta["judge_round"] = round_idx
            meta["judge_alpha"] = alpha
            meta["judge_passed"] = key in passed_ids
            annotated.append(Document(page_content=doc.page_content, metadata=meta))
        return annotated

    def _retrieve_across_queries(
        self,
        retriever,
        queries: list[str],
        top_k: int,
    ) -> list[Document]:
        seen: set[str] = set()
        docs: list[Document] = []
        for expanded_query in queries:
            for doc in retriever.invoke(expanded_query):
                key = str((doc.metadata or {}).get("chunk_id", doc.page_content[:80]))
                if key in seen:
                    continue
                seen.add(key)
                docs.append(doc)
        return docs[: top_k * 3]

    def _build_round_queries(self, query: str, round_idx: int) -> list[str]:
        if round_idx <= 1:
            return [query]
        if round_idx == 2:
            return self._query_expander.expand_query(query, method="combined", max_expansions=4)

        combined = self._query_expander.expand_query(query, method="combined", max_expansions=5)
        decomposed = self._query_expander.expand_query(query, method="decomposition", max_expansions=4)
        queries: list[str] = []
        seen: set[str] = set()
        for item in [query, *combined, *decomposed]:
            key = item.lower()
            if key not in seen:
                seen.add(key)
                queries.append(item)
        return queries

    @staticmethod
    def _build_alpha_schedule(base_alpha: float, max_rounds: int) -> list[float]:
        candidates = [
            base_alpha,
            max(0.15, base_alpha - 0.25),
            min(0.85, base_alpha + 0.25),
            0.2,
            0.8,
        ]
        schedule: list[float] = []
        for value in candidates:
            if value not in schedule:
                schedule.append(value)
        return schedule[:max_rounds] or [base_alpha]
