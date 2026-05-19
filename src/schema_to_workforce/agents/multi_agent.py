"""
Multi-agent pipeline for policy document analysis.

This module implements a 5-stage multi-agent workflow:
1. Retriever - Hybrid RAG retrieval with query expansion
2. Relevance Agent - Evaluate evidence sufficiency (loops back if insufficient)
3. Context Resolver - Navigate to original source for scope/exceptions
4. Judge Agents (×3) - Parallel judges for accuracy/compliance/completeness
5. Result Agent - Aggregate into 3 labels
"""

from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any

import traceback

from camel.agents import ChatAgent

logger = logging.getLogger(__name__)
from camel.messages import BaseMessage
from camel.models import ModelFactory
from camel.types import ModelPlatformType, ModelType, RoleType

from schema_to_workforce.rag.enhanced_pipeline import EnhancedRAGPipeline
from schema_to_workforce.rag.pipeline import RAGPipeline
from schema_to_workforce.utils.llm_response import extract_json_from_llm, normalize_judge_result
from schema_to_workforce.utils.model_utils import create_model, detect_platform_and_key


def _get_model_and_platform() -> tuple[Any, str | None, str | None]:
    """Detect the best available LLM platform, API key, and base URL."""
    platform, _, api_key, base_url = detect_platform_and_key()
    return platform, api_key, base_url


def _create_model(model_type: Any, api_key: str | None, platform: Any = None, base_url: str | None = None) -> Any:
    """Create a model instance based on platform."""
    # Handle ModelType enum or string
    if hasattr(model_type, 'value'):
        model_name = model_type.value
    else:
        model_name = model_type or os.getenv("MINIMAX_MODEL", "MINIMAX_M2_7")
    return create_model(model_name, api_key, platform, base_url)


@dataclass
class AgentResult:
    """Result from a pipeline agent."""

    agent_id: str
    agent_name: str
    status: str = "pending"  # pending, running, done, error
    elapsed_seconds: float = 0.0
    output: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


class RelevanceAgent:
    """Agent that evaluates if retrieved evidence is sufficient for the query."""


    def __init__(self, model: Any, api_key: str | None = None, model_platform: Any = None, base_url: str | None = None):
        self.model = _create_model(model, api_key, model_platform, base_url)
        system_message = BaseMessage(
            role_name="Relevance Evaluator",
            role_type=RoleType.ASSISTANT,
            meta_dict=None,
            content=self._get_system_prompt(),
        )
        self.agent = ChatAgent(system_message=system_message, model=self.model)

    def _get_system_prompt(self) -> str:
        return """You are a relevance evaluation agent for policy document analysis.

Evaluate whether the retrieved chunks provide sufficient, reliable evidence to answer the query.

Be STRICT: only mark "sufficient" if the chunks are directly relevant and trustworthy.
If chunks are tangential, vague, or from unrelated sections, recommend retry.

Respond in JSON:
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
    "recommendation": "sufficient" | "needs_more" | "try_expansion",
    "retry_query": "optional: suggest a refined query for retry"
}"""

    def evaluate(self, query: str, chunks: list[dict]) -> dict:
        """Evaluate the relevance and sufficiency of retrieved chunks."""
        chunks_text = ""
        for i, chunk in enumerate(chunks):
            source = chunk.get("source", chunk.get("metadata", {}).get("source", "Unknown"))
            content = chunk.get("content", "")
            chunks_text += f"\n--- Chunk {i} (Source: {source}) ---\n{content}\n"

        prompt = f"""Query: {query}

Retrieved Chunks:
{chunks_text}

Evaluate the relevance and sufficiency of these chunks for answering the query.
Provide scores and key points for each chunk, and an overall assessment."""

        response = self.agent.step(prompt)
        try:
            content = response.msg.content
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            return json.loads(content.strip())
        except Exception:
            return {
                "overall_sufficient": True,
                "sufficiency_score": 0.5,
                "chunks": [{"index": i, "relevance_score": 0.5, "sufficiency_score": 0.5, "key_points": []} for i in range(len(chunks))],
                "recommendation": "sufficient",
            }


