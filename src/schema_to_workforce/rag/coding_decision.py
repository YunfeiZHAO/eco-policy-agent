"""Distinguish a source-backed negative finding from an incomplete review.

Coverage receipts are program facts; choosing the appropriate scope and
interpreting its text remain model judgments. A search miss is never a receipt.
"""
from __future__ import annotations

DECISION_VERSION = "1129-decision-v1-result-owned"

DECISION_RULES = """
1129 CODING AND NULL REASONS (overrides older whole-scope requirements):
0 is Result's negative finding under the codebook and supplied relevant originals,
not a claim that the whole agreement was exhaustively examined. Explain which
conditions are not met. Partial retrieval or incomplete overall coverage is NOT
alone a review trigger or a reason to withhold 0. A related chunk alone is not
sufficient to choose 0; consider its actual text and the complete coding criteria.
No relevant originals: Result returns null with null_reason=no_relevant_evidence.
Relevant originals but a specific missing material is essential to a decision:
Result returns null with null_reason=missing_required_material and review_gaps
stating missing_material, why_material and a concrete locator or search_query.
Preserve a source-supported code when an unread auxiliary reference might change
scope/exception; record the specific issue with review_required and review_gaps.
Do not infer necessity from the mere presence of a reference. Do not invent texts.
NA/N/A requires an allowed codebook value and its actual applicability rule.
Post-review is advisory only: only Result selects the final code and explanation.
Coverage remains an audit record, never a universal prerequisite for a negative code.
"""


def coverage_prompt(snapshot, max_bytes=8000, preferred_scope_ids=()):
    """Bound metadata only; original source passages are never shortened here."""
    if not isinstance(snapshot, dict):
        snapshot = {}
    import json
    scopes = []
    original_scopes = snapshot.get("scopes", [])
    preferred = {sid for sid in preferred_scope_ids if isinstance(sid, str)}
    priority = lambda s: (-1 if s.get("scope_id") in preferred else 0 if s.get("kind") == "AGREEMENT"
                          else 1 if s.get("kind") in {"CHAPTER", "MODULE"} else 2 if s.get("complete") else 3)
    source_names = {}
    for scope in sorted(original_scopes, key=priority):
        item = {k: scope[k] for k in ("scope_id", "kind", "heading", "source", "complete",
                                     "required_unit_count", "source_health") if k in scope}
        source = item.pop("source", "")
        item["source_id"] = source_names.setdefault(source, "D" + str(len(source_names) + 1))
        for field in ("covered_chunk_ids", "missing_section_ids"):
            values = scope.get(field, [])
            item[field] = values if scope.get("complete") else values[:4]
            if len(values) > len(item[field]):
                item[field + "_remaining_count"] = len(values) - len(item[field])
        scopes.append(item)
    targets = [{k: t[k] for k in ("target_node_id", "heading", "page_num") if k in t}
               for t in snapshot.get("article_targets", [])]
    result = {"version": DECISION_VERSION, "scopes": [], "article_targets": [],
              "sources": {label: source for source, label in source_names.items()},
              "scope_count": len(scopes), "target_count": len(targets),
              "note": "This is a bounded metadata catalogue. Omitted entries do not prove absence. Complete receipts certify source coverage, not legal applicability or a negative conclusion."}
    # Keep retrieval guidance alongside receipts without allowing duplicated
    # outline facts to crowd out original legal text in a Qwen request.
    for scope in scopes:
        trial = {**result, "scopes": [*result["scopes"], scope]}
        if len(json.dumps(trial, ensure_ascii=False).encode("utf-8")) <= min(6000, max_bytes):
            result = trial
    for target in targets:
        trial = {**result, "article_targets": [*result["article_targets"], target]}
        if len(json.dumps(trial, ensure_ascii=False).encode("utf-8")) <= max_bytes:
            result = trial
    return result


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _list(value):
    return value if isinstance(value, list) else []


_GENERIC = {"insufficient evidence", "evidence insufficient", "not found", "missing context",
            "missing evidence", "unknown", "unclear", "none", "n/a", "null",
            "证据不足", "材料不足", "未找到", "缺少上下文", "不知道", "不明确"}


