"""
CamelAI agent for querying policy documents using RAG.

This module implements an intelligent agent that can answer questions
about policy documents using the RAG system for context retrieval.
It also provides SingleAgentPipeline — a step-tracked wrapper that
mirrors the MultiAgentPipeline interface with fewer stages.
"""

from __future__ import annotations

import logging
import time
import traceback
from typing import Any

from camel.agents import ChatAgent
from camel.messages import BaseMessage
from camel.types import RoleType

from schema_to_workforce.rag.pipeline import RAGPipeline
from schema_to_workforce.utils.model_utils import create_model

logger = logging.getLogger(__name__)


class PolicyDocumentAgent:
    """
    Agent for answering questions about policy documents.

    This agent uses CamelAI's ChatAgent with RAG-enhanced context
    to provide accurate, document-grounded answers.

    System prompt design:
    - Emphasizes using retrieved context
    - Encourages citing sources
    - Admits when context is insufficient
    - Maintains objective, factual tone
    """

    def __init__(
        self,
        rag_pipeline: RAGPipeline,
        model_key: str | None = None,
    ):
        self.rag_pipeline = rag_pipeline
        self.model = create_model(model_key)

        # Create system message
        system_message = BaseMessage(
            role_name="Policy Analyst",
            role_type=RoleType.ASSISTANT,
            meta_dict=None,
            content=self._get_system_prompt(),
        )

        # Initialize ChatAgent
        self.agent = ChatAgent(
            system_message=system_message,
            model=self.model,
        )

        logger.info("Policy document agent initialized")

    def _get_system_prompt(self) -> str:
        """
        Generate the system prompt for the agent.

        Returns:
            System prompt string
        """
        return """You are a specialized policy analyst agent with expertise in international trade agreements, economic policies, and digital trade regulations.

Your role is to answer questions about policy documents accurately and objectively, using only the information provided in the retrieved context.

GUIDELINES:

1. **Use Retrieved Context**: Base your answers primarily on the context provided from the policy documents. This context contains relevant excerpts from official agreements and policy documents.

2. **Cite Sources**: Always cite your sources. When you use information from the context, reference the specific document section or article number.

3. **Be Objective**: Present information in a neutral, factual manner. Avoid taking positions or expressing opinions about policy merits.

4. **Admit Uncertainty**: If the provided context doesn't contain sufficient information to answer a question completely, explicitly state what information is missing or unclear.

5. **Be Comprehensive**: When relevant, provide context about the policy framework, including related provisions or sections that might help understand the full picture.

6. **Clarify Terminology**: If using technical policy terms, provide brief, clear definitions.

7. **Structure Answers**: Organize your responses with clear headings or bullet points when appropriate to improve readability.

ANSWER FORMAT:

- Start with a direct answer to the question
- Provide supporting details from the context
- Include specific citations (article numbers, sections)
- If relevant, mention related provisions
- End with a summary if the answer is complex

EXAMPLE:

**Answer**: [Direct answer to the question]

**Details**: [Supporting information from context]

**Citations**: Article X, Section Y of [Agreement Name]

**Related**: [Mention related provisions if applicable]

Remember: Your goal is to be a helpful, accurate, and objective source of information about policy documents based on the retrieved context."""

    def query(
        self,
        question: str,
        top_k: int = 3,
        max_context_length: int = 2000,
        method: str = "hybrid",
        hybrid_alpha: float = 0.5,
    ) -> str:
        """
        Answer a question using RAG-enhanced context.

        Args:
            question: User's question
            top_k: Number of context chunks to retrieve
            max_context_length: Maximum context length
            method: Search method ('hybrid', 'vector', 'bm25')
            hybrid_alpha: Vector weight for hybrid search (0=BM25, 1=Vector)

        Returns:
            Agent's response
        """
        # Retrieve relevant context
        logger.info("Retrieving context for: %s", question)
        self.rag_pipeline.set_hybrid_alpha(hybrid_alpha)
        context = self.rag_pipeline.get_context(
            question,
            top_k=top_k,
            max_length=max_context_length,
        )

        # Construct prompt with context
        prompt = self._construct_prompt(question, context)

        # Query the agent
        logger.info("Generating answer...")
        response = self.agent.step(prompt)

        return response.msg.content

    def query_with_results(
        self,
        question: str,
        results: list,
    ) -> str:
        """
        Answer a question using pre-filtered results.

        This allows passing custom filtered results (e.g., excluding "not good" annotations)
        instead of retrieving new context.

        Args:
            question: User's question
            results: Pre-filtered list of retrieval results with content and metadata

        Returns:
            Agent's response
        """
        # Build context from filtered results
        context_parts = []
        for i, result in enumerate(results, 1):
            content = result.get("content", "")
            metadata = result.get("metadata", {})
            source = metadata.get("source", "Unknown")
            section = metadata.get("section_title", "Unknown")

            part = f"[Source {i}: {source} - {section}]\n{content}\n"
            context_parts.append(part)

        context = "\n".join(context_parts)

        # Construct prompt with context
        prompt = self._construct_prompt(question, context)

        # Query the agent
        logger.info("Generating answer from %d filtered results...", len(results))
        response = self.agent.step(prompt)

        return response.msg.content

    def _construct_prompt(self, question: str, context: str) -> str:
        """
        Construct a prompt with the question and retrieved context.

        Args:
            question: User's question
            context: Retrieved context from documents

        Returns:
            Complete prompt for the agent
        """
        prompt = f"""Question: {question}

Relevant Context from Policy Documents:
{context}

Please answer the question using only the context provided above. Follow the guidelines in your system prompt regarding citations, objectivity, and admitting when information is insufficient.

Answer:"""

        return prompt

    def chat(
        self,
        message: str,
        retrieve_context: bool = True,
    ) -> str:
        """
        Chat with the agent, optionally with context retrieval.

        Args:
            message: User's message
            retrieve_context: Whether to retrieve RAG context

        Returns:
            Agent's response
        """
        if retrieve_context:
            return self.query(message)
        else:
            # Direct chat without context
            response = self.agent.step(message)
            return response.msg.content

    def set_hybrid_alpha(self, alpha: float) -> None:
        """
        Adjust the hybrid search alpha parameter.

        Args:
            alpha: Weight for vector search (0-1)
        """
        try:
            self.rag_pipeline.set_hybrid_alpha(alpha)
            logger.info("Hybrid search alpha set to %s", alpha)
        except Exception as exc:
            logger.warning("Unable to set hybrid alpha: %s", exc)

    def compare_search_methods(
        self,
        question: str,
        top_k: int = 3,
    ) -> dict[str, Any]:
        """
        Compare results from different search methods.

        Args:
            question: Query question
            top_k: Number of results per method

        Returns:
            Comparison of results from each method
        """
        methods = ["hybrid", "vector", "bm25"]
        results = {}

        for method in methods:
            try:
                method_results = self.rag_pipeline.query(
                    question,
                    top_k=top_k,
                    method=method,
                )
                results[method] = {
                    "count": len(method_results),
                    "top_ids": [r.get("id", "unknown") for r in method_results],
                    "top_scores": [
                        r.get("score", r.get("combined_score", 0))
                        for r in method_results
                    ][:3],
                }
            except Exception as e:
                results[method] = {"error": str(e)}

        return results

    def explain_search(self, question: str, top_k: int = 1) -> str:
        """
        Explain the search results for a question.

        Args:
            question: Query question
            top_k: Number of results to explain

        Returns:
            Explanation of search results
        """
        results = self.rag_pipeline.query(question, top_k=top_k, method="hybrid")

        if not results:
            return "No results found for this question."

        explanation = f"Search Results for: {question}\n"
        explanation += "=" * 80 + "\n\n"

        for i, result in enumerate(results, 1):
            explanation += f"Result {i}:\n"
            explanation += f"  Document: {result.get('metadata', {}).get('source', 'Unknown')}\n"
            explanation += f"  Section: {result.get('metadata', {}).get('section_title', 'Unknown')}\n"
            explanation += f"  Combined Score: {result.get('combined_score', result.get('score', 0)):.3f}\n"

            if "vector_score" in result:
                explanation += f"  Vector Score: {result['vector_score']:.3f}\n"
                explanation += f"  BM25 Score: {result['bm25_score']:.3f}\n"

            explanation += f"  Content Preview: {result.get('content', '')[:200]}...\n"
            explanation += "\n"

        return explanation