class ScopeContextResolver:
    """Agent that resolves scope and exception context from policy documents."""


    def __init__(self, model: Any, api_key: str | None = None, model_platform: Any = None, base_url: str | None = None):
        self.model = _create_model(model, api_key, model_platform, base_url)
        system_message = BaseMessage(
            role_name="Scope & Context Resolver",
            role_type=RoleType.ASSISTANT,
            meta_dict=None,
            content=self._get_system_prompt(),
        )
        self.agent = ChatAgent(system_message=system_message, model=self.model)

    def _get_system_prompt(self) -> str:
        return """You are a context resolver for policy document analysis.

Your task is to navigate each chunk back to its original source document and find:
1. **Source Location**: Identify the module, chapter, and article the chunk belongs to
2. **Scope**: Find the scope of application at the SAME hierarchical level
3. **General Exceptions**: Find exceptions/exemptions at the SAME hierarchical level
4. **Related Context**: Adjacent articles or sections at the same level

Document hierarchy (from broad to specific):
- Module (e.g. "Chapter 3: Market Access")
  - Chapter/Section (e.g. "Section A: Tariffs")
    - Article (e.g. "Article 3.1: Most-Favoured-Nation Treatment")

For each chunk, identify its level and find scope/exceptions at THAT level.
Do NOT mix levels — if a chunk is an Article, find scope at Article level within the same Chapter.

Respond in JSON:
{
    "chunks_context": [
        {
            "chunk_index": 0,
            "source_location": {"module": "...", "chapter": "...", "article": "..."},
            "scope": "scope at same level",
            "exceptions": ["exception 1", "exception 2"],
            "related_at_same_level": ["related article/section refs"]
        }
    ],
    "enriched_context": "Summary combining all chunks' scope, exceptions, and context"
}"""

    def resolve(self, query: str, chunks: list[dict], relevance_result: dict) -> dict:
        """Resolve scope and context from validated chunks."""
        chunks_text = ""
        for i, chunk in enumerate(chunks):
            source = chunk.get("source", chunk.get("metadata", {}).get("source", "Unknown"))
            content = chunk.get("content", "")
            chunks_text += f"\n--- Chunk {i} (Source: {source}) ---\n{content}\n"

        prompt = f"""Query: {query}

Policy Document Excerpts:
{chunks_text}

Analyze these excerpts to identify the scope, exceptions, cross-references, and overall context.
Provide a comprehensive context resolution that will help answer the query accurately."""

        response = self.agent.step(prompt)
        try:
            content = response.msg.content
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            return json.loads(content.strip())
        except Exception:
            return {
                "scope": {"geographic": [], "temporal": "", "entities": []},
                "exceptions": [],
                "cross_references": [],
                "enriched_context": chunks_text,
            }


