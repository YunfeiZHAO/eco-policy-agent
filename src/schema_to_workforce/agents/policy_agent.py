"""
CamelAI agent for querying policy documents using RAG.

This module implements an intelligent agent that can answer questions
about policy documents using the RAG system for context retrieval.
"""

from typing import Any
import os
import re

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
        model_type: ModelType = ModelType.GLM_4_AIR,
        model_platform: ModelPlatformType = ModelPlatformType.ZHIPU,
        api_key: str | None = None,
    ):
        """
        Initialize the policy document agent.

        Args:
            rag_pipeline: RAG pipeline for context retrieval
            model_type: CamelAI model type to use (default: GLM_4_AIR for z.ai)
            model_platform: Model platform type (default: ZHIPU for z.ai/GLM)
            api_key: API key for the model (optional, reads from env if not provided)
        """
        self.rag_pipeline = rag_pipeline
        self.model_type = model_type
        self.model_platform = model_platform

        # Get API key
        if api_key is None:
            # Try ZHIPU_API_KEY first, then OPENAI_API_KEY as fallback
            api_key = os.getenv("ZHIPU_API_KEY") or os.getenv("OPENAI_API_KEY")
            if not api_key:
                raise ValueError(
                    "API key not found. Set ZHIPU_API_KEY or OPENAI_API_KEY environment variable "
                    "or pass api_key parameter."
                )
        self.api_key = api_key

        # Configure model with platform
        self.model = ModelFactory.create(
            model_platform=model_platform,
            model_type=model_type,
            api_key=api_key,
        )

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
        semantic_explanation: str | None = None,
        coding_scheme: str | None = None,
        raw_question: str | None = None,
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
        prompt = self._construct_prompt(
            question,
            context,
            semantic_explanation=semantic_explanation,
            coding_scheme=coding_scheme,
            raw_question=raw_question,
        )

        # Query the agent
        print("Generating answer...")
        response = self.agent.step(prompt)

        return response.msg.content

    def query_with_results(
        self,
        question: str,
        results: list,
        semantic_explanation: str | None = None,
        coding_scheme: str | None = None,
        raw_question: str | None = None,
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
        prompt = self._construct_prompt(
            question,
            context,
            semantic_explanation=semantic_explanation,
            coding_scheme=coding_scheme,
            raw_question=raw_question,
        )

        # Query the agent
        print(f"Generating answer from {len(results)} filtered results...")
        response = self.agent.step(prompt)

        return response.msg.content

    def analyze_with_multi_agents(
        self,
        question: str,
        results: list[dict[str, Any]],
        role_models: dict[str, str | None] | None = None,
        semantic_explanation: str | None = None,
        coding_scheme: str | None = None,
        raw_question: str | None = None,
    ) -> dict[str, Any]:
        """Run role-specific answer agents over a shared evidence bundle."""
        evidence_bundle = self._build_evidence_bundle(results)
        role_models = role_models or {}

        answer_output = self._run_role_analysis(
            role_key="answer",
            role_title="Answer Agent",
            role_instruction=(
                "Produce the primary substantive interpretation from the evidence bundle. "
                "Explain whether the validated chunks support the presence or absence of the concept in question. "
                "Do not assign a final code."
            ),
            question=question,
            evidence_bundle=evidence_bundle,
            model_name=role_models.get("answer"),
            semantic_explanation=semantic_explanation,
            coding_scheme=coding_scheme,
            raw_question=raw_question,
        )
        boundary_output = self._run_role_analysis(
            role_key="boundary",
            role_title="Boundary Agent",
            role_instruction=(
                "Focus on the limits of the interpretation. Check how definitions, scope, and exceptions "
                "constrain the meaning of the validated chunks, and flag overreach or missing qualifications. "
                "Do not assign a final code."
            ),
            question=question,
            evidence_bundle=evidence_bundle,
            model_name=role_models.get("boundary"),
            semantic_explanation=semantic_explanation,
            coding_scheme=coding_scheme,
            raw_question=raw_question,
        )
        challenge_output = self._run_role_analysis(
            role_key="challenge",
            role_title="Challenge Agent",
            role_instruction=(
                "Act as a critical reviewer. Identify weak points, ambiguity, alternative readings, "
                "or missing evidentiary support in the current record. Do not assign a final code."
            ),
            question=question,
            evidence_bundle=evidence_bundle,
            model_name=role_models.get("challenge"),
            semantic_explanation=semantic_explanation,
            coding_scheme=coding_scheme,
            raw_question=raw_question,
        )

        result_output = self._run_result_synthesis(
            question=question,
            evidence_bundle=evidence_bundle,
            answer_outputs=[answer_output, boundary_output, challenge_output],
            model_name=role_models.get("result"),
            semantic_explanation=semantic_explanation,
            coding_scheme=coding_scheme,
            raw_question=raw_question,
        )

        return {
            "evidence_bundle": evidence_bundle,
            "answer_agents": [
                answer_output,
                boundary_output,
                challenge_output,
            ],
            "result_agent": result_output,
        }

    def _construct_prompt(
        self,
        question: str,
        context: str,
        semantic_explanation: str | None = None,
        coding_scheme: str | None = None,
        raw_question: str | None = None,
    ) -> str:
        """
        Construct a prompt with the question and retrieved context.

        Args:
            question: User's question
            context: Retrieved context from documents

        Returns:
            Complete prompt for the agent
        """
        packet_lines = []
        if raw_question:
            packet_lines.append(f"Original Codebook Entry:\n{raw_question}")
        packet_lines.append(f"Core Question:\n{question}")
        if semantic_explanation:
            packet_lines.append(f"Semantic Explanation:\n{semantic_explanation}")
        if coding_scheme:
            packet_lines.append(f"Coding Scheme:\n{coding_scheme}")

        prompt = f"""{chr(10).join(packet_lines)}

Relevant Context from Policy Documents:
{context}

Please answer the question using only the context provided above. Follow the guidelines in your system prompt regarding citations, objectivity, and admitting when information is insufficient.

Answer:"""

        return prompt

    def _create_chat_agent(self, system_prompt: str, model_name: str | None = None) -> ChatAgent:
        """Create a role-specific chat agent, optionally overriding the model."""
        model = self.model
        if model_name:
            model_type = getattr(ModelType, model_name)
            model_platform, api_key = self._resolve_platform_for_model(model_name)
            model = ModelFactory.create(
                model_platform=model_platform,
                model_type=model_type,
                api_key=api_key,
            )

        system_message = BaseMessage(
            role_name="Policy Analyst",
            role_type=RoleType.ASSISTANT,
            meta_dict=None,
            content=system_prompt,
        )
        return ChatAgent(system_message=system_message, model=model)

    def _resolve_platform_for_model(self, model_name: str) -> tuple[ModelPlatformType, str]:
        """Resolve platform and API key for an explicit model selection."""
        if model_name.startswith("GPT_"):
            api_key = os.getenv("OPENAI_API_KEY")
            if not api_key:
                raise ValueError("OPENAI_API_KEY is required for OpenAI answer-agent models.")
            return ModelPlatformType.OPENAI, api_key
        if model_name.startswith("GEMINI_"):
            api_key = os.getenv("GOOGLE_API_KEY")
            if not api_key:
                raise ValueError("GOOGLE_API_KEY is required for Gemini answer-agent models.")
            return ModelPlatformType.GEMINI, api_key

        api_key = os.getenv("ZHIPU_API_KEY") or self.api_key
        if not api_key:
            raise ValueError("ZHIPU_API_KEY is required for GLM answer-agent models.")
        return ModelPlatformType.ZHIPU, api_key

    def _build_evidence_bundle(self, results: list[dict[str, Any]]) -> dict[str, Any]:
        """Build a shared evidence bundle from validated chunks and linked context."""
        validated_chunks = []
        source_names = set()
        context_map = {"definitions": {}, "scope": {}, "exceptions": {}}

        for index, result in enumerate(results, 1):
            metadata = result.get("metadata", {}) or {}
            source = result.get("source") or metadata.get("source") or "Unknown"
            source_names.add(source)
            chunk_id = result.get("id") or metadata.get("chunk_id") or f"chunk-{index}"
            validated_chunks.append(
                {
                    "id": chunk_id,
                    "source": source,
                    "section_title": metadata.get("section_title") or "Unknown",
                    "judge_reason": metadata.get("judge_reason") or "",
                    "judge_score": metadata.get("judge_score"),
                    "content": result.get("content", ""),
                }
            )

            linked_context = metadata.get("linked_treaty_context", {}) or {}
            for category in ("definitions", "scope", "exceptions"):
                for item in linked_context.get(category, []) or []:
                    context_id = item.get("id") or f"{category}:{source}:{item.get('section_title', '')}"
                    context_map[category][context_id] = {
                        "id": context_id,
                        "source": source,
                        "section_title": item.get("section_title") or "Unknown",
                        "content": item.get("content", ""),
                    }

        return {
            "validated_chunks": validated_chunks,
            "definitions": list(context_map["definitions"].values()),
            "scope": list(context_map["scope"].values()),
            "exceptions": list(context_map["exceptions"].values()),
            "sources": sorted(source_names),
        }

    def _format_evidence_bundle(self, evidence_bundle: dict[str, Any]) -> str:
        """Render the evidence bundle into a prompt-friendly text block."""
        lines = ["Validated Chunks:"]
        for chunk in evidence_bundle["validated_chunks"]:
            lines.append(
                f"- [{chunk['id']}] {chunk['source']} | {chunk['section_title']}\n"
                f"  Content: {chunk['content']}\n"
                f"  Judge Reason: {chunk['judge_reason'] or 'Not provided'}"
            )

        for category in ("definitions", "scope", "exceptions"):
            label = category.capitalize()
            lines.append(f"\n{label}:")
            items = evidence_bundle.get(category, [])
            if not items:
                lines.append("- None attached")
                continue
            for item in items:
                lines.append(
                    f"- [{item['id']}] {item['source']} | {item['section_title']}\n"
                    f"  Content: {item['content']}"
                )

        return "\n".join(lines)

    def _run_role_analysis(
        self,
        role_key: str,
        role_title: str,
        role_instruction: str,
        question: str,
        evidence_bundle: dict[str, Any],
        model_name: str | None = None,
        semantic_explanation: str | None = None,
        coding_scheme: str | None = None,
        raw_question: str | None = None,
    ) -> dict[str, Any]:
        """Run a single answer-role agent and parse its structured output."""
        system_prompt = (
            "You are part of a multi-agent policy analysis workflow. "
            "Only use the evidence bundle provided. If evidence is insufficient, say so clearly. "
            "Respond with the exact sections POSITION, RATIONALE, CONFIDENCE, and EVIDENCE_USED. "
            "Do not output a code."
        )
        prompt = f"""Role: {role_title}

Instruction:
{role_instruction}

Question Packet:
Original Entry: {raw_question or question}
Core Question: {question}
Semantic Explanation: {semantic_explanation or 'None provided'}
Coding Scheme: {coding_scheme or 'None provided'}

Evidence Bundle:
{self._format_evidence_bundle(evidence_bundle)}

Return exactly this format:
POSITION: <your substantive interpretation, not a code>
RATIONALE: <short explanation grounded in the evidence bundle>
CONFIDENCE: <number between 0 and 1>
EVIDENCE_USED: <comma-separated evidence ids, or 'none'>
"""
        agent = self._create_chat_agent(system_prompt, model_name=model_name)
        response = agent.step(prompt)
        parsed = self._parse_structured_sections(response.msg.content)
        return {
            "role": role_key,
            "title": role_title,
            "model_name": model_name or self.model_type.name,
            "position": parsed.get("position", parsed.get("answer", "")),
            "rationale": parsed.get("rationale", ""),
            "confidence": parsed.get("confidence", ""),
            "evidence_used": parsed.get("evidence_used", ""),
            "raw_output": response.msg.content,
        }

    def _run_result_synthesis(
        self,
        question: str,
        evidence_bundle: dict[str, Any],
        answer_outputs: list[dict[str, Any]],
        model_name: str | None = None,
        semantic_explanation: str | None = None,
        coding_scheme: str | None = None,
        raw_question: str | None = None,
    ) -> dict[str, Any]:
        """Run the final result agent over prior agent outputs."""
        system_prompt = (
            "You are the final result agent in a multi-agent policy analysis workflow. "
            "Synthesize the answer agents' outputs into one coding decision. "
            "You must map the evidence and the prior agents' reasoning onto the provided coding scheme. "
            "Respond with the exact sections FINAL_CODE, FINAL_LABEL, FINAL_ANSWER, DECISION_RATIONALE, AGREEMENT_SUMMARY, and FINAL_CONFIDENCE."
        )
        outputs_text = "\n\n".join(
            (
                f"{output['title']} ({output['model_name']}):\n"
                f"POSITION: {output['position']}\n"
                f"RATIONALE: {output['rationale']}\n"
                f"CONFIDENCE: {output['confidence']}\n"
                f"EVIDENCE_USED: {output['evidence_used']}"
            )
            for output in answer_outputs
        )
        prompt = f"""Question Packet:
Original Entry: {raw_question or question}
Core Question: {question}
Semantic Explanation: {semantic_explanation or 'None provided'}
Coding Scheme: {coding_scheme or 'None provided'}

Evidence Bundle Summary:
Validated chunks: {len(evidence_bundle['validated_chunks'])}
Definitions: {len(evidence_bundle['definitions'])}
Scope: {len(evidence_bundle['scope'])}
Exceptions: {len(evidence_bundle['exceptions'])}

Answer Agent Outputs:
{outputs_text}

Return exactly this format:
FINAL_CODE: <one code from the coding scheme, or 'uncertain'>
FINAL_LABEL: <the matching coding-scheme label>
FINAL_ANSWER: <best final answer>
DECISION_RATIONALE: <why this answer is the best synthesis>
AGREEMENT_SUMMARY: <where the agents agreed or disagreed>
FINAL_CONFIDENCE: <number between 0 and 1>
"""
        agent = self._create_chat_agent(system_prompt, model_name=model_name)
        response = agent.step(prompt)
        parsed = self._parse_structured_sections(response.msg.content)
        final_code = parsed.get("final_code", "").strip()
        final_label = parsed.get("final_label", "").strip()
        if coding_scheme and not final_code:
            resolved_code, resolved_label = self._resolve_final_code(
                question=question,
                coding_scheme=coding_scheme,
                final_answer=parsed.get("final_answer", parsed.get("answer", "")),
                decision_rationale=parsed.get("decision_rationale", parsed.get("rationale", "")),
                agreement_summary=parsed.get("agreement_summary", ""),
                model_name=model_name,
                raw_question=raw_question,
            )
            final_code = resolved_code
            final_label = final_label or resolved_label
        return {
            "title": "Result Agent",
            "model_name": model_name or self.model_type.name,
            "final_code": final_code,
            "final_label": final_label,
            "final_answer": parsed.get("final_answer", parsed.get("answer", "")),
            "decision_rationale": parsed.get("decision_rationale", parsed.get("rationale", "")),
            "agreement_summary": parsed.get("agreement_summary", ""),
            "final_confidence": parsed.get("final_confidence", parsed.get("confidence", "")),
            "raw_output": response.msg.content,
        }

    def _resolve_final_code(
        self,
        question: str,
        coding_scheme: str,
        final_answer: str,
        decision_rationale: str,
        agreement_summary: str,
        model_name: str | None = None,
        raw_question: str | None = None,
    ) -> tuple[str, str]:
        """Force a final coding decision when the result agent omits it."""
        system_prompt = (
            "You are a strict codebook coder. "
            "Map the provided analysis to exactly one code from the coding scheme. "
            "Respond with the exact sections FINAL_CODE and FINAL_LABEL only."
        )
        prompt = f"""Question Packet:
Original Entry: {raw_question or question}
Core Question: {question}

Coding Scheme:
{coding_scheme}

Synthesized Answer:
{final_answer}

Decision Rationale:
{decision_rationale}

Agreement Summary:
{agreement_summary}

Return exactly this format:
FINAL_CODE: <one code from the coding scheme>
FINAL_LABEL: <the matching label from the coding scheme>
"""
        agent = self._create_chat_agent(system_prompt, model_name=model_name)
        response = agent.step(prompt)
        parsed = self._parse_structured_sections(response.msg.content)
        return parsed.get("final_code", "").strip(), parsed.get("final_label", "").strip()

    def _parse_structured_sections(self, text: str) -> dict[str, str]:
        """Parse KEY: value style sections from agent output."""
        matches = list(
            re.finditer(
                r"(?im)^(POSITION|ANSWER|RATIONALE|CONFIDENCE|EVIDENCE_USED|FINAL_CODE|FINAL_LABEL|FINAL_ANSWER|DECISION_RATIONALE|AGREEMENT_SUMMARY|FINAL_CONFIDENCE):\s*",
                text,
            )
        )
        if not matches:
            return {"position": text.strip(), "rationale": "", "confidence": "", "evidence_used": ""}

        parsed: dict[str, str] = {}
        for idx, match in enumerate(matches):
            key = match.group(1).lower()
            start = match.end()
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
            parsed[key] = text[start:end].strip()
        return parsed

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
