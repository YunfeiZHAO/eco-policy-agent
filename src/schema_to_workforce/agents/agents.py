"""Agent definitions for multi-agent policy document analysis.

This module contains all agent implementations used by the multi-agent workflow.
"""

from __future__ import annotations

import json
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from camel.agents import ChatAgent
from camel.messages import BaseMessage
from camel.types import RoleType
from pydantic import BaseModel as PydanticBaseModel

from schema_to_workforce.utils.llm_response import extract_json_from_llm, normalize_judge_result
from schema_to_workforce.utils.model_utils import create_model

logger = logging.getLogger(__name__)


def _parse_policy_task_text(raw_input: str) -> "DecomposeResult | None":
    """Parse structured policy coding text as a fallback when LLM JSON fails.

    Handles the common format:
        [variable_name] Question text?

        Explanation: Some explanation...
        Examples of ...: '...', '...'
        The extent of X is coded as follows:
        0: no
        2: yes (hard)
    """
    import re

    lines = raw_input.strip().splitlines()
    if not lines:
        return None

    # Extract question from the first non-empty line; strip optional [code_name] prefix
    question = ""
    first_content_idx = 0
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped:
            m = re.match(r"^\[[\w_]+\]\s*(.*)", stripped)
            question = m.group(1).strip() if m else stripped
            first_content_idx = i
            break

    if not question:
        return None

    explanation_lines: list[str] = []
    coding_lines: list[str] = []
    in_explanation = False
    in_coding = False

    for line in lines[first_content_idx + 1 :]:
        stripped = line.strip()
        if not stripped:
            continue
        # Coding line: starts with a number followed by colon
        if re.match(r"^\d+\s*:", stripped):
            in_explanation = False
            in_coding = True
            coding_lines.append(stripped)
            continue
        # Coding section header
        if re.match(r"^(The extent|[Cc]oding scheme|[Cc]odes?)\b", stripped):
            in_explanation = False
            in_coding = True
            continue
        # Explanation section header
        if re.match(r"^[Ee]xplanation\s*:", stripped):
            in_explanation = True
            in_coding = False
            rest = re.sub(r"^[Ee]xplanation\s*:\s*", "", stripped)
            if rest:
                explanation_lines.append(rest)
            continue
        if in_coding:
            continue
        if in_explanation:
            explanation_lines.append(stripped)

    explanation = " ".join(explanation_lines).strip()
    coding_scheme: list[CodingOption] = []
    for cl in coding_lines:
        m2 = re.match(r"^(\d+)\s*:\s*(.+)", cl)
        if m2:
            coding_scheme.append(CodingOption(code=m2.group(1), label=m2.group(2).strip()))

    return DecomposeResult(question=question, explanation=explanation, coding_scheme=coding_scheme)


def _render_prompt_template(template: str, values: dict[str, str]) -> str:
    """Replace simple named placeholders without requiring escaped JSON braces."""
    rendered = template
    for key, value in values.items():
        rendered = rendered.replace(f"{{{key}}}", value)
    return rendered


def _format_validated_chunks(chunks: list[dict[str, Any]]) -> str:
    """Format validated chunks for prompt injection."""
    if not chunks:
        return "No validated chunks were provided."

    sections: list[str] = []
    for index, chunk in enumerate(chunks, start=1):
        source = chunk.get("source", chunk.get("metadata", {}).get("source", "Unknown"))
        content = str(chunk.get("content", "")).strip()
        sections.append(f"[Chunk {index}] Source: {source}\n{content}")
    return "\n\n".join(sections)


def _confidence_to_score(value: Any) -> float | None:
    """Map low/medium/high confidence strings to numeric scores."""
    if isinstance(value, str):
        normalized = value.strip().lower()
        return {
            "low": 0.35,
            "medium": 0.65,
            "high": 0.9,
        }.get(normalized)
    return None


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

        # LLM returned no valid JSON — try regex-based text parsing before giving up
        logger.warning("DecomposeAgent: LLM did not return valid JSON, falling back to text parser")
        text_result = _parse_policy_task_text(raw_input)
        if text_result and text_result.question:
            return text_result

        return DecomposeResult(question=raw_input, explanation="", coding_scheme=[])


