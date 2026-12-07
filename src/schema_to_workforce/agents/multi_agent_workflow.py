"""
Multi-agent pipeline for policy document analysis.

This module implements a 6-stage multi-agent workflow:
0. Decompose Agent - Parse raw input into question/explanation/coding scheme (pauses for confirmation)
1. Retriever - Hybrid RAG retrieval with query expansion
2. Relevance Agent - Evaluate evidence sufficiency
3. Scope & Context Resolver - Always skipped (reserved for future use)
4. Judge Agents (×3) - Three parallel judges for metrics
5. Result Agent - Aggregate metrics into results
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any

import traceback
from schema_to_workforce.utils.context_budget import ContextBudgetExceeded
from schema_to_workforce.rag.result_inputs import result_context
from schema_to_workforce.rag.coding_basis import VERIFICATION_POLICY
from schema_to_workforce.rag.judge_inputs import judge_context
from schema_to_workforce.rag.evidence_context import (
    EVIDENCE_VERSION, EvidenceContext, merge_chunks, review_result, select_judge_candidates,
    validate_evidence_groups,
)
from concurrent.futures import ThreadPoolExecutor, as_completed

from schema_to_workforce.agents.agents import (
    CodingOption,
    DecomposeAgent,
    DecomposeResult,
    JudgeAgent,
    RelevanceAgent,
    ResultAgent,
    ScopeContextResolver,
)
from schema_to_workforce.rag.enhanced_pipeline import EnhancedRAGPipeline
from schema_to_workforce.rag.pipeline import RAGPipeline
from schema_to_workforce.rag.compact_requirements import REQUIREMENTS_VERSION

logger = logging.getLogger(__name__)


@dataclass
class AgentResult:
    """Result from a pipeline agent."""

    agent_id: str
    agent_name: str
    status: str = "pending"  # pending, running, done, error
    elapsed_seconds: float = 0.0
    output: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


class MultiAgentPipeline:
    """
    Multi-agent pipeline for policy document analysis.

    Orchestrates 5 stages:
    1. Retriever - Uses existing RAG pipeline
    2. Relevance Agent - Evaluate evidence sufficiency
    3. Scope & Context Resolver - Resolve context
    4. Judge Agents (×3) - Parallel evaluation
    5. Result Agent - Aggregate results
    """

    def __init__(self, rag_pipeline: RAGPipeline, api_key: str | None = None):
        self.rag_pipeline = rag_pipeline

    def _resolve_model(self, stage_id: str, global_model: str | None, stage_models: dict[str, str] | None) -> str | None:
        """Return the model key for a stage, or None to auto-detect."""
        if stage_models and stage_id in stage_models:
            return stage_models[stage_id]
        return global_model

    @staticmethod
    def _build_retrieval_query(question: str, explanation: str, fallback_query: str) -> str:
        """Build the search query from the decomposed question and codebook context."""
        q = (question or "").strip()
        e = (explanation or "").strip()
        if q and e:
            return f"Core question: {q}\nCoding criteria and context: {e}"
        return q or fallback_query

    def run_pipeline(
        self,
        query: str,
        top_k: int = 5,
        method: str = "hybrid",
        hybrid_alpha: float = 0.5,
        score_threshold: float = 0.0,
        bypass_cache: bool = False,
        use_reranking: bool | None = None,
        use_query_expansion: bool | None = None,
        # Model configuration
        global_model: str | None = None,
        stage_models: dict[str, str] | None = None,
        num_judges: int = 3,
        judge_models: list[str] | None = None,
        judge_prompts: list[str] | None = None,
        result_prompt: str | None = None,
        relevance_prompt: str | None = None,
        # Rerun-from-step support
        from_step: int = 0,
        cached_stages: dict[str, Any] | None = None,
        # Run tracking (optional - for step-by-step status)
        run_id: str | None = None,
        db_id: str | None = None,
    ) -> dict[str, Any]:
        """
        Run the full multi-agent pipeline.

        Returns results from all stages with timing and status information.

        Pass from_step > 0 together with cached_stages (a dict matching the
        workflow_output["stages"] format) to skip earlier steps and resume from
        a specific stage, reusing the outputs of all preceding stages.
        """
        from schema_to_workforce.backend.deps import (
            update_step_status, complete_workflow_run, fail_workflow_run, get_workflow_run)

        def _track_step(step_num: int, status: str, elapsed: float = 0.0, output: dict | None = None, error: str | None = None):
            if run_id:
                update_step_status(run_id, step_num, status, elapsed, output, error)

        def _load_cached(stage_name: str) -> dict:
            """Extract the output dict from a cached stage entry."""
            stage = (cached_stages or {}).get(stage_name, {})
            return stage.get("output", stage)

        def _cached_elapsed(stage_name: str) -> float:
            stage = (cached_stages or {}).get(stage_name, {})
            return float(stage.get("elapsed_seconds", 0.0))

        results: dict[str, Any] = {
            "query": query,
            "stages": {},
            "elapsed_seconds": 0.0,
            "success": False,
            "evidence_version": EVIDENCE_VERSION,
            "basis_verification_policy": VERIFICATION_POLICY,
            "requirements_version": REQUIREMENTS_VERSION,
        }

        # Old evidence/judge caches cannot bypass this version's gate.
        cached_relevance = _load_cached("relevance") if cached_stages else {}
        if from_step > 2 and cached_relevance.get("evidence_version") != EVIDENCE_VERSION:
            from_step = 2
            results["cache_notice"] = "Re-evaluated legacy evidence; old relevance/judge results were not reused."

        total_start = time.perf_counter()

        try:
            # ----------------------------------------------------------------
            # Stage 0: Decompose Agent
            # ----------------------------------------------------------------
            if from_step > 0 and cached_stages and "decompose" in cached_stages:
                cached_out = _load_cached("decompose")
                decompose_result = DecomposeResult(
                    question=cached_out.get("question", ""),
                    explanation=cached_out.get("explanation", ""),
                    coding_scheme=[
                        CodingOption(code=str(o.get("code", "")), label=str(o.get("label", "")))
                        for o in cached_out.get("coding_scheme", [])
                        if isinstance(o, dict)
                    ],
                )
                _track_step(0, "cached", _cached_elapsed("decompose"), cached_out)
                results["stages"]["decompose"] = {
                    "status": "cached",
                    "elapsed_seconds": _cached_elapsed("decompose"),
                    "output": cached_out,
                }
                results["decompose"] = cached_out
            else:
                stage_start = time.perf_counter()
                _track_step(0, "running")
                decompose_model = self._resolve_model("decompose", global_model, stage_models)
                decompose_agent = DecomposeAgent(decompose_model)
                decompose_result = decompose_agent.decompose(query)
                decompose_elapsed = round(time.perf_counter() - stage_start, 4)
                _track_step(0, "waiting_confirmation", decompose_elapsed, decompose_result.model_dump())

                # Pause until user confirms (timeout 300s → proceed with original result)
                if run_id:
                    active_run = get_workflow_run(run_id)
                    if active_run:
                        active_run.confirm_event.wait(timeout=300)
                        if active_run.decompose_override:
                            override = active_run.decompose_override
                            decompose_result = DecomposeResult(
                                question=override.get("question", decompose_result.question),
                                explanation=override.get("explanation", decompose_result.explanation),
                                coding_scheme=[
                                    CodingOption(code=str(o.get("code", "")), label=str(o.get("label", "")))
                                    for o in override.get("coding_scheme", [])
                                    if isinstance(o, dict)
                                ],
                            )

                _track_step(0, "done", decompose_elapsed, decompose_result.model_dump())
                results["stages"]["decompose"] = {
                    "status": "done",
                    "elapsed_seconds": decompose_elapsed,
                    "output": decompose_result.model_dump(),
                }
                results["decompose"] = decompose_result.model_dump()

            # ----------------------------------------------------------------
            # Stage 1: Retriever
            # ----------------------------------------------------------------
            initial_retrieval_errors = []
            if from_step > 1 and cached_stages and "retriever" in cached_stages:
                cached_out = _load_cached("retriever")
                retrieved_results = cached_out.get("results", [])
                initial_retrieval_errors = cached_out.get("search_errors", [])
                retriever_elapsed = _cached_elapsed("retriever")
                results["stages"]["retriever"] = {
                    "status": "cached",
                    "elapsed_seconds": retriever_elapsed,
                    "output": cached_out,
                }
                _track_step(1, "cached", retriever_elapsed, {"num_results": len(retrieved_results), "results": retrieved_results})
            else:
                stage_start = time.perf_counter()
                _track_step(1, "running")
                retriever_query = self._build_retrieval_query(
                    decompose_result.question,
                    decompose_result.explanation,
                    query,
                )
                self.rag_pipeline.set_hybrid_alpha(hybrid_alpha)

                query_kwargs: dict[str, Any] = {"top_k": top_k, "method": method}
                if isinstance(self.rag_pipeline, EnhancedRAGPipeline):
                    query_kwargs["bypass_cache"] = bypass_cache
                    query_kwargs["hybrid_alpha"] = hybrid_alpha
                    if use_reranking is not None:
                        query_kwargs["use_rerank"] = use_reranking
                    if use_query_expansion is not None:
                        query_kwargs["use_expansion"] = use_query_expansion

                try:
                    retrieved_results = self.rag_pipeline.query(retriever_query, **query_kwargs)
                except Exception as exc:
                    retrieved_results = []
                    initial_retrieval_errors = [{"route": "initial_index_search",
                                                 "error_type": type(exc).__name__}]
                    logger.warning("Initial index search failed; continuing the fixed plan: %s", type(exc).__name__)

                if score_threshold > 0:
                    retrieved_results = [
                        r for r in retrieved_results
                        if r.get("combined_score", r.get("score", 0)) >= score_threshold
                    ]

                retriever_elapsed = round(time.perf_counter() - stage_start, 4)
                results["stages"]["retriever"] = {
                    "status": "done",
                    "elapsed_seconds": retriever_elapsed,
                    "output": {"num_results": len(retrieved_results), "results": retrieved_results,
                               "search_errors": initial_retrieval_errors},
                }
                _track_step(1, "done", retriever_elapsed, {"num_results": len(retrieved_results),
                    "results": retrieved_results, "search_errors": initial_retrieval_errors})

            sources = [str(c.get("metadata", {}).get("source", c.get("source", "")))
                for c in retrieved_results]
            sources.extend(str(s) for s in getattr(self.rag_pipeline, "indexed_docs", []))
            if not any(sources):
                try:
                    sources = [c.get("metadata", {}).get("source", "")
                        for c in self.rag_pipeline.vector_store.get_all_documents()]
                except Exception as exc:
                    logger.warning("Could not list source PDFs for context retrieval: %s", exc)
            evidence_context = EvidenceContext([s for s in sources if s])
            context_elapsed = 0.0
            _track_step(3, "running", output={"phase": "Prepare source locations; fetch missing original text only on justified relevance requests"})

            def _expand_context(chunks: list, question: str, explanation: str) -> list:
                nonlocal context_elapsed
                started = time.perf_counter()
                try:
                    return evidence_context.expand(chunks, question, explanation)
                finally:
                    context_elapsed += time.perf_counter() - started

            # Build a retrieve_fn so RelevanceAgent can issue additional retrieval attempts.
            retriever_query_for_retry = self._build_retrieval_query(
                decompose_result.question,
                decompose_result.explanation,
                query,
            )

            def _retrieve_fn(
                top_k: int = 5,
                hybrid_alpha: float = 0.5,
                score_threshold: float = 0.0,
                use_reranking: bool = False,
                use_query_expansion: bool = False,
                query_override: str | None = None,
                method_override: str | None = None,
                exclude_ids: list[str] | None = None,
                program_search: bool = False,
            ) -> list:
                nonlocal context_elapsed
                from schema_to_workforce.rag.coverage_retrieval import SearchHits
                self.rag_pipeline.set_hybrid_alpha(hybrid_alpha)
                route_errors = []
                excluded = set(exclude_ids or [])
                depth = top_k + len(excluded) if program_search else top_k
                search_method = method_override or method
                _kwargs: dict[str, Any] = {"top_k": depth, "method": search_method}
                if isinstance(self.rag_pipeline, EnhancedRAGPipeline):
                    _kwargs["bypass_cache"] = bypass_cache
                    _kwargs["hybrid_alpha"] = hybrid_alpha
                    _kwargs["use_rerank"] = use_reranking
                    _kwargs["use_expansion"] = use_query_expansion
                search_query = query_override or retriever_query_for_retry
                try:
                    if program_search and isinstance(self.rag_pipeline, RAGPipeline):
                        # Execute the planned ranking directly, without model
                        # rewriting/reranking or repeated Top-K head hits.
                        _results = RAGPipeline.retrieval_chain(
                            self.rag_pipeline, method=search_method, top_k=depth).invoke(search_query)
                    else:
                        _results = self.rag_pipeline.query(search_query, **_kwargs)
                except Exception as exc:
                    logger.warning("RAG query failed; trying original-article search: %s", exc)
                    _results = []
                    route_errors.append({"route": search_method, "error_type": type(exc).__name__})
                if score_threshold > 0:
                    _results = [r for r in _results if r.get("combined_score", r.get("score", 0)) >= score_threshold]
                _results = [r for r in _results if r.get("id") not in excluded
                    and r.get("metadata", {}).get("section_id") not in excluded][:top_k]
                started = time.perf_counter()
                try:
                    supplement = evidence_context.search(search_query, top_k=4, exclude_ids=excluded)
                except Exception as exc:
                    supplement = []
                    route_errors.append({"route": "source_lexical", "error_type": type(exc).__name__})
                finally:
                    context_elapsed += time.perf_counter() - started
                return SearchHits(merge_chunks(_results, supplement), route_errors)

            initial_retrieval_params = {
                "top_k": top_k,
                "hybrid_alpha": hybrid_alpha,
                "score_threshold": score_threshold,
                "use_reranking": bool(use_reranking),
                "use_query_expansion": bool(use_query_expansion),
            }

            # ----------------------------------------------------------------
            # Stage 2: Relevance Agent
            # ----------------------------------------------------------------
            if from_step > 2 and cached_stages and "relevance" in cached_stages:
                relevance_result = _load_cached("relevance")
                relevance_elapsed = _cached_elapsed("relevance")
                results["stages"]["relevance"] = {
                    "status": "cached",
                    "elapsed_seconds": relevance_elapsed,
                    "output": relevance_result,
                }
                _track_step(2, "cached", relevance_elapsed, relevance_result)
            else:
                stage_start = time.perf_counter()
                _track_step(2, "running")
                relevance_model = self._resolve_model("relevance", global_model, stage_models)

                # Live attempt updates pushed to the status store while Stage 2 is still running.
                _live_attempts: list[dict] = []

                def _on_attempt(attempt_record: dict, _eval: dict, raw_chunks: list) -> None:
                    _live_attempts.append(attempt_record)
                    if run_id:
                        # Context lookups have their own timeline and never
                        # increment or overwrite the formal-search counter.
                        if attempt_record["kind"] == "search" and attempt_record["search_round"] > 1:
                            _track_step(
                                1, "done", retriever_elapsed,
                                {
                                    "num_results": len(raw_chunks),
                                    "results": raw_chunks,
                                    "retrieval_attempt": attempt_record["search_round"],
                                    "accumulated_candidates": True,
                                },
                            )
                        _track_step(2, "running", output={
                            "retrieval_attempts": [a for a in _live_attempts if a["kind"] == "search"],
                            "context_attempts": [a for a in _live_attempts if a["kind"] == "context"],
                            "evidence_attempts": list(_live_attempts),
                            "retrieval_summary": {
                                "search_rounds": attempt_record["search_round"], "search_round_limit": 3,
                                "context_batches": attempt_record["context_batch"], "context_batch_limit": 1,
                                "context_hop_limit": 1,
                                "relevance_evaluations": sum(a["reassessed"] for a in _live_attempts),
                                "screened_candidates": sum(a.get("screened_count", 0) for a in _live_attempts)},
                        })

                relevance_agent = RelevanceAgent(
                    relevance_model,
                    scoring_prompt=relevance_prompt,
                    retrieve_fn=_retrieve_fn,
                    max_retries=3,
                )
                relevance_result = relevance_agent.evaluate_with_retrieval(
                    question=decompose_result.question,
                    explanation=decompose_result.explanation or "",
                    initial_chunks=retrieved_results,
                    initial_params=initial_retrieval_params,
                    on_attempt=_on_attempt,
                    context_expander=_expand_context,
                    scope_retriever=evidence_context.retrieve_scope,
                    initial_query=retriever_query_for_retry,
                )
                if initial_retrieval_errors:
                    relevance_result["search_coverage"]["initial_search_errors"] = initial_retrieval_errors
                    relevance_result["search_coverage"]["plan_completed"] = False
                    relevance_result["retrieval_summary"]["initial_search_failed"] = True
                    if relevance_result["retrieval_summary"]["stop_reason"] == "search_plan_completed":
                        relevance_result["retrieval_summary"]["stop_reason"] = "search_errors"
                relevance_elapsed = round(time.perf_counter() - stage_start, 4)
                results["stages"]["relevance"] = {
                    "status": "done",
                    "elapsed_seconds": relevance_elapsed,
                    "output": relevance_result,
                    "model": relevance_model,
                }
                _track_step(2, "done", relevance_elapsed, {**relevance_result, "_model": relevance_model})

            # Stage 3 is now a real source-based expansion step (no invented headings).
            results["article_location_reviews"] = relevance_result.get("article_location_reviews", [])
            resolver_result = evidence_context.report()
            if from_step > 2 and cached_stages and "resolver" in cached_stages:
                resolver_result = _load_cached("resolver")
            resolver_elapsed = round(context_elapsed, 4)
            if from_step > 2 and cached_stages and "resolver" in cached_stages:
                resolver_elapsed = _cached_elapsed("resolver")
            results["stages"]["resolver"] = {"status": "done", "elapsed_seconds": resolver_elapsed,
                "output": resolver_result}
            _track_step(3, "done", resolver_elapsed, resolver_result)

            # Use the best retrieval attempt's raw chunks as the source for judge filtering.
            best_raw_chunks = relevance_result.get("best_chunks", retrieved_results)

            groups, group_errors = validate_evidence_groups(relevance_result, best_raw_chunks)
            relevance_result["evidence_groups"] = groups
            relevance_result["overall_sufficient"] = bool(groups)
            relevance_result.setdefault("validation_errors", []).extend(group_errors)
            relevant_chunks = select_judge_candidates(relevance_result, best_raw_chunks)
            verification_coverage = evidence_context.coverage_snapshot(relevant_chunks,
                decompose_result.question, decompose_result.explanation or "")
            results["verification_coverage"] = verification_coverage
            # ----------------------------------------------------------------
            # Stage 4: Judge Agents
            # ----------------------------------------------------------------
            judge_input = judge_context(relevant_chunks, relevance_result, resolver_result, verification_coverage)

            judge_input["source_availability"] = judge_input.get("context_retrieval", {})
            judge_input["relevance_candidate_count"] = len(relevant_chunks)
            if not relevant_chunks:
                judge_results = []
                results["stages"]["judges"] = {"status": "skipped", "elapsed_seconds": 0,
                    "output": [], "model": [], "reason": "no_relevant_evidence"}
                _track_step(4, "skipped", output={"reason": "no_relevant_evidence"})
            elif from_step > 4 and cached_stages and "judges" in cached_stages:
                judges_stage = cached_stages["judges"]
                judge_results = judges_stage.get("output", [])
                if not isinstance(judge_results, list):
                    judge_results = []
                from schema_to_workforce.rag.judge_opinion import judge_opinion
                judge_results = [judge_opinion(item) for item in judge_results if isinstance(item, dict)]
                judges_elapsed = float(judges_stage.get("elapsed_seconds", 0.0))
                judge_models_cached = judges_stage.get("model", [])
                results["stages"]["judges"] = {
                    "status": "cached",
                    "elapsed_seconds": judges_elapsed,
                    "output": judge_results,
                    "model": judge_models_cached,
                    "num_judges": len(judge_results),
                }
                _track_step(4, "cached", judges_elapsed, {
                    "output": judge_results,
                    "models": judge_models_cached,
                    "num_judges": len(judge_results),
                })
            else:
                stage_start = time.perf_counter()
                _track_step(4, "running")
                judge_types = ["accuracy", "compliance", "completeness", "consistency", "relevance"]
                judge_query = decompose_result.question or query

                def _run_judge(i: int) -> dict:
                    judge_type = judge_types[i % len(judge_types)]
                    if judge_models and i < len(judge_models) and judge_models[i]:
                        judge_model = judge_models[i]
                    else:
                        judge_model = self._resolve_model("judges", global_model, stage_models)
                    judge_prompt = judge_prompts[i] if judge_prompts and i < len(judge_prompts) else None
                    judge_agent = JudgeAgent(judge_type, judge_model, prompt_override=judge_prompt)
                    try:
                        result = judge_agent.evaluate(judge_query, judge_input, {}, decompose_result)
                    except ContextBudgetExceeded as exc:
                        # A failed individual packet must not discard other
                        # judges' real judgments or prevent Result from reading
                        # the complete candidate set through its staged path.
                        result = {"assigned_code": None, "uncertainties": [str(exc)],
                            "scope_checks": [], "scope_validation": "failed",
                            "scope_validation_errors": [str(exc)], "assessed_chunk_ids": [], "raw_model_output": ""}
                    return {
                        **result,
                        "judge_type": result.get("judge_type", judge_type),
                        "model": judge_model,
                        "index": i,
                    }

                with ThreadPoolExecutor(max_workers=num_judges) as executor:
                    futures = {executor.submit(_run_judge, i): i for i in range(num_judges)}
                    raw_results = {}
                    for future in as_completed(futures):
                        i = futures[future]
                        raw_results[i] = future.result()

                judge_results = [raw_results[i] for i in range(num_judges)]
                judge_models_used: list[str] = [r["model"] for r in judge_results]

                judges_elapsed = round(time.perf_counter() - stage_start, 4)
                results["stages"]["judges"] = {
                    "status": "done",
                    "elapsed_seconds": judges_elapsed,
                    "output": judge_results,
                    "model": judge_models_used,
                    "num_judges": num_judges,
                }
                _track_step(4, "done", judges_elapsed, {
                    "output": judge_results,
                    "models": judge_models_used,
                    "num_judges": num_judges,
                })

            # ----------------------------------------------------------------
            # Stage 5: Result Agent — always re-executed
            # ----------------------------------------------------------------
            stage_start = time.perf_counter()
            _track_step(5, "running")
            result_model = self._resolve_model("result", global_model, stage_models)
            result_agent = ResultAgent(result_model, prompt_override=result_prompt)
            result_query = decompose_result.question or query
            result_data = result_agent.aggregate(result_query, judge_results,
                result_context(judge_input, judge_results), decompose_result)
            result_elapsed = round(time.perf_counter() - stage_start, 4)
            results["stages"]["result"] = {
                "status": "done",
                "elapsed_seconds": result_elapsed,
                "output": result_data,
                "model": result_model,
            }
            _track_step(5, "done", result_elapsed, {**result_data, "_model": result_model})

            # Final result
            results["success"] = True
            results["final_answer"] = result_data.get("answer", "")
            results["confidence"] = result_data.get("overall_score")
            results["evidence"] = result_data.get("evidence", [])
            results["citations"] = result_data.get("citations", [])
            results["assigned_code"] = result_data.get("assigned_code")
            results["assigned_label"] = result_data.get("assigned_label")
            results["coding_status"] = result_data.get("coding_status", "needs_review" if result_data.get("assigned_code") is None else "coded")
            results["missing_evidence"] = result_data.get("missing_evidence", [])
            for field in ("post_review", "result_decision", "result_original_output", "null_reason", "result_call_error", "review_kind", "review_required", "review_status", "review_reasons", "code_validated",
                          "delivery_gaps", "output_delivery_policy", "unverified_citations",
                          "model_proposed_code", "basis_validation", "code_withheld", "raw_model_output", "citation_validation", "citation_validation_errors", "citation_warnings",
                          "scope_checks", "scope_validation", "scope_validation_errors", "initial_raw_model_output",
                          "result_delivery_version", "result_delivery_validation", "result_delivery_attempts", "result_repair_count",
                          "result_input_version", "result_input_audit",
                          "input_budget_audit", "staged_input_review",
                          "judge_disagreement", "disagreement_review",
                          "decision_policy_version", "negative_assessment", "review_gaps", "absence_verified", "decision_validation_errors"):
                if field in result_data:
                    results[field] = result_data[field]
            results["code_explanation"] = result_data.get("code_explanation", "")
            results["metadata"] = {
                "global_model": global_model or self._resolve_model("default", global_model, stage_models),
                "stage_models": stage_models or {},
                "num_judges": num_judges,
                "judge_prompts_configured": len([p for p in (judge_prompts or []) if p]),
                "result_prompt_configured": bool(result_prompt),
            }
            if run_id:
                results["run_id"] = run_id
                complete_workflow_run(run_id, results)

        except Exception as e:
            logger.error("MultiAgentPipeline exception: %s\n%s", e, traceback.format_exc())
            results["error"] = str(e)
            results["success"] = False
            if run_id:
                # Mark any step still "running" as error, remaining "pending" as skipped
                active_run = get_workflow_run(run_id)
                if active_run:
                    for step_num, step in active_run.steps.items():
                        if step.status in ("running", "waiting_confirmation"):
                            _track_step(step_num, "error", error=str(e))
                        elif step.status == "pending":
                            _track_step(step_num, "skipped")
                fail_workflow_run(run_id, str(e))

        results["elapsed_seconds"] = round(time.perf_counter() - total_start, 4)
        return results
