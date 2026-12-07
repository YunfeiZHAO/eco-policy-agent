"""Agent definitions for multi-agent policy document analysis.

This module contains all agent implementations used by the multi-agent workflow.
"""

from __future__ import annotations

import json
from copy import deepcopy
import logging
import os
import re
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from camel.agents import ChatAgent
from camel.messages import BaseMessage
from camel.types import RoleType
from pydantic import BaseModel as PydanticBaseModel

from schema_to_workforce.utils.llm_response import extract_json_from_llm, normalize_judge_result
from schema_to_workforce.utils.model_utils import create_model
from schema_to_workforce.rag.evidence_context import (
    EVIDENCE_VERSION, JUDGE_HANDOFF_POLICY, chunk_id, context_request_key, format_evidence, merge_chunks,
    citation_supports_group, quote_exists, review_result, validate_evidence_groups,
)
from schema_to_workforce.rag.evidence_scope import SCOPE_OUTPUT_RULES, validate_scope_checks
from schema_to_workforce.rag.evidence_bindings import EvidenceBindings, format_model_evidence
from schema_to_workforce.rag.compact_requirements import (
    REQUIREMENTS_VERSION, RELEVANCE_RULES, RELEVANCE_CONTRACT, RESULT_SCOPE_RULES, RESULT_CONTRACT,
    screening_source_errors,
)
from schema_to_workforce.rag.judge_inputs import format_judge_evidence, judge_handoff_facts, judge_coverage
from schema_to_workforce.rag.result_validation import validate_result_delivery
from schema_to_workforce.rag.delivery_gaps import DELIVERY_POLICY, OUTPUT_RULES, output_gaps
from schema_to_workforce.rag.judge_opinion import judge_opinion
from schema_to_workforce.rag.coding_decision import DECISION_RULES, DECISION_VERSION, coverage_prompt, current_coding_prompt
from schema_to_workforce.rag.judge_disagreement import (
    DISAGREEMENT_RULES, assess_judge_disagreement, judge_code_summary,
)
from schema_to_workforce.rag.coding_basis import BASIS_RULES, VERIFICATION_POLICY, assess_basis, apply_basis_policy, decision_code, original_decision
from schema_to_workforce.rag.result_inputs import (
    EXACT_QUESTION_RULES, RESULT_INPUT_RULES, RESULT_INPUT_VERSION,
    result_context, result_judge_handoff,
)
from schema_to_workforce.rag.prompt_payloads import (
    compact_evidence_payload, judge_handoff, model_json, restricted_coverage, partition_originals,
)
from schema_to_workforce.utils.context_budget import (
    budgeted_step, conservative_size, ContextBudgetExceeded, evidence_messages, fit_coverage_request,
)

logger = logging.getLogger(__name__)


def _source_agent(**kwargs):
    """Original evidence uses a checked budget, never an LLM-written summary."""
    if isinstance(getattr(kwargs.get("model"), "evidence_input_budget", None), int):
        kwargs["summarize_threshold"] = None
    return ChatAgent(**kwargs)


def _assess_coding_basis(candidate, context, task, model):
    def verifier(rules, backend):
        return _source_agent(system_message=BaseMessage(role_name="Result Reasoning Reviewer",
            role_type=RoleType.ASSISTANT, meta_dict=None, content=rules), model=backend)
    return assess_basis(candidate, context.get("chunks", []), task,
        context.get("verification_coverage", {}), model, verifier, context.get("source_availability"))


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
        matches = list(re.finditer(r"(\d+)\s*:", cl))
        for idx, match in enumerate(matches):
            start = match.end()
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(cl)
            label = cl[start:end].strip(" ;,")
            if label:
                coding_scheme.append(CodingOption(code=match.group(1), label=label))

    return DecomposeResult(question=question, explanation=explanation, coding_scheme=coding_scheme)


def _render_prompt_template(template: str, values: dict[str, str]) -> str:
    """Replace simple named placeholders without requiring escaped JSON braces."""
    rendered = template
    for key, value in values.items():
        rendered = rendered.replace(f"{{{key}}}", value)
    return rendered


def _format_validated_chunks(chunks: list[dict[str, Any]]) -> str:
    return format_model_evidence(chunks)


def _handoff_context(context: dict) -> str:
    """Transmit retrieval gaps as caveats, never as evidence or a global veto."""
    if not context.get("context_retrieval"):
        return ""
    return ("\nCANDIDATE HANDOFF: These are relevant ORIGINAL candidates, not pre-approved "
            "support for a code. Read ALL supplied passages, including low-scoring and incomplete "
            "candidates. Successful supplements are separate originals. A failed or pending lookup "
            "does not invalidate other independent evidence. Decide which gaps affect the actual "
            "provisions you rely on; do not invent missing text or treat lookup failure as code 0/NA. "
            "Retain a primary-text code with review when an unread auxiliary reference may change its scope or exception. Establish necessary combinations and applicability yourself. Retrieval notes are not treaty text.\n"
            "Under context_hop_limit=1, only direct Relevance requests are fulfilled. "
            "References discovered in supplements remain unread unless independently retrieved. "
            "No Judge request starts another lookup. If an unread original prevents reliable coding, "
            "leave assigned_code null and record its locator and why it is necessary in review_gaps; "
            "otherwise explain why the remaining gap does not prevent the proposed code.\n"
            + json.dumps(context["context_retrieval"], ensure_ascii=False, separators=(",", ":")))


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


CODING_STRENGTH_RULES = """
==================================================
CODING STRENGTH RULES
==================================================

When the code scheme distinguishes soft and hard commitments, use these rules:

- Hard commitment: assign the hard/highest affirmative code supported by the code scheme when the validated chunks contain a directly relevant mandatory obligation, prohibition, or requirement. Mandatory language includes "shall", "must", "shall adopt or maintain", "shall not", "is required to", "prohibit", or "proscribe".
- Soft commitment: assign the soft affirmative code only when the validated chunks contain only aspirational, cooperative, best-efforts, recognition, promotion, or encouragement language, such as "recognise", "endeavour", "promote", "encourage", "cooperate", "as appropriate", or "subject to cooperation", without a directly relevant mandatory obligation.
- If the same article contains both mandatory language and soft cooperation language, do not downgrade the mandatory clause to soft merely because nearby paragraphs are cooperative.
- If at least one validated chunk directly answers the Core Question with mandatory legal language, do not answer "unclear" unless a specific exception in the validated chunks negates or makes that obligation inapplicable.
- For consumer protection questions, language such as "Each Party shall adopt or maintain consumer protection laws" is hard evidence for a hard affirmative code when the code scheme includes yes (hard).
"""


RELEVANCE_EVIDENCE_RULES = """
==================================================
RELEVANCE EVIDENCE SUFFICIENCY RULES
==================================================

A retrieved passage must provide decision-useful evidence for the specific coding question, not merely mention related terms.

Assign score 3 or lower, with judge_passed=false, when:
- The passage is only a heading, title, table of contents entry, or article name without operative text.
- The passage is a truncated fragment that starts or ends in the middle of a clause and does not show the complete legal rule.
- The passage only contains a cross-reference, carve-out, exception, or compatibility phrase without the surrounding operative clause needed to understand what is being reconciled or protected.
- The passage merely mentions an institution, chapter, treaty, or legal area such as "TRIPS Agreement" or "Intellectual Property" without explicitly connecting it to the e-commerce/digital trade provision required by the question.
- The question requires an explicit mention of e-commerce/digital trade together with another policy area, and the passage only shows one side of that relationship.

For questions asking whether e-commerce/digital trade is reconciled with intellectual property, a fragment such as "obligations in the TRIPS Agreement or with Chapter 13 (Intellectual Property)" is not sufficient by itself. It should receive score 3 or lower unless the passage also shows the relevant e-commerce/digital trade obligation and how it is limited by, preserves, or otherwise reconciles with IP rights.

Use score 4 or 5 only when the passage contains enough surrounding operative text for a human coder to make the coding decision from that passage.
"""

