"""Small model handoffs; full bound results remain in the local audit.

Only program-added copies of an available original are replaced by pointers.
Model reasoning, short quotations, uncertainty and contradictory quotes survive.
"""
from copy import deepcopy
import json

from schema_to_workforce.rag.evidence_context import chunk_id
from schema_to_workforce.rag.judge_opinion import judge_opinion
from schema_to_workforce.utils.context_budget import ContextBudgetExceeded

JUDGE_FIELDS = {
    "agent", "judge_type", "answer", "assigned_code", "final_code", "coding_status", "assigned_label", "model_proposed_code",
    "reasoning", "legal_interpretation", "key_evidence", "key_supporting_evidence", "evidence",
    "concerns", "limitations", "exceptions", "robustness_concerns", "confidence", "score",
    "feedback", "issues", "scope_checks", "scope_validation", "scope_validation_errors",
    "evidence_groups", "citations", "negative_assessment", "review_gaps", "review_required",
    "review_reasons", "review_kind", "batch_assessments", "assessed_chunk_ids", "findings",
    "selected_chunk_ids", "required_chunk_ids", "unresolved_issues", "code_explanation",
    "basis_validation", "code_withheld", "analysis", "evaluation", "summary", "detailed_feedback", "review", "rationale", "assessment",
    "delivery_gaps", "provided_chunk_ids", "unparsed_reply", "unverified_citations", "uncertainties",
}
AUDIT_FIELDS = {"raw_model_output", "initial_raw_model_output", "evidence_bindings",
                "binding_version", "quote_origin", "basis_origin", "result_delivery_attempts",
                "input_budget_audit", "staged_input_review", "judge_delivery_attempts",
                "withheld_code", "withheld_answer", "withheld_rationale", "delivery_attempts"}


def model_json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)


def compact_evidence_payload(payload, chunks, known_chunks=None):
    """Losslessly reference complete source copies already in this request."""
    available = {chunk_id(c) for c in chunks}
    originals = {chunk_id(c): c.get("content", "") for c in (known_chunks if known_chunks is not None else chunks)}

    def visit(value):
        if isinstance(value, list):
            return [visit(item) for item in value]
        if not isinstance(value, dict):
            return value
        result = {key: visit(item) for key, item in value.items() if key not in AUDIT_FIELDS}
        cid = value.get("chunk_id")
        original = originals.get(cid) if isinstance(cid, str) else None
        if original:
            if cid not in available:
                result["source_available_in_request"] = False
            if value.get("basis_quote") == original:
                result.pop("basis_quote", None)
                result["basis_use_source_text"] = True
            if value.get("quote") == original:
                result.pop("quote", None)
                result["use_source_text"] = True
        return result

    return visit(payload)


def judge_handoff(result, chunks, known_chunks=None):
    if not isinstance(result, dict):
        return result
    result = judge_opinion(result)
    return compact_evidence_payload({key: value for key, value in result.items() if key in JUDGE_FIELDS}, chunks, known_chunks)


def restricted_coverage(snapshot, chunks):
    """A prior whole-input receipt must not certify an unread batch or subset."""
    result = deepcopy(snapshot or {})
    supplied = {chunk_id(c) for c in chunks}
    for scope in result.get("scopes", []):
        covered = set(scope.get("covered_chunk_ids", []))
        scope["complete"] = bool(scope.get("complete") and covered and covered <= supplied)
        scope["covered_chunk_ids"] = sorted(covered & supplied)
    return result


def partition_originals(chunks, fits):
    """Greedy packets with complete unchanged passages, never a Top-K cut."""
    packets, pending = [], []
    for chunk in chunks:
        if fits([*pending, chunk]):
            pending.append(chunk)
            continue
        if pending:
            packets.append(pending)
        if not fits([chunk]):
            raise ContextBudgetExceeded(f"A complete single original ({chunk_id(chunk)}) exceeds the input budget; no text was truncated.")
        pending = [chunk]
    if pending:
        packets.append(pending)
    return packets
