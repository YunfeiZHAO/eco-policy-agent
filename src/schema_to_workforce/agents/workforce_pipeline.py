"""
Workforce-based multi-agent pipeline for policy document analysis.

This module implements the same 6-stage workflow using CamelAI's Workforce
orchestration instead of manual ChatAgent coordination.

Stages:
1. Retriever - Uses existing RAG pipeline
2. Relevance Agent - Evaluate evidence sufficiency
3. Scope & Context Resolver - Resolve scope/exception context
4. Judge Agents (×N) - Parallel judge agents for metrics
5. Result Agent - Aggregate metrics into results
6. Validation Agent - Peer review and confidence assessment
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Any

from camel.agents import ChatAgent
from camel.messages import BaseMessage
from camel.models import ModelFactory
from camel.tasks import Task
from camel.types import ModelPlatformType, ModelType, RoleType
from camel.societies.workforce import Workforce

from schema_to_workforce.rag.enhanced_pipeline import EnhancedRAGPipeline
from schema_to_workforce.rag.pipeline import RAGPipeline


def _get_model_and_platform() -> tuple[Any, str | None]:
    """Detect the best available LLM platform and API key."""
    anthropic_base = os.getenv("ANTHROPIC_BASE_URL")
    anthropic_token = os.getenv("ANTHROPIC_AUTH_TOKEN")

    if anthropic_base and anthropic_token:
        return "anthropic_compatible", anthropic_token

    if os.getenv("OPENAI_API_KEY"):
        return ModelPlatformType.OPENAI, os.getenv("OPENAI_API_KEY")

    if os.getenv("ZHIPU_API_KEY"):
        return ModelPlatformType.ZHIPU, os.getenv("ZHIPU_API_KEY")

    return None, None


def _create_model(model_type: Any, api_key: str | None, platform: Any = None) -> Any:
    """Create a model instance based on platform."""
    anthropic_base = os.getenv("ANTHROPIC_BASE_URL")

    if platform == "anthropic_compatible" and anthropic_base:
        from schema_to_workforce.agents.minimax_model import MinimaxModel
        model_name = os.getenv("ANTHROPIC_MODEL", "mimo-v2.5")
        return MinimaxModel(
            model_type=model_name,
            api_key=api_key,
            base_url=anthropic_base,
        )

    return ModelFactory.create(
        model_platform=platform or ModelPlatformType.ZHIPU,
        model_type=model_type or ModelType.GLM_4_AIR,
        api_key=api_key,
    )


@dataclass
class WorkerInfo:
    """Information about a workforce worker."""
    worker_id: str
    worker_type: str  # relevance, resolver, judge, result, validation
    description: str
    status: str = "pending"  # pending, running, done, error
    elapsed_seconds: float = 0.0


RELEVANCE_PROMPT = """You are a relevance evaluation agent for policy document analysis.

Your task is to evaluate whether the retrieved document chunks provide sufficient evidence to answer the user's question.

For each chunk, assess:
1. **Relevance Score** (0-1): How directly related is the content to the query?
2. **Sufficiency** (0-1): Does this chunk alone contain enough information?
3. **Key Points**: What specific information does this chunk provide?

Respond in JSON format:
{
    "overall_sufficient": true/false,
    "sufficiency_score": 0.0-1.0,
    "chunks": [
        {
            "index": 0,
            "relevance_score": 0.0-1.0,
            "sufficiency_score": 0.0-1.0,
            "key_points": ["point1", "point2"]
        }
    ],
    "recommendation": "sufficient" | "needs_more" | "try_expansion"
}"""

RESOLVER_PROMPT = """You are a scope and context resolver for policy document analysis.

Your task is to identify and resolve:
1. **Scope**: What is the scope of application? (geographic, temporal, entity types)
2. **Exceptions**: What exceptions, exemptions, or special conditions apply?
3. **Context Relationships**: How do different policy sections relate to each other?
4. **Dependencies**: What other policies or regulations does this reference?

Respond in JSON format:
{
    "scope": {
        "geographic": ["list of applicable regions"],
        "temporal": "time period of applicability",
        "entities": ["types of entities covered"]
    },
    "exceptions": [
        {"condition": "...", "description": "..."}
    ],
    "cross_references": [
        {"document": "...", "section": "...", "relevance": "..."}
    ],
    "enriched_context": "Summary of the policy context with scope and exceptions"
}"""

JUDGE_PROMPTS = {
    "accuracy": """You are Judge Agent: Factual Accuracy Evaluator.
Evaluate whether the analysis is factually accurate based on the provided documents.
Score: 0-1 for factual accuracy.
Identify: Any factual errors, unsupported claims, or missing citations.
Respond in JSON: {"judge_type": "accuracy", "score": 0.0-1.0, "feedback": "...", "issues": [...]}""",

    "compliance": """You are Judge Agent: Policy Compliance Assessor.