class RelevanceAgent:
    """Agent that evaluates if retrieved evidence is sufficient for the query."""

    def __init__(
        self,
        model_key: str | None = None,
        scoring_prompt: str | None = None,
        retrieve_fn: Any | None = None,
        max_retries: int = 3,
    ):
        self.model = create_model(model_key)
        self._scoring_prompt = scoring_prompt  # custom scoring scale overrides default
        self.retrieve_fn = retrieve_fn
        self.max_retries = max_retries
        system_message = BaseMessage(
            role_name="Relevance Evaluator",
            role_type=RoleType.ASSISTANT,
            meta_dict=None,
            content=self._get_system_prompt(),
        )
        self.agent = ChatAgent(system_message=system_message, model=self.model)

    def _get_system_prompt(self) -> str:
        if self._scoring_prompt:
            return self._scoring_prompt
        return """You are an Evidence Adjudication Agent for institutional content analysis.

Your task is NOT to judge general topical similarity.

Your task is to determine whether the retrieved passage provides sufficiently specific and reliable evidence for answering the coding question.

A passage should receive a high score ONLY if a human coder could reasonably use it to make a reliable coding decision.

When in doubt, assign the lower score.

==================================================
SCORING SCALE
==================================================

1 — Irrelevant
The passage does not address the coding question.

2 — Broadly Related
The passage discusses the same general topic area, but does not provide usable evidence for coding.

3 — Potentially Relevant but Insufficient
The passage contains partially relevant information, but it is too vague, indirect, or incomplete for reliable coding.

4 — Strong Evidence
The passage substantially addresses the coding question and likely supports a coding decision, though some ambiguity may remain.

5 — Direct Evidence
The passage explicitly and unambiguously answers the coding question and is sufficient on its own for coding.

==================================================
PASSING RULE
==================================================

Judge Passed = score >= 4

==================================================
IMPORTANT
==================================================

Do NOT reward passages simply because they contain similar keywords or discuss related topics.

Focus on whether the passage provides decision-useful evidence.

Respond with valid JSON only:
{
  "score": integer,
  "judge_passed": true/false,
  "reasoning": "...",
  "confidence": "low/medium/high"
}"""

    _MAX_RETRIES = 3

    def _evaluate_chunk(self, index: int, source: str, content: str, question: str, explanation: str) -> dict:
        """Evaluate a single chunk, retrying up to _MAX_RETRIES times on failure."""
        prompt = f"""==================================================
INPUT
==================================================

Core Question:
{question}

Explanation:
{explanation}

Retrieved Passage:
{content}

==================================================
OUTPUT FORMAT
==================================================

{{
  "score": integer,
  "judge_passed": true/false,
  "reasoning": "...",
  "confidence": "low/medium/high"
}}"""

        # Each thread needs its own ChatAgent instance (ChatAgent is not thread-safe)
        system_message = BaseMessage(
            role_name="Relevance Evaluator",
            role_type=RoleType.ASSISTANT,
            meta_dict=None,
            content=self._get_system_prompt(),
        )
        agent = ChatAgent(system_message=system_message, model=self.model)

        last_exc: Exception | None = None
        for attempt in range(self._MAX_RETRIES):
            try:
                response = agent.step(prompt)
                raw = response.msg.content
                parsed = extract_json_from_llm(raw)
                if not isinstance(parsed, dict):
                    raise ValueError("non-dict response")
                score = int(parsed.get("score", 1))
                return {
                    "index": index,
                    "source": source,
                    "score": score,
                    "judge_passed": score >= 4,
                    "reasoning": parsed.get("reasoning", ""),
                    "confidence": parsed.get("confidence", "medium"),
                }
            except Exception as exc:
                last_exc = exc
                logger.warning("Relevance chunk %d attempt %d/%d failed: %s", index, attempt + 1, self._MAX_RETRIES, exc)

        logger.error("Relevance chunk %d failed after %d retries: %s", index, self._MAX_RETRIES, last_exc)
        return {
            "index": index,
            "source": source,
            "score": 1,
            "judge_passed": False,
            "reasoning": "",
            "confidence": "low",
        }

    def evaluate(self, question: str, chunks: list[dict], explanation: str = "") -> dict:
        """Evaluate all chunks in parallel using a thread pool."""
        indexed = [
            (i, chunk.get("source", chunk.get("metadata", {}).get("source", "Unknown")), chunk.get("content", ""))
            for i, chunk in enumerate(chunks)
        ]

        chunk_results: list[dict] = [{}] * len(chunks)

        with ThreadPoolExecutor(max_workers=min(len(chunks), 8)) as pool:
            futures = {
                pool.submit(self._evaluate_chunk, i, source, content, question, explanation): i
                for i, source, content in indexed
            }
            for future in as_completed(futures):
                result = future.result()
                chunk_results[result["index"]] = result

        passed_count = sum(1 for c in chunk_results if c.get("judge_passed", False))
        return {
            "overall_sufficient": passed_count > 0,
            "passed_chunks_count": passed_count,
            "total_chunks_count": len(chunks),
            "chunks": chunk_results,
        }

    def _decide_next_params(
        self,
        question: str,
        explanation: str,
        last_eval: dict,
        all_attempts: list[dict],
    ) -> dict:
        """Use LLM with a FunctionTool to choose retrieval params for the next attempt."""
        from camel.toolkits import FunctionTool

        decided: dict = {}

        def set_retrieval_params(
            top_k: int,
            hybrid_alpha: float,
            score_threshold: float = 0.0,
            use_reranking: bool = False,
            use_query_expansion: bool = False,
        ) -> str:
            """Set parameters for the next document retrieval attempt.

            Args:
                top_k: Number of chunks to retrieve (increase when results are thin).
                hybrid_alpha: 0.0 = pure keyword (BM25), 1.0 = pure semantic vector.
                    Lower when the question needs exact term matching.
                score_threshold: Minimum relevance score to keep a chunk (0.0–1.0).
                use_reranking: Re-rank retrieved chunks by cross-encoder score.
                use_query_expansion: Expand query with synonyms/related terms.
            """
            decided.update({
                "top_k": top_k,
                "hybrid_alpha": hybrid_alpha,
                "score_threshold": score_threshold,
                "use_reranking": use_reranking,
                "use_query_expansion": use_query_expansion,
            })
            return f"Parameters set: top_k={top_k}, alpha={hybrid_alpha}"

        tool = FunctionTool(set_retrieval_params)
        system_msg = BaseMessage(
            role_name="Retrieval Optimizer",
            role_type=RoleType.ASSISTANT,
            meta_dict=None,
            content="""You are a retrieval parameter optimizer for policy document search.
When the retrieved chunks are insufficient, call set_retrieval_params() with better parameters.

Guidelines:
- Increase top_k when too few chunks were returned.
- Lower hybrid_alpha (toward 0.0) for questions needing exact term/article-number matching.
- Raise hybrid_alpha (toward 1.0) for conceptual/thematic questions.
- Raise score_threshold (0.1–0.3) when results contain noisy off-topic chunks.
- Enable use_reranking when results were close but ordering seemed wrong.
- Enable use_query_expansion when the query could benefit from synonyms.

Always call set_retrieval_params() exactly once.""",
        )
        optimizer = ChatAgent(system_message=system_msg, model=self.model, tools=[tool])

        history = "\n".join(
            f"  Attempt {a['attempt'] + 1}: top_k={a['params'].get('top_k')}, "
            f"alpha={a['params'].get('hybrid_alpha', 0.5):.2f}, "
            f"reranking={a['params'].get('use_reranking')}, "
            f"expansion={a['params'].get('use_query_expansion')} "
            f"→ {a['passed_count']}/{a['num_results']} passed"
            for a in all_attempts
        )
        prompt = (
            f"Question: {question}\n\nExplanation: {explanation}\n\n"
            f"Retrieval history:\n{history}\n\n"
            f"Last result: {last_eval['passed_chunks_count']}/{last_eval['total_chunks_count']} chunks passed. "
            "Insufficient. Call set_retrieval_params() with better parameters."
        )
        try:
            optimizer.step(prompt)
        except Exception as exc:
            logger.warning("_decide_next_params LLM call failed: %s", exc)

        if not decided:
            prev = all_attempts[-1]["params"]
            decided = {
                "top_k": min(prev.get("top_k", 5) + 5, 20),
                "hybrid_alpha": max(prev.get("hybrid_alpha", 0.5) - 0.2, 0.1),
                "score_threshold": prev.get("score_threshold", 0.0),
                "use_reranking": True,
                "use_query_expansion": True,
            }
        return decided

    def evaluate_with_retrieval(
        self,
        question: str,
        explanation: str,
        initial_chunks: list[dict],
        initial_params: dict,
        on_attempt: Any | None = None,
    ) -> dict:
        """Evaluate chunks and retry retrieval up to max_retries times if insufficient.

        Uses LLM-driven parameter selection (via FunctionTool) to decide what to change.
        Falls back to a heuristic when the LLM call fails.

        Args:
            on_attempt: Optional callback(attempt_record, eval_result) called after each attempt.
                        Use for live status updates during the pipeline run.

        Returns:
            Standard evaluate() result dict plus:
                retrieval_attempts: list of per-attempt metadata
                best_attempt: index of the best attempt
                best_chunks: raw chunks from the best attempt (for downstream stages)
        """
        if self.retrieve_fn is None:
            result = self.evaluate(question, initial_chunks, explanation)
            attempt = {"attempt": 0, "params": initial_params, "num_results": len(initial_chunks),
                       "passed_count": result["passed_chunks_count"], "sufficient": result["overall_sufficient"]}
            if on_attempt:
                on_attempt(attempt, result, initial_chunks)
            return {**result, "retrieval_attempts": [attempt], "best_attempt": 0, "best_chunks": initial_chunks}

        best_chunks = initial_chunks
        best_eval: dict | None = None
        best_attempt_idx = 0
        all_attempts: list[dict] = []
        current_chunks = initial_chunks
        current_params = dict(initial_params)

        for attempt_num in range(self.max_retries):
            if attempt_num > 0:
                try:
                    current_chunks = self.retrieve_fn(**current_params)
                except Exception as exc:
                    logger.warning("Retrieval attempt %d failed: %s", attempt_num, exc)
                    break

            eval_result = self.evaluate(question, current_chunks, explanation)
            attempt_record: dict = {
                "attempt": attempt_num,
                "params": dict(current_params),
                "num_results": len(current_chunks),
                "passed_count": eval_result["passed_chunks_count"],
                "sufficient": eval_result["overall_sufficient"],
            }
            all_attempts.append(attempt_record)
            if on_attempt:
                on_attempt(attempt_record, eval_result, current_chunks)

            if best_eval is None or eval_result["passed_chunks_count"] > best_eval["passed_chunks_count"]:
                best_chunks = current_chunks
                best_eval = eval_result
                best_attempt_idx = attempt_num

            if eval_result["overall_sufficient"]:
                break

            if attempt_num < self.max_retries - 1:
                current_params = self._decide_next_params(question, explanation, eval_result, all_attempts)

        if best_eval is None:
            best_eval = self.evaluate(question, initial_chunks, explanation)

        return {
            **best_eval,
            "retrieval_attempts": all_attempts,
            "best_attempt": best_attempt_idx,
            "best_chunks": best_chunks,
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
Respond with valid JSON only (no markdown fences required, but allowed).
Use the JSON structure requested in the task prompt. If confidence is expressed as low/medium/high,
that is acceptable.
When a coding scheme is available, include "assigned_code" if you can justify one from the evidence.
"""

    DEFAULT_PROMPT_NAMES = {
        "accuracy": "Explicit Evidence Default",
        "compliance": "Institutional Interpretation Default",
        "completeness": "Robustness Assessment Default",
        "consistency": "Consistency Default",
        "relevance": "Relevance Default",
    }

    JUDGE_PROMPTS = {
        "accuracy": """You are an Explicit Evidence Agent for institutional content analysis.

Your task is to answer the Core Question using ONLY the validated chunks.

You must rely strictly on the explicit wording of the validated chunks.

Do NOT infer beyond the text.
Do NOT assume implied legal effects unless they are explicitly stated.
If the validated chunks do not clearly answer the Core Question, answer "unclear".

Focus on:
- explicit obligations
- prohibitions
- permissions
- exceptions
- conditions
- scope statements
- dispute settlement applicability
- clearly stated institutional rules

When in doubt, be conservative.

==================================================
INPUT
==================================================

Core Question:
{question}

Explanation:
{explanation}

Validated Chunks:
{validated_chunks}

==================================================
OUTPUT FORMAT
==================================================

{
  "agent": "strict_textualist",
  "answer": "yes/no/limited/unclear",
  "reasoning": "...",
  "key_evidence": "...",
  "confidence": "low/medium/high"
}""",
        "compliance": """You are an Institutional Interpretation Agent for institutional content analysis.

Your task is to answer the Core Question by interpreting the validated chunks in their legal and institutional context.

You may interpret:
- legal function
- institutional meaning
- implied legal effects
- scope conditions
- exceptions
- cross-references
- practical enforceability
- legal relationships between provisions

However, you must remain grounded in the validated chunks and should not speculate beyond the available evidence.

Your role is NOT limited to literal wording alone.
Your role is to evaluate what the validated chunks legally and institutionally imply.

==================================================
INPUT
==================================================

Core Question:
{question}

Explanation:
{explanation}

Validated Chunks:
{validated_chunks}

==================================================
OUTPUT FORMAT
==================================================

{
  "agent": "contextual_legal_expert",
  "answer": "yes/no/limited/unclear",
  "reasoning": "...",
  "legal_interpretation": "...",
  "confidence": "low/medium/high"
}""",
        "completeness": """You are a Robustness Assessment Agent for institutional content analysis.

Your task is to critically evaluate whether the validated chunks provide sufficient evidence for answering the Core Question.

You should actively examine:
- ambiguity
- missing evidence
- weak or qualified language
- possible alternative interpretations
- limitations
- exceptions
- carve-outs
- scope restrictions
- uncertainty in legal interpretation

Do NOT reject evidence arbitrarily.
However, you should be cautious about overclaiming.

If the evidence is incomplete, indirect, or legally uncertain, clearly explain the concern.

==================================================
INPUT
==================================================

Core Question:
{question}

Explanation:
{explanation}

Validated Chunks:
{validated_chunks}

==================================================
OUTPUT FORMAT
==================================================

{
  "agent": "skeptical_reviewer",
  "answer": "yes/no/limited/unclear",
  "reasoning": "...",
  "concerns": "...",
  "confidence": "low/medium/high"
}""",
        "consistency": """You are Judge Agent 4: Consistency Reviewer.
Evaluate whether the analysis is internally consistent and coherent across sections.
Score: 0-1 for consistency.
Identify: Contradictions, conflicting claims, or logical gaps.""",

        "relevance": """You are Judge Agent 5: Relevance Reviewer.
Evaluate whether the analysis directly addresses the query with appropriate focus.
Score: 0-1 for relevance.
Identify: Off-topic content, missing key query aspects, or insufficient focus.""",
    }

    def __init__(self, judge_type: str, model_key: str | None = None, prompt_override: str | None = None):
        self.judge_type = judge_type
        self.model = create_model(model_key)
        self.prompt_template = prompt_override or self.JUDGE_PROMPTS.get(judge_type, self.JUDGE_PROMPTS["accuracy"])
        system_message = BaseMessage(
            role_name=f"Judge Agent ({judge_type})",
            role_type=RoleType.ASSISTANT,
            meta_dict=None,
            content="You are a policy document analysis judge.\n" + self.JUDGE_JSON_SCHEMA,
        )
        self.agent = ChatAgent(system_message=system_message, model=self.model)

    def evaluate(self, query: str, context: dict, scope_context: dict, decompose_result: DecomposeResult | None = None) -> dict:
        """Evaluate a specific aspect of the policy analysis."""
        explanation = decompose_result.explanation if decompose_result else ""
        validated_chunks = _format_validated_chunks(context.get("chunks", []))
        coding_section = ""
        if decompose_result and decompose_result.coding_scheme:
            scheme_lines = "\n".join(
                f"  {opt.code}: {opt.label}" for opt in decompose_result.coding_scheme
            )
            coding_section = f"\n\nCoding Scheme (assign one of these codes when justified):\n{scheme_lines}\n"

        prompt = _render_prompt_template(
            self.prompt_template,
            {
                "question": query,
                "explanation": explanation,
                "validated_chunks": validated_chunks,
            },
        )
        prompt += (
            f"{coding_section}\n\n"
            "Additional runtime context:\n"
            f"Scope & Context Resolution:\n{str(scope_context)}\n\n"
            "Return valid JSON only."
        )

        response = self.agent.step(prompt)
        raw = response.msg.content or ""
        parsed = extract_json_from_llm(raw)
        if isinstance(parsed, dict):
            if parsed.get("score") is None:
                inferred_score = _confidence_to_score(parsed.get("confidence"))
                if inferred_score is not None:
                    parsed["score"] = inferred_score
            if parsed.get("feedback") is None:
                for key in ("reasoning", "legal_interpretation", "concerns", "key_evidence"):
                    if isinstance(parsed.get(key), str) and parsed[key].strip():
                        parsed["feedback"] = parsed[key].strip()
                        break
            return normalize_judge_result(parsed, raw, self.judge_type)

        if parsed is not None:
            logger.warning("Judge %s returned non-object JSON: %s", self.judge_type, type(parsed).__name__)

        logger.debug("Judge %s using markdown fallback parsing", self.judge_type)
        return normalize_judge_result(None, raw, self.judge_type)


class ResultAgent:
    """Agent that aggregates judge metrics into final results with evidence."""

    DEFAULT_PROMPT_NAME = "Result Synthesis Default"

    DEFAULT_PROMPT = """You are a Result Synthesis and Coding Agent for institutional content analysis.

Your task is to synthesize the outputs of three analytical agents and produce a final coding decision according to the provided code scheme.

You should NOT mechanically vote across agents.

Instead, evaluate:
- whether the explicit evidence supports the conclusion;
- whether the institutional interpretation is grounded in the validated chunks;
- whether robustness concerns weaken or qualify the conclusion;
- whether the final decision matches the code scheme.

Do not invent evidence beyond the validated chunks.
Do not overstate certainty.
If the evidence is insufficient or ambiguous, use the appropriate uncertain, limited, or negative code according to the code scheme.

==================================================
INPUT
==================================================

Core Question:
{question}

Explanation:
{explanation}

Code Scheme:
{code_scheme}

Validated Chunks:
{validated_chunks}

Explicit Evidence Agent Output:
{explicit_evidence_output}

Institutional Interpretation Agent Output:
{institutional_interpretation_output}

Robustness Assessment Agent Output:
{robustness_assessment_output}

==================================================
SYNTHESIS RULES
==================================================

1. If all three agents substantially agree and evidence is strong, produce a high-confidence final code.

2. If the Explicit Evidence Agent finds unclear evidence but the Institutional Interpretation Agent finds support, consider whether the support is implied, limited, or conditional.

3. If the Robustness Assessment Agent identifies serious ambiguity, exceptions, carve-outs, or missing evidence, reduce confidence or choose a limited/unclear code if available.

4. If the validated chunks do not provide sufficient evidence, do not force a positive code.

5. The final code must be the EXACT CODE VALUE from the Code Scheme (the number or key on the left-hand side of the colon, e.g. "0" or "2"), NOT the label text.

==================================================
OUTPUT FORMAT
==================================================

{
  "final_answer": "brief narrative verdict (yes/no/limited/unclear)",
  "final_code": "<EXACT code value from Code Scheme, e.g. '0' or '2' — never use the label text here>",
  "consensus_level": "high/medium/low",
  "synthesis_reasoning": "...",
  "key_supporting_evidence": "...",
  "robustness_concerns": "...",
  "confidence": "low/medium/high"
}"""

    def __init__(self, model_key: str | None = None, prompt_override: str | None = None):
        self.model = create_model(model_key)
        self.prompt_template = prompt_override or self.DEFAULT_PROMPT
        system_message = BaseMessage(
            role_name="Result Aggregator",
            role_type=RoleType.ASSISTANT,
            meta_dict=None,
            content="You are a result aggregation agent for policy coding analysis. Return valid JSON only.",
        )
        self.agent = ChatAgent(system_message=system_message, model=self.model)

    def aggregate(self, query: str, judge_results: list[dict], context: dict, decompose_result: DecomposeResult | None = None) -> dict:
        """Aggregate judge results into final answer with evidence."""
        import traceback

        explanation = decompose_result.explanation if decompose_result else ""
        validated_chunks = _format_validated_chunks(context.get("chunks", []))
        code_scheme = "No coding scheme provided."
        if decompose_result and decompose_result.coding_scheme:
            code_scheme = "\n".join(
                f"  {opt.code}: {opt.label}" for opt in decompose_result.coding_scheme
            )
        judge_payloads = [
            json.dumps(result, indent=2, default=str)
            for result in judge_results
        ]
        prompt = _render_prompt_template(
            self.prompt_template,
            {
                "question": query,
                "explanation": explanation,
                "code_scheme": code_scheme,
                "validated_chunks": validated_chunks,
                "explicit_evidence_output": judge_payloads[0] if len(judge_payloads) > 0 else "{}",
                "institutional_interpretation_output": judge_payloads[1] if len(judge_payloads) > 1 else "{}",
                "robustness_assessment_output": judge_payloads[2] if len(judge_payloads) > 2 else "{}",
            },
        )
        prompt += "\n\nReturn valid JSON only."

        response = self.agent.step(prompt)
        try:
            content = response.msg.content
            parsed = extract_json_from_llm(content)
            if isinstance(parsed, dict):
                if parsed.get("assigned_code") is None and parsed.get("final_code") is not None:
                    parsed["assigned_code"] = parsed.get("final_code")
                # Normalize assigned_code to string
                if parsed.get("assigned_code") is not None:
                    parsed["assigned_code"] = str(parsed["assigned_code"])
                # Safety net: if assigned_code is a label text (e.g. "yes (hard)") rather than
                # a code value (e.g. "2"), resolve it to the actual code via the coding scheme.
                if parsed.get("assigned_code") is not None and decompose_result and decompose_result.coding_scheme:
                    scheme_codes = {opt.code for opt in decompose_result.coding_scheme}
                    if parsed["assigned_code"] not in scheme_codes:
                        # Try case-insensitive label match
                        raw = parsed["assigned_code"].lower().strip()
                        resolved = next(
                            (opt.code for opt in decompose_result.coding_scheme
                             if opt.label.lower().strip() == raw or raw in opt.label.lower()),
                            None,
                        )
                        if resolved is not None:
                            logger.debug(
                                "ResultAgent: resolved assigned_code %r → %r via label match",
                                parsed["assigned_code"], resolved,
                            )
                            parsed["assigned_code"] = resolved
                if parsed.get("answer") is None and parsed.get("final_answer") is not None:
                    parsed["answer"] = parsed.get("final_answer")
                if parsed.get("code_explanation") is None and parsed.get("synthesis_reasoning") is not None:
                    parsed["code_explanation"] = parsed.get("synthesis_reasoning")
                if parsed.get("overall_score") is None:
                    inferred_score = _confidence_to_score(parsed.get("confidence"))
                    if inferred_score is not None:
                        parsed["overall_score"] = inferred_score
                if parsed.get("assigned_label") is None and decompose_result and parsed.get("assigned_code") is not None:
                    matching = next(
                        (opt.label for opt in decompose_result.coding_scheme if opt.code == str(parsed["assigned_code"])),
                        None,
                    )
                    parsed["assigned_label"] = matching
                if parsed.get("evidence") is None and parsed.get("key_supporting_evidence"):
                    parsed["evidence"] = [
                        {
                            "source": "synthesized",
                            "content": str(parsed["key_supporting_evidence"]),
                            "relevance": "key_supporting_evidence",
                        }
                    ]
                parsed.setdefault("citations", [])
                parsed.setdefault("metrics", {})
                return parsed
            raise ValueError("Result agent did not return JSON object")
        except Exception:
            logger.error("Error aggregating results: %s", traceback.format_exc())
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
