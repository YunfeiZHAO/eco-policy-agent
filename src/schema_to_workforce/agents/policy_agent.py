"""
CamelAI agent for querying policy documents using RAG.

This module implements an intelligent agent that can answer questions
about policy documents using the RAG system for context retrieval.
"""

from typing import Any
import os

from camel.agents import ChatAgent
from camel.messages import BaseMessage
from camel.models import ModelFactory
from camel.types import ModelType, RoleType, ModelPlatformType

from schema_to_workforce.rag.pipeline import RAGPipeline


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
        model_type: ModelType = ModelType.MINIMAX_M2_7,
        model_platform: ModelPlatformType = ModelPlatformType.OPENAI_COMPATIBLE_MODEL,
        api_key: str | None = None,
        base_url: str | None = None,
    ):
        """
        Initialize the policy document agent.

        Args:
            rag_pipeline: RAG pipeline for context retrieval
            model_type: CamelAI model type to use (default: MINIMAX_M2_7)
            model_platform: Model platform type (default: OPENAI_COMPATIBLE_MODEL for MiniMax)
            api_key: API key for the model (optional, reads from env if not provided)
            base_url: Custom base URL for OpenAI-compatible endpoints
        """
        self.rag_pipeline = rag_pipeline
        self.model_type = model_type
        self.model_platform = model_platform

        # Get API key
        if api_key is None:
            # Try MINIMAX_API_KEY first, then OPENAI_API_KEY as fallback
            api_key = os.getenv("MINIMAX_API_KEY") or os.getenv("OPENAI_API_KEY") or os.getenv("ZHIPU_API_KEY")
            if not api_key:
                raise ValueError(
                    "API key not found. Set MINIMAX_API_KEY, OPENAI_API_KEY, or ZHIPU_API_KEY environment variable "
                    "or pass api_key parameter."
                )

        # Configure model with platform
        kwargs = {
            "model_platform": model_platform,
            "model_type": model_type,
            "api_key": api_key,
        }
        if base_url:
            kwargs["url"] = base_url
        self.model = ModelFactory.create(**kwargs)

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

        print("Policy document agent initialized")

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
        print(f"Retrieving context for: {question}")
        self.rag_pipeline.set_hybrid_alpha(hybrid_alpha)
        context = self.rag_pipeline.get_context(
            question,
            top_k=top_k,
            max_length=max_context_length,
        )

        # Construct prompt with context
        prompt = self._construct_prompt(question, context)

        # Query the agent
        print("Generating answer...")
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
        print(f"Generating answer from {len(results)} filtered results...")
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
            print(f"Hybrid search alpha set to {alpha}")
        except Exception as exc:
            print(f"Warning: unable to set hybrid alpha: {exc}")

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
