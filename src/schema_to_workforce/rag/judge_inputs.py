"""Deterministic Judge input boundary; execution audits stay local.

No source judgments or missing explanations are generated here. Operative
originals stay unchanged; source facts, coverage and concrete gaps are selected
without asking a model to summarise them.
"""
from copy import deepcopy

from .evidence_bindings import EvidenceBindings, ModelEvidenceText
from .evidence_context import chunk_id
from .evidence_scope import array, location_packet
from .prompt_payloads import model_json, restricted_coverage

JUDGE_INPUT_VERSION = "1022-judge-inputs-v1-sources-and-gaps"

_GAP_FIELDS = {
    "chunk_id", "chunk_ids", "affected_chunk_ids", "reference_id", "target_node_id",
    "target_heading", "heading", "source", "pages", "page_num", "page_end", "term",
    "request_type", "reason", "message", "status", "field", "kind", "stage",
    "missing_material", "why_material", "expression", "potential_dependency",
    "candidate_targets", "request", "validation_error", "reason_unread", "section_id", "parent_chunk_id", "error_type",
}
_SUCCESS = {"resolved", "reused", "already_available", "source_already_complete", "returned_originals"}


def _unique(items):
    seen, result = set(), []
    for item in items:
        encoded = model_json(item)
        if encoded not in seen:
            seen.add(encoded)
            result.append(item)
    return result


def _gap(value, aliases):
    if isinstance(value, list):
        return [_gap(v, aliases) for v in value]
    if not isinstance(value, dict):
        return value
    result = {k: _gap(v, aliases) for k, v in value.items() if k in _GAP_FIELDS}
    for field in ("chunk_id", "target_node_id"):
        if isinstance(result.get(field), str):
            result[field] = aliases.get(result[field], result[field])
    for field in ("chunk_ids", "affected_chunk_ids"):
        if isinstance(result.get(field), list):
            result[field] = list(dict.fromkeys(aliases.get(v, v) for v in result[field] if isinstance(v, str)))
    return result


def judge_handoff_facts(context, chunks, known_chunks=None, resolver=None):
    """Keep all concrete caveats, never a score, query plan or success log.

    When partitioned, omit only gaps whose *known* source is exclusively in
    another packet. Global and ambiguous-source gaps remain visible.
    """
    raw = context.get("context_retrieval") or {}
    available = {chunk_id(c) for c in chunks}
    known = {chunk_id(c) for c in (known_chunks if known_chunks is not None else chunks)}
    aliases = raw.get("article_replacements") or {}
    def selected(items):
        result = []
        for item in items or []:
            item = _gap(item, aliases)
            if not item:
                continue
            ids = set()
            if isinstance(item, dict):
                ids.update(v for v in (item.get("chunk_id"),) if isinstance(v, str))
                ids.update(v for field in ("chunk_ids", "affected_chunk_ids")
                           for v in array(item.get(field)) if isinstance(v, str))
            if ids and ids <= known and not ids & available:
                continue
            result.append(item)
        return _unique(result)

    result = {}
    if raw.get("context_hop_limit") is not None:
        result["context_hop_limit"] = raw["context_hop_limit"]
    for key in ("pending_requests", "unfollowed_references", "missing_evidence", "delivery_gaps",
                "article_handoff_notes", "unread_container_bodies"):
        values = selected(raw.get(key))
        if values:
            result[key] = values
    problems = selected([*raw.get("processing_gaps", []), *raw.get("relevance_validation_errors", []),
                         *raw.get("individual_evaluation_errors", [])])
    if problems:
        result["processing_gaps"] = problems
    failed = selected([*raw.get("lookup_gaps", []), *raw.get("rejected_requests", []),
        *[v for v in raw.get("outcomes", []) if v.get("status") not in _SUCCESS and not v.get("nonblocking")]])
    if failed:
        result["lookup_gaps"] = failed
    # The raw plan contains repeated question/codebook text. Only execution
    # limits belong in a Judge request; it cannot launch another search.
    search = raw.get("search_status")
    if search is None and raw.get("search_coverage"):
        coverage = raw["search_coverage"]
        search = {"plan_completed": coverage.get("plan_completed", False),
                  "unexecuted_query_count": len(coverage.get("unexecuted_queries", [])),
                  "failed_query_count": len(coverage.get("failed_queries", [])),
                  "initial_search_failed": bool(coverage.get("initial_search_errors")),
                  "agreement_exhaustive": False}
    if search is not None:
        result["search_status"] = {k: search[k] for k in ("plan_completed", "unexecuted_query_count",
            "failed_query_count", "initial_search_failed", "agreement_exhaustive") if k in search}
    errors = (resolver or {}).get("source_errors", {})
    source_gaps = selected(raw.get("source_gaps"))
    # A failed source can have no delivered chunks at all. Preserve that
    # availability gap rather than inferring irrelevance from its absence.
    source_gaps += [{"source": s, "status": "source_unavailable"} for s in errors]
    if source_gaps:
        result["source_gaps"] = _unique(source_gaps)
    return result