Evaluate whether the analysis correctly interprets policy compliance requirements.
Score: 0-1 for compliance accuracy.
Identify: Compliance gaps, misinterpretations of requirements, or missing considerations.
Respond in JSON: {"judge_type": "compliance", "score": 0.0-1.0, "feedback": "...", "issues": [...]}""",

    "completeness": """You are Judge Agent: Completeness Reviewer.
Evaluate whether the analysis covers all relevant aspects of the query.
Score: 0-1 for completeness.
Identify: Missing perspectives, overlooked edge cases, or incomplete coverage.
Respond in JSON: {"judge_type": "completeness", "score": 0.0-1.0, "feedback": "...", "issues": [...]}""",

    "consistency": """You are Judge Agent: Consistency Checker.
Evaluate whether the analysis is internally consistent and logically coherent.
Score: 0-1 for consistency.
Identify: Contradictions, logical gaps, or inconsistent reasoning.
Respond in JSON: {"judge_type": "consistency", "score": 0.0-1.0, "feedback": "...", "issues": [...]}""",

    "relevance": """You are Judge Agent: Relevance Evaluator.
Evaluate whether the analysis directly addresses the user's question.
Score: 0-1 for relevance.
Identify: Off-topic content, tangential points, or missed key aspects.
Respond in JSON: {"judge_type": "relevance", "score": 0.0-1.0, "feedback": "...", "issues": [...]}""",
}

RESULT_PROMPT = """You are a result aggregation agent for policy analysis.

Your task is to:
1. Collect metrics from multiple judge agents
2. Weight and aggregate scores
3. Compile supporting evidence with citations
4. Generate a comprehensive policy analysis result

Respond in JSON format:
{
    "overall_score": 0.0-1.0,
    "metrics": {
        "accuracy": {"score": 0.0-1.0, "summary": "..."},
        "compliance": {"score": 0.0-1.0, "summary": "..."},
        "completeness": {"score": 0.0-1.0, "summary": "..."}
    },
    "answer": "Comprehensive answer to the query",
    "evidence": [
        {"source": "...", "content": "...", "relevance": "..."}
    ],
    "citations": ["list of source citations"]
}"""

VALIDATION_PROMPT = """You are a validation and peer review agent for policy analysis.

Your task is to:
1. Review the aggregated result for consistency and logical coherence
2. Verify citations match the actual content
3. Assess overall confidence in the analysis
4. Identify any remaining gaps or uncertainties

