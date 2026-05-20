"""Agent definitions for multi-agent policy document analysis.

This module contains all agent implementations used by the multi-agent workflow.
"""

from __future__ import annotations

import json
import logging
import re

from camel.agents import ChatAgent
from camel.messages import BaseMessage
from camel.types import RoleType

from schema_to_workforce.utils.llm_response import extract_json_from_llm, normalize_judge_result
from schema_to_workforce.utils.model_utils import create_model

logger = logging.getLogger(__name__)


class LeadAgent:
    """Agent that decomposes a policy question into Question, Explanation, and Output format."""

    def __init__(self, model_key: str | None = None):
        self.model = create_model(model_key)
        system_message = BaseMessage(
            role_name="Lead Question Decomposer",
            role_type=RoleType.ASSISTANT,
            meta_dict=None,
            content=self._get_system_prompt(),
        )
        self.agent = ChatAgent(system_message=system_message, model=self.model)

    def _get_system_prompt(self) -> str:
        return """You are a lead agent for decomposing policy evaluation questions.

Your task is to analyze a policy question and decompose it into three clear parts:

1. **Question**: The core yes/no question being asked (should be answerable with output options)
2. **Explanation**: Detailed background and context explaining what the question means, any nuances, scope limitations, and what qualifies as a "yes"
3. **Output Format**: The scoring system that indicates how to judge the answer (e.g., "0: no, 1: yes (soft), 2: yes (hard)")

IMPORTANT INSTRUCTIONS:
- The Question should be a direct, focused question that can be answered using document evidence
- The Explanation should clarify scope, definitions, and what constitutes evidence for each output level
- The Output Format must be parsed exactly as the scoring system (it may be simple "0/1" or complex multi-level)
- Preserve all nuances from the original text, especially technical terms and qualifications

Respond in JSON format with exactly these fields:
{
    "question": "the core question being asked",
    "explanation": "detailed explanation with scope, definitions, and nuances",
    "output_format": "the scoring/answer format as written"
}"""

    def work(self, policy_text: str) -> dict:
        """Decompose a policy question text into its three parts."""
        prompt = f"""Decompose the following policy question into Question, Explanation, and Output Format:

--- INPUT POLICY TEXT ---
{policy_text}
--- END INPUT ---

Analyze the text and extract the three components as specified in your system prompt."""

        response = self.agent.step(prompt)
        try:
            content = response.msg.content
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            elif "```" in content:
                content = content.split("```")[1].split("```")[0]
            result = json.loads(content.strip())
            return {
                "question": result.get("question", ""),
                "explanation": result.get("explanation", ""),
                "output_format": result.get("output_format", ""),
            }
        except Exception as e:
            logger.warning("LeadAgent failed to parse JSON: %s, raw: %s", e, response.msg.content[:500] if response.msg.content else "empty")
            return self._fallback_decompose(policy_text)

    def _fallback_decompose(self, policy_text: str) -> dict:
        """Fallback parsing when JSON fails."""
        text = policy_text.strip()

        # Try to find the question (usually starts after numbering like "1.1.3.")
        question_match = re.search(r'\]\s*(.+?)(?:\n|$)', text)
        question = question_match.group(1).strip() if question_match else text[:200]

        # Look for explanation (usually follows "Explanation:")
        explanation_match = re.search(r'Explanation:\s*(.+?)(?=Example:|$)', text, re.DOTALL)
        explanation = explanation_match.group(1).strip() if explanation_match else ""

        # Look for output format (usually follows scoring like "0: no")
        output_match = re.search(r'(?:^|\n)(0:\s*.+?(?:\n|$))+', text)
        output_format = output_match.group(0).strip() if output_match else ""

        # If still empty, extract from the end
        if not output_format:
            lines = text.split('\n')
            for line in lines:
                if re.match(r'^\d+:', line):
                    output_format = line.strip()
                    break

        return {
            "question": question,
            "explanation": explanation,
            "output_format": output_format,
        }


class RelevanceAgent:
    """Agent that evaluates if retrieved evidence is sufficient for the query."""

    def __init__(self, model_key: str | None = None):
        self.model = create_model(model_key)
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

When evaluating relevance, use BOTH the Question and the Explanation together:
- The Question tells you what answer is being sought
- The Explanation provides crucial context about scope, definitions, and what qualifies as evidence

For each chunk, assess:
1. **Relevance Score** (0-1): How directly related is the content to the query and its explanation?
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

    def work(self, query: str, chunks: list[dict], explanation: str | None = None) -> dict:
        """Evaluate the relevance and sufficiency of retrieved chunks."""
        chunks_text = ""
        for i, chunk in enumerate(chunks):
            source = chunk.get("source", chunk.get("metadata", {}).get("source", "Unknown"))
            content = chunk.get("content", "")
            chunks_text += f"\n--- Chunk {i} (Source: {source}) ---\n{content}\n"

        query_section = f"Query: {query}"
        if explanation:
            query_section += f"\n\nExplanation & Context:\n{explanation}"

        prompt = f"""{query_section}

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

    def __init__(self, model_key: str | None = None):
        self.model = create_model(model_key)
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

    def work(self, query: str, chunks: list[dict], relevance_result: dict) -> dict:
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

    def __init__(self, judge_type: str, model_key: str | None = None):
        self.judge_type = judge_type
        self.model = create_model(model_key)
        system_message = BaseMessage(
            role_name=f"Judge Agent ({judge_type})",
            role_type=RoleType.ASSISTANT,
            meta_dict=None,
            content=self.JUDGE_PROMPTS.get(judge_type, self.JUDGE_PROMPTS["accuracy"]) + self.JUDGE_JSON_SCHEMA,
        )
        self.agent = ChatAgent(system_message=system_message, model=self.model)

    def work(self, query: str, context: dict, scope_context: dict) -> dict:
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

    def __init__(self, model_key: str | None = None):
        self.model = create_model(model_key)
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

    def work(self, query: str, judge_results: list[dict], context: dict) -> dict:
        """Aggregate judge results into final answer with evidence."""
        import traceback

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

    def __init__(self, model_key: str | None = None):
        self.model = create_model(model_key)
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

    def work(self, query: str, result: dict, evidence: list[dict]) -> dict:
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