def judge_coverage(snapshot, chunks):
    """Receipt facts only: no article target catalogue or long missing-ID lists."""
    receipt = restricted_coverage(snapshot, chunks)
    scopes, sources = [], {}
    for scope in receipt.get("scopes", []):
        item = {k: deepcopy(scope[k]) for k in ("scope_id", "kind", "heading", "complete",
            "required_unit_count", "source_health") if k in scope}
        source = scope.get("source", "")
        if source:
            item["source_id"] = sources.setdefault(source, "D" + str(len(sources) + 1))
        covered = len(set(scope.get("covered_chunk_ids", [])))
        item["covered_unit_count"] = covered
        item["missing_unit_count"] = max(len(set(scope.get("missing_section_ids", []))),
            max(0, scope.get("required_unit_count", covered) - covered))
        scopes.append(item)
    return {"coverage_known": bool(scopes), "sources": {label: name for name, label in sources.items()},
        "scopes": _unique(scopes),
        "note": "Coverage describes supplied originals, not legal applicability. Partial retrieval is normal and is not itself a coding veto or review trigger. Assess the materiality of specific unread references."}


def _location(value):
    return {k: deepcopy(v) for k, v in value.items() if k in {
        "node_id", "section_id", "parent_node_id", "kind", "number", "heading", "title",
        "source", "page_num", "page_end", "start", "end", "start_char", "end_char",
        "location_status", "section_path"}}


def format_judge_evidence(chunks, known_chunks=None):
    """One original per block, with one copy of each required location/ref fact."""
    bindings = EvidenceBindings(chunks)
    available = {chunk_id(c) for c in chunks}
    section_ids = available | {c.get("metadata", {}).get("section_id") for c in chunks}
    known_ids = {value for c in (known_chunks if known_chunks is not None else chunks)
                 for value in (chunk_id(c), c.get("metadata", {}).get("section_id")) if value}
    complete = {value for c in chunks if c.get("metadata", {}).get("context_complete") is True
                and not c.get("metadata", {}).get("structural_only")
                for value in (chunk_id(c), c.get("metadata", {}).get("section_id")) if value}
    blocks = []
    for selector, cid in bindings.selectors.items():
        chunk = bindings.by_id[cid]
        meta, packet = chunk.get("metadata", {}), location_packet(chunk)
        facts = {"selector": selector, "chunk_id": cid,
            "heading": meta.get("section_title", ""), "source": packet["source"], "pages": packet["pages"],
            "location_status": packet["status"], "hierarchy": [_location(n) for n in packet["hierarchy"]],
            "passage_complete": packet["passage_complete"], "structural_only": packet["structural_only"]}
        if packet["source_locations"]:
            facts["source_locations"] = [{**_location(p),
                "hierarchy": [_location(n) for n in array(p.get("hierarchy"))]}
                for p in packet["source_locations"]]
        if meta.get("context_for"):
            facts["context_for"] = deepcopy(meta["context_for"])
        refs = []
        for label, ref in bindings.reference_selectors[cid].items():
            item = {k: deepcopy(ref[k]) for k in ("reference_id", "expression", "required", "status", "target_node_id",
                "target_heading") if k in ref}
            target = ref.get("target_node_id")
            item.update(selector=label, target_supplied=target is not None and target in section_ids,
                        target_complete=target is not None and target in complete)
            if target in known_ids and target not in section_ids:
                item["target_in_another_packet"] = True
            refs.append(item)
        if refs:
            facts["references"] = refs
        if packet["structural_only"]:
            facts.update({k: packet[k] for k in ("container_policy", "container_body_available",
                "container_body_provided") if k in packet})
            body = "STRUCTURE METADATA ONLY; container body is unread. Full navigation catalogue remains in local audit."
        else:
            # Preserve the supplied operative original byte-for-byte.
            body = str(chunk.get("content", ""))
        blocks.append(f"[Chunk {len(blocks) + 1}; ID={cid}]\nSOURCE FACTS: " + model_json(facts) + "\nORIGINAL:\n" + body)
    return ModelEvidenceText("PROGRAM EVIDENCE SELECTORS: use each source's selector and its reference selectors. "
        "The program attaches original IDs, locations and unchanged text to your selections. "
        "Provide your own substantive scope and reference reasoning.\n\n" + "\n\n".join(blocks), chunks)


def judge_context(chunks, relevance, resolver, coverage):
    """Do not place full upstream reports inside the Judge's runtime context."""
    raw = {"context_hop_limit": relevance.get("context_hop_limit"),
           "outcomes": relevance.get("context_retrieval_outcomes", []),
           "rejected_requests": relevance.get("rejected_context_requests", []),
           "pending_requests": relevance.get("scope_requests", [])}
    for key in ("search_coverage", "unfollowed_references", "missing_evidence", "relevance_validation_errors",
                "individual_evaluation_errors", "delivery_gaps", "article_handoff_notes", "article_replacements",
                "unread_container_bodies"):
        raw[key] = relevance.get("validation_errors" if key == "relevance_validation_errors" else key, [])
    return {"chunks": chunks, "verification_coverage": coverage, "judge_input_version": JUDGE_INPUT_VERSION,
            "context_retrieval": judge_handoff_facts({"context_retrieval": raw}, chunks, resolver=resolver)}