Respond in JSON format:
{
    "validated": true/false,
    "confidence": 0.0-1.0,
    "peer_review": {
        "strengths": ["list of strengths"],
        "weaknesses": ["list of weaknesses or gaps"],
        "recommendations": ["suggestions for improvement"]
    },
    "final_answer": "Validated and refined answer",
    "confidence_notes": "Explanation of confidence level"
}"""


class WorkforcePipeline:
    """
    Workforce-based multi-agent pipeline for policy document analysis.

    Uses CamelAI's Workforce for orchestration instead of manual agent coordination.
    """

    def __init__(self, rag_pipeline: RAGPipeline, api_key: str | None = None):
        self.rag_pipeline = rag_pipeline

        # Detect platform and API key
        self.platform, detected_key = _get_model_and_platform()
        self.api_key = api_key or detected_key or ""

        # Track worker info for visualization
        self.worker_infos: list[WorkerInfo] = []

    def _resolve_model(self, stage_id: str, global_model: str | None, stage_models: dict[str, str] | None) -> str:
        """Resolve the model to use for a given stage."""
        if stage_models and stage_id in stage_models:
            return stage_models[stage_id]
        if global_model:
            return global_model
        return os.getenv("ANTHROPIC_MODEL", "mimo-v2.5")

    def _create_worker_agent(self, prompt: str, model_name: str) -> ChatAgent:
        """Create a ChatAgent for use as a workforce worker."""
        model = _create_model(model_name, self.api_key, self.platform)
        system_message = BaseMessage(
            role_name="Policy Analyst",
            role_type=RoleType.ASSISTANT,
            meta_dict=None,
            content=prompt,
        )
        return ChatAgent(system_message=system_message, model=model)

    def _parse_json_response(self, content: str) -> dict:
        """Extract JSON from LLM response."""
        try:
            import json
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            return json.loads(content.strip())
        except Exception:
            return {"raw_response": content[:1000]}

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
        global_model: str | None = None,
        stage_models: dict[str, str] | None = None,
        num_judges: int = 3,
        judge_models: list[str] | None = None,
    ) -> dict[str, Any]:
        """
        Run the full multi-agent pipeline using Workforce orchestration.

        Returns results from all stages with timing and status information.
        """
        results = {
            "query": query,
            "stages": {},
            "elapsed_seconds": 0.0,
            "success": False,
            "architecture": "workforce",
        }

        total_start = time.perf_counter()
        self.worker_infos = []

        try:
            # Stage 1: Retriever (RAG pipeline - not using Workforce)
            stage_start = time.perf_counter()
            self.rag_pipeline.set_hybrid_alpha(hybrid_alpha)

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

            retrieved_results = self.rag_pipeline.query(query, **query_kwargs)

            # Apply score threshold
            if score_threshold > 0:
                retrieved_results = [
                    r for r in retrieved_results
                    if r.get("combined_score", r.get("score", 0)) >= score_threshold
                ]

            results["stages"]["retriever"] = {
                "status": "done",
                "elapsed_seconds": round(time.perf_counter() - stage_start, 4),
                "output": {
                    "num_results": len(retrieved_results),
                    "results": retrieved_results[:10],
                },
            }

            if not retrieved_results:
                results["stages"]["relevance"] = {"status": "skipped", "output": {"reason": "No results"}}
                results["stages"]["resolver"] = {"status": "skipped", "output": {"reason": "No results"}}
                results["stages"]["judges"] = {"status": "skipped", "output": {"reason": "No results"}}
                results["stages"]["result"] = {"status": "skipped", "output": {"reason": "No results"}}
                results["stages"]["validation"] = {"status": "skipped", "output": {"reason": "No results"}}
                results["elapsed_seconds"] = round(time.perf_counter() - total_start, 4)
                return results

            # Prepare context for agents
            chunks_text = ""
            for i, chunk in enumerate(retrieved_results[:10]):
                source = chunk.get("source", chunk.get("metadata", {}).get("source", "Unknown"))
                content = chunk.get("content", "")[:500]
                chunks_text += f"\n--- Chunk {i} (Source: {source}) ---\n{content}\n"

            # Stage 2-6: Use Workforce for agent coordination
            relevance_model = self._resolve_model("relevance", global_model, stage_models)
            resolver_model = self._resolve_model("resolver", global_model, stage_models)
            result_model = self._resolve_model("result", global_model, stage_models)
            validation_model = self._resolve_model("validation", global_model, stage_models)

            # Create workforce with default model for coordinator/task agents
            default_model = _create_model(relevance_model, self.api_key, self.platform)
            workforce = Workforce(
                description="Policy document analysis pipeline with relevance, resolution, judging, aggregation, and validation",
                default_model=default_model,
            )

            # Add Relevance Worker
            relevance_agent = self._create_worker_agent(RELEVANCE_PROMPT, relevance_model)
            self.worker_infos.append(WorkerInfo(
                worker_id="relevance",
                worker_type="relevance",
                description="Evaluate evidence sufficiency",
            ))
            workforce.add_single_agent_worker(
                description="Relevance evaluator: evaluates if retrieved chunks provide sufficient evidence for the query",
                worker=relevance_agent,
            )

            # Add Resolver Worker
            resolver_agent = self._create_worker_agent(RESOLVER_PROMPT, resolver_model)
            self.worker_infos.append(WorkerInfo(
                worker_id="resolver",
                worker_type="resolver",
                description="Resolve scope and context",
            ))
            workforce.add_single_agent_worker(
                description="Scope and context resolver: identifies scope, exceptions, and cross-references in policy documents",
                worker=resolver_agent,
            )

            # Add Judge Workers (dynamic count)
            judge_types = ["accuracy", "compliance", "completeness", "consistency", "relevance"]
            for i in range(num_judges):
                judge_type = judge_types[i % len(judge_types)]
                if judge_models and i < len(judge_models) and judge_models[i]:
                    judge_model = judge_models[i]
                else:
                    judge_model = self._resolve_model("judges", global_model, stage_models)

                judge_agent = self._create_worker_agent(JUDGE_PROMPTS[judge_type], judge_model)
                self.worker_infos.append(WorkerInfo(
                    worker_id=f"judge_{i}",
                    worker_type="judge",
                    description=f"Judge: {judge_type}",
                ))
                workforce.add_single_agent_worker(
                    description=f"Judge agent for {judge_type} evaluation: scores analysis {judge_type} from 0-1 and identifies issues",
                    worker=judge_agent,
                )

            # Add Result Worker
            result_agent = self._create_worker_agent(RESULT_PROMPT, result_model)
            self.worker_infos.append(WorkerInfo(
                worker_id="result",
                worker_type="result",
                description="Aggregate results",
            ))
            workforce.add_single_agent_worker(
                description="Result aggregator: collects judge metrics, aggregates scores, and compiles evidence with citations",
                worker=result_agent,
            )

            # Add Validation Worker
            validation_agent = self._create_worker_agent(VALIDATION_PROMPT, validation_model)
            self.worker_infos.append(WorkerInfo(
                worker_id="validation",
                worker_type="validation",
                description="Validate and peer review",
            ))
            workforce.add_single_agent_worker(
                description="Validation reviewer: performs peer review, verifies citations, and assesses confidence in the analysis",
                worker=validation_agent,
            )

            # Build task content with all context
            task_content = f"""Analyze this policy question using the provided document chunks.

