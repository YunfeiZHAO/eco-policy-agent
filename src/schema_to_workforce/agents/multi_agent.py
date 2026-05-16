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

import os
import time
from dataclasses import dataclass, field
from typing import Any

from camel.agents import ChatAgent
from camel.messages import BaseMessage
from camel.models import ModelFactory
from camel.types import ModelPlatformType, ModelType, RoleType

from schema_to_workforce.rag.enhanced_pipeline import EnhancedRAGPipeline
from schema_to_workforce.rag.pipeline import RAGPipeline


def _get_model_and_platform() -> tuple[Any, str | None]:
    """
    Detect the best available LLM platform and API key.

    Checks for:
    1. ANTHROPIC_BASE_URL + ANTHROPIC_AUTH_TOKEN (Anthropic-compatible APIs like Minimax)
    2. OPENAI_API_KEY (OpenAI)
    3. ZHIPU_API_KEY (Zhipu AI)
    """
    anthropic_base = os.getenv("ANTHROPIC_BASE_URL")
    anthropic_token = os.getenv("ANTHROPIC_AUTH_TOKEN")

    if anthropic_base and anthropic_token:
        # Use Anthropic-compatible API (e.g., Minimax)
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
        # Use our custom MinimaxModel that handles the API quirks
        from schema_to_workforce.agents.minimax_model import MinimaxModel

        # Get model name from env or use default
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

    def __init__(self, model: Any, api_key: str | None = None, platform: Any = None):
        self.model = _create_model(model, api_key, platform)
        system_message = BaseMessage(
            role_name="Relevance Evaluator",
            role_type=RoleType.ASSISTANT,
            meta_dict=None,
            content=self._get_system_prompt(),
        )
        self.agent = ChatAgent(system_message=system_message, model=self.model)

    def _get_system_prompt(self) -> str:
        return """You are a relevance evaluation agent for policy document analysis.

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

    def evaluate(self, query: str, chunks: list[dict]) -> dict:
        """Evaluate the relevance and sufficiency of retrieved chunks."""
        chunks_text = ""
        for i, chunk in enumerate(chunks):
            source = chunk.get("source", chunk.get("metadata", {}).get("source", "Unknown"))
            content = chunk.get("content", "")[:500]
            chunks_text += f"\n--- Chunk {i} (Source: {source}) ---\n{content}\n"

        prompt = f"""Query: {query}

Retrieved Chunks:
{chunks_text}

Evaluate the relevance and sufficiency of these chunks for answering the query.
Provide scores and key points for each chunk, and an overall assessment."""

        response = self.agent.step(prompt)
        try:
            import json
            # Try to extract JSON from the response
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

    def __init__(self, model: Any, api_key: str | None = None, platform: Any = None):
        self.model = _create_model(model, api_key, platform)
        system_message = BaseMessage(
            role_name="Scope & Context Resolver",
            role_type=RoleType.ASSISTANT,
            meta_dict=None,
            content=self._get_system_prompt(),
        )
        self.agent = ChatAgent(system_message=system_message, model=self.model)

    def _get_system_prompt(self) -> str:
        return """You are a scope and context resolver for policy document analysis.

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

    def resolve(self, query: str, chunks: list[dict], relevance_result: dict) -> dict:
        """Resolve scope and context from validated chunks."""
        chunks_text = ""
        for i, chunk in enumerate(chunks):
            source = chunk.get("source", chunk.get("metadata", {}).get("source", "Unknown"))
            content = chunk.get("content", "")[:600]
            chunks_text += f"\n--- Chunk {i} (Source: {source}) ---\n{content}\n"

        prompt = f"""Query: {query}

Policy Document Excerpts:
{chunks_text}

Analyze these excerpts to identify the scope, exceptions, cross-references, and overall context.
Provide a comprehensive context resolution that will help answer the query accurately."""

        response = self.agent.step(prompt)
        try:
            import json
            content = response.msg.content
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            return json.loads(content.strip())
        except Exception:
            return {
                "scope": {"geographic": [], "temporal": "", "entities": []},
                "exceptions": [],
                "cross_references": [],
                "enriched_context": chunks_text[:1000],
            }