class JudgeAgent:
    """Individual judge agent that evaluates specific aspects of the policy analysis."""

    JUDGE_JSON_SCHEMA = """
Respond with valid JSON only (no markdown fences required, but allowed):
{
    "score": 0.0-1.0,
    "feedback": "detailed evaluation (put narrative here, not the issues list)",
    "issues": ["up to 5 concise issues, each under 240 characters"]
}"""

    JUDGE_PROMPTS = {
        "accuracy": """You are Judge Agent 1: Factual Accuracy Evaluator.
Evaluate whether the analysis is factually accurate based on the provided documents.
Score: 0-1 for factual accuracy.
Identify: Any factual errors, unsupported claims, or missing citations.""",

        "compliance": """You are Judge Agent 2: Policy Compliance Assessor.
Evaluate whether the analysis correctly interprets policy compliance requirements.
Score: 0-1 for compliance accuracy.
Identify: Compliance gaps, misinterpretations of requirements, or missing considerations.""",

        "completeness": """You are Judge Agent 3: Completeness Reviewer.
Evaluate whether the analysis covers all relevant aspects of the query.
Score: 0-1 for completeness.
Identify: Missing perspectives, overlooked edge cases, or incomplete coverage.""",

        "consistency": """You are Judge Agent 4: Consistency Reviewer.
Evaluate whether the analysis is internally consistent and coherent across sections.
Score: 0-1 for consistency.
Identify: Contradictions, conflicting claims, or logical gaps.""",

        "relevance": """You are Judge Agent 5: Relevance Reviewer.
Evaluate whether the analysis directly addresses the query with appropriate focus.
Score: 0-1 for relevance.
Identify: Off-topic content, missing key query aspects, or insufficient focus.""",
    }

    # Removed old __init__ with 'platform' argument
    def __init__(self, judge_type: str, model: Any, api_key: str | None = None, model_platform: Any = None, base_url: str | None = None):
        self.judge_type = judge_type
        self.model = _create_model(model, api_key, model_platform, base_url)
        system_message = BaseMessage(
            role_name=f"Judge Agent ({judge_type})",
            role_type=RoleType.ASSISTANT,
            meta_dict=None,
            content=self.JUDGE_PROMPTS.get(judge_type, self.JUDGE_PROMPTS["accuracy"]) + self.JUDGE_JSON_SCHEMA,
        )
        self.agent = ChatAgent(system_message=system_message, model=self.model)

    def evaluate(self, query: str, context: dict, scope_context: dict) -> dict:
        """Evaluate a specific aspect of the policy analysis."""
        prompt = f"""Query: {query}

Context from Documents:
{str(context)}

Scope & Context Resolution:
{str(scope_context)}

Evaluate the analysis based on your specific criteria.
Provide a score (0-1) and detailed feedback in the required JSON format."""

        response = self.agent.step(prompt)
        raw = response.msg.content or ""
        parsed = extract_json_from_llm(raw)
        if isinstance(parsed, dict):
            return normalize_judge_result(parsed, raw, self.judge_type)

        if parsed is not None:
            logger.warning("Judge %s returned non-object JSON: %s", self.judge_type, type(parsed).__name__)

        logger.debug("Judge %s using markdown fallback parsing", self.judge_type)
        return normalize_judge_result(None, raw, self.judge_type)


class ResultAgent:
    """Agent that aggregates judge metrics into final results with evidence."""


    def __init__(self, model: Any, api_key: str | None = None, model_platform: Any = None, base_url: str | None = None):
        self.model = _create_model(model, api_key, model_platform, base_url)
        system_message = BaseMessage(
            role_name="Result Aggregator",
            role_type=RoleType.ASSISTANT,
            meta_dict=None,
            content=self._get_system_prompt(),
        )
        self.agent = ChatAgent(system_message=system_message, model=self.model)

    def _get_system_prompt(self) -> str:
        return """You are a result aggregation agent for policy analysis.

Based on the judge evaluations and document context, output exactly 3 labels:

1. **Compliance Status**: "Compliant" | "Non-Compliant" | "Partial" | "Unclear"
2. **Risk Level**: "High" | "Medium" | "Low"
3. **Coverage**: "Complete" | "Partial" | "Insufficient"

Respond in JSON:
{
    "label_compliance": "Compliant|Non-Compliant|Partial|Unclear",
    "label_risk": "High|Medium|Low",
    "label_coverage": "Complete|Partial|Insufficient",
    "reasoning": "Brief 2-3 sentence explanation",
    "evidence": ["key evidence point 1", "key evidence point 2"],
    "citations": ["source citations if available"]
}"""

    def aggregate(self, query: str, judge_results: list[dict], context: dict) -> dict:
        """Aggregate judge results into final answer with evidence."""
        judges_text = ""
        for result in judge_results:
            judges_text += f"\n--- {result.get('judge_type', 'unknown')} ---\n"
            judges_text += json.dumps(result, indent=2, default=str) + "\n"

        prompt = f"""Query: {query}

Judge Agent Results:
{judges_text}

Original Context:
{str(context)}

Aggregate these judge evaluations into a final comprehensive answer with supporting evidence and citations."""

        response = self.agent.step(prompt)
        try:
            content = response.msg.content
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            return json.loads(content.strip())
        except Exception:
            logger.error(f"Error aggregating results: {traceback.format_exc()}")
            return {
                "overall_score": None,
                "metrics": {},
                "answer": response.msg.content,
                "evidence": [],
                "citations": [],
            }