def validate_decision(parsed, chunks, coverage=None):
    """Check auditable completeness; do not manufacture a substantive decision."""
    from schema_to_workforce.rag.evidence_context import chunk_id

    errors = []
    def error(kind, message):
        errors.append({"kind": kind, "message": message})

    code = parsed.get("assigned_code", parsed.get("final_code"))
    by_id = {chunk_id(c): c for c in chunks}
    scopes = {s["scope_id"]: s for s in (coverage or {}).get("scopes", [])}
    known_targets = set(scopes)
    known_targets.update(sid for s in scopes.values() for sid in s.get("missing_section_ids", []))
    known_targets.update(t.get("target_node_id") for t in (coverage or {}).get("article_targets", []))
    for chunk in chunks:
        refs = chunk.get("metadata", {}).get("scope_references", [])
        known_targets.update(r.get("target_node_id") for r in _list(refs) if isinstance(r, dict))
    known_targets.discard(None)
    if code is None and parsed.get("null_reason") == "no_relevant_evidence" and not chunks:
        return {"errors": [], "absence_verified": False}
    if code is None or parsed.get("review_gaps"):
        gaps = parsed.get("review_gaps")
        if not isinstance(gaps, list) or not gaps:
            error("missing_material_gap", "For needs_review name the missing material AND how it could change the answer in review_gaps. A Top-K miss alone is not an explanation; request a targeted verification.")
            return {"errors": errors, "absence_verified": False}
        for gap in gaps:
            if not isinstance(gap, dict):
                error("invalid_material_gap", "Each review_gaps entry must be an object.")
                continue
            if any(not _text(gap.get(k)) or gap[k].strip().casefold().rstrip("。.") in _GENERIC
                   for k in ("missing_material", "why_material")):
                error("generic_material_gap", "Specify exactly which text or unresolved issue is missing and why it can change this decision; do not repeat 'insufficient evidence'.")
            ids = gap.get("affected_chunk_ids", [])
            if not isinstance(ids, list) or any(not isinstance(cid, str) or cid not in by_id for cid in ids):
                error("invalid_gap_source", "affected_chunk_ids must select supplied originals.")
                ids = []
            scope_id = gap.get("scope_id")
            if scope_id is not None and (not isinstance(scope_id, str) or scope_id not in scopes):
                error("invalid_gap_scope", "The review gap's scope_id is not a program-supplied source scope.")
            target = gap.get("target_node_id")
            if target is not None and (not isinstance(target, str) or target not in known_targets):
                error("invalid_gap_target", "Use an actual advertised/source-resolved target_node_id, or give a targeted search_query instead of inventing a source node.")
            if not (ids or (isinstance(scope_id, str) and scope_id in scopes) or _text(gap.get("target_node_id")) or
                    (_text(gap.get("search_query")) and gap["search_query"].strip().casefold() not in _GENERIC)):
                error("unlocated_material_gap", "Locate the missing material by supplied passage, scope, target node, or a concrete targeted search_query.")
        if code is None:
            return {"errors": errors, "absence_verified": False}
    if str(code) != "0":
        return {"errors": errors, "absence_verified": False}
    # Legacy scope receipts are retained for audit, never a veto on 0.
    audit = parsed.get("negative_assessment")
    if not isinstance(audit, dict):
        return {"errors": errors, "absence_verified": False}
    checked = _list(audit.get("checked_chunk_ids"))
    if any(not isinstance(cid, str) or cid not in by_id for cid in checked):
        error("unknown_negative_sources", "An absence-check source is not among supplied originals.")
    scope_ids = _list(audit.get("scope_ids"))
    complete = bool(scope_ids and checked) and all(
        isinstance(sid, str) and sid in scopes and scopes[sid].get("complete") is True
        and set(scopes[sid].get("covered_chunk_ids", [])) <= set(checked)
        for sid in scope_ids)
    return {"errors": errors, "absence_verified": bool(complete and not errors and not audit.get("material_gaps") and not parsed.get("review_gaps"))}


def current_coding_prompt(template):
    """Remove the exact legacy policy block from persisted frontend profiles.

    Preserve the user's other analytical instructions and task text.
    """
    import re
    return re.sub(r"(?s)NEGATIVE CODING AND MATERIAL-GAP RULES \(mandatory for all prompts\):.*?A complete source-scope examination may justify 0\.",
                  DECISION_RULES.strip(), template)
