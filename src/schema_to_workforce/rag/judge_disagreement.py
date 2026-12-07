"""Require an auditable resolution of actual Judge code disagreements.

The model assesses competing interpretations. The program checks identities,
source selections and completeness, and never chooses a code or majority vote.
"""
DISAGREEMENT_VERSION = "1014-2-judge-disagreement-v1"

DISAGREEMENT_RULES = """JUDGE DISAGREEMENT REVIEW (mandatory when Judge codes differ):
Use the program's J1/J2/J3 identifiers and actual Judge codes. Never decide by
majority vote. If at least two non-null, in-scheme Judge codes differ, return:
"disagreement_review": {
  "status": "resolved|unresolved",
  "positions": [{"judge_id": "J1", "code": "actual Judge code",
    "assessment": "supported|rejected|uncertain", "evidence_chunk_ids": ["E1"],
    "reasoning": "assess this position against the original and exact codebook"}],
  "resolution_reason": "the decisive scope/strength/codebook rule, or the unresolved issue"
}
Assess EVERY Judge with a non-null valid code, including Judges sharing a code.
supported means this code remains defensible for THIS exact question after
considering the supplied originals and codebook; a real but inapplicable quote
is not sufficient. Cite actual supplied passages supporting that position.
rejected requires a specific explanation why its code does not follow from the
originals, applicable scope or codebook; disagreement with the majority is not
a reason. uncertain means you cannot yet assess the position's support.
If different codes remain supported, or a material interpretation remains
uncertain, use status=unresolved and review_required=true. Keep your best
defensible final_code and explain the competing codes and dispute. Do not
invent a material-document gap when the issue is interpretation of supplied text.
Use resolved only if the selected final code alone remains supported and every
alternative is explicitly ruled out using the sources/codebook. Record that
decisive reasoning. If no Judge code disagreement exists, this field may be null.
"""


def judge_code_summary(judges, scheme_codes=()):
    """Assign stable IDs from the supplied order; abstentions are not votes."""
    records = []
    for index, judge in enumerate(judges or [], 1):
        if not isinstance(judge, dict):
            continue
        code = judge.get("assigned_code")
        if code is None:
            code = judge.get("final_code")
        code = str(code).strip() if code is not None else None
        if not code or (scheme_codes and code not in scheme_codes):
            code = None
        records.append({"judge_id": f"J{index}", "code": code,
                        "agent": judge.get("agent") or judge.get("judge_type") or f"Judge {index}"})
    return records


def assess_judge_disagreement(parsed, judges, chunks, scheme_codes=()):
    from schema_to_workforce.rag.evidence_context import chunk_id

    records = judge_code_summary(judges, scheme_codes)
    expected = {record["judge_id"]: record["code"] for record in records if record["code"] is not None}
    codes = sorted(set(expected.values()))
    audit = {"version": DISAGREEMENT_VERSION, "detected": len(codes) > 1,
             "judge_codes": records, "distinct_codes": codes, "positions": [],
             "status": "not_required", "review_required": False, "review_reasons": [],
             "resolution_reason": "", "errors": []}
    if not audit["detected"]:
        return audit

    def error(kind, message):
        audit["errors"].append({"kind": kind, "message": message})

    report = parsed.get("disagreement_review") if isinstance(parsed, dict) else None
    audit.update(status="assessment_missing", review_required=True)
    if not isinstance(report, dict):
        error("missing_disagreement_review", "Judge codes differ. Supply disagreement_review with an assessment for every coded Judge and a source/codebook-based resolution or unresolved issue.")
    else:
        audit["reported_status"] = report.get("status")
        if report.get("status") not in ("resolved", "unresolved"):
            error("invalid_disagreement_status", "disagreement_review.status must be resolved or unresolved.")
        explanation = report.get("resolution_reason")
        if not isinstance(explanation, str) or not explanation.strip():
            error("missing_disagreement_reason", "Explain the decisive scope/strength/codebook rule or exact unresolved interpretation in resolution_reason.")
        else:
            audit["resolution_reason"] = explanation
        positions = report.get("positions")
        if not isinstance(positions, list) or not positions:
            error("missing_disagreement_positions", "Assess every coded Judge in disagreement_review.positions.")
            positions = []
        by_id = {chunk_id(c): c for c in chunks}
        seen = set()
        for position in positions:
            if not isinstance(position, dict):
                error("invalid_disagreement_position", "Each disagreement position must be an object.")
                continue
            audit["positions"].append(dict(position))
            jid = position.get("judge_id")
            if not isinstance(jid, str) or jid not in expected or jid in seen:
                error("invalid_disagreement_judge", "Use each actual coded Judge ID exactly once; do not invent or duplicate a Judge.")
                continue
            seen.add(jid)
            if str(position.get("code")) != expected[jid]:
                error("changed_disagreement_code", f"{jid} actually returned {expected[jid]}; do not change its code in the disagreement report.")
            assessment = position.get("assessment")
            if assessment not in ("supported", "rejected", "uncertain"):
                error("invalid_disagreement_assessment", "Each position needs assessment=supported, rejected or uncertain.")
            reasoning = position.get("reasoning")
            if not isinstance(reasoning, str) or not reasoning.strip():
                error("unexplained_disagreement_position", f"Explain why {jid}'s code is supported, rejected or still uncertain under this question and codebook.")
            ids = position.get("evidence_chunk_ids")
            if not isinstance(ids, list) or any(not isinstance(cid, str) or cid not in by_id
                    or not isinstance(by_id[cid].get("content"), str)
                    or not by_id[cid]["content"].strip() for cid in ids):
                error("invalid_disagreement_sources", "evidence_chunk_ids must select supplied, nonempty originals; do not invent source IDs.")
            elif assessment == "supported" and not ids:
                error("unsupported_disagreement_position", f"Select original evidence supporting {jid}'s position; a claimed plausible code without sources cannot clear disagreement review.")
        if seen != set(expected):
            error("incomplete_disagreement_positions", "Assess every coded Judge, including the minority and Judges sharing a code.")
        if not audit["errors"]:
            supported = {str(p["code"]) for p in positions if p["assessment"] == "supported"}
            uncertain = any(p["assessment"] == "uncertain" for p in positions)
            audit["supported_codes"] = sorted(supported)
            selected = parsed.get("assigned_code")
            if selected is None:
                selected = parsed.get("final_code")
            if selected is None:
                selected = parsed.get("model_proposed_code")
            if report["status"] == "unresolved" or len(supported) > 1 or uncertain:
                audit["status"] = "unresolved"
                audit["review_reasons"].append("Judge编码存在尚未解决的分歧（" + "、".join(codes) + "）：" + audit["resolution_reason"])
            elif supported != {str(selected)}:
                error("unjustified_disagreement_resolution", "A resolved disagreement must support the selected final code and explicitly rule out all alternative codes; it cannot reject every position or select an unsupported code.")
            else:
                audit.update(status="resolved", review_required=False)
    if audit["errors"]:
        audit["status"] = "invalid" if isinstance(report, dict) else "assessment_missing"
        audit["review_reasons"] = ["Judge编码不一致，汇总模块尚未提供完整、可核对的分歧说明。"]
    return audit
