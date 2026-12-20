"""Source-backed location packets and checks shared by the three agents.

Structural membership is a fact. Legal applicability is a model judgment that
must cite source text; these checks cannot prove the legal interpretation.
"""
from __future__ import annotations
import json
import re
from schema_to_workforce.utils.treaty_structure import LOCATION_METADATA_VERSION

LOCATION_VERSION = LOCATION_METADATA_VERSION


def array(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return []
    return value if isinstance(value, list) else []


def location_packet(chunk: dict) -> dict:
    meta = chunk.get("metadata", {})
    return {"version": meta.get("location_metadata_version"),
            "status": meta.get("location_status", "unresolved"),
            "source": meta.get("source", chunk.get("source", "")),
            "pages": [meta.get("page_num"), meta.get("page_end", meta.get("page_num"))],
            "hierarchy": array(meta.get("hierarchy", [])),
            "source_locations": array(meta.get("source_locations", [])),
            "resolved_references": array(meta.get("scope_references", [])),
            "passage_complete": meta.get("context_complete"),
            "available_context_targets": array(meta.get("available_context_targets", [])),
            "structural_only": meta.get("structural_only", False),
            "structure_catalogue": array(meta.get("structure_catalogue", [])),
            "scope_context": array(meta.get("scope_context", [])),
            "location_basis": array(meta.get("location_basis", [])),
            "location_reviews": array(meta.get("location_reviews", [])),
            "related_scopes": array(meta.get("related_scopes", [])),
            **{k: meta[k] for k in ("article_location_status", "article_completion_allowed") if k in meta},
            **{k: meta[k] for k in ("container_policy", "container_body_available", "container_body_provided") if k in meta}}


def attach_chunk_locations(chunks, documents):
    by_id = {d.metadata["section_id"]: d.metadata for d in documents}
    for chunk in chunks:
        locations = []
        for span in chunk.metadata.get("source_spans", []):
            meta = by_id[span["section_id"]]
            locations.append({**span, "source": meta.get("source"),
                "page_num": meta.get("page_num"), "page_end": meta.get("page_end"),
                "hierarchy": array(meta.get("hierarchy", [])),
                "section_path": array(meta.get("section_path", [])),
                "location_status": meta.get("location_status", "unresolved")})
        ids = {p["section_id"] for p in locations}
        chunk.metadata["source_locations"] = locations
        chunk.metadata["location_metadata_version"] = LOCATION_VERSION
        chunk.metadata["location_status"] = ("mixed" if len(ids) > 1 else
            locations[0]["location_status"] if locations else "unresolved")
        if len(ids) == 1:
            meta = by_id[next(iter(ids))]
            for field in ("hierarchy", "section_path", "title_heading", "chapter_heading", "section_heading",
                          "article_heading", "article_title", "parent_node_id", "section_id", "page_num", "page_end",
                          "annex_heading", "related_scopes", "location_basis", "location_reviews", "source_range"):
                if field in meta:
                    chunk.metadata[field] = meta[field]
            chunk.section_path = array(meta.get("section_path", []))
        else:
            # A single parent label would misrepresent a chunk spanning articles.
            chunk.metadata["hierarchy"] = []
            chunk.metadata["section_path"] = []
            chunk.metadata["parent_node_id"] = None
            chunk.section_path = []
            for field in ("title_heading", "chapter_heading", "section_heading", "article_heading", "article_title", "annex_heading"):
                chunk.metadata[field] = ""


def check_scope(scope_check: dict, chunk: dict, require_support: bool = True) -> list[str]:
    """Check facts and required reasoning, without guessing applicability."""
    meta = chunk.get("metadata", {})
    if meta.get("location_metadata_version") != LOCATION_VERSION:
        return []  # Legacy callers; the workflow enriches PDF candidates first.
    cid = str(chunk.get("id") or meta.get("chunk_id") or "")
    prefix = f"范围检查 {cid}："
    if not isinstance(scope_check, dict):
        return [prefix + "缺少位置与适用范围判断。"]
    nodes = array(meta.get("hierarchy", []))
    for location in array(meta.get("source_locations", [])):
        nodes += array(location.get("hierarchy", []))
    expected = {n["node_id"] for n in nodes if isinstance(n, dict) and n.get("node_id")}
    observed = scope_check.get("location_node_ids", [])
    errors = []
    if not isinstance(observed, list) or not all(isinstance(n, str) for n in observed) or set(observed) != expected:
        errors.append(prefix + "所述章节位置与原文 metadata 不一致。")
    status = scope_check.get("status")
    if status not in {"applies", "limited", "not_applicable", "unresolved"}:
        errors.append(prefix + "缺少明确的范围判断状态。")
    if not isinstance(scope_check.get("reasoning"), str) or not scope_check["reasoning"].strip():
        errors.append(prefix + "没有解释所在位置如何影响本题判断。")
    if require_support and (status in {"not_applicable", "unresolved"} or not expected or meta.get("location_status") == "unresolved"):
        errors.append(prefix + "当前范围尚不能支持本题。")
    references = array(meta.get("scope_references", []))
    known_references = {r["reference_id"] for r in references if r.get("reference_id")}
    required = {r["reference_id"] for r in references if r.get("required")}
    addressed = {r.get("reference_id"): r for r in array(scope_check.get("references", [])) if isinstance(r, dict)}
    if set(addressed) - known_references:
        errors.append(prefix + "引用选择不在该段原文的已知引用中。")
    for ref in references:
        if ref.get("reference_id") not in required:
            continue
        if not require_support and status in {"not_applicable", "unresolved"}:
            continue  # Reporting a real scope gap is a valid assessment.
        assessment = addressed.get(ref["reference_id"], {})
        # Materiality is a model judgment anchored to an independently quoted
        # operative clause, not an automatic waiver of unresolved references.
        if assessment.get("material_to_decision") is False:
            from schema_to_workforce.rag.evidence_context import quote_exists
            quote = assessment.get("independent_quote", "")
            if (isinstance(assessment.get("reasoning"), str) and assessment["reasoning"].strip()
                    and isinstance(assessment.get("why_not_material"), str) and assessment["why_not_material"].strip()
                    and quote_exists(quote, chunk.get("content", ""))
                    and (assessment.get("target_node_id") is None or assessment.get("target_node_id") == ref.get("target_node_id"))
                    and re.sub(r"\s+", " ", str(ref.get("expression", ""))).casefold()
                        not in re.sub(r"\s+", " ", str(quote)).casefold()):
                continue
            errors.append(prefix + "非必要引用需说明为何不影响答案，并提供同段中独立成立的连续原文 independent_quote。")
            continue
        if ref.get("status") != "resolved":
            errors.append(prefix + f"指代 {ref.get('expression')} 尚未定位到唯一章节或条文；请先核对标题和编号，若来源确实缺失再补取原文。")
        elif (assessment.get("target_node_id") != ref.get("target_node_id")
              or not isinstance(assessment.get("reasoning"), str)
              or not assessment["reasoning"].strip()):
            errors.append(prefix + f"未解释 {ref.get('expression')} 指向的范围。")
    # Metadata membership alone does not prove a legal obligation or exception.
    if scope_check.get("basis_use_source_text") is True:
        scope_check["basis_quote"] = chunk.get("content", "")
        scope_check["basis_origin"] = "original_chunk"
    basis = scope_check.get("basis_quote", "")
    from schema_to_workforce.rag.evidence_context import quote_exists
    if not quote_exists(basis, chunk.get("content", "")):
        errors.append(prefix + "引用不是连续原文；请设置 basis_use_source_text: true，由程序复制本条原文作为依据，不要加省略号或改写空格。")
    return errors


def validate_scope_checks(checks, chunks: list[dict], required_ids: set[str], require_support: bool = True) -> tuple[set[str], list[str]]:
    indexed = {c.get("chunk_id"): c for c in array(checks) if isinstance(c, dict)}
    valid, errors = set(), []
    for chunk in chunks:
        cid = str(chunk.get("id") or chunk.get("metadata", {}).get("chunk_id") or "")
        if cid not in required_ids:
            continue
        failures = check_scope(indexed.get(cid), chunk, require_support=require_support)
        if failures:
            errors.extend(failures)
        else:
            valid.add(cid)
    return valid, errors


SCOPE_OUTPUT_RULES = """
MANDATORY LOCATION AND SCOPE CHECK (also applies to custom prompts):
Read Source location metadata for EACH passage before deciding relevance or coding.
Each scope_checks entry must contain:
{"chunk_id":"provided short passage selector, e.g. E1",
 "status":"applies|limited|not_applicable|unresolved",
 "reasoning":"how the verified location AND operative text affect this exact question",
 "references":[{"reference_id":"provided reference selector for this passage, e.g. R1",
                "reasoning":"how this reference affects applicability to THIS question"}]}
Select passages and references using PROGRAM EVIDENCE SELECTORS. Full source IDs
are also accepted for compatibility. The program attaches location_node_ids,
target_node_id, source/page metadata and the complete original passage. Do not
retype these mechanical fields, basis_quote or source quotations.
You must still give a status and your own substantive scope reasoning. Explain
EACH required reference; if it has no effect on this question, say why. Missing
reference explanations are not generated by the program. Supply them now;
omissions are recorded and handed downstream without requesting a new answer.
For a genuinely non-material reference, you may set material_to_decision=false,
give why_not_material and an independent_quote copied continuously from this
same original passage. Explain why that operative text answers the question
without resolving this reference. A bare 'irrelevant' declaration is not enough.
Essential unresolved references must remain material and block reliance on them.
Never invent a Title/Chapter/Section. Explain legal effect separately from source
text; copied metadata and original quotations are facts, not model judgments.
This Title/Chapter/Section refers to its containing node of that exact kind;
use source-resolved references and the supplied scope_context, not guessing.
Resolve required references that are material to the decision. If essential text is absent, report it and request
the named chapter's scope/application article, not an unrelated keyword passage.
A location establishes membership, NOT legal applicability. Establish applicability
from operative wording and any supplied scope provisions. Explain sector limits
without adding codebook exclusions. A broadly scoped codebook can admit sector
evidence; sector specificity alone does not mean inapplicable.
Read each scope_context entry's OWN hierarchy. A scope restriction in one child
chapter or financial-services section does not automatically restrict the whole
title or a different chapter. Explain an operative connecting rule if applying it.
Do not assume privacy/necessary/shall keywords answer the question.
One independently sufficient, applicable article is enough. Optional context
failures do not cancel valid support. Necessary combined clauses remain required.
"""
