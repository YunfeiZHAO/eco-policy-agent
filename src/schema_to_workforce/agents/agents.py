"""Agent definitions for multi-agent policy document analysis.

This module contains all agent implementations used by the multi-agent workflow.
"""

from __future__ import annotations

import json
import logging

from camel.agents import ChatAgent
from camel.messages import BaseMessage
from camel.types import RoleType
from pydantic import BaseModel as PydanticBaseModel

from schema_to_workforce.utils.llm_response import extract_json_from_llm, normalize_judge_result
from schema_to_workforce.utils.model_utils import create_model

logger = logging.getLogger(__name__)


class CodingOption(PydanticBaseModel):
    code: str
    label: str


class DecomposeResult(PydanticBaseModel):
    question: str
    explanation: str
    coding_scheme: list[CodingOption]


class DecomposeAgent:
    """Agent that parses raw user input into question, explanation, and coding scheme."""

    def __init__(self, model_key: str | None = None):
        self.model = create_model(model_key)
        system_message = BaseMessage(
            role_name="Input Decomposer",
            role_type=RoleType.ASSISTANT,
            meta_dict=None,
            content=self._get_system_prompt(),
        )
        self.agent = ChatAgent(system_message=system_message, model=self.model)

    def _get_system_prompt(self) -> str:
        return """You are an input decomposition agent for policy coding tasks.

Your task is to parse a raw user input into three structured parts:
1. question: The core policy question being asked (a single sentence)
2. explanation: The contextual explanation or coding guidance provided
3. coding_scheme: The list of valid response codes with their labels

Respond with valid JSON only:
{
    "question": "...",
    "explanation": "...",
    "coding_scheme": [
        {"code": "0", "label": "no"},
        {"code": "1", "label": "yes"}
    ]
}"""

    def decompose(self, raw_input: str) -> DecomposeResult:
        """Parse raw user input into structured question, explanation, and coding scheme."""
        prompt = f"""Parse this raw policy coding task into the structured JSON format:

{raw_input}

Extract:
- The core policy question (single sentence)
- Any contextual explanation or coding guidance
- The coding scheme options with their code values and descriptive labels"""

        response = self.agent.step(prompt)
        raw = response.msg.content or ""
        parsed = extract_json_from_llm(raw)

        if isinstance(parsed, dict):
            try:
                return DecomposeResult(
                    question=parsed.get("question", ""),
                    explanation=parsed.get("explanation", ""),
                    coding_scheme=[
                        CodingOption(code=str(opt.get("code", "")), label=str(opt.get("label", "")))
                        for opt in parsed.get("coding_scheme", [])
                        if isinstance(opt, dict)
                    ],
                )
            except Exception:
                logger.exception("Failed to build DecomposeResult from parsed JSON")

        return DecomposeResult(question=raw_input, explanation="", coding_scheme=[])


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
    "issues": ["up to 5 concise issues, each under 240 characters"],
    "assigned_code": "the code value from the coding scheme that best applies, or null if no scheme provided"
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

    def evaluate(self, query: str, context: dict, scope_context: dict, decompose_result: DecomposeResult | None = None) -> dict:
        """Evaluate a specific aspect of the policy analysis."""
        coding_section = ""
        if decompose_result and decompose_result.coding_scheme:
            scheme_lines = "\n".join(
                f"  {opt.code}: {opt.label}" for opt in decompose_result.coding_scheme
            )
            coding_section = f"\nCoding Scheme (assign one of these codes):\n{scheme_lines}\n"

        prompt = f"""Query: {query}
{coding_section}
Context from Documents:
{str(context)}

Scope & Context Resolution:
{str(scope_context)}

Evaluate the analysis based on your specific criteria.
Provide a score (0-1), detailed feedback, and if a coding scheme is provided, assign the most appropriate code.
Return the required JSON format."""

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
        return """You are a result aggregation agent for policy coding analysis.

Your PRIMARY task is to assign the correct code from the coding scheme, then support that decision with evidence from the judge evaluations.

IMPORTANT: The coding assignment must come FIRST in the output. The answer and explanation must directly reference the assigned code and follow the coding scheme structure.

Respond in JSON format — code assignment fields MUST appear first:
{
    "assigned_code": "the code value from the coding scheme that best applies (required when coding scheme provided, else null)",
    "assigned_label": "the full label of the assigned code",
    "code_explanation": "2-4 sentences explaining why this code applies, citing specific evidence from the documents",
    "overall_score": 0.0-1.0,
    "answer": "Narrative explanation structured around the coding decision. Start with: 'Coded as [code]: [label]. [Evidence-based reasoning that references the coding scheme options and explains why this code was chosen over others.]'",
    "metrics": {
        "accuracy": {"score": 0.0-1.0, "summary": "..."},
        "compliance": {"score": 0.0-1.0, "summary": "..."},
        "completeness": {"score": 0.0-1.0, "summary": "..."}
    },
    "evidence": [
        {"source": "...", "content": "...", "relevance": "..."}
    ],
    "citations": ["list of source citations"]
}"""

    def aggregate(self, query: str, judge_results: list[dict], context: dict, decompose_result: DecomposeResult | None = None) -> dict:
        """Aggregate judge results into final answer with evidence."""
        import traceback

        judges_text = ""
        for result in judge_results:
            judges_text += f"\n--- {result.get('judge_type', 'unknown')} ---\n"
            judges_text += json.dumps(result, indent=2, default=str) + "\n"

        coding_section = ""
        if decompose_result and decompose_result.coding_scheme:
            scheme_lines = "\n".join(
                f"  {opt.code}: {opt.label}" for opt in decompose_result.coding_scheme
            )
            judge_codes = [r.get("assigned_code") for r in judge_results if r.get("assigned_code")]
            code_votes = f"\nJudge code suggestions: {judge_codes}" if judge_codes else ""
            coding_section = (
                f"Coding Scheme (ASSIGN ONE — this is your primary task):\n{scheme_lines}{code_votes}\n"
            )

        prompt = f"""Query: {query}

{coding_section}
Step 1 — Assign a code: Review the coding scheme above and the judge evaluations below. Choose the single best code.
Step 2 — Explain: Justify your code assignment with specific evidence from the documents.
Step 3 — Aggregate: Summarise judge scores and compile supporting evidence.

Judge Agent Results:
{judges_text}

Original Context:
{str(context)}

Output the JSON with assigned_code and assigned_label FIRST, then code_explanation, then the rest."""

        response = self.agent.step(prompt)
        try:
            content = response.msg.content
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            return json.loads(content.strip())
        except Exception:
            logger.error(f"Error aggregating results: {traceback.format_exc()}")
            return {
                "assigned_code": None,
                "assigned_label": None,
                "code_explanation": "",
                "overall_score": None,
                "answer": response.msg.content,
                "metrics": {},
                "evidence": [],
                "citations": [],
            }
