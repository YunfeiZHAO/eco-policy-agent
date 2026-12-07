"""1024 delivery requirements: substantive judgments without repeated reports."""

REQUIREMENTS_VERSION = "1129-requirements-v1-advisory-review"

RELEVANCE_RULES = """RELEVANCE FILTER AND FIRST-HOP CONTEXT:
Select originals useful to the EXACT question and explanation. Do not assign a
final code. Keep rules, definitions, qualifications, exceptions, contrary text
and material for a negative examination; a low similarity/score or incomplete
wording alone does not make a passage irrelevant. Mere topic overlap is not
enough. Explain the primary passage's relevance and material scope once.
Read supplied source locations and resolved references as facts, not proof of
legal applicability. Do not transfer one Article's rule to another based only
on proximity. Do not invent chapter titles, source IDs or unavailable rules.
Request only missing text necessary to interpret this passage: its complete
Article, a necessary first-hop Article reference, or an exact definition term.
Use advertised passage/reference/target selectors. Retrieved prose is preserved,
including passages located only at Chapter level and mixed-Article passages.
When article_completion_allowed=false, keep the passage and do not request its
own full Article or expand all Articles it crosses. Its explicit references
may still justify first-hop requests. Article targets supply full original text;
referenced Chapter/Section/Title targets supply headings and structure only.
Location-review signals alone do not change relevance or the final coding.
All formal searches are finished; submit necessary requests together once.
Reuse supplied originals. Supplements go directly to Judges without rescreening
or recursive requests. Keep unresolved material limitations explicit.
A search miss is not absence and not proof of irrelevance. Final negative
coding and full-scope certification belong to Result, not this filter.
"""

RELEVANCE_CONTRACT = """AUTHORITATIVE RELEVANCE OUTPUT (including saved/custom profiles):
Return one JSON object with ALL required fields on the first response:
{"context_status":"irrelevant|needs_context|sufficient",
 "reasoning":"One brief explanation of relevance and material scope; no repeated essay",
 "context_requests":[]}
Only clearly unrelated text with a reason may be irrelevant. Keep uncertain or
incomplete useful evidence. For needs_context, each context_requests entry names
chunk_id, request_type (reference|scope|definition|continuation), the supplied
reference_id/target_node_id or exact term, and reason (what is missing and why it
matters). Describe a requested gap there once; do not repeat it in missing_evidence.
Otherwise use context_requests=[]. Do not output scope_check, per-reference
essays or final-coding reports. score/confidence are optional legacy display
fields, not additional required judgments. This contract overrides older output
examples. Never invent facts to complete a field; omissions travel downstream.
"""

RESULT_SCOPE_RULES = """SELECTED-SOURCE APPLICABILITY:
Read ALL supplied originals, including contrary evidence. Write scope_checks
only for selected citations, necessary evidence-group members, and originals
named in a verified-absence examination; unselected candidates need no report.
For those sources select chunk_id, status=applies|limited|not_applicable|unresolved,
and one brief substantive reasoning. Explain material qualifications in the
integrated decision. Location membership alone does not establish applicability.
Use source-resolved reference selectors, never invented headings/targets.
For each required reference of a selected source, give reference_id and its
effect on this question. Essential unresolved references remain limitations.
If a reference is not material, explain reasoning and why_not_material, set
material_to_decision=false, and quote an independent continuous operative clause
from that same original as independent_quote. Never waive a reference by label.
The program attaches source IDs, hierarchy and unchanged originals to selections;
do not retype those mechanical fields or quotations. Do not apply a child
chapter's restriction to other chapters without an operative connecting rule.
"""

RESULT_CONTRACT = """MANDATORY RESULT OUTPUT CONTRACT (also applies to custom prompts):
Return ONE JSON object, with a single integrated explanation:
{"final_code":null,"synthesis_reasoning":"One integrated source-backed explanation",
 "citations":[{"chunk_id":"supplied selector","role":"support|context"}],
 "evidence_groups":[],"scope_checks":[],"review_gaps":[]}
Use an exact allowed code or null; select actual supplied sources. Read all
originals and Judge positions independently; do not vote or inherit their checks.
For a code select your own sufficient evidence group: sufficient=true,
support_mode=any_one|combined, chunk_ids, direct_chunk_ids, reasoning, connections.
For combined support include the necessary provisions and connections with
from_id, to_id, quote_chunk_id and relationship. The program copies originals.
For 0, cite examined originals and explain the negative finding. A positive group
or complete whole-agreement receipt is not required.
Use selected-source scope_checks as specified below, not a report per candidate.
For 0 explain the negative finding in synthesis_reasoning; negative_assessment
is optional audit metadata and never certification of exhaustive reading. For an unresolved
material issue give review_gaps with missing_material, why_material and a real
locator; set review_required=true when appropriate. For conflicting Judge codes
include disagreement_review under the disagreement rules. These are conditional.
Do not repeat synthesis_reasoning as final_answer, key_supporting_evidence,
robustness_concerns or several summaries. Older fields remain accepted but are
not required. Source-backed primary rules may retain a code with explicit review
of an unread restriction; missing rule existence/strength itself requires null.
For null include null_reason="no_relevant_evidence" ONLY when no relevant originals
were supplied; otherwise use "missing_required_material" and name missing_material,
why_material and a concrete locator in review_gaps. Do not classify technical
failure as no evidence. Never substitute 0/NA for a missing essential text.
Result alone decides the code and rationale; reviewers only append concerns.
"""


def screening_source_errors(payload, chunks):
    """Audit explicit legacy source claims; never require a second scope essay."""
    from .evidence_context import chunk_id, quote_exists
    from .evidence_scope import array, location_packet
    check = payload.get("scope_check")
    if check is None:
        return []
    if not isinstance(check, dict):
        return ["相关性回复中的旧版scope_check不是对象。"]
    by_id = {chunk_id(c): c for c in chunks}
    cid = check.get("chunk_id")
    if not isinstance(cid, str) or cid not in by_id:
        return ["相关性回复所选的原文编号不在本次提供的来源中。"]
    packet = location_packet(by_id[cid])
    nodes = packet["hierarchy"] + [n for part in packet["source_locations"]
        if isinstance(part, dict) for n in array(part.get("hierarchy"))]
    expected = {n["node_id"] for n in nodes if isinstance(n, dict) and n.get("node_id")}
    errors = []
    observed = check.get("location_node_ids")
    if observed is not None and (not isinstance(observed, list)
            or not all(isinstance(n, str) for n in observed) or set(observed) != expected):
        errors.append("相关性回复所述章节位置与原文metadata不一致。")
    if "basis_quote" in check and not quote_exists(check["basis_quote"], by_id[cid].get("content", "")):
        errors.append("相关性回复的引文与所选原文不匹配。")
    known = {ref.get("reference_id"): ref for ref in packet["resolved_references"] if isinstance(ref, dict)}
    for ref in array(check.get("references")):
        if not isinstance(ref, dict):
            errors.append("相关性回复中的引用不是对象。")
            continue
        target = known.get(ref.get("reference_id")) if isinstance(ref.get("reference_id"), str) else None
        if target is None or "target_node_id" in ref and ref["target_node_id"] != target.get("target_node_id"):
            errors.append("相关性回复所述引用目标与原文metadata不一致。")
    return errors
