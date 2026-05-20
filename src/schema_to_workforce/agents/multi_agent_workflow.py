"""
Multi-agent pipeline for policy document analysis.

This module implements a 6-stage multi-agent workflow:
1. Retriever - Hybrid RAG retrieval with query expansion
2. Relevance Agent - Evaluate evidence sufficiency
3. Scope & Context Resolver - Resolve scope/exception context
4. Judge Agents (×3) - Three parallel judges for metrics
5. Result Agent - Aggregate metrics into results
6. Validation Agent - Peer review and confidence assessment
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any

import traceback

from schema_to_workforce.agents.agents import (
    JudgeAgent,
    LeadAgent,
    RelevanceAgent,
    ResultAgent,
    ScopeContextResolver,
    ValidationAgent,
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

    Orchestrates 6 stages:
    1. Retriever - Uses existing RAG pipeline
    2. Relevance Agent - Evaluate evidence sufficiency
    3. Scope & Context Resolver - Resolve context
    4. Judge Agents (×3) - Parallel evaluation
    5. Result Agent - Aggregate results
    6. Validation Agent - Peer review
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
        # Run tracking (optional - for step-by-step status)
        run_id: str | None = None,
        db_id: str | None = None,
        # Lead agent decomposition (optional pre-processing)
        policy_text: str | None = None,
    ) -> dict[str, Any]:
        """
        Run the full multi-agent pipeline.

        Returns results from all stages with timing and status information.
        """
        from schema_to_workforce.backend.deps import update_step_status, complete_workflow_run, fail_workflow_run

        # Lead agent decomposition: split policy_text into Question, Explanation, Output Format
        lead_decomposition: dict[str, Any] = {"status": "skipped"}
        resolved_question = query  # Default to using query directly
        resolved_explanation: str | None = None
        output_format: str | None = None

        # Default step mapping (retriever=1, relevance=2, etc.)
        _track_step_fn = lambda step: step

        # Define _track_step before using it - it depends on _track_step_fn
        def _track_step(step_num: int, status: str, elapsed: float = 0.0, output: dict | None = None, error: str | None = None):
            if run_id:
                update_step_status(run_id, _track_step_fn(step_num), status, elapsed, output, error)

        if policy_text:
            stage_start = time.perf_counter()
            _track_step(1, "running")  # Lead agent is step 1 now
            lead_model = self._resolve_model("lead", global_model, stage_models)
            lead_agent = LeadAgent(lead_model)
            lead_result = lead_agent.work(policy_text)
            lead_elapsed = round(time.perf_counter() - stage_start, 4)
            lead_decomposition = {
                "status": "done",
                "elapsed_seconds": lead_elapsed,
                "output": lead_result,
                "model": lead_model,
            }
            resolved_question = lead_result.get("question", query)
            resolved_explanation = lead_result.get("explanation")
            output_format = lead_result.get("output_format")
            _track_step(1, "done", lead_elapsed, {**lead_result, "_model": lead_model})
            # Adjust step numbers for the rest: retriever is now step 2
            _track_step_fn = lambda step: step + 1

        results = {
            "query": query,
            "lead_decomposition": lead_decomposition,
            "resolved_question": resolved_question,
            "output_format": output_format,
            "stages": {},
            "elapsed_seconds": 0.0,
            "success": False,
        }

        total_start = time.perf_counter()

        try:
            # Stage 1 (or 2 if lead agent): Retriever - use resolved_question from lead agent
            stage_start = time.perf_counter()
            _track_step(2 if policy_text else 1, "running")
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

            # Use resolved_question from lead agent, not the original query
            retrieval_query = resolved_question if policy_text else query
            retrieved_results = self.rag_pipeline.query(retrieval_query, **query_kwargs)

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
            _track_step(2 if policy_text else 1, "done", retriever_elapsed, {"num_results": len(retrieved_results), "results": retrieved_results})

            if not retrieved_results:
                results["stages"]["relevance"] = {"status": "skipped", "output": {"reason": "No results"}}
                results["stages"]["resolver"] = {"status": "skipped", "output": {"reason": "No results"}}
                results["stages"]["judges"] = {"status": "skipped", "output": [], "model": []}
                results["stages"]["result"] = {"status": "skipped", "output": {"reason": "No results"}}
                results["stages"]["validation"] = {"status": "skipped", "output": {"reason": "No results"}}
                # Mark remaining steps as skipped (use adjusted step numbers)
                skipped_steps = [3, 4, 5, 6, 7] if policy_text else [2, 3, 4, 5, 6]
                for step_num in skipped_steps:
                    _track_step(step_num, "skipped")
                results["elapsed_seconds"] = round(time.perf_counter() - total_start, 4)
                if run_id:
                    complete_workflow_run(run_id, results)
                return results

            # Stage 2 (or 3 if lead agent): Relevance Agent - use question+explanation together
            stage_start = time.perf_counter()
            _track_step(3 if policy_text else 2, "running")
            relevance_model = self._resolve_model("relevance", global_model, stage_models)
            # Pass None for api_key when using explicit model so create_model can resolve correct provider key
            relevance_agent = RelevanceAgent(relevance_model)
            relevance_result = relevance_agent.work(resolved_question, retrieved_results, explanation=resolved_explanation)
            relevance_elapsed = round(time.perf_counter() - stage_start, 4)
            results["stages"]["relevance"] = {
                "status": "done",
                "elapsed_seconds": relevance_elapsed,
                "output": relevance_result,
                "model": relevance_model,
            }
            _track_step(3 if policy_text else 2, "done", relevance_elapsed, {**relevance_result, "_model": relevance_model})

            # Stage 3 (or 4 if lead agent): Scope & Context Resolver
            stage_start = time.perf_counter()
            _track_step(4 if policy_text else 3, "running")
            # Use only relevant chunks based on relevance evaluation
            relevant_chunks = []
            for chunk_info in relevance_result.get("chunks", []):
                idx = chunk_info.get("index", 0)
                if idx < len(retrieved_results) and chunk_info.get("relevance_score", 0) > 0.3:
                    relevant_chunks.append(retrieved_results[idx])

            if not relevant_chunks:
                relevant_chunks = retrieved_results[:top_k]

            resolver_model = self._resolve_model("resolver", global_model, stage_models)
            resolver_agent = ScopeContextResolver(resolver_model)
            resolver_result = resolver_agent.work(resolved_question, relevant_chunks, relevance_result)
            resolver_elapsed = round(time.perf_counter() - stage_start, 4)
            results["stages"]["resolver"] = {
                "status": "done",
                "elapsed_seconds": resolver_elapsed,
                "output": resolver_result,
                "model": resolver_model,
            }
            _track_step(4 if policy_text else 3, "done", resolver_elapsed, {**resolver_result, "_model": resolver_model})

            # Stage 4 (or 5 if lead agent): Judge Agents
            stage_start = time.perf_counter()
            _track_step(5 if policy_text else 4, "running")
            judge_context = {
                "chunks": relevant_chunks,
                "relevance": relevance_result,
                "resolver": resolver_result,
            }

            # Define judge types (cycle through these for scalable judges)
            judge_types = ["accuracy", "compliance", "completeness", "consistency", "relevance"]
            judge_results = []
            judge_models_used: list[str] = []

            for i in range(num_judges):
                judge_type = judge_types[i % len(judge_types)]
                # Resolve model for this judge (check judge_models list first)
                if judge_models and i < len(judge_models) and judge_models[i]:
                    judge_model = judge_models[i]
                else:
                    judge_model = self._resolve_model("judges", global_model, stage_models)

                judge_models_used.append(judge_model)
                judge_agent = JudgeAgent(judge_type, judge_model)
                judge_result = judge_agent.work(resolved_question, judge_context, resolver_result)
                judge_results.append({
                    **judge_result,
                    "judge_type": judge_result.get("judge_type", judge_type),
                    "model": judge_model,
                    "index": i,
                })

            judges_elapsed = round(time.perf_counter() - stage_start, 4)
            results["stages"]["judges"] = {
                "status": "done",
                "elapsed_seconds": judges_elapsed,
                "output": judge_results,
                "model": judge_models_used,
                "num_judges": num_judges,
            }
            _track_step(5 if policy_text else 4, "done", judges_elapsed, {
                "output": judge_results,
                "models": judge_models_used,
                "num_judges": num_judges,
            })

            # Stage 5 (or 6 if lead agent): Result Agent
            stage_start = time.perf_counter()
            _track_step(6 if policy_text else 5, "running")
            result_model = self._resolve_model("result", global_model, stage_models)
            result_agent = ResultAgent(result_model)
            result_data = result_agent.work(resolved_question, judge_results, judge_context)
            result_elapsed = round(time.perf_counter() - stage_start, 4)
            results["stages"]["result"] = {
                "status": "done",
                "elapsed_seconds": result_elapsed,
                "output": result_data,
                "model": result_model,
            }
            _track_step(6 if policy_text else 5, "done", result_elapsed, {**result_data, "_model": result_model})

            # Stage 6 (or 7 if lead agent): Validation Agent
            stage_start = time.perf_counter()
            _track_step(7 if policy_text else 6, "running")
            validation_model = self._resolve_model("validation", global_model, stage_models)
            validation_agent = ValidationAgent(validation_model)
            validation_result = validation_agent.work(resolved_question, result_data, result_data.get("evidence", []))
            validation_elapsed = round(time.perf_counter() - stage_start, 4)
            results["stages"]["validation"] = {
                "status": "done",
                "elapsed_seconds": validation_elapsed,
                "output": validation_result,
                "model": validation_model,
            }
            _track_step(7 if policy_text else 6, "done", validation_elapsed, {**validation_result, "_model": validation_model})

            # Final result
            results["success"] = True
            results["final_answer"] = validation_result.get("final_answer", result_data.get("answer", ""))
            results["confidence"] = validation_result.get("confidence", result_data.get("overall_score", 0.5))
            results["evidence"] = result_data.get("evidence", [])
            results["citations"] = result_data.get("citations", [])
            results["metadata"] = {
                "global_model": global_model or self._resolve_model("default", global_model, stage_models),
                "stage_models": stage_models or {},
                "num_judges": num_judges,
            }
            if run_id:
                results["run_id"] = run_id
                complete_workflow_run(run_id, results)

        except Exception as e:
            logger.error("MultiAgentPipeline exception: %s\n%s", e, traceback.format_exc())
            results["error"] = str(e)
            results["success"] = False
            if run_id:
                fail_workflow_run(run_id, str(e))

        results["elapsed_seconds"] = round(time.perf_counter() - total_start, 4)
        return results