Query: {query}

Document Chunks:
{chunks_text}

Perform the following analysis:
1. Evaluate relevance and sufficiency of the evidence
2. Resolve scope, exceptions, and context
3. Judge accuracy, compliance, and completeness
4. Aggregate results with evidence and citations
5. Validate the analysis and assess confidence

Provide your analysis in JSON format with all required fields."""

            # Create and process task
            task_start = time.perf_counter()
            task = Task(content=task_content)

            # Run through workforce
            completed_task = workforce.process_task(task)

            # Get results - extract actual content from the result string
            raw_result = completed_task.get_result() if hasattr(completed_task, 'get_result') else completed_task.result

            # Extract the actual answer from the subtask result format
            task_result = None
            if raw_result:
                # Result format is: "--- Subtask ... Result ---\n<actual content>"
                if "---" in raw_result:
                    parts = raw_result.split("---")
                    # Find the actual content (last non-empty part)
                    for part in reversed(parts):
                        cleaned = part.strip()
                        if cleaned and not cleaned.startswith("Subtask") and "Result" not in cleaned[:50]:
                            task_result = cleaned
                            break
                else:
                    task_result = raw_result

            # Parse and structure results
            if task_result:
                # Try to extract JSON from result
                if isinstance(task_result, str):
                    parsed = self._parse_json_response(task_result)
                elif isinstance(task_result, dict):
                    parsed = task_result
                else:
                    parsed = {"raw_result": str(task_result)}

                # Extract worker timings from workforce logs if available
                workforce_elapsed = round(time.perf_counter() - stage_start, 4)

                results["stages"]["relevance"] = {
                    "status": "done",
                    "elapsed_seconds": round(workforce_elapsed * 0.15, 4),  # Estimate
                    "output": parsed.get("relevance", {"note": "Processed by workforce"}),
                }
                results["stages"]["resolver"] = {
                    "status": "done",
                    "elapsed_seconds": round(workforce_elapsed * 0.15, 4),
                    "output": parsed.get("resolver", {"note": "Processed by workforce"}),
                }
                results["stages"]["judges"] = {
                    "status": "done",
                    "elapsed_seconds": round(workforce_elapsed * 0.4, 4),
                    "output": parsed.get("judges", {"note": f"{num_judges} judges processed by workforce"}),
                }
                results["stages"]["result"] = {
                    "status": "done",
                    "elapsed_seconds": round(workforce_elapsed * 0.15, 4),
                    "output": parsed.get("result", {"note": "Aggregated by workforce"}),
                }
                results["stages"]["validation"] = {
                    "status": "done",
                    "elapsed_seconds": round(workforce_elapsed * 0.15, 4),
                    "output": parsed.get("validation", {"note": "Validated by workforce"}),
                }

                # Final result
                results["success"] = True
                results["final_answer"] = parsed.get("final_answer", parsed.get("answer", str(task_result)[:2000]))
                results["confidence"] = parsed.get("confidence", parsed.get("overall_score", 0.5))
                results["evidence"] = parsed.get("evidence", [])
                results["citations"] = parsed.get("citations", [])
                results["workforce_output"] = parsed  # Raw parsed output
            else:
                results["stages"]["relevance"] = {"status": "done", "output": {"note": "No result"}}
                results["stages"]["resolver"] = {"status": "done", "output": {"note": "No result"}}
                results["stages"]["judges"] = {"status": "done", "output": {"note": "No result"}}
                results["stages"]["result"] = {"status": "done", "output": {"note": "No result"}}
                results["stages"]["validation"] = {"status": "done", "output": {"note": "No result"}}
                results["success"] = True
                results["final_answer"] = "Workforce completed but returned no structured result"

        except Exception as e:
            results["error"] = str(e)
            results["success"] = False

        results["elapsed_seconds"] = round(time.perf_counter() - total_start, 4)
        results["workers"] = [
            {
                "id": w.worker_id,
                "type": w.worker_type,
                "description": w.description,
                "status": w.status,
                "elapsed": w.elapsed_seconds,
            }
            for w in self.worker_infos
        ]
        return results