CODEBOOK_INTERPRETATION_RULES = """
CODEBOOK EXAMPLES AND EXPLICIT REQUIREMENTS:
Wording introduced by 'e.g.', 'for example', 'could include' or 'among others'
illustrates possible provisions; it is not a mandatory list of phrases to find.
Assess the legal function actually stated by the supplied text and its verified
relationships. Do not require an example's literal words merely because the
codebook gives that example. Conversely, preserve explicit requirements such as
'coded only if', a specified chapter/sector, or an express reference to content,
fees or algorithms. Examples do not relax those requirements. Explain whether
the actual rule answers the question; headings or related keywords alone are
not enough. Do not automatically accept a conflict clause or cooperation clause.
"""

INDEPENDENT_BUNDLE_RULES = """
INDEPENDENT EVIDENCE-SET ASSESSMENT:
Reassess the ORIGINAL passages and their text-supported relationships afresh.
No earlier individual scores or relevance rationales are supplied for this step.
A passage insufficient alone may contribute to a sufficient connected group.
Do not treat a low individual score as a veto, and do not force a positive result
merely because several related passages were retrieved. Explain the operative
connection and scope from the sources themselves. Evaluate one independently
sufficient article and necessary combinations separately.
"""

EVIDENCE_RELATION_RULES = """
EVIDENCE RELATION RULES (apply also to custom prompts):
- First establish that the text answers the exact coding question, then assess
  its strength. A soft commitment about a related topic is not a soft YES to
  the target question. Missing evidence is not code 0, code 1, or 'limited'.
- A storage chunk can contain multiple articles. Read each article and paragraph
  separately. Cooperation language in one article does not modify the next.
- Supplementary evidence describes scope, conditions, exceptions, or references.
  It must have a text-supported relationship to direct evidence; it cannot
  support a positive code by itself. A score-3 fragment can be useful together
  with a related article even though it is insufficient alone.
- Chapter/Title locations come from the source headings. Same-page proximity,
  common keywords, or being in one chunk do not establish applicability.
- Do not invent referenced chapter titles. Use the supplied resolved headings;
  if a required reference remains unresolved, report missing evidence.
- Follow the supplied codebook scope. Identify sector-specific restrictions
  (e.g. financial services) explicitly; do not silently generalize them.
- For data-flow exceptions identify the data-flow rule, the exception, and the
  quoted text connecting them. Generic privacy/cooperation provisions alone
  do not establish an exception to free movement of data. Apply any alternative
  route explicitly allowed by the supplied codebook explanation.
- For least-restrictive-measure questions identify the necessity/proportionality
  rule or the general-exception route allowed by the codebook, including scope.
- Select supplied evidence; the program attaches source IDs and original text.
""" + SCOPE_OUTPUT_RULES + CODEBOOK_INTERPRETATION_RULES + DECISION_RULES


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
        self.model_key = model_key
        if model_key == "deepseek-chat":
            self.model = None
            self.agent = None
            return

        self.model = create_model(model_key)
        system_message = BaseMessage(
            role_name="Input Decomposer",
            role_type=RoleType.ASSISTANT,
            meta_dict=None,
            content=self._get_system_prompt(),
        )
        self.agent = _source_agent(system_message=system_message, model=self.model)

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
        if self.model_key == "deepseek-chat":
            text_result = _parse_policy_task_text(raw_input)
            if text_result and text_result.question and text_result.coding_scheme:
                return text_result
            raw = self._decompose_with_deepseek_http(raw_input)
            if raw:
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
                        logger.exception("Failed to build DecomposeResult from DeepSeek JSON")
            return DecomposeResult(question=raw_input, explanation="", coding_scheme=[])

        prompt = f"""Parse this raw policy coding task into the structured JSON format:

{raw_input}

Extract:
- The core policy question (single sentence)
- Any contextual explanation or coding guidance
- The coding scheme options with their code values and descriptive labels"""

        response = budgeted_step(self.agent, prompt, getattr(self, "model", None))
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

    def _decompose_with_deepseek_http(self, raw_input: str) -> str:
        prompt = f"""Parse this raw policy coding task into the structured JSON format:

{raw_input}

Extract:
- The core policy question (single sentence)
- Any contextual explanation or coding guidance
- The coding scheme options with their code values and descriptive labels"""
        api_key = os.getenv("DEEPSEEK_API_KEY")
        if not api_key:
            raise ValueError("No DeepSeek API key configured. Set DEEPSEEK_API_KEY.")

        payload = json.dumps({
            "model": "deepseek-chat",
            "messages": [
                {"role": "system", "content": self._get_system_prompt()},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0,
            "max_tokens": 1000,
        }).encode("utf-8")
        request = urllib.request.Request(
            os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/") + "/chat/completions",
            data=payload,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                data = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            logger.exception("DeepSeek direct decompose call failed: %s", exc)
            return ""
        return data.get("choices", [{}])[0].get("message", {}).get("content", "") or ""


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
        self.max_retries = max_retries  # Formal search rounds, including the initial search.
        system_message = BaseMessage(
            role_name="Relevance Evaluator",
            role_type=RoleType.ASSISTANT,
            meta_dict=None,
            content=self._get_system_prompt(),
        )
        self.agent = _source_agent(system_message=system_message, model=self.model)

    def _get_system_prompt(self) -> str:
        custom = self._scoring_prompt or ""
        for rule in (DECISION_RULES, SCOPE_OUTPUT_RULES, RELEVANCE_CONTRACT):
            custom = custom.replace(rule.strip(), "")
        custom = re.sub(
            r"(?ms)^=+\s*\nOUTPUT FORMAT\s*\n=+\s*\n.*?(?=^=+\s*\n[A-Z][A-Z &]+\s*\n=+|\Z)",
            "", custom)
        return (custom + "\n" + RELEVANCE_RULES + "\n" + CODEBOOK_INTERPRETATION_RULES
                + "\n" + EXACT_QUESTION_RULES)

    _MAX_RETRIES = 3

    def _evaluate_chunk(self, index: int, source: str, content: str, question: str, explanation: str,
                        evidence_chunk: dict | None = None) -> dict:
        """Screen once; only transport failures may retry in a fresh conversation."""
        supplied_chunks = getattr(content, "chunks", [])
        if evidence_chunk is None and supplied_chunks:
            evidence_chunk = supplied_chunks[0]
        prompt = ("Core Question:\n" + question + "\nExplanation:\n" + explanation
                  + "\nRetrieved Passage:\n" + str(content) + "\n" + RELEVANCE_CONTRACT)
        # Each thread needs its own ChatAgent instance (ChatAgent is not thread-safe)
        system_message = BaseMessage(
            role_name="Relevance Evaluator",
            role_type=RoleType.ASSISTANT,
            meta_dict=None,
            content=self._get_system_prompt(),
        )
        prompt += "\n" + OUTPUT_RULES
        raw, received, last_exc = "", False, None
        input_audit = []
        # Transport failures may retry in a fresh conversation. Once any reply
        # arrives, missing fields/invalid JSON never cause another model call.
        for attempt in range(self._MAX_RETRIES):
            try:
                agent = _source_agent(system_message=system_message, model=self.model)
                response = budgeted_step(agent, prompt, getattr(self, "model", None), input_audit)
                raw, received = response.msg.content or "", True
                break
            except ContextBudgetExceeded as exc:
                last_exc = exc
                break
            except Exception as exc:
                last_exc = exc
                logger.warning("Relevance transport attempt %d failed: %s", attempt + 1, type(exc).__name__)
        parsed = extract_json_from_llm(raw) if received else None
        scope_errors = []
        if isinstance(parsed, dict):
            if evidence_chunk is not None:
                parsed = EvidenceBindings(supplied_chunks or [evidence_chunk]).output(parsed)
                scope_errors = screening_source_errors(parsed, [evidence_chunk])
            gaps = output_gaps("relevance", parsed,
                ("reasoning", "context_status", "context_requests"), scope_errors,
                check_scope_explanations=False)
            status = parsed.get("context_status")
            if not isinstance(status, str) or status not in {"irrelevant", "needs_context", "sufficient"}:
                gaps += output_gaps("relevance", {}, errors=["筛选状态缺失或无效；保留候选。"])
            if parsed.get("context_status") == "needs_context" and not parsed.get("context_requests"):
                gaps += output_gaps("relevance", {}, errors=["需要补取但没有具体目标；保留原文和缺口，不编造请求。"])
            try:
                score = int(parsed.get("score"))
                if isinstance(parsed.get("score"), bool) or score not in range(1, 6):
                    raise ValueError("Score outside 1..5")
            except (TypeError, ValueError, OverflowError):
                score = None
                if "score" in parsed:
                    gaps += output_gaps("relevance", {}, errors=["旧版相关性评分不是1至5的整数；保留候选。"])
            return {"index": index, "source": source, "score": score,
                "judge_passed": score is not None and score >= 4,
                "reasoning": parsed.get("reasoning"), "confidence": parsed.get("confidence"),
                "evidence_role": parsed.get("evidence_role", "candidate"),
                "missing_evidence": parsed.get("missing_evidence", []),
                "scope_check": parsed.get("scope_check"), "raw_model_output": raw,
                "raw_model_attempts": [raw], "explanation_validation_errors": scope_errors,
                "evidence_bindings": parsed.get("evidence_bindings"),
                "context_status": status if isinstance(status, str) else "candidate",
                "context_requests": parsed.get("context_requests", []),
                "delivery_gaps": gaps, "output_delivery_policy": DELIVERY_POLICY,
                "input_budget_audit": input_audit}
        gaps = output_gaps("relevance", parsed)
        if received:
            gaps[0]["raw_reply"] = raw
        return {"index": index, "source": source, "score": None, "judge_passed": False,
            "reasoning": None, "confidence": None, "context_status": "candidate",
            "context_requests": [], "raw_model_output": raw,
            "raw_model_attempts": [raw] if received else [],
            "delivery_gaps": gaps,
            "output_delivery_policy": DELIVERY_POLICY, "input_budget_audit": input_audit,
            "evaluation_error": "Relevance reply is not a JSON object" if received else str(last_exc),
            "input_budget_exceeded": isinstance(last_exc, ContextBudgetExceeded)}

    def _evaluate_bundle(self, question: str, explanation: str, chunks: list[dict], judgments: list[dict],
                         repair_errors: list[str] | None = None, *,
                         _preflight: bool = False, _packet: bool = False) -> dict | bool:
        prompt = f"""Assess the evidence as a SET, after reading separate articles.
Core question: {question}
Codebook explanation (do not add scope rules): {explanation}
Candidates:
{format_model_evidence(chunks)}
{INDEPENDENT_BUNDLE_RULES}

Return JSON:
{{
  "evidence_groups": [{{
    "sufficient": true,
    "support_mode": "any_one or combined",
    "chunk_ids": ["selected passage selectors, e.g. E1"],
    "direct_chunk_ids": ["selectors answering the target question"],
    "reasoning": "why this group answers the target, including scope",
    "scope_checks": [{{"chunk_id": "selected passage selector",
      "status": "applies|limited|not_applicable|unresolved", "reasoning": "position AND operative scope effect",
      "references": [{{"reference_id": "reference selector for that passage, e.g. R1",
                       "reasoning": "applicability effect"}}]}}],
    "connections": [{{"from_id": "direct passage selector", "to_id": "supplement selector",
      "quote_chunk_id": "selector containing the operative connecting rule",
      "relationship": "how the supplement applies"}}]
  }}],
  "missing_evidence": ["concrete missing information"],
  "negative_assessment": null,
  "review_gaps": [],
  "scope_requests": [{{"chunk_id": "candidate selector; omit for verification", "reference_id": "reference selector",
                      "request_type": "reference|scope|definition|continuation|verification|container_text",
                      "target_node_id": "verified advertised node ID when no reference selector exists",
                      "term": "exact source term for a definition request",
                      "reason": "specific missing original text and why it affects the answer"}}],
  "retry_queries": ["up to two short searches for that missing information"]
}}
An evidence group may be one direct article or several connected articles.
Use any_one when each direct article independently answers the target question;
only one of those articles is needed for the final decision, others are helpful
context. Use combined when definitions, exceptions, scope, or fragments must be
read together to establish the answer. Do not mark incomplete fragments any_one.
The program copies the exact original text for every selected known passage,
including supplementary evidence, and attaches all source IDs and locations.
Do not output quotes or copy mechanical location/target IDs. Explain scope and
each required reference yourself. Independent alternatives need only one
verifiable direct passage. For necessary combinations choose the passage
containing the connecting rule and explain the relationship; the program
attaches its original text. Candidate links alone are not proof.
When no group is sufficient return an empty evidence_groups array, explain what
is missing, and supply different targeted queries; do not force a positive code.
{EVIDENCE_RELATION_RULES}
"""
        prompt += _handoff_context({"context_retrieval": {
            "outcomes": getattr(self, "_context_outcomes", []),
            "note": "Judge receives every non-irrelevant candidate even if no group is sufficient yet."}})
        prompt += "\nPROGRAM SOURCE COVERAGE (source facts, not a legal decision):\n" + json.dumps(
            coverage_prompt(getattr(self, "_coverage_snapshot", {})), ensure_ascii=False)
        prompt += ("\nWhen no positive group is available, assess the required negative-check scope. "
            "Do not treat all-unrelated Top-K results as proof of NO. Issue up to two targeted retry_queries "
            "or up to three scope_requests with request_type=verification, target_node_id selected from "
            "article_targets, and reason explaining how that specific original can change this answer. "
            "Verification requests need no existing chunk_id; do not invent targets or request whole chapters. "
            "A complete negative check can return evidence_groups=[] with a negative_assessment, "
            "reviewed originals, and no further requests; the downstream agents still decide the code. "
            "For genuinely missing material also return review_gaps with missing_material, why_material "
            "and a concrete locator. Merely asking for more evidence indefinitely is not a decision.\n")
        prompt += ("\nNecessary original references may be followed until complete; there is no total "
            "supplement-batch limit. A fetched original can reveal another necessary reference. "
            "Explain how each request can change this exact answer. Reuse supplied originals and "
            "their existing links; do not repeat fulfilled requests or expand unrelated references.\n")
        prompt += "\n" + EXACT_QUESTION_RULES + (
            "\nRELEVANCE ROLE: Select originals for Judge examination, including contrary "
            "evidence. Sufficiency is a routing judgment, not a final code or approval of YES. "
            "Do not declare the coding criteria satisfied merely because words appear.\n")
        if repair_errors:
            prompt += ("\nRepair the preceding evidence selection using these SAME source passages. "
                       "Explain missing scope, required references, or necessary connections. "
                       "The program supplies original text and IDs. Reassess sufficiency normally; "
                       "do not invent a supporting interpretation to pass a check.\n"
                       + json.dumps(repair_errors, ensure_ascii=False))
        agent = _source_agent(system_message=BaseMessage(role_name="Evidence Set Evaluator",
            role_type=RoleType.ASSISTANT, meta_dict=None, content=(
                "You assess whether original treaty excerpts, individually or in connected groups, "
                "provide sufficient evidence for the exact coding question. Return the evidence_groups, "
                "missing_evidence and retry_queries JSON schema requested in the user message. "
                "You are not scoring a single passage. Individual scores do not determine set sufficiency.\n"
                + INDEPENDENT_BUNDLE_RULES + EVIDENCE_RELATION_RULES)), model=self.model)
        if _preflight:
            budget = getattr(getattr(self, "model", None), "evidence_input_budget", None)
            return not isinstance(budget, int) or conservative_size(evidence_messages(agent, prompt)) <= budget
        try:
            raw = budgeted_step(agent, prompt, getattr(self, "model", None)).msg.content
            parsed = extract_json_from_llm(raw)
            if not isinstance(parsed, dict):
                raise ValueError("Evidence-set response is not an object")
            return {**EvidenceBindings(chunks).output(parsed), "raw_model_output": raw}
        except Exception as exc:
            if isinstance(exc, ContextBudgetExceeded) and not _packet and len(chunks) > 1:
                try:
                    return self._evaluate_bundle_packets(question, explanation, chunks, repair_errors)
                except Exception as packet_exc:
                    exc = packet_exc
            logger.warning("Evidence-set evaluation failed: %s", exc)
            return {"evidence_groups": [], "missing_evidence": [], "retry_queries": [],
                    "evaluation_error": (str(exc) if isinstance(exc, ContextBudgetExceeded)
                                         else "Evidence-set evaluation failed; review required."),
                    "input_budget_exceeded": isinstance(exc, ContextBudgetExceeded),
                    "raw_model_output": locals().get("raw", "")}

    def _evaluate_bundle_packets(self, question, explanation, chunks, repair_errors=None):
        """Read all originals in bounded packets; never certify cross-packet absence."""
        coverage = getattr(self, "_coverage_snapshot", {})
        packets, readings = [], []

        def fits(packet):
            self._coverage_snapshot = restricted_coverage(coverage, packet)
            return self._evaluate_bundle(question, explanation, packet, [], repair_errors,
                                         _preflight=True, _packet=True) is True

        try:
            packets = partition_originals(chunks, fits)
            for packet in packets:
                self._coverage_snapshot = restricted_coverage(coverage, packet)
                output = self._evaluate_bundle(question, explanation, packet, [], repair_errors, _packet=True)
                readings.append({"chunk_ids": [chunk_id(c) for c in packet], "output": output})
        finally:
            self._coverage_snapshot = coverage
        result = {"bundle_input_policy": "all_originals_read_in_bounded_packets",
                  "packet_evaluations": readings, "negative_assessment": None,
                  "input_budget_exceeded": any(r["output"].get("input_budget_exceeded") for r in readings)}
        for field in ("evidence_groups", "missing_evidence", "scope_requests", "retry_queries", "review_gaps"):
            values, seen = [], set()
            for reading in readings:
                items = reading["output"].get(field, [])
                if not isinstance(items, list):
                    continue
                for value in items:
                    key = json.dumps(value, ensure_ascii=False, sort_keys=True)
                    if key not in seen:
                        values.append(value)
                        seen.add(key)
            result[field] = values
        errors = [r["output"]["evaluation_error"] for r in readings if r["output"].get("evaluation_error")]
        result["evaluation_error"] = "; ".join(errors) if errors else None
        return result

    def evaluate(self, question: str, chunks: list[dict], explanation: str = "", *,
                 triage_only: bool = False) -> dict:
        """Evaluate all chunks in parallel using a thread pool."""
        if not chunks and not getattr(self, "_coverage_snapshot", {}).get("article_targets"):
            return {"overall_sufficient": False, "passed_chunks_count": 0, "total_chunks_count": 0,
                    "chunks": [], "evidence_groups": [], "evidence_version": EVIDENCE_VERSION,
                    "missing_evidence": ["Operative text for: " + question], "retry_queries": []}
        indexed = []
        for i, chunk in enumerate(chunks):
            cid = chunk_id(chunk)
            origins = set(chunk.get("metadata", {}).get("context_for", []))
            companions = [c for c in chunks if chunk_id(c) != cid and
                (cid in c.get("metadata", {}).get("context_for", []) or chunk_id(c) in origins)]
            indexed.append((i, chunk.get("source", chunk.get("metadata", {}).get("source", "Unknown")),
                            format_model_evidence([chunk, *companions], scope_reports=False), chunk))

        chunk_results: list[dict] = [{}] * len(chunks)

        with ThreadPoolExecutor(max_workers=max(1, min(len(chunks), 8))) as pool:
            futures = {
                pool.submit(self._evaluate_chunk, i, source, content, question, explanation): i
                for i, source, content, chunk in indexed
            }
            for future in as_completed(futures):
                result = future.result()
                chunk_results[result["index"]] = result

        for item, chunk in zip(chunk_results, chunks):
            item["chunk_id"] = chunk_id(chunk)
            scope_errors = screening_source_errors(item, [chunk])
            item["scope_validation_errors"] = scope_errors
        excluded = {item["chunk_id"] for item in chunk_results
                    if item.get("context_status") == "irrelevant"
                    and isinstance(item.get("reasoning"), str) and item["reasoning"].strip()}
        requests = [request for item in chunk_results if item.get("context_status") == "needs_context"
                    for request in (item.get("context_requests") or []) if isinstance(request, dict)
                    and request.get("chunk_id") not in excluded
                    and isinstance(request.get("reason"), str) and request["reason"].strip()]
        model_errors = [item["evaluation_error"] for item in chunk_results if item.get("evaluation_error")]
        active = [c for c in chunks if chunk_id(c) not in excluded]
        if triage_only:
            # 1022: no evidence-set approval before the independent Judges.
            bundle = {"evidence_groups": [], "missing_evidence": [], "retry_queries": []}
        elif not active and not getattr(self, "_coverage_snapshot", {}).get("article_targets"):
            bundle = {"evidence_groups": [], "missing_evidence": ["All candidates were explicitly judged unrelated."],
                      "retry_queries": []}
        else:
            # The set evaluator reads originals and relationships, never the
            # passage scores. Only explicit irrelevance excludes a candidate.
            bundle = self._evaluate_bundle(question, explanation, active, chunk_results)
        groups, errors = validate_evidence_groups(bundle, active)
        bundle_attempts = [{"output": bundle, "validation_errors": errors}]
        if not groups and errors:
            # Repair formatting against the already retrieved originals once.
            # Searching a treaty for a validator's error message cannot fix it.
            bundle = self._evaluate_bundle(question, explanation, active, chunk_results,
                                           repair_errors=errors)
            groups, errors = validate_evidence_groups(bundle, active)
            bundle_attempts.append({"output": bundle, "validation_errors": errors})
        supported = {cid for group in groups for cid in group["chunk_ids"]}
        retained = {chunk_id(c) for c in active}
        direct = {cid for group in groups for cid in group["direct_chunk_ids"]}
        scope_by_id = {check["chunk_id"]: check for group in groups
                       for check in group.get("scope_checks", []) if isinstance(check, dict) and check.get("chunk_id")}
        for item in chunk_results:
            item["individually_passed"] = item["judge_passed"] and not item.get("scope_validation_errors")
            if item["chunk_id"] in scope_by_id:
                item["individual_scope_check"] = item.get("scope_check")
                item["scope_check"] = scope_by_id[item["chunk_id"]]
                item["scope_check_origin"] = "evidence_set_evaluation"
            item["retained_for_judges"] = item["chunk_id"] in retained
            item["validated_group_member"] = item["chunk_id"] in supported
            item["retention_reason"] = ("相关候选交给 Judge；补取和证据组校验结果作为审查信息，不作为整题阻断条件。"
                if item["chunk_id"] in retained else "已明确判断与本题无关。")
            item["retention_reason"] += "；".join(e for e in errors if item["chunk_id"] in e)
            if item["chunk_id"] in retained:
                item["evidence_role"] = "direct" if item["chunk_id"] in direct else "candidate"
        passed_count = sum(1 for c in chunk_results if c["retained_for_judges"])
        scope_requests = []
        seen_requests = set()
        for request in [*requests, *(bundle.get("scope_requests", []) or [])]:
            if not isinstance(request, dict) or request.get("chunk_id") in excluded:
                continue
            key = context_request_key(request)
            if key not in seen_requests:
                seen_requests.add(key)
                scope_requests.append(request)
        missing_scope = (bool(scope_requests) or any(check.get("status") == "unresolved"
            for group in bundle.get("evidence_groups", []) if isinstance(group, dict)
            for check in group.get("scope_checks", []) if isinstance(check, dict)))
        bundle_missing = bundle.get("missing_evidence")
        bundle_gaps = bundle.get("review_gaps")
        gap_queries = [g["search_query"] for g in bundle_gaps
            if isinstance(g, dict) and isinstance(g.get("search_query"), str) and g["search_query"].strip()] if isinstance(bundle_gaps, list) else []
        missing = list(bundle_missing) if isinstance(bundle_missing, list) and not groups and (not errors or missing_scope) else []
        if not groups and missing_scope and not missing:
            missing = ["Referenced chapter or title scope/application text needed to establish applicability."]
        return {
            "overall_sufficient": bool(groups),
            "passed_chunks_count": passed_count,
            "total_chunks_count": len(chunks),
            "chunks": chunk_results,
            "evidence_groups": groups, "evidence_version": EVIDENCE_VERSION,
            "handoff_policy": JUDGE_HANDOFF_POLICY, "judge_candidate_ids": sorted(retained),
            "has_judge_candidates": bool(retained), "supported_chunks_count": len(supported),
            "missing_evidence": missing, "scope_requests": scope_requests,
            "retry_queries": (bundle.get("retry_queries", []) or gap_queries) if not errors else [],
            "validation_errors": errors, "bundle_evaluations": bundle_attempts,
            "evidence_bindings": bundle.get("evidence_bindings"),
            "bundle_input_policy": "original_passages_only_no_individual_judgments",
            "evaluation_error": bundle.get("evaluation_error"), "individual_evaluation_errors": model_errors,
            "negative_assessment": bundle.get("negative_assessment"),
            "review_gaps": bundle.get("review_gaps", []),
            "excluded_chunk_ids": sorted(excluded),
            "context_triage": [{"chunk_id": item["chunk_id"], "status": item.get("context_status", "candidate"),
                                "requests": item.get("context_requests", [])} for item in chunk_results],
            "input_budget_exceeded": bundle.get("input_budget_exceeded", False),
            "validation_blocked": bool(not groups and (errors and not missing_scope or bundle.get("evaluation_error"))),
        }

    def screen_candidates(self, question: str, chunks: list[dict], explanation: str = "") -> dict:
        """Screen new retrieval candidates once; leave set reasoning to Judges."""
        return self.evaluate(question, chunks, explanation, triage_only=True)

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
        optimizer = _source_agent(system_message=system_msg, model=self.model, tools=[tool])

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
        self, question: str, explanation: str, initial_chunks: list[dict],
        initial_params: dict, on_attempt: Any | None = None,
        context_expander: Any | None = None,
        scope_retriever: Any | None = None,
        initial_query: str | None = None,
        retrieval_policy: str = "search_then_screen",
    ) -> dict:
        """Collect broad candidates without sufficiency-based early stopping.

        legacy_1019 is explicit support for replaying historical audit records;
        the demo uses search_then_screen; coverage_incremental remains an API alias.
        """
        if retrieval_policy == "legacy_1019":
            from schema_to_workforce.rag.retrieval_control import run_retrieval
        elif retrieval_policy in {"coverage_incremental", "search_then_screen"}:
            from schema_to_workforce.rag.coverage_retrieval import run_retrieval
        else:
            raise ValueError(f"Unknown retrieval policy: {retrieval_policy}")
        return run_retrieval(self, question, explanation, initial_chunks, initial_params,
                             on_attempt, context_expander, scope_retriever, initial_query)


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
        self.agent = _source_agent(system_message=system_message, model=self.model)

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
Your code is an unverified Judge opinion for Result; do not claim independent verification.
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
            content="You are a policy document analysis judge.\n" + self.JUDGE_JSON_SCHEMA + "\n" + BASIS_RULES + "\n" + DECISION_RULES,
        )
        self.agent = _source_agent(system_message=system_message, model=self.model)

    def _request(self, query, context, scope_context, decompose_result):
        explanation = decompose_result.explanation if decompose_result else ""
        chunks = context.get("chunks", [])
        known_chunks = context.get("_judge_known_chunks", chunks)
        validated_chunks = format_judge_evidence(chunks, known_chunks)
        coding_section = ""
        if decompose_result and decompose_result.coding_scheme:
            scheme_lines = "\n".join(
                f"  {opt.code}: {opt.label}" for opt in decompose_result.coding_scheme
            )
            coding_section = f"\n\nCoding Scheme (assign one of these codes when justified):\n{scheme_lines}\n"

        prompt = _render_prompt_template(
            current_coding_prompt(self.prompt_template).replace(DECISION_RULES.strip(), ""),
            {
                "question": query,
                "explanation": explanation,
                "validated_chunks": validated_chunks,
            },
        )
        if "{validated_chunks}" not in self.prompt_template:
            prompt += f"\n\nValidated Chunks:\n{validated_chunks}\n"
        if "{question}" not in self.prompt_template:
            prompt += f"\nCore Question:\n{query}\n"
        if "{explanation}" not in self.prompt_template:
            prompt += f"\nExplanation:\n{explanation}\n"
        prompt += (
            f"\n{CODING_STRENGTH_RULES}\n"
            f"\n{EVIDENCE_RELATION_RULES}\n"
            f"{coding_section}\n\n"
            "Return valid JSON only. Include scope_checks for EACH supplied passage, "
            "using the mandatory location/scope schema above."
        )
        prompt += _handoff_context({"context_retrieval": judge_handoff_facts(
            context, chunks, known_chunks, resolver=scope_context)})
        prompt += "\n" + EXACT_QUESTION_RULES + "\n" + OUTPUT_RULES
        coverage_block = "\nPROGRAM SOURCE COVERAGE:\n" + json.dumps(
            judge_coverage(context.get("verification_coverage"), chunks), ensure_ascii=False)
        prompt += coverage_block
        if context.get("_budget_partitioned"):
            prompt += ("\nBATCH ASSESSMENT: You see a subset of the relevant originals. "
                "Assess every supplied passage. Your code is provisional for this packet, "
                "not a whole-agreement conclusion. A feature missing here cannot establish global absence. "
                "Keep cross-packet references and unresolved issues explicit.\n")
        return prompt, coverage_block

    def evaluate(self, query: str, context: dict, scope_context: dict, decompose_result: DecomposeResult | None = None) -> dict:
        """Evaluate all originals, using bounded independent packets if needed."""
        prompt, coverage_block = self._request(query, context, scope_context, decompose_result)
        input_audit = []
        # Judge coverage is already a compact receipt, with no optional target
        # catalogue. Preserve its facts and all gaps; split originals if needed.
        try:
            response = budgeted_step(self.agent, prompt, getattr(self, "model", None), input_audit)
        except ContextBudgetExceeded:
            if context.get("_budget_partitioned") or len(context.get("chunks", [])) < 2:
                raise
            return self._evaluate_batches(query, context, scope_context, decompose_result)
        raw = response.msg.content or ""
        initial_raw = raw
        judge_attempts = [{"attempt": 0, "raw_model_output": raw}]
        bindings = EvidenceBindings(context.get("chunks", []))
        parsed = bindings.output(extract_json_from_llm(raw))
        required_ids = {chunk_id(c) for c in context.get("chunks", [])}
        if isinstance(parsed, dict):
            _, scope_errors = validate_scope_checks(parsed.get("scope_checks", []), context.get("chunks", []), required_ids, require_support=False)
            judge_attempts[0]["scope_validation_errors"] = scope_errors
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
            result = normalize_judge_result(parsed, raw, self.judge_type)
            _, scope_errors = validate_scope_checks(parsed.get("scope_checks", []), context.get("chunks", []), required_ids, require_support=False)
            result["scope_checks"] = parsed.get("scope_checks", [])
            result["scope_validation_errors"] = scope_errors
            result["scope_validation"] = "failed" if scope_errors else "passed"
            result["delivery_gaps"] = output_gaps("judge", parsed, ("scope_checks",), scope_errors)
            result["provided_chunk_ids"] = [chunk_id(c) for c in context.get("chunks", [])]
            result["output_delivery_policy"] = DELIVERY_POLICY
            result["raw_model_output"] = raw
            result["initial_raw_model_output"] = initial_raw
            result["judge_delivery_attempts"] = judge_attempts
            result["evidence_bindings"] = parsed.get("evidence_bindings")
            result["input_budget_audit"] = input_audit
            for field in ("negative_assessment", "review_gaps", "model_proposed_code"):
                if field in parsed:
                    result[field] = parsed[field]
            return self._deliver_opinion(result)

        if parsed is not None:
            logger.warning("Judge %s returned non-object JSON: %s", self.judge_type, type(parsed).__name__)

        logger.debug("Judge %s using markdown fallback parsing", self.judge_type)
        result = normalize_judge_result(None, raw, self.judge_type)
        _, scope_errors = validate_scope_checks([], context.get("chunks", []), required_ids, require_support=False)
        result.update({"scope_checks": [], "scope_validation_errors": scope_errors,
                       "scope_validation": "failed" if scope_errors else "passed", "raw_model_output": raw,
                       "initial_raw_model_output": initial_raw, "judge_delivery_attempts": judge_attempts,
                       "input_budget_audit": input_audit})
        result["delivery_gaps"] = output_gaps("judge", parsed, errors=scope_errors)
        result["provided_chunk_ids"] = [chunk_id(c) for c in context.get("chunks", [])]
        result["output_delivery_policy"] = DELIVERY_POLICY
        result["unparsed_reply"] = raw
        return self._deliver_opinion(result)

    @staticmethod
    def _deliver_opinion(result):
        """Deliver a Judge opinion; only post-review decides human review status."""
        result = judge_opinion(result)
        # Preserve existing execution provenance, not a human-review decision.
        result.update(code_validated=False, code_withheld=False,
                      basis_verification="not_run", basis_verification_policy=VERIFICATION_POLICY)
        if decision_code(result) is None:
            result["model_proposed_code"] = None
        return result

    def _evaluate_batches(self, query, context, scope_context, task):
        model = self.model
        budget = model.evidence_input_budget
        def subset(chunks):
            return {**context, "chunks": chunks, "_budget_partitioned": True,
                    "_judge_known_chunks": context.get("_judge_known_chunks", context["chunks"]),
                    "verification_coverage": restricted_coverage(context.get("verification_coverage"), chunks)}
        def fits(chunks):
            ctx = subset(chunks)
            request, block = self._request(query, ctx, scope_context, task)
            return conservative_size(evidence_messages(self.agent, request)) <= budget
        packets = partition_originals(context["chunks"], fits)
        outputs = []
        for packet in packets:
            worker = JudgeAgent.__new__(JudgeAgent)
            worker.judge_type, worker.model, worker.prompt_template = self.judge_type, model, self.prompt_template
            worker.agent = _source_agent(system_message=self.agent.system_message, model=model)
            output = worker.evaluate(query, subset(packet), scope_context, task)
            output["assessed_chunk_ids"] = [chunk_id(c) for c in packet]
            outputs.append(output)
        checks = [check for output in outputs for check in output.get("scope_checks", [])]
        errors = [error for output in outputs for error in output.get("scope_validation_errors", [])]
        return self._deliver_opinion({"judge_type": self.judge_type, "assigned_code": None,
            "answer": "All candidates were assessed in separate packets; packet codes are not global decisions.",
            "feedback": "Result must independently synthesise the packet findings against original evidence.",
            "scope_checks": checks, "scope_validation": "failed" if errors else "passed",
            "scope_validation_errors": errors,
            "batch_assessments": [judge_handoff(output, context["chunks"]) for output in outputs],
            "assessed_chunk_ids": [chunk_id(c) for c in context["chunks"]],
            "raw_model_output": model_json([output.get("raw_model_output", "") for output in outputs]),
            "judge_delivery_attempts": [{"assessed_chunk_ids": output["assessed_chunk_ids"],
                "attempts": output.get("judge_delivery_attempts", [])} for output in outputs],
            "input_budget_audit": [entry for output in outputs for entry in output.get("input_budget_audit", [])],
            "delivery_gaps": [gap for output in outputs for gap in output.get("delivery_gaps", [])],
            "provided_chunk_ids": [chunk_id(c) for c in context["chunks"]],
            "output_delivery_policy": DELIVERY_POLICY})


