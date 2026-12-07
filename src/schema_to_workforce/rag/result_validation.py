"""Validate a Result delivery without selecting evidence for the model."""
from copy import deepcopy
from schema_to_workforce.rag.evidence_context import (
    chunk_id, citation_supports_group, quote_exists, validate_evidence_groups,
)
from schema_to_workforce.rag.evidence_scope import validate_scope_checks
from schema_to_workforce.rag.coding_decision import validate_decision
from schema_to_workforce.rag.judge_disagreement import assess_judge_disagreement


def validate_result_delivery(parsed, chunks, groups, scheme_codes, verification_coverage=None, judge_results=None):
    errors, rejected, valid = [], [], []

    def error(kind, message):
        errors.append({"kind": kind, "message": message})

    disagreement = assess_judge_disagreement(parsed, judge_results, chunks, scheme_codes)
    errors.extend(disagreement["errors"])
    if not isinstance(parsed, dict):
        error("invalid_json_object", "Return one JSON object, not prose, an array or invalid JSON.")
        return {"errors": errors, "valid_citations": [], "rejected_citations": [],
                "scope_errors": [], "coverage_options": [], "judge_disagreement": disagreement}
    if "final_code" not in parsed and "assigned_code" not in parsed:
        error("missing_code", "Include final_code explicitly: an exact code value or JSON null.")
    code = parsed.get("assigned_code", parsed.get("final_code"))
    if (parsed.get("final_code") is not None and parsed.get("assigned_code") is not None
            and str(parsed["final_code"]) != str(parsed["assigned_code"])):
        error("conflicting_codes", "final_code and assigned_code disagree; provide one consistent decision.")
    if code is not None and scheme_codes and str(code) not in scheme_codes:
        error("invalid_code", "The proposed code is not in the supplied code scheme.")
    proposal = parsed.get("model_proposed_code")
    if proposal is not None and scheme_codes and str(proposal) not in scheme_codes:
        error("invalid_proposal", "model_proposed_code must be null or an exact value from the supplied scheme.")
    if "review_required" in parsed and not isinstance(parsed["review_required"], bool):
        error("invalid_review_flag", "review_required must be a JSON boolean, independently of final_code.")
    reasons = parsed.get("review_reasons", [])
    if not isinstance(reasons, list) or any(not isinstance(reason, str) or not reason.strip() for reason in reasons):
        error("invalid_review_reasons", "review_reasons must be an array of specific nonempty explanations.")
    if parsed.get("review_required") is True and not reasons and not parsed.get("review_gaps"):
        error("missing_review_reason", "Explain the review flag in review_reasons or specific review_gaps while retaining your best code.")
    citations = parsed.get("citations")
    if "citations" not in parsed:
        error("missing_citations", "Missing citations field. Submit an array of selected chunk_id and role objects.")
    elif not isinstance(citations, list):
        error("invalid_citations_type", "citations must be an array, including when final_code is null.")
    citations = citations if isinstance(citations, list) else []
    by_id = {chunk_id(c): c for c in chunks}
    for index, citation in enumerate(citations):
        reason = None
        if not isinstance(citation, dict):
            reason = "引用必须是含 chunk_id 和 role 的对象。"
        else:
            cid = citation.get("chunk_id")
            if not isinstance(cid, str) or cid not in by_id:
                reason = "引用编号不在已提供原文中。"
            elif citation.get("role") not in ("support", "context"):
                reason = "必须由模型说明引用角色 support 或 context。"
            elif citation.get("binding_error"):
                reason = citation["binding_error"]
            elif not quote_exists(citation.get("quote", ""), by_id[cid].get("content", "")):
                reason = "引用文字与原文不匹配；选择原文编号即可，不要改写引文。"
        if reason:
            rejected.append(f"第 {index + 1} 条引用：{reason}")
        else:
            valid.append(citation)
    checks = parsed.get("scope_checks")
    if not isinstance(checks, list):
        error("invalid_scope_checks", "scope_checks must be an array for selected citations, necessary group members and absence-check originals.")
        checks = []
    required_scope_ids = {c.get("chunk_id") for c in valid}
    for group in parsed.get("evidence_groups", []) if isinstance(parsed.get("evidence_groups"), list) else []:
        if isinstance(group, dict) and isinstance(group.get("chunk_ids"), list):
            required_scope_ids.update(cid for cid in group.get("chunk_ids", [])
                if isinstance(cid, str) and cid in by_id)
    negative = parsed.get("negative_assessment")
    if isinstance(negative, dict) and isinstance(negative.get("checked_chunk_ids"), list):
        required_scope_ids.update(cid for cid in negative["checked_chunk_ids"] if isinstance(cid, str) and cid in by_id)
    _, structural_scope_errors = validate_scope_checks(checks, chunks, required_scope_ids, require_support=False)
    for reason in structural_scope_errors:
        error("scope_output", reason)
    decision = validate_decision(parsed, chunks, verification_coverage)
    errors.extend(decision["errors"])
    absence_verified = decision["absence_verified"]
    # Result can select its own support from ALL relevant originals. Relevance
    # groups are optional prior assessments, not a prerequisite for coding.
    selected_groups = parsed.get("evidence_groups", [])
    if not isinstance(selected_groups, list):
        error("invalid_evidence_groups", "evidence_groups must be an array of your selected support groups.")
        selected_groups = []
    prepared_groups = deepcopy(selected_groups)
    for group in prepared_groups:
        if isinstance(group, dict) and "scope_checks" not in group:
            ids = group.get("chunk_ids", [])
            if not isinstance(ids, list):
                ids = []
            group["scope_checks"] = [deepcopy(c) for c in checks
                if isinstance(c, dict) and c.get("chunk_id") in ids]
    accepted_groups, group_errors = validate_evidence_groups({"evidence_groups": prepared_groups}, chunks)
    groups = [*groups, *accepted_groups]
    if code is not None and str(code) != "0" and not groups and not absence_verified:
        error("missing_support_selection", "No support group is verified yet. Select your own evidence_groups from the supplied originals, with sufficient=true, support_mode, chunk_ids, direct_chunk_ids and source-supported connections when combined. Top-level scope_checks are reused. If key facts are supported and only citation delivery is imperfect, retain the code with review_required. If key facts are missing or require outside assumptions, both primary and proposed codes must be null.")
        for reason in group_errors:
            error("invalid_support_group", reason)
    cited = {c["chunk_id"] for c in valid}
    scoped, support_scope_errors = validate_scope_checks(checks, chunks, cited)
    if absence_verified:
        checked_ids = set(parsed["negative_assessment"]["checked_chunk_ids"])
        absence_verified = checked_ids <= (cited & scoped)
        if not absence_verified:
            error("invalid_negative_scope", "All absence-check sources need valid applicability checks; material unresolved references cannot certify NO.")
        valid_ids = {c["chunk_id"] for c in valid}
        if not checked_ids <= valid_ids:
            absence_verified = False
            error("invalid_negative_citations", "Each examined original must have a valid citation with a source-matching quote and role.")
    supporting = {c["chunk_id"] for c in valid if c["role"] == "support"} & scoped
    sufficient = (str(code) == "0" and bool(valid) and not decision["errors"]) or absence_verified or any(citation_supports_group(g, cited & scoped, supporting) for g in groups)
    # Keep the existing independent-support rule: invalid optional extras are
    # discarded and audited, rather than vetoing a complete valid support group.
    if not sufficient:
        for reason in rejected:
            error("invalid_citation", reason)
    coverage_options = []
    if code is not None:
        if not valid:
            error("empty_citations", "A submitted code, including 0 or NA, requires verifiable citations. Topic prose is not a citation.")
        if not sufficient:
            for group in groups:
                ids, direct = set(group.get("chunk_ids", [])), set(group.get("direct_chunk_ids", []))
                mode = group.get("support_mode")
                if mode not in ("any_one", "combined"):
                    mode = "any_one" if ids == direct and not group.get("connections") else "combined"
                coverage_options.append({"support_mode": mode, "direct_chunk_ids": sorted(direct),
                    "required_chunk_ids": sorted(ids) if mode == "combined" else [],
                    "missing_chunk_ids": sorted(ids - (cited & scoped)) if mode == "combined" else [],
                    "has_applicable_support": bool(direct & supporting)})
            error("incomplete_coverage", "Citations must cover ONE independently sufficient support article OR all necessary passages of ONE combined group. Reassess actual support; do not copy every candidate or cite unrelated material to pass.")
            for reason in support_scope_errors:
                error("scope_support", reason)
    scope_errors = list(dict.fromkeys(structural_scope_errors + support_scope_errors))
    return {"errors": errors, "valid_citations": valid, "rejected_citations": rejected,
            "scope_errors": scope_errors, "coverage_options": coverage_options,
            "validated_groups": groups, "evidence_group_errors": group_errors,
            "decision_validation": decision, "absence_verified": absence_verified,
            "judge_disagreement": disagreement}