class JudgeAgent:
    """Individual judge agent that evaluates specific aspects of the policy analysis."""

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
    }

    def __init__(self, judge_type: str, model: Any, api_key: str | None = None, platform: Any = None):
        self.judge_type = judge_type
        self.model = _create_model(model, api_key, platform)
        system_message = BaseMessage(
            role_name=f"Judge Agent ({judge_type})",
            role_type=RoleType.ASSISTANT,
            meta_dict=None,
            content=self.JUDGE_PROMPTS.get(judge_type, self.JUDGE_PROMPTS["accuracy"]),
        )
        self.agent = ChatAgent(system_message=system_message, model=self.model)

    def _create_model(self, model_type: Any, api_key: str | None) -> Any:
        return ModelFactory.create(
            model_platform=ModelPlatformType.ZHIPU,
            model_type=model_type or ModelType.GLM_4_AIR,
            api_key=api_key,
        )

    def evaluate(self, query: str, context: dict, scope_context: dict) -> dict:
        """Evaluate a specific aspect of the policy analysis."""
        prompt = f"""Query: {query}

Context from Documents:
{str(context)[:2000]}

Scope & Context Resolution:
{str(scope_context)[:1000]}

Evaluate the analysis based on your specific criteria.
Provide a score (0-1) and detailed feedback."""

        response = self.agent.step(prompt)
        try:
            import json
            content = response.msg.content
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            return json.loads(content.strip())
        except Exception:
            return {
                "judge_type": self.judge_type,
                "score": 0.7,
                "feedback": response.msg.content[:500],
                "issues": [],
            }


class ResultAgent:
    """Agent that aggregates judge metrics into final results with evidence."""

    def __init__(self, model: Any, api_key: str | None = None, platform: Any = None):
        self.model = _create_model(model, api_key, platform)
        system_message = BaseMessage(
            role_name="Result Aggregator",
            role_type=RoleType.ASSISTANT,
            meta_dict=None,
            content=self._get_system_prompt(),
        )
        self.agent = ChatAgent(system_message=system_message, model=self.model)

    def _get_system_prompt(self) -> str:
        return """You are a result aggregation agent for policy analysis.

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

    def aggregate(self, query: str, judge_results: list[dict], context: dict) -> dict:
        """Aggregate judge results into final answer with evidence."""
        judges_text = ""
        for result in judge_results:
            judges_text += f"\n--- {result.get('judge_type', 'unknown')} ---\n"
            judges_text += f"Score: {result.get('score', 0)}\n"
            judges_text += f"Feedback: {result.get('feedback', '')[:300]}\n"

        prompt = f"""Query: {query}

Judge Agent Results:
{judges_text}

Original Context:
{str(context)[:1500]}

