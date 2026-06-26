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
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Any

from schema_to_workforce.agents.agents import (
    CodingOption,
    DecomposeAgent,
    DecomposeResult,
    JudgeAgent,
    RelevanceAgent,
    ResultAgent,
)
from schema_to_workforce.rag.enhanced_pipeline import EnhancedRAGPipeline
from schema_to_workforce.rag.pipeline import RAGPipeline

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
            complete_workflow_run,
            fail_workflow_run,
            get_workflow_run,
            update_step_status,
        )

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
        }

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
            if from_step > 1 and cached_stages and "retriever" in cached_stages:
                cached_out = _load_cached("retriever")
                retrieved_results = cached_out.get("results", [])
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
                retriever_query = decompose_result.question or query
                self.rag_pipeline.set_hybrid_alpha(hybrid_alpha)

                query_kwargs: dict[str, Any] = {"top_k": top_k, "method": method}
                if isinstance(self.rag_pipeline, EnhancedRAGPipeline):
                    query_kwargs["bypass_cache"] = bypass_cache
                    query_kwargs["hybrid_alpha"] = hybrid_alpha
                    if use_reranking is not None:
                        query_kwargs["use_rerank"] = use_reranking
                    if use_query_expansion is not None:
                        query_kwargs["use_expansion"] = use_query_expansion

                retrieved_results = self.rag_pipeline.query(retriever_query, **query_kwargs)

                if score_threshold > 0:
                    retrieved_results = [
                        r for r in retrieved_results
                        if r.get("combined_score", r.get("score", 0)) >= score_threshold
                    ]

                retriever_elapsed = round(time.perf_counter() - stage_start, 4)
                results["stages"]["retriever"] = {
                    "status": "done",
                    "elapsed_seconds": retriever_elapsed,
                    "output": {"num_results": len(retrieved_results), "results": retrieved_results},
                }
                _track_step(1, "done", retriever_elapsed, {"num_results": len(retrieved_results), "results": retrieved_results})

            if not retrieved_results:
                results["stages"]["relevance"] = {"status": "skipped", "output": {"reason": "No results"}}
                results["stages"]["resolver"] = {"status": "skipped", "output": {"reason": "No results"}}
                results["stages"]["judges"] = {"status": "skipped", "output": [], "model": []}
                results["stages"]["result"] = {"status": "skipped", "output": {"reason": "No results"}}
                for step_num in [2, 3, 4, 5]:
                    _track_step(step_num, "skipped")
                results["elapsed_seconds"] = round(time.perf_counter() - total_start, 4)
                if run_id:
                    complete_workflow_run(run_id, results)
                return results

            # Build a retrieve_fn so RelevanceAgent can issue additional retrieval attempts.
            retriever_query_for_retry = decompose_result.question or query

            def _retrieve_fn(
                top_k: int = 5,
                hybrid_alpha: float = 0.5,
                score_threshold: float = 0.0,
                use_reranking: bool = False,
                use_query_expansion: bool = False,
            ) -> list:
                self.rag_pipeline.set_hybrid_alpha(hybrid_alpha)
                _kwargs: dict[str, Any] = {"top_k": top_k, "method": method}
                if isinstance(self.rag_pipeline, EnhancedRAGPipeline):
                    _kwargs["bypass_cache"] = bypass_cache
                    _kwargs["hybrid_alpha"] = hybrid_alpha
                    _kwargs["use_rerank"] = use_reranking
                    _kwargs["use_expansion"] = use_query_expansion
                _results = self.rag_pipeline.query(retriever_query_for_retry, **_kwargs)
                if score_threshold > 0:
                    _results = [r for r in _results if r.get("combined_score", r.get("score", 0)) >= score_threshold]
                return _results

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
                        # On retries (attempt > 0), push the new chunks back to the retriever step
                        # so the Retriever block in the UI live-updates with the latest results.
                        if attempt_record["attempt"] > 0:
                            _track_step(
                                1, "done", retriever_elapsed,
                                {
                                    "num_results": len(raw_chunks),
                                    "results": raw_chunks,
                                    "retrieval_attempt": attempt_record["attempt"] + 1,
                                },
                            )
                        _track_step(2, "running", output={"retrieval_attempts": list(_live_attempts)})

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
                )
                relevance_elapsed = round(time.perf_counter() - stage_start, 4)
                results["stages"]["relevance"] = {
                    "status": "done",
                    "elapsed_seconds": relevance_elapsed,
                    "output": relevance_result,
                    "model": relevance_model,
                }
                _track_step(2, "done", relevance_elapsed, {**relevance_result, "_model": relevance_model})

            # Stage 3: Scope & Context Resolver — always skipped (reserved for future use)
            _track_step(3, "skipped")
            results["stages"]["resolver"] = {"status": "skipped", "elapsed_seconds": 0, "output": {}}
            resolver_result = {"enriched_context": "", "scope": {}, "exceptions": [], "cross_references": []}

            # Use the best retrieval attempt's raw chunks as the source for judge filtering.
            best_raw_chunks = relevance_result.get("best_chunks", retrieved_results)

            # Build relevant_chunks: keep chunks that passed the evidence adjudication (score >= 4)
            relevant_chunks = []
            for chunk_info in relevance_result.get("chunks", []):
                idx = chunk_info.get("index", 0)
                if idx < len(best_raw_chunks) and chunk_info.get("judge_passed", False):
                    relevant_chunks.append(best_raw_chunks[idx])
            if not relevant_chunks:
                relevant_chunks = best_raw_chunks[:top_k]

            # ----------------------------------------------------------------
            # Stage 4: Judge Agents
            # ----------------------------------------------------------------
            judge_context = {
                "chunks": relevant_chunks,
                "relevance": relevance_result,
                "resolver": resolver_result,
                "decompose": decompose_result.model_dump(),
            }

            if from_step > 4 and cached_stages and "judges" in cached_stages:
                judges_stage = cached_stages["judges"]
                judge_results = judges_stage.get("output", [])
                if not isinstance(judge_results, list):
                    judge_results = []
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
                    result = judge_agent.evaluate(judge_query, judge_context, resolver_result, decompose_result)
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
            result_data = result_agent.aggregate(result_query, judge_results, judge_context, decompose_result)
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
            results["confidence"] = result_data.get("overall_score", 0.5)
            results["evidence"] = result_data.get("evidence", [])
            results["citations"] = result_data.get("citations", [])
            results["assigned_code"] = result_data.get("assigned_code")
            results["assigned_label"] = result_data.get("assigned_label")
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