class ValidationAgent:
    """Agent that performs peer review validation and confidence assessment."""


    def __init__(self, model: Any, api_key: str | None = None, model_platform: Any = None, base_url: str | None = None):
        self.model = _create_model(model, api_key, model_platform, base_url)
        system_message = BaseMessage(
            role_name="Validation Reviewer",
            role_type=RoleType.ASSISTANT,
            meta_dict=None,
            content=self._get_system_prompt(),
        )
        self.agent = ChatAgent(system_message=system_message, model=self.model)

    def _get_system_prompt(self) -> str:
        return """You are a validation and peer review agent for policy analysis.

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

    def validate(self, query: str, result: dict, evidence: list[dict]) -> dict:
        """Perform peer review validation on the result."""
        prompt = f"""Query: {query}

Result to Validate:
Answer: {result.get('answer', 'No answer provided')}
Overall Score: {result.get('overall_score', 0)}
Metrics: {result.get('metrics', {})}

Evidence:
{evidence}

Perform a thorough peer review of this analysis.
Assess confidence and identify any issues."""

        response = self.agent.step(prompt)
        try:
            content = response.msg.content
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            return json.loads(content.strip())
        except Exception:
            return {
                "validated": True,
                "confidence": result.get("overall_score", 0.5),
                "peer_review": {"strengths": [], "weaknesses": [], "recommendations": []},
                "final_answer": result.get("answer", ""),
                "confidence_notes": "Automated validation completed",
            }


class MultiAgentPipeline:
    """
    Multi-agent pipeline for policy document analysis.

    Orchestrates 5 stages:
    1. Retriever - Uses existing RAG pipeline
    2. Relevance Agent - Evaluate evidence sufficiency (loops back if insufficient)
    3. Context Resolver - Navigate to source for scope/exceptions
    4. Judge Agents (×3) - Parallel evaluation
    5. Result Agent - Output 3 labels
    """

    def __init__(self, rag_pipeline: RAGPipeline, api_key: str | None = None):
        self.rag_pipeline = rag_pipeline

        # Detect platform, API key, and base URL
        self.model_platform, detected_key, self.base_url = _get_model_and_platform()
        self.api_key = api_key or detected_key or ""

        # Get the default model type based on platform detection
        _, detected_model_type, _, _ = detect_platform_and_key()
        default_model = detected_model_type or ModelType.GLM_4_AIR

        # Initialize agents with the detected platform
        self.relevance_agent = RelevanceAgent(default_model, self.api_key, self.model_platform, self.base_url)
        self.resolver_agent = ScopeContextResolver(default_model, self.api_key, self.model_platform, self.base_url)
        self.judge_accuracy = JudgeAgent("accuracy", default_model, self.api_key, self.model_platform, self.base_url)
        self.judge_compliance = JudgeAgent("compliance", default_model, self.api_key, self.model_platform, self.base_url)
        self.judge_completeness = JudgeAgent("completeness", default_model, self.api_key, self.model_platform, self.base_url)
        self.result_agent = ResultAgent(default_model, self.api_key, self.model_platform, self.base_url)

    def _get_api_key(self) -> str:
        return os.getenv("MINIMAX_API_KEY") or os.getenv("OPENAI_API_KEY") or os.getenv("ZHIPU_API_KEY") or os.getenv("GOOGLE_API_KEY", "")

    def _resolve_model(self, stage_id: str, global_model: str | None, stage_models: dict[str, str] | None) -> str:
        """Resolve the model to use for a given stage."""
        # First check stage-specific override
        if stage_models and stage_id in stage_models:
            return stage_models[stage_id]
        # Then check global model
        if global_model:
            return global_model
        # Default to env model or MINIMAX_M2_7
        return os.getenv("MINIMAX_MODEL", "MINIMAX_M2_7")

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
        # Relevance retry config
        max_retrieval_retries: int = 3,
        # Run tracking (optional - for step-by-step status)
        run_id: str | None = None,
        db_id: str | None = None,
    ) -> dict[str, Any]:
        """
        Run the multi-agent pipeline (5 stages).

        Returns results from all stages with timing and status information.
        """
        from schema_to_workforce.backend.deps import update_step_status, complete_workflow_run, fail_workflow_run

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
            # ── Stage 1: Retriever ──────────────────────────────────────
            stage_start = time.perf_counter()
            _track_step(1, "running")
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

            retrieved_results = self.rag_pipeline.query(query, **query_kwargs)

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
                # No results — skip everything
                for stage_name in ["relevance", "resolver", "judges", "result"]:
                    results["stages"][stage_name] = {"status": "skipped", "output": {"reason": "No results"}}
                for step_num in [2, 3, 4, 5]:
                    _track_step(step_num, "skipped")
                results["elapsed_seconds"] = round(time.perf_counter() - total_start, 4)
                if run_id:
                    complete_workflow_run(run_id, results)
                return results

            # ── Stage 2: Relevance Agent (with retry loop) ──────────────
            stage_start = time.perf_counter()
            _track_step(2, "running")
            relevance_model = self._resolve_model("relevance", global_model, stage_models)
            relevance_agent = RelevanceAgent(relevance_model, None, None)
            relevance_result = relevance_agent.evaluate(query, retrieved_results)

            # Retry loop: if relevance says not sufficient, re-retrieve with adjusted params
            retrieval_attempts = 1
            current_results = retrieved_results
            current_query = query
            current_top_k = top_k
            current_alpha = hybrid_alpha

            while (
                retrieval_attempts < max_retrieval_retries
                and relevance_result.get("recommendation") in ("needs_more", "try_expansion")
                and not relevance_result.get("overall_sufficient", True)
            ):
                retrieval_attempts += 1
                logger.info(
                    "Relevance insufficient (attempt %d/%d, score %.2f), retrying retrieval…",
                    retrieval_attempts, max_retrieval_retries,
                    relevance_result.get("sufficiency_score", 0),
                )

                # Adjust retrieval parameters for retry
                current_top_k = min(current_top_k * 2, 20)
                current_alpha = 1.0 - current_alpha  # Flip search bias

                # Use suggested query if provided
                retry_query = relevance_result.get("retry_query", current_query)
                if retry_query and retry_query.strip():
                    current_query = retry_query

                # Re-retrieve
                retry_kwargs = {
                    "top_k": current_top_k,
                    "method": method,
                }
                if isinstance(self.rag_pipeline, EnhancedRAGPipeline):
                    retry_kwargs["bypass_cache"] = True
                    retry_kwargs["hybrid_alpha"] = current_alpha
                    if use_query_expansion is not None:
                        retry_kwargs["use_expansion"] = True  # Force expansion on retry

                current_results = self.rag_pipeline.query(current_query, **retry_kwargs)
                if score_threshold > 0:
                    current_results = [
                        r for r in current_results
                        if r.get("combined_score", r.get("score", 0)) >= score_threshold
                    ]

                # Merge with previous results (deduplicate by content)
                existing_contents = {r.get("content", "") for r in retrieved_results}
                for r in current_results:
                    if r.get("content", "") not in existing_contents:
                        retrieved_results.append(r)
                        existing_contents.add(r.get("content", ""))

                # Re-evaluate relevance
                relevance_result = relevance_agent.evaluate(query, retrieved_results)

            # Update retriever output with final merged results
            results["stages"]["retriever"]["output"]["num_results"] = len(retrieved_results)
            results["stages"]["retriever"]["output"]["results"] = retrieved_results
            results["stages"]["retriever"]["output"]["retrieval_attempts"] = retrieval_attempts

            relevance_elapsed = round(time.perf_counter() - stage_start, 4)
            results["stages"]["relevance"] = {
                "status": "done",
                "elapsed_seconds": relevance_elapsed,
                "output": {**relevance_result, "retrieval_attempts": retrieval_attempts},
                "model": relevance_model,
            }
            _track_step(2, "done", relevance_elapsed, {**relevance_result, "_model": relevance_model, "retrieval_attempts": retrieval_attempts})

            # ── Stage 3: Context Resolver ───────────────────────────────
            stage_start = time.perf_counter()
            _track_step(3, "running")
            # Use only relevant chunks
            relevant_chunks = []
            for chunk_info in relevance_result.get("chunks", []):
                idx = chunk_info.get("index", 0)
                if idx < len(retrieved_results) and chunk_info.get("relevance_score", 0) > 0.3:
                    relevant_chunks.append(retrieved_results[idx])

            if not relevant_chunks:
                relevant_chunks = retrieved_results[:top_k]

            resolver_model = self._resolve_model("resolver", global_model, stage_models)
            resolver_agent = ScopeContextResolver(resolver_model, None, None)
            resolver_result = resolver_agent.resolve(query, relevant_chunks, relevance_result)
            resolver_elapsed = round(time.perf_counter() - stage_start, 4)
            results["stages"]["resolver"] = {
                "status": "done",
                "elapsed_seconds": resolver_elapsed,
                "output": resolver_result,
                "model": resolver_model,
            }
            _track_step(3, "done", resolver_elapsed, {**resolver_result, "_model": resolver_model})

            # ── Stage 4: Judge Agents ───────────────────────────────────
            stage_start = time.perf_counter()
            _track_step(4, "running")
            judge_context = {
                "chunks": relevant_chunks,
                "relevance": relevance_result,
                "resolver": resolver_result,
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
                judge_agent = JudgeAgent(judge_type, judge_model, None, None)
                judge_result = judge_agent.evaluate(query, judge_context, resolver_result)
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
            _track_step(4, "done", judges_elapsed, {
                "output": judge_results,
                "models": judge_models_used,
                "num_judges": num_judges,
            })

            # ── Stage 5: Result Agent (3 labels) ────────────────────────
            stage_start = time.perf_counter()
            _track_step(5, "running")
            result_model = self._resolve_model("result", global_model, stage_models)
            result_agent = ResultAgent(result_model, None, None)
            result_data = result_agent.aggregate(query, judge_results, judge_context)
            result_elapsed = round(time.perf_counter() - stage_start, 4)
            results["stages"]["result"] = {
                "status": "done",
                "elapsed_seconds": result_elapsed,
                "output": result_data,
                "model": result_model,
            }
            _track_step(5, "done", result_elapsed, {**result_data, "_model": result_model})

            # ── Final result ────────────────────────────────────────────
            results["success"] = True
            results["final_answer"] = result_data.get("reasoning", "")
            results["labels"] = {
                "compliance": result_data.get("label_compliance", "Unclear"),
                "risk": result_data.get("label_risk", "Medium"),
                "coverage": result_data.get("label_coverage", "Partial"),
            }
            results["evidence"] = result_data.get("evidence", [])
            results["citations"] = result_data.get("citations", [])
            results["metadata"] = {
                "global_model": global_model or self._resolve_model("default", global_model, stage_models),
                "stage_models": stage_models or {},
                "num_judges": num_judges,
                "retrieval_attempts": retrieval_attempts,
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