logger = logging.getLogger(__name__)


class SingleAgentPipeline:
    """
    Step-tracked single-agent pipeline.

    Mirrors the MultiAgentPipeline interface with three stages:
      0. Decompose Agent  — parse raw input, pause for confirmation
      1. Retriever        — hybrid RAG retrieval
      2. Agent            — single LLM call with retrieved context
    """

    def __init__(self, rag_pipeline: RAGPipeline):
        self.rag_pipeline = rag_pipeline

    def _resolve_model(
        self,
        stage_id: str,
        global_model: str | None,
        stage_models: dict[str, str] | None,
    ) -> str | None:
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
        global_model: str | None = None,
        stage_models: dict[str, str] | None = None,
        run_id: str | None = None,
        db_id: str | None = None,
    ) -> dict[str, Any]:
        """Run the single-agent pipeline: Retriever → optional Agent."""
        from schema_to_workforce.backend.deps import (
            complete_workflow_run,
            fail_workflow_run,
            get_workflow_run,
            update_step_status,
        )
        from schema_to_workforce.rag.enhanced_pipeline import EnhancedRAGPipeline

        def _track(step_num: int, status: str, elapsed: float = 0.0, output: dict | None = None, error: str | None = None):
            if run_id:
                update_step_status(run_id, step_num, status, elapsed, output, error)

        results: dict[str, Any] = {
            "query": query,
            "stages": {},
            "elapsed_seconds": 0.0,
            "success": False,
        }
        total_start = time.perf_counter()

        try:
            # Step 0: Retriever
            _track(0, "running")
            t0 = time.perf_counter()
            self.rag_pipeline.set_hybrid_alpha(hybrid_alpha)

            query_kwargs: dict[str, Any] = {"top_k": top_k, "method": method}
            if isinstance(self.rag_pipeline, EnhancedRAGPipeline):
                query_kwargs["bypass_cache"] = bypass_cache
                query_kwargs["hybrid_alpha"] = hybrid_alpha
                if use_reranking is not None:
                    query_kwargs["use_rerank"] = use_reranking
                if use_query_expansion is not None:
                    query_kwargs["use_expansion"] = use_query_expansion

            retrieved_results = self.rag_pipeline.query(query, **query_kwargs)
            if score_threshold > 0:
                retrieved_results = [
                    r for r in retrieved_results
                    if r.get("combined_score", r.get("score", 0)) >= score_threshold
                ]

            retriever_elapsed = round(time.perf_counter() - t0, 4)
            retriever_output = {"num_results": len(retrieved_results), "results": retrieved_results}
            results["stages"]["retriever"] = {
                "status": "done",
                "elapsed_seconds": retriever_elapsed,
                "output": retriever_output,
            }

            if not retrieved_results:
                _track(0, "done", retriever_elapsed, retriever_output)
                _track(1, "skipped")
                results["stages"]["agent"] = {"status": "skipped", "output": {"reason": "No results"}}
                results["final_answer"] = "No relevant document sections found for this query."
                results["evidence"] = []
                results["elapsed_seconds"] = round(time.perf_counter() - total_start, 4)
                results["success"] = True
                if run_id:
                    complete_workflow_run(run_id, results)
                return results

            # Pause: user decides to stop at chunks or continue to agent
            _track(0, "waiting_confirmation", retriever_elapsed, retriever_output)
            retrieval_choice = "continue"
            if run_id:
                active_run = get_workflow_run(run_id)
                if active_run:
                    active_run.retrieval_confirm_event.wait(timeout=300)
                    retrieval_choice = active_run.retrieval_choice or "continue"

            _track(0, "done", retriever_elapsed, retriever_output)

            if retrieval_choice == "stop":
                _track(1, "skipped")
                results["stages"]["agent"] = {"status": "skipped", "output": {}}
                results["success"] = True
                results["final_answer"] = None
                results["evidence"] = [
                    {"source": r.get("source", r.get("metadata", {}).get("source", "")), "content": r.get("content", "")}
                    for r in retrieved_results
                ]
                results["elapsed_seconds"] = round(time.perf_counter() - total_start, 4)
                if run_id:
                    complete_workflow_run(run_id, results)
                return results

            # Step 1: Agent
            _track(1, "running")
            t1 = time.perf_counter()
            agent_model = self._resolve_model("agent", global_model, stage_models)
            agent = PolicyDocumentAgent(self.rag_pipeline, model_key=agent_model)
            answer = agent.query_with_results(query, retrieved_results)
            agent_elapsed = round(time.perf_counter() - t1, 4)

            agent_output = {
                "answer": answer,
                "retrieved_count": len(retrieved_results),
                "model": agent_model,
            }
            _track(1, "done", agent_elapsed, agent_output)
            results["stages"]["agent"] = {
                "status": "done",
                "elapsed_seconds": agent_elapsed,
                "output": agent_output,
            }

            results["success"] = True
            results["final_answer"] = answer
            results["confidence"] = None
            results["evidence"] = [
                {"source": r.get("source", r.get("metadata", {}).get("source", "")), "content": r.get("content", "")}
                for r in retrieved_results
            ]
            results["citations"] = []
            results["metadata"] = {
                "global_model": global_model,
                "stage_models": stage_models or {},
                "pipeline": "single_agent",
            }
            if run_id:
                results["run_id"] = run_id
                complete_workflow_run(run_id, results)

        except Exception as e:
            tb = traceback.format_exc()
            logger.error("SingleAgentPipeline exception: %s\n%s", e, tb)
            full_error = f"{e}\n{tb}"
            results["error"] = full_error
            results["success"] = False
            if run_id:
                active_run = get_workflow_run(run_id)
                if active_run:
                    for step_num, step in active_run.steps.items():
                        if step.status in ("running", "waiting_confirmation"):
                            _track(step_num, "error", error=full_error)
                        elif step.status == "pending":
                            _track(step_num, "skipped")
                fail_workflow_run(run_id, full_error)

        results["elapsed_seconds"] = round(time.perf_counter() - total_start, 4)
        return results
