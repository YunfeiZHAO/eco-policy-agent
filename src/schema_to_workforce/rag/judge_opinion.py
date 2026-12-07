"""Keep Judge opinions and concrete uncertainty separate from review decisions."""
from copy import deepcopy


REVIEW_FIELDS = (
    "review_required", "review_status", "review_kind", "review_reasons",
    "coding_status", "code_withheld", "code_validated", "post_review",
    "basis_validation", "basis_verification", "basis_verification_policy",
)


def judge_opinion(value):
    """Preserve evidence and uncertainty; archive, never adopt, review flags.

    This also handles saved runs and batched opinions. No model is called and
    no code, rationale, quotation, scope check or material gap is rewritten.
    """
    if not isinstance(value, dict):
        return deepcopy(value)
    result = deepcopy(value)
    audit = result.get("judge_review_audit")
    audit = dict(audit) if isinstance(audit, dict) else {}
    notes = result.get("uncertainties", [])
    notes = list(notes) if isinstance(notes, list) else [notes] if notes else []

    def keep_notes(items):
        for item in items if isinstance(items, list) else [items]:
            if item and item not in notes:
                notes.append(deepcopy(item))

    keep_notes(result.get("review_reasons", []))
    report = result.get("post_review")
    if isinstance(report, dict):
        for issue in report.get("issues", []) if isinstance(report.get("issues"), list) else []:
            if isinstance(issue, dict):
                keep_notes(issue.get("message"))
        keep_notes(report.get("incomplete_reasons", []))
        if report.get("status") in {"needs_review", "incomplete"}:
            keep_notes(report.get("reason"))
    for field in REVIEW_FIELDS:
        if field in result:
            audit.setdefault(field, result.pop(field))
    if audit:
        result["judge_review_audit"] = audit
    if notes:
        result["uncertainties"] = notes
    if isinstance(result.get("batch_assessments"), list):
        result["batch_assessments"] = [judge_opinion(item) for item in result["batch_assessments"]]
    return result
