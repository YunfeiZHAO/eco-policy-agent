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
        # Run tracking (optional - for step-by-step status)
        run_id: str | None = None,
        db_id: str | None = None,
    ) -> dict[str, Any]:
        """
        Run the full multi-agent pipeline.

        Returns results from all stages with timing and status information.
        """
        from schema_to_workforce.backend.deps import (
            update_step_status, complete_workflow_run, fail_workflow_run, get_workflow_run)

        def _track_step(step_num: int, status: str, elapsed: float = 0.0, output: dict | None = None, error: str | None = None):
            if run_id:
                update_step_status(run_id, step_num, status, elapsed, output, error)
        results = {
            "query": query,
            "stages": {},
            "elapsed_seconds": 0.0,
            "success": False,
        }

        total_start = time.perf_counter()

        try:
            # Stage 0: Decompose Agent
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
            results["decompose"] = decompose_result.model_dump()

            # Stage 1: Retriever — use the decomposed question
            stage_start = time.perf_counter()
            _track_step(1, "running")
            retriever_query = decompose_result.question or query
            self.rag_pipeline.set_hybrid_alpha(hybrid_alpha)

            # Build query kwargs
            query_kwargs = {
                "top_k": top_k,
                "method": method,
            }
            if isinstance(self.rag_pipeline, EnhancedRAGPipeline):
                query_kwargs["bypass_cache"] = bypass_cache
                query_kwargs["hybrid_alpha"] = hybrid_alpha
                if use_reranking is not None:
                    query_kwargs["use_rerank"] = use_reranking
                if use_query_expansion is not None:
                    query_kwargs["use_expansion"] = use_query_expansion

            retrieved_results = self.rag_pipeline.query(retriever_query, **query_kwargs)

            # Apply score threshold
            if score_threshold > 0:
                retrieved_results = [
                    r for r in retrieved_results
                    if r.get("combined_score", r.get("score", 0)) >= score_threshold
                ]

            retriever_elapsed = round(time.perf_counter() - stage_start, 4)
            results["stages"]["retriever"] = {
                "status": "done",
                "elapsed_seconds": retriever_elapsed,
                "output": {
                    "num_results": len(retrieved_results),
                    "results": retrieved_results,
                },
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

            # Stage 2: Relevance Agent — use decomposed question + explanation for richer evaluation
            stage_start = time.perf_counter()
            _track_step(2, "running")
            relevance_model = self._resolve_model("relevance", global_model, stage_models)
            relevance_agent = RelevanceAgent(relevance_model)
            relevance_query = decompose_result.question
            if decompose_result.explanation:
                relevance_query = f"{decompose_result.question}\n\n{decompose_result.explanation}"
            relevance_result = relevance_agent.evaluate(relevance_query, retrieved_results)
            relevance_elapsed = round(time.perf_counter() - stage_start, 4)
            results["stages"]["relevance"] = {
                "status": "done",
                "elapsed_seconds": relevance_elapsed,
                "output": relevance_result,
                "model": relevance_model,
            }
            _track_step(2, "done", relevance_elapsed, {**relevance_result, "_model": relevance_model})

            # Stage 3: Scope & Context Resolver — skipped (reserved for future use)
            _track_step(3, "skipped")
            results["stages"]["resolver"] = {"status": "skipped", "elapsed_seconds": 0, "output": {}}
            resolver_result = {"enriched_context": "", "scope": {}, "exceptions": [], "cross_references": []}

            # Build relevant_chunks from relevance scores for downstream stages
            relevant_chunks = []
            for chunk_info in relevance_result.get("chunks", []):
                idx = chunk_info.get("index", 0)
                if idx < len(retrieved_results) and chunk_info.get("relevance_score", 0) > 0.3:
                    relevant_chunks.append(retrieved_results[idx])
            if not relevant_chunks:
                relevant_chunks = retrieved_results[:top_k]

            # Stage 4: Judge Agents (dynamic count, configurable models)
            stage_start = time.perf_counter()
            _track_step(4, "running")
            judge_context = {
                "chunks": relevant_chunks,
                "relevance": relevance_result,
                "resolver": resolver_result,
                "decompose": decompose_result.model_dump(),
            }

            judge_types = ["accuracy", "compliance", "completeness", "consistency", "relevance"]
            judge_results = []
            judge_models_used: list[str] = []

            for i in range(num_judges):
                judge_type = judge_types[i % len(judge_types)]
                if judge_models and i < len(judge_models) and judge_models[i]:
                    judge_model = judge_models[i]
                else:
                    judge_model = self._resolve_model("judges", global_model, stage_models)

                judge_models_used.append(judge_model)
                judge_prompt = judge_prompts[i] if judge_prompts and i < len(judge_prompts) else None
                judge_agent = JudgeAgent(judge_type, judge_model, prompt_override=judge_prompt)
                judge_query = decompose_result.question or query
                judge_result = judge_agent.evaluate(judge_query, judge_context, resolver_result, decompose_result)
                judge_results.append({
                    **judge_result,
                    "judge_type": judge_result.get("judge_type", judge_type),
                    "model": judge_model,
                    "index": i,
                    "prompt_used": judge_prompt or judge_agent.prompt_template,
                })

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

            # Stage 5: Result Agent (create with configured model)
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