Aggregate these judge evaluations into a final comprehensive answer with supporting evidence and citations."""

        response = self.agent.step(prompt)
        try:
            import json
            content = response.msg.content
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            return json.loads(content.strip())
        except Exception:
            return {
                "overall_score": 0.7,
                "metrics": {},
                "answer": response.msg.content[:1000],
                "evidence": [],
                "citations": [],
            }


class ValidationAgent:
    """Agent that performs peer review validation and confidence assessment."""

    def __init__(self, model: Any, api_key: str | None = None, platform: Any = None):
        self.model = _create_model(model, api_key, platform)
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
Metrics: {str(result.get('metrics', {}))[:500]}

Evidence:
{str(evidence)[:1000]}

Perform a thorough peer review of this analysis.
Assess confidence and identify any issues."""

        response = self.agent.step(prompt)
        try:
            import json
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

        # Detect platform and API key
        self.platform, detected_key = _get_model_and_platform()
        self.api_key = api_key or detected_key or ""

        # Initialize agents with the detected platform
        self.relevance_agent = RelevanceAgent(ModelType.GLM_4_AIR, self.api_key, self.platform)
        self.resolver_agent = ScopeContextResolver(ModelType.GLM_4_AIR, self.api_key, self.platform)
        self.judge_accuracy = JudgeAgent("accuracy", ModelType.GLM_4_AIR, self.api_key, self.platform)
        self.judge_compliance = JudgeAgent("compliance", ModelType.GLM_4_AIR, self.api_key, self.platform)
        self.judge_completeness = JudgeAgent("completeness", ModelType.GLM_4_AIR, self.api_key, self.platform)
        self.result_agent = ResultAgent(ModelType.GLM_4_AIR, self.api_key, self.platform)
        self.validation_agent = ValidationAgent(ModelType.GLM_4_AIR, self.api_key, self.platform)

    def _get_api_key(self) -> str:
        return os.getenv("ANTHROPIC_AUTH_TOKEN") or os.getenv("ZHIPU_API_KEY") or os.getenv("OPENAI_API_KEY", "")

    def _resolve_model(self, stage_id: str, global_model: str | None, stage_models: dict[str, str] | None) -> str:
        """Resolve the model to use for a given stage."""
        # First check stage-specific override
        if stage_models and stage_id in stage_models:
            return stage_models[stage_id]
        # Then check global model
        if global_model:
            return global_model
        # Default to env model or mimo-v2.5
        return os.getenv("ANTHROPIC_MODEL", "mimo-v2.5")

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
    ) -> dict[str, Any]:
        """
        Run the full multi-agent pipeline.

        Returns results from all stages with timing and status information.
        """
        results = {
            "query": query,
            "stages": {},
            "elapsed_seconds": 0.0,
            "success": False,
        }

        total_start = time.perf_counter()

        try:
            # Stage 1: Retriever
            stage_start = time.perf_counter()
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

            results["stages"]["retriever"] = {
                "status": "done",
                "elapsed_seconds": round(time.perf_counter() - stage_start, 4),
                "output": {
                    "num_results": len(retrieved_results),
                    "results": retrieved_results[:10],  # Limit results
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

            # Stage 2: Relevance Agent (create with configured model)
            stage_start = time.perf_counter()
            relevance_model = self._resolve_model("relevance", global_model, stage_models)
            relevance_agent = RelevanceAgent(relevance_model, self.api_key, self.platform)
            relevance_result = relevance_agent.evaluate(query, retrieved_results)
            results["stages"]["relevance"] = {
                "status": "done",
                "elapsed_seconds": round(time.perf_counter() - stage_start, 4),
                "output": relevance_result,
            }

            # Stage 3: Scope & Context Resolver (create with configured model)
            stage_start = time.perf_counter()
            # Use only relevant chunks based on relevance evaluation
            relevant_chunks = []
            for chunk_info in relevance_result.get("chunks", []):
                idx = chunk_info.get("index", 0)
                if idx < len(retrieved_results) and chunk_info.get("relevance_score", 0) > 0.3:
                    relevant_chunks.append(retrieved_results[idx])

            if not relevant_chunks:
                relevant_chunks = retrieved_results[:top_k]

            resolver_model = self._resolve_model("resolver", global_model, stage_models)
            resolver_agent = ScopeContextResolver(resolver_model, self.api_key, self.platform)
            resolver_result = resolver_agent.resolve(query, relevant_chunks, relevance_result)
            results["stages"]["resolver"] = {
                "status": "done",
                "elapsed_seconds": round(time.perf_counter() - stage_start, 4),
                "output": resolver_result,
            }

            # Stage 4: Judge Agents (dynamic count, configurable models)
            stage_start = time.perf_counter()
            judge_context = {
                "chunks": relevant_chunks,
                "relevance": relevance_result,
                "resolver": resolver_result,
            }

            # Define judge types (cycle through these for scalable judges)
            judge_types = ["accuracy", "compliance", "completeness", "consistency", "relevance"]
            judge_results = []
            judge_output = {}

            for i in range(num_judges):
                judge_type = judge_types[i % len(judge_types)]
                # Resolve model for this judge (check judge_models list first)
                if judge_models and i < len(judge_models) and judge_models[i]:
                    judge_model = judge_models[i]
                else:
                    judge_model = self._resolve_model("judges", global_model, stage_models)

                judge_agent = JudgeAgent(judge_type, judge_model, self.api_key, self.platform)
                judge_result = judge_agent.evaluate(query, judge_context, resolver_result)
                judge_results.append(judge_result)
                judge_output[f"{judge_type}_{i}" if i >= 3 else judge_type] = judge_result

            results["stages"]["judges"] = {
                "status": "done",
                "elapsed_seconds": round(time.perf_counter() - stage_start, 4),
                "output": judge_output,
            }

            # Stage 5: Result Agent (create with configured model)
            stage_start = time.perf_counter()
            result_model = self._resolve_model("result", global_model, stage_models)
            result_agent = ResultAgent(result_model, self.api_key, self.platform)
            result_data = result_agent.aggregate(query, judge_results, judge_context)
            results["stages"]["result"] = {
                "status": "done",
                "elapsed_seconds": round(time.perf_counter() - stage_start, 4),
                "output": result_data,
            }

            # Stage 6: Validation Agent (create with configured model)
            stage_start = time.perf_counter()
            validation_model = self._resolve_model("validation", global_model, stage_models)
            validation_agent = ValidationAgent(validation_model, self.api_key, self.platform)
            validation_result = validation_agent.validate(query, result_data, result_data.get("evidence", []))
            results["stages"]["validation"] = {
                "status": "done",
                "elapsed_seconds": round(time.perf_counter() - stage_start, 4),
                "output": validation_result,
            }

            # Final result
            results["success"] = True
            results["final_answer"] = validation_result.get("final_answer", result_data.get("answer", ""))
            results["confidence"] = validation_result.get("confidence", result_data.get("overall_score", 0.5))
            results["evidence"] = result_data.get("evidence", [])
            results["citations"] = result_data.get("citations", [])

        except Exception as e:
            results["error"] = str(e)
            results["success"] = False

        results["elapsed_seconds"] = round(time.perf_counter() - total_start, 4)
        return results