class ResultAgent:
    """Agent that aggregates judge metrics into final results with evidence."""

    DEFAULT_PROMPT_NAME = "Result Synthesis Default"
    MAX_REPAIRS = 0
    DELIVERY_VERSION = "1129-result-delivery-v1-immutable-decision"
    OUTPUT_CONTRACT = RESULT_CONTRACT

    DEFAULT_PROMPT = """You are the final adjudicator of the Judge Agents' assessments for policy analysis.
Use the supplied Judge outputs as the starting point and organizing basis of your decision.
Compare their conclusions, reasoning and reservations, then verify their arguments against
the complete original task, codebook and supplied original passages. Retain responsibility
for the final code; Judge opinions are unverified and agreement is not proof.

In the existing synthesis_reasoning field, give one integrated explanation that:
- Identifies each supplied Judge by its actual J1/J2/J3 identifier or supplied role,
  states its actual proposed code or answer, and summarizes its central argument or concern.
- Explains which arguments you accept, qualify or reject, and why, using the original
  passages and the exact codebook conditions. Distinguish accepting a Judge's code
  from accepting all of that Judge's reasoning.
- When Judges disagree, identifies the precise disputed condition or interpretation,
  addresses each competing position including minority opinions, and explains the
  decisive source or codebook rule behind your resolution. Never decide by majority vote.
  Include the required disagreement_review when Judge codes differ, and make its
  resolution consistent with synthesis_reasoning and final_code.
- When Judges agree, briefly explains their shared basis and whether their different
  reasons or robustness concerns affect the final code, scope or confidence.
- Connects the final code explicitly to this adjudication, preserving material exceptions,
  contrary evidence and unresolved issues. If departing from every Judge's proposed code,
  explain the specific omission or error that warrants doing so. If a material dispute
  remains unresolved, retain the best defensible code when possible and record the
  competing interpretation with review_required and review_reasons under the existing rules.

Make the adjudication visible in synthesis_reasoning itself, even when a separate
disagreement_review is present. Do not merely list Judge outputs and then give an
unconnected evidence analysis. Do not invent a missing Judge position or treat an
abstention or missing output as agreement; explain any material limit on adjudication.
Use the authoritative output contract supplied by the backend.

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
{robustness_assessment_output}"""

    def __init__(self, model_key: str | None = None, prompt_override: str | None = None):
        self.model = create_model(model_key)
        self.prompt_template = prompt_override or self.DEFAULT_PROMPT
        system_message = BaseMessage(
            role_name="Result Aggregator",
            role_type=RoleType.ASSISTANT,
            meta_dict=None,
            content="You are the final adjudicator of the supplied Judge assessments. "
                "Organize your decision around their arguments, verify them against the original "
                "task, codebook and supplied sources, and explain which positions you accept, "
                "qualify or reject in synthesis_reasoning. You are responsible for the final code. "
                "Follow the complete task, source rules and output contract in the user request. "
                "Judge opinions are unverified; never decide by majority vote.",
        )
        self.agent = _source_agent(system_message=system_message, model=self.model)

    def _stage_originals(self, query, context, task):
        """Read every candidate in bounded packets; the MODEL chooses rereads.

        This is evidence selection, not programmatic coding or Top-K pruning.
        Cross-packet dependencies are retained. The final request still receives
        the full originals selected as necessary, never generated substitutes.
        """
        chunks = context["chunks"]
        all_ids = {chunk_id(c) for c in chunks}
        catalogue = [{"chunk_id": chunk_id(c), "heading": c.get("metadata", {}).get("section_title", "")}
                     for c in chunks]
        system = BaseMessage(role_name="Result Evidence Reader", role_type=RoleType.ASSISTANT,
            meta_dict=None, content="Read original evidence and identify necessary rereads. Do not assign a final global code.")
        probe = _source_agent(system_message=system, model=self.model)
        def request(packet):
            return ("STAGED ORIGINAL READING. Assess EACH supplied passage against this question. "
                "Select every potentially decisive provision, definition, qualification and exception for final rereading. "
                "Keep cross-packet dependencies explicit using actual chunk IDs from the catalogue. "
                "A missing feature in this packet is not proof of whole-agreement absence. "
                "Do not assign a final code. Return JSON with assessments (one object per supplied chunk, "
                "with chunk_id and reasoning), selected_chunk_ids (from THIS packet), required_chunk_ids "
                "(necessary related originals from the global catalogue), and unresolved_issues (array). "
                "Explain selections and uncertainty in the assessments; do not copy the full originals.\nQuestion:\n"
                + OUTPUT_RULES + query + "\nExplanation and codebook:\n" + model_json(task.model_dump() if task else {})
                + "\nAvailable original IDs (directory only):\n" + model_json(catalogue)
                + "\nOriginals for this packet:\n" + str(_format_validated_chunks(packet)))
        budget = self.model.evidence_input_budget
        packets = partition_originals(chunks, lambda packet:
            conservative_size(evidence_messages(probe, request(packet))) <= budget)
        selections, notes, calls, input_audit = set(), [], [], []
        audit = {"all_read_chunk_ids": [], "reread_chunk_ids": [], "packet_count": len(packets),
                 "reader_calls": calls, "input_budget_audit": input_audit}
        self._staged_budget_audit = audit
        for packet in packets:
            binding = EvidenceBindings(packet)
            packet_ids = {chunk_id(c) for c in packet}
            base = request(packet)
            draft, errors = None, []
            for attempt in range(1):
                agent = _source_agent(system_message=system, model=self.model)
                prompt = base
                response = budgeted_step(agent, prompt, self.model, input_audit)
                raw = response.msg.content or ""
                draft = extract_json_from_llm(raw)
                calls.append({"chunk_ids": sorted(packet_ids), "attempt": attempt, "raw_model_output": raw})
                errors = []
                if not isinstance(draft, dict):
                    errors.append("Return the required JSON source-selection object.")
                else:
                    assessments = draft.get("assessments", [])
                    if not isinstance(assessments, list):
                        assessments = []
                    assessed = [binding.resolve(item.get("chunk_id")) for item in assessments if isinstance(item, dict)]
                    if (len(assessed) != len(packet_ids) or set(assessed) != packet_ids
                            or any(not isinstance(item, dict) or not isinstance(item.get("reasoning"), str)
                                   or not item["reasoning"].strip() for item in assessments)):
                        errors.append("Explain exactly every supplied original, using each chunk_id once.")
                    resolved = {}
                    for field, allowed in (("selected_chunk_ids", packet_ids), ("required_chunk_ids", all_ids)):
                        values = draft.get(field)
                        if not isinstance(values, list) or any(not isinstance(value, str) for value in values):
                            errors.append(f"{field} must be an array of supplied original IDs.")
                            continue
                        resolved[field] = [value if value in all_ids else binding.resolve(value) for value in values]
                        if any(value not in allowed for value in resolved[field]):
                            errors.append(f"{field} includes an unknown or out-of-packet ID.")
                    if not isinstance(draft.get("unresolved_issues"), list):
                        errors.append("Preserve uncertainties in an unresolved_issues array.")
                    if not errors:
                        for item, cid in zip(assessments, assessed):
                            item["chunk_id"] = cid
                        draft.update(resolved)
                        selections.update(resolved["selected_chunk_ids"] + resolved["required_chunk_ids"])
                        notes.append(compact_evidence_payload(draft, chunks))
                        audit["all_read_chunk_ids"].extend(chunk_id(c) for c in packet)
                        break
            if errors:
                selections.update(packet_ids)
                if isinstance(draft, dict):
                    for field in ("selected_chunk_ids", "required_chunk_ids"):
                        values = draft.get(field, [])
                        if isinstance(values, list):
                            selections.update(cid for value in values
                                if (cid := (value if isinstance(value, str) and value in all_ids
                                            else binding.resolve(value))) in all_ids)
                notes.append({"provided_chunk_ids": sorted(packet_ids),
                    "first_reply": compact_evidence_payload(draft, chunks),
                    "delivery_gaps": output_gaps("result_reader", draft, errors=errors)})
                audit["all_read_chunk_ids"].extend(chunk_id(c) for c in packet)
                audit.setdefault("delivery_gaps", []).extend(output_gaps("result_reader", draft, errors=errors))
        if not selections:
            raise ContextBudgetExceeded("Staged reading selected no original for a defensible final judgment; no synthetic 0/NA was assigned.")
        selected = [c for c in chunks if chunk_id(c) in selections]
        staged = {**context, "chunks": selected, "_budget_staged": True,
            "verification_coverage": restricted_coverage(context.get("verification_coverage"), selected),
            "staged_findings": notes, "_all_originals": chunks, "source_availability": context.get("source_availability", {}),
            "relevance_candidate_count": context.get("relevance_candidate_count", len(chunks))}
        audit["reread_chunk_ids"] = [chunk_id(c) for c in selected]
        return staged, audit

    def aggregate(self, query: str, judge_results: list[dict], context: dict, decompose_result: DecomposeResult | None = None) -> dict:
        """Aggregate judge results into final answer with evidence."""
        context = result_context(context, judge_results)
        if decompose_result:
            query = decompose_result.question
        if not context.get("_budget_staged"):
            self._staged_budget_audit = None
        explanation = decompose_result.explanation if decompose_result else ""
        validated_chunks = _format_validated_chunks(context.get("chunks", []))
        code_scheme = "No coding scheme provided."
        if decompose_result and decompose_result.coding_scheme:
            code_scheme = "\n".join(
                f"  {opt.code}: {opt.label}" for opt in decompose_result.coding_scheme
            )
        judge_payloads = [
            model_json({**result_judge_handoff(result, context.get("chunks", []), context.get("_all_originals")),
                        "judge_id": f"J{index}"})
            for index, result in enumerate(judge_results, 1) if isinstance(result, dict)
        ]
        # Remove the standard legacy OUTPUT FORMAT section from saved frontend
        # profiles. Preserve all other analytical instructions and input slots.
        template = re.sub(
            r"(?ms)^=+\s*\nOUTPUT FORMAT\s*\n=+\s*\n.*?(?=^=+\s*\n[A-Z][A-Z &]+\s*\n=+|\Z)",
            "", current_coding_prompt(self.prompt_template))
        template = template.replace(self.OUTPUT_CONTRACT.strip(), "")
        template = template.replace(DECISION_RULES.strip(), "")
        template = template.replace(DISAGREEMENT_RULES.strip(), "")
        template = re.sub(
            r"(?ms)^MANDATORY RESULT OUTPUT CONTRACT[^\n]*\n.*?(?=^=+\s*\n[A-Z][A-Z &]+\s*\n=+|\Z)",
            "", template)
        prompt = _render_prompt_template(
            template,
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
        if "{validated_chunks}" not in template:
            prompt += f"\n\nValidated Chunks:\n{validated_chunks}\n"
        if "{code_scheme}" not in template:
            prompt += f"\n\nCode Scheme:\n{code_scheme}\n"
        # Custom profiles may omit Judge slots, or configure more than three
        # Judges. A disagreement assessment still needs every actual argument.
        for payload in judge_payloads:
            if payload not in prompt:
                prompt += "\nJUDGE ASSESSMENT:\n" + payload
        # Custom templates may omit task slots. Always include the complete,
        # authoritative task rather than relying on an agent's restatement.
        prompt += "\nCOMPLETE ORIGINAL TASK (authoritative; do not shorten or reinterpret):\n" + model_json(
            decompose_result.model_dump() if decompose_result else {"question": query})
        prompt += (f"\n{CODING_STRENGTH_RULES}\n{EVIDENCE_RELATION_RULES.replace(SCOPE_OUTPUT_RULES, RESULT_SCOPE_RULES)}\n"
            "Return valid JSON only. Include citations as an array of objects with "
            "chunk_id (supplied selector E1/E2...) and role (support or context). "
            "The program attaches the exact original passage and its source location; "
            "do not copy quotes or mechanical IDs. "
            "One verified support citation that independently establishes the assigned code is enough; "
            "do not require citations for every retrieved or corroborating article. Other articles are "
            "auxiliary information. For combined groups, cite the necessary related provisions. "
            "A support quote must justify the actual assigned code, including its strength and scope, "
            "not merely mention the topic. "
            "Include applicability checks for selected citations, necessary group members and absence-check sources only. "
            "Independently verify scope rather than inheriting a judge's claim. "
            "Give a defensible best code as final_code; record uncertainty separately with "
            "review_required and review_reasons. Null is reserved for no defensible judgment.")

        prompt += "\n" + self.OUTPUT_CONTRACT + "\n" + BASIS_RULES + "\n" + DECISION_RULES
        prompt += "\n" + RESULT_INPUT_RULES + "\n" + EXACT_QUESTION_RULES
        prompt += "\n" + DISAGREEMENT_RULES + "\n" + OUTPUT_RULES
        prompt += "\nPROGRAM JUDGE CODE RECORDS (IDs and codes are facts, not votes):\n" + model_json(
            judge_code_summary(judge_results, {o.code for o in decompose_result.coding_scheme} if decompose_result else set()))
        if context.get("staged_findings"):
            prompt += ("\nSTAGED SOURCE FINDINGS: All original candidates were assessed in earlier packets. "
                "These are unvalidated model notes, not original evidence. Necessary originals selected by the reader "
                "are supplied in full above. Verify the code against them, preserve material unresolved issues, "
                "and never infer absence from an unselected passage or a partial receipt.\n"
                + model_json(compact_evidence_payload(context["staged_findings"], context["chunks"])))
        prompt += "\nPROGRAM MATERIAL AVAILABILITY (facts, not coding instructions):\n" + model_json({
            "relevant_candidate_count": context.get("relevance_candidate_count", len(context.get("chunks", []))),
            "source_availability": context.get("source_availability", {})})
        coverage_block = "\nPROGRAM SOURCE COVERAGE:\n" + json.dumps(
            coverage_prompt(context.get("verification_coverage")), ensure_ascii=False)
        prompt += coverage_block
        bindings = EvidenceBindings(context.get("chunks", []))
        chunks = context.get("chunks", [])
        # Result must select its own groups. Retrieval assessments cannot clear
        # a citation check or reappear as repair coverage recommendations.
        groups = []
        scheme_codes = {o.code for o in decompose_result.coding_scheme} if decompose_result else set()
        attempts, candidate, parsed = [], None, None
        initial_raw = last_raw = ""
        request = prompt
        checked = {"errors": [], "valid_citations": [], "rejected_citations": [], "scope_errors": []}
        call_error = None
        input_audit = []
        for attempt in range(1):
            try:
                agent = self.agent
                audit = candidate.get("negative_assessment") if isinstance(candidate, dict) else None
                preferred = audit.get("scope_ids", []) if isinstance(audit, dict) else []
                bounded_request = fit_coverage_request(agent, request, getattr(self, "model", None),
                    context.get("verification_coverage"), coverage_block, preferred if isinstance(preferred, list) else [])
                response = budgeted_step(agent, bounded_request, getattr(self, "model", None), input_audit)
                last_raw = response.msg.content or ""
                if attempt == 0:
                    initial_raw = last_raw
                payload = extract_json_from_llm(last_raw)
                if isinstance(payload, dict):
                    candidate = payload
                    parsed = self._normalize_result(bindings.output(candidate), decompose_result)
                else:
                    parsed = None
                checked = validate_result_delivery(parsed, chunks, groups, scheme_codes,
                    verification_coverage=context.get("verification_coverage"), judge_results=judge_results)
                attempts.append({"attempt": attempt, "kind": "initial" if not attempt else "repair",
                    "raw_model_output": last_raw,
                    "model_proposed_code": parsed.get("assigned_code") if isinstance(parsed, dict) else None,
                    "validation_errors": checked["errors"], "scope_errors": checked["scope_errors"],
                    "passed": not checked["errors"]})
                if not checked["errors"]:
                    break
            except Exception as exc:
                is_budget = isinstance(exc, ContextBudgetExceeded)
                if is_budget and not attempt and getattr(self, "model", None) is not None and not context.get("_budget_staged") and len(chunks) > 1:
                    try:
                        staged, staged_audit = self._stage_originals(query, context, decompose_result)
                        result = self.aggregate(query, judge_results, staged, decompose_result)
                        result["staged_input_review"] = staged_audit
                        result["input_budget_audit"] = input_audit + result.get("input_budget_audit", [])
                        return result
                    except Exception as stage_exc:
                        exc = stage_exc
                        is_budget = isinstance(exc, ContextBudgetExceeded)
                call_error = {"kind": "input_budget" if is_budget else "model_call_error",
                              "message": str(exc) if is_budget else type(exc).__name__}
                attempts.append({"attempt": attempt, "kind": "repair" if attempt else "initial",
                                 "passed": False, "call_error": call_error})
                logger.warning("Result delivery stopped: %s", call_error)
                break

        # Keep a separate immutable snapshot before any advisory checks.
        original = deepcopy(candidate) if isinstance(candidate, dict) else {}
        decision = original_decision(original)
        result = deepcopy(parsed) if isinstance(parsed, dict) else {}
        code, reason = decision["code"], decision["reason"]
        result.update(assigned_code=code, final_code=code, result_decision=decision,
            result_original_output=original, model_proposed_code=code,
            null_reason=decision.get("null_reason"), code_withheld=False,
            coding_status="coded" if code is not None else decision.get("null_reason") or "result_output_error")
        # Compatibility narrative aliases contain Result's own words only.
        for key in ("answer", "final_answer", "code_explanation"):
            result[key] = original.get(key, reason)
        result["assigned_label"] = next((o.label for o in decompose_result.coding_scheme
            if str(o.code) == str(code)), None) if code is not None and decompose_result else None
        result.update(raw_model_output=last_raw, initial_raw_model_output=initial_raw,
            result_delivery_version=self.DELIVERY_VERSION, result_delivery_attempts=attempts,
            result_repair_count=0, result_delivery_validation="passed" if not checked.get("errors") else "failed",
            result_delivery_report=checked,
            citation_validation_errors=[e["message"] for e in checked.get("errors", [])
                if e not in checked.get("judge_disagreement", {}).get("errors", [])],
            scope_validation_errors=checked.get("scope_errors", []),
            scope_validation="failed" if checked.get("scope_errors") else "passed",
            citation_warnings=checked.get("scope_errors", []) + checked.get("rejected_citations", []),
            unverified_citations=checked.get("rejected_citations", []),
            decision_policy_version=DECISION_VERSION,
            basis_verification_policy=VERIFICATION_POLICY,
            verification_coverage=coverage_prompt(context.get("verification_coverage")),
            absence_verified=checked.get("absence_verified", False),
            result_input_version=RESULT_INPUT_VERSION,
            requirements_version=REQUIREMENTS_VERSION,
            result_input_audit={"provided_chunk_ids": [chunk_id(c) for c in chunks],
                "original_chunk_ids": [chunk_id(c) for c in chunks], "judge_count": len(judge_results),
                "relevance_assessments_forwarded": False, "upstream_support_groups_used": False},
            input_budget_audit=input_audit,
            result_call_error=call_error,
            evidence_bindings=bindings.output({})["evidence_bindings"])
        by_id = {chunk_id(c): c for c in chunks}
        result["citations"] = [{**citation,
            "source": by_id[citation["chunk_id"]].get("metadata", {}).get("source", ""),
            "page_num": by_id[citation["chunk_id"]].get("metadata", {}).get("page_num")}
            for citation in checked.get("valid_citations", [])]
        result["judge_disagreement"] = checked.get("judge_disagreement", {})
        result["decision_validation_errors"] = checked.get("decision_validation", {}).get("errors", [])
        if getattr(self, "_staged_budget_audit", None) is not None:
            result["staged_input_review"] = self._staged_budget_audit
        if call_error:
            result["review_kind"] = call_error["kind"]
        result["delivery_gaps"] = output_gaps("result", original,
            errors=checked.get("errors", []), check_scope_explanations=False)
        result["output_delivery_policy"] = DELIVERY_POLICY
        # Fixed source checks run before the small reasoning-only LLM audit.
        assessment = _assess_coding_basis(original, context, decompose_result, getattr(self, "model", None))
        if call_error:
            assessment.setdefault("incomplete_reasons", []).append("Result 调用或输出处理异常：" + call_error["message"])
            if assessment.get("status") == "trusted":
                assessment["status"] = "incomplete"
        result = apply_basis_policy(result, assessment)
        result["citation_validation"] = ("needs_review" if assessment.get("fixed_checks", {}).get("issues")
            else "incomplete" if assessment.get("fixed_checks", {}).get("errors") else "passed")
        return result

    @staticmethod
    def _normalize_result(parsed, decompose_result):
        original_code = parsed.get("assigned_code", parsed.get("final_code"))
        if "final_code" in parsed or "assigned_code" in parsed:
            selected = parsed.get("final_code") if "final_code" in parsed else parsed.get("assigned_code")
            parsed["assigned_code"] = selected
            parsed["final_code"] = selected
        if not parsed.get("final_answer") and isinstance(parsed.get("synthesis_reasoning"), str):
            parsed["final_answer"] = parsed["synthesis_reasoning"]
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
        if "final_code" in parsed and parsed["final_code"] == original_code:
            parsed["final_code"] = parsed.get("assigned_code")
        if "final_code" not in parsed and "assigned_code" in parsed:
            parsed["final_code"] = parsed["assigned_code"]
        if "final_code" in parsed and "assigned_code" not in parsed:
            parsed["assigned_code"] = parsed["final_code"]
        if parsed.get("assigned_code") is None:
            parsed["assigned_label"] = None
        parsed.setdefault("metrics", {})
        return parsed
