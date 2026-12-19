"""Deterministic search coverage, one-time screening and direct context handoff.

Completing this bounded search plan is not proof that an agreement has no other
relevant provisions. Source-reading coverage is recorded separately.
"""
from __future__ import annotations

from copy import deepcopy
import logging
import re

from .evidence_context import (
    EVIDENCE_VERSION, JUDGE_HANDOFF_POLICY, chunk_id, context_request_key, merge_chunks,
    normalized_quote, tokens,
)
from .query_expansion import QueryExpander
from .evidence_scope import array
from .article_handoff import ARTICLE_HANDOFF_POLICY, collapse_articles

logger = logging.getLogger(__name__)
POLICY = "1127-search-all-then-screen-v1"
CONTEXT_POLICY = "1127-single-first-hop-batch"
DEPENDENCY = re.compile(
    r"\b(?:subject to|except|exception|notwithstanding|as defined|meaning|means|"
    r"defined in|in accordance with|pursuant to|shall apply|does not apply|"
    r"shall not apply|provided (?:in|for|that)|referred to)\b", re.I)


def original_identity(chunk):
    """Same source location and original, even if indexed and outline IDs differ."""
    meta = chunk.get("metadata", {})
    node = meta.get("section_id") or chunk_id(chunk)
    text = normalized_quote(chunk.get("content", ""))
    heading = normalized_quote(meta.get("section_title", ""))
    if heading and text.startswith(heading + " "):
        text = text[len(heading):].strip()
    return (str(meta.get("source", chunk.get("source", ""))), node, text)


def merge_originals(*batches):
    """Preserve the first actual chunk ID and merge provenance for exact aliases."""
    originals, by_original = [], {}
    for chunk in merge_chunks(*batches):
        identity = original_identity(chunk)
        if identity in by_original:
            old = by_original[identity]
            alias = {**chunk, "id": chunk_id(old)}
            combined = merge_chunks([old], [alias])[0]
            old["metadata"] = combined["metadata"]
        else:
            item = {**chunk, "metadata": dict(chunk.get("metadata", {}))}
            originals.append(item)
            by_original[identity] = item
    return originals


class SearchHits(list):
    """Preserve successful candidates alongside failures in another search route."""
    def __init__(self, items=(), route_errors=()):
        super().__init__(items)
        self.route_errors = list(route_errors)


def search_plan(question, explanation, initial_query=None):
    """Finite, reproducible queries; no model call or guessed codebook scope."""
    query = initial_query or question + ("\n" + explanation if explanation else "")
    plans = [
        {"query": question, "method": "vector", "purpose": "question_semantic"},
        {"query": query, "method": "bm25", "purpose": "question_and_codebook_lexical"},
        {"query": question + " definitions scope application exceptions limitations",
         "method": "hybrid", "purpose": "qualifications"},
    ]
    # Every explicit explanation clause remains a separate search facet. A
    # bounded run reports unexecuted facets rather than silently dropping them.
    for clause in re.split(r"\n+|[;；]|(?<=[.!?。])\s+", explanation):
        if len(tokens(clause)) >= 2:
            plans.append({"query": question + "\n" + clause.strip(),
                          "method": "hybrid", "purpose": "codebook_facet"})
    for variant in QueryExpander().expand_query(query, max_expansions=4)[1:]:
        plans.append({"query": variant, "method": "hybrid", "purpose": "fixed_synonym"})
    # Search for qualifications independently, even if the first candidate
    # already appears to support a code. These are query terms, not scope rules.
    unique, seen = [], set()
    for item in plans:
        key = (item["method"], " ".join(item["query"].casefold().split()))
        if item["query"].strip() and key not in seen:
            seen.add(key)
            unique.append(item)
    return unique


def unfollowed_references(chunks, supplementary_ids=(), requests=()):
    """Record unread references for Judges without creating lookup requests."""
    deferred = []
    supplied_ids = {value for c in chunks for value in
                    (chunk_id(c), c.get("metadata", {}).get("section_id"))
                    if value and c.get("metadata", {}).get("context_complete")
                    and not c.get("metadata", {}).get("structural_only")}
    for chunk in chunks:
        cid, meta = chunk_id(chunk), chunk.get("metadata", {})
        text = str(chunk.get("content", ""))
        for ref in meta.get("scope_references", []):
            if ref.get("target_node_id") in {cid, meta.get("section_id")} - {None}:
                continue  # A source heading/self-reference needs no lookup.
            expression = ref.get("expression", ref.get("reference", ""))
            if not expression:
                continue
            if ref.get("target_node_id") in supplied_ids:
                continue
            # Preserve decimal article numbers by splitting sentences only at
            # punctuation followed by whitespace. Test the actual reference's
            # sentence so a nearby unrelated dependency cannot trigger it.
            sentences = re.split(r"(?<=[.;!?])\s+|\n+", text)
            escaped = re.escape(expression).replace(r"\ ", r"\s+")
            operative = not meta.get("structural_only") and any(
                re.search(escaped, sentence, re.I) and DEPENDENCY.search(sentence) for sentence in sentences)
            requested = any(r.get("chunk_id") == cid and (
                ref.get("reference_id") and r.get("reference_id") == ref["reference_id"]
                or ref.get("target_node_id") and r.get("target_node_id") == ref["target_node_id"])
                for r in requests)
            deferred.append({"chunk_id": cid, "reference_id": ref.get("reference_id"),
                "target_node_id": ref.get("target_node_id"), "expression": expression,
                "potential_dependency": operative,
                "status": "first_hop_unresolved" if requested else
                    "beyond_first_hop" if cid in supplementary_ids else "not_requested_by_relevance"})
    return deferred


def run_retrieval(agent, question, explanation, initial_chunks, initial_params,
                  on_attempt=None, context_expander=None, scope_retriever=None,
                  initial_query=None):
    search_limit = max(1, int(agent.max_retries))
    plan = search_plan(question, explanation, initial_query)
    planned = [{**item, "status": "pending"} for item in plan]
    pool, retained, screened = [], set(), set()
    supplements, judgments, requests = set(), {}, {}
    retrieval_upgrades = set()
    executed_requests, context_outcomes, excluded_audit = {}, [], []
    rejected_requests = []
    attempts, search_attempts, context_attempts, batch_outputs = [], [], [], []
    search_rounds, context_batches, evaluations, query_calls = 1, 0, 0, 1
    individual_calls = 0
    owner = getattr(scope_retriever, "__self__", None)
    coverage_fn = getattr(owner, "coverage_snapshot", None)
    coverage = {}
    agent._context_outcomes = context_outcomes

    def delivery():
        return collapse_articles([c for c in pool if original_identity(c) in retained])

    def kept():
        return delivery()[0]

    def remap_requests():
        """A child source ID may now name a delivered parent, not a missing chunk."""
        _, aliases, _ = delivery()
        remapped, statuses = {}, {}
        for old_key, original in requests.items():
            item = deepcopy(original)
            origin = item.get("chunk_id")
            if origin in aliases:
                item["original_chunk_id"] = item.get("original_chunk_id", origin)
                item["chunk_id"] = aliases[origin]
            key = context_request_key(item)
            remapped.setdefault(key, item)
            previous = executed_requests.get(old_key)
            if previous and (key not in statuses or previous.get("fulfilled") or previous.get("terminal")):
                statuses[key] = previous
        requests.clear()
        requests.update(remapped)
        executed_requests.clear()
        executed_requests.update(statuses)

    def refresh_coverage(candidates=None):
        nonlocal coverage
        if callable(coverage_fn):
            try:
                coverage = coverage_fn(kept() if candidates is None else candidates, question, explanation)
            except Exception as exc:
                coverage = {"scopes": [], "article_targets": [],
                            "error_type": type(exc).__name__}
        agent._coverage_snapshot = coverage

    def add_requests(items, screened_ids):
        _, aliases, _ = delivery()
        for raw in items or []:
            if not isinstance(raw, dict) or not str(raw.get("reason", "")).strip():
                continue
            item = {"request_type": "reference", **raw}
            # Only the current search candidates can originate first-hop
            # requests. A supplied original cannot become a new request root.
            if item.get("chunk_id") not in screened_ids:
                rejected_requests.append({**deepcopy(item), "status": "origin_not_screened"})
                continue
            if item.get("chunk_id") in aliases:
                item["original_chunk_id"] = item["chunk_id"]
                item["chunk_id"] = aliases[item["chunk_id"]]
            if item.get("chunk_id") and item["chunk_id"] not in {chunk_id(c) for c in kept()}:
                continue
            requests.setdefault(context_request_key(item), item)

    def output():
        delivered, aliases, replacement_notes = delivery()
        delivered_ids = {chunk_id(c) for c in delivered}
        chunks = []
        for index, chunk in enumerate(pool):
            identity, cid = original_identity(chunk), chunk_id(chunk)
            item = deepcopy(judgments.get(identity, {}))
            item.update(index=index, chunk_id=cid, retained_for_judges=cid in delivered_ids)
            if identity in supplements:
                item.update(context_status="supplement", evidence_role="supplementary",
                    screening_origin="explicit_context_lookup", judge_passed=False,
                    retention_reason="按具体请求补取，保留完整原文及关联，由 Judge 综合判断。")
                if identity in retrieval_upgrades:
                    item.update(screening_origin="retrieval_article_upgrade",
                        retention_reason="检索取得既有候选所属Article的全文；直接替换子片段交给Judge，不再次筛选。")
            if cid in aliases:
                item.update(replaced_by=aliases[cid], screening_origin=item.get("screening_origin", "retrieval"),
                    retention_reason="该子chunk的文字已包含在完整Article中；向下仅交付全文，子chunk保留在审计。")
            chunks.append(item)
        pending = [r for key, r in requests.items()
                   if not executed_requests.get(key, {}).get("fulfilled")
                   and not executed_requests.get(key, {}).get("nonblocking")]
        deferred = unfollowed_references(delivered, {chunk_id(c) for c in delivered
            if original_identity(c) in supplements}, requests.values())
        candidate_ids = [chunk_id(c) for c in delivered]
        gaps = []
        for identity, item in judgments.items():
            if identity not in retained:
                continue
            origin = item.get("chunk_id")
            for raw in item.get("delivery_gaps", []):
                gap = deepcopy(raw)
                if origin in aliases:
                    gap.update(original_chunk_id=origin, chunk_id=aliases[origin])
                    if "raw_reply" in gap:
                        gap.pop("raw_reply")
                        gap["raw_reply_retained_in_screening_audit"] = True
                gaps.append(gap)
        return {"evidence_version": EVIDENCE_VERSION, "retrieval_policy": POLICY,
            "handoff_policy": JUDGE_HANDOFF_POLICY,
            "overall_sufficient": False, "sufficiency_assessed": False,
            "evidence_groups": [], "bundle_evaluations": [], "validation_errors": [],
            "validation_blocked": False, "has_judge_candidates": bool(candidate_ids),
            "judge_candidate_ids": candidate_ids, "passed_chunks_count": len(candidate_ids),
            "total_chunks_count": len(pool), "chunks": chunks,
            "scope_requests": deepcopy(pending), "missing_evidence": [r["reason"] for r in pending],
            "individual_evaluation_errors": [v["evaluation_error"] for v in judgments.values()
                                             if v.get("evaluation_error")],
            "input_budget_exceeded": any(v.get("input_budget_exceeded") for v in judgments.values()),
            "unfollowed_references": deferred, "best_chunks": deepcopy(kept()),
            "context_policy": CONTEXT_POLICY, "context_hop_limit": 1,
            "rejected_context_requests": deepcopy(rejected_requests),
            "context_retrieval_outcomes": deepcopy(context_outcomes),
            "verification_coverage": deepcopy(coverage),
            "excluded_evidence_audit": deepcopy(excluded_audit),
            "screening_batches": deepcopy(batch_outputs),
            "article_handoff_policy": ARTICLE_HANDOFF_POLICY,
            "article_replacements": aliases,
            "article_handoff_notes": replacement_notes,
            "unread_container_bodies": [{"chunk_id": chunk_id(c),
                "section_id": c.get("metadata", {}).get("section_id"),
                "heading": c.get("metadata", {}).get("section_title"),
                "message": "仅提供大结构metadata及目录；其自身正文未读取，不能据标题推断规则。"}
                for c in delivered if c.get("metadata", {}).get("structural_only")
                and c.get("metadata", {}).get("container_body_available")],
            "article_location_reviews": [
                {"chunk_id": chunk_id(c), **note}
                for c in pool for note in array(c.get("metadata", {}).get("article_location_reviews", []))
                if isinstance(note, dict)],
            "delivery_gaps": gaps}

    def accept(kind, returned, queries=(), wanted=(), errors=(), query_details=()):
        nonlocal pool, evaluations, individual_calls
        old = {original_identity(c) for c in pool}
        incoming = context_expander(returned, question, explanation) if context_expander else returned
        incoming = merge_originals(incoming)
        incoming_ids = {original_identity(c) for c in incoming}
        pool = merge_originals(pool, incoming)
        new_ids = [chunk_id(c) for c in pool if original_identity(c) not in old]
        to_screen = []
        if kind == "context":
            # Even an original previously irrelevant in isolation can be useful
            # as an explicitly requested qualifier; do not screen it again.
            supplements.update(incoming_ids)
            retained.update(incoming_ids)
        elif kind == "screening":
            # All formal searches finish before any model screening. Collapse
            # only verified single-Article fragments covered by a full original.
            candidates = list(pool)
            _, covered, _ = collapse_articles(candidates)
            covered_ids = set(covered)
            to_screen = [c for c in candidates if chunk_id(c) not in covered_ids]
            if to_screen:
                evaluated = agent.screen_candidates(question, to_screen, explanation)
                evaluations += 1
                individual_calls += len(to_screen)
                batch_outputs.append(deepcopy(evaluated))
                by_id = {v.get("chunk_id"): v for v in evaluated.get("chunks", [])}
                excluded = set(evaluated.get("excluded_chunk_ids", []))
                for chunk in to_screen:
                    identity, cid = original_identity(chunk), chunk_id(chunk)
                    item = deepcopy(by_id.get(cid, {}))
                    screened.add(identity)
                    judgments[identity] = item
                    unrelated = (item.get("context_status") == "irrelevant"
                                 and isinstance(item.get("reasoning"), str) and bool(item["reasoning"].strip()))
                    # Missing/failed evaluations retain candidates, never
                    # silently turn an API problem into an irrelevance finding.
                    if unrelated or cid in excluded:
                        excluded_audit.append({"chunk_id": cid, "reasoning": item.get("reasoning", "")})
                    else:
                        retained.add(identity)
                remap_requests()
                add_requests(evaluated.get("scope_requests", []), {chunk_id(c) for c in to_screen})
            active_ids = {chunk_id(c) for c in pool if original_identity(c) in retained}
            retained.update(original_identity(c) for c in candidates
                            if covered.get(chunk_id(c)) in active_ids)
        remap_requests()
        if kind != "search":
            refresh_coverage()
        _, aliases, _ = delivery()
        novel_ids = [cid for cid in new_ids if cid not in aliases]
        record = {"attempt": len(attempts), "kind": kind, "search_round": search_rounds,
            "context_batch": context_batches, "params": dict(initial_params),
            "queries": list(queries), "query_details": list(query_details),
            "requested_context": deepcopy(list(wanted)), "returned_count": len(returned),
            "new_results": len(novel_ids), "new_chunk_ids": novel_ids, "num_results": len(pool) if kind == "search" else len(kept()),
            "new_raw_results": len(new_ids), "new_raw_chunk_ids": new_ids,
            "reassessed": bool(to_screen), "screened_count": len(to_screen),
            "screened_chunk_ids": [chunk_id(c) for c in to_screen],
            "skip_reason": (None if to_screen else
                            ("supplement_direct_to_judges" if incoming else "context_lookup_without_original")
                            if kind == "context" else "awaiting_combined_screening" if kind == "search"
                            else "no_unseen_candidate"),
            "passed_count": len(kept()), "sufficient": None, "errors": list(errors)}
        attempts.append(record)
        if kind == "search":
            search_attempts.append(record)
        elif kind == "context":
            context_attempts.append(record)
        if on_attempt:
            on_attempt(record, output(), pool if kind == "search" else kept())

    accept("search", initial_chunks, [initial_query or question])
    cursor = 0
    while True:
        # Search completion is independent of scores, positive groups or Judge
        # opinions. An empty round does not cancel remaining different queries.
        if cursor >= len(planned) or not agent.retrieve_fn or search_rounds >= search_limit:
            break
        search_rounds += 1
        batch = planned[cursor:cursor + 2]
        cursor += len(batch)
        returned, errors = [], []
        for task in batch:
            excluded_ids = list(dict.fromkeys([
                value for c in merge_originals(pool, returned) for value in [chunk_id(c),
                    c.get("metadata", {}).get("section_id") if c.get("metadata", {}).get("context_complete") else None]
                if value]))
            query_calls += 1
            try:
                hits = agent.retrieve_fn(**initial_params, query_override=task["query"],
                    method_override=task["method"], exclude_ids=excluded_ids,
                    program_search=True)
                returned.extend(deepcopy(hits))
                route_errors = getattr(hits, "route_errors", [])
                task.update(status=("partial" if hits else "failed") if route_errors else "executed",
                            returned_count=len(hits))
                if route_errors:
                    task["route_errors"] = deepcopy(route_errors)
                    errors.extend(route_errors)
            except Exception as exc:
                task.update(status="failed", error_type=type(exc).__name__)
                errors.append({"kind": "search_error", "query": task["query"],
                               "error_type": type(exc).__name__})
        accept("search", returned, [t["query"] for t in batch], errors=errors,
               query_details=deepcopy(batch))

    refresh_coverage(pool)
    accept("screening", [])
    pending = []
    for key, item in requests.items():
        # A first-hop request is attempted once, even if it fails. New
        # search results must not restart an old supplement attempt.
        if key in executed_requests:
            continue
        pending.append(item)
    if pending and scope_retriever:
        context_batches += 1
        before = len(getattr(owner, "scope_requests", []))
        errors = []
        try:
            returned = scope_retriever(kept(), pending)
            reported = getattr(owner, "scope_requests", [])[before:]
        except Exception as exc:
            returned, reported = [], []
            errors = [{"kind": "context_lookup_error", "error_type": type(exc).__name__}]
            logger.warning("Context lookup failed: %s", type(exc).__name__)
        successful = {"resolved", "reused", "already_available", "source_already_complete"}
        for index, item in enumerate(pending):
            event = reported[index] if len(reported) == len(pending) else {
                **item, "status": "lookup_error" if errors else
                "returned_originals" if returned else "no_original_returned"}
            context_outcomes.append(event)
            fulfilled = event.get("status") in successful
            if not reported:
                fulfilled = any(context_request_key(item) in c.get("metadata", {}).get("fulfilled_context_requests", [])
                    or item.get("target_node_id") is not None and item["target_node_id"] in {
                        chunk_id(c), c.get("metadata", {}).get("section_id")} for c in returned)
            executed_requests[context_request_key(item)] = {"fulfilled": fulfilled,
                "nonblocking": bool(event.get("nonblocking")), "terminal": event.get("status") == "metadata_only_body_unread"}
        accept("context", returned, wanted=pending, errors=errors)

    result = output()
    remaining = [t for t in planned if t["status"] == "pending"]
    failed = [t for t in planned if t["status"] in {"failed", "partial"}]
    stop = ("search_unavailable" if remaining and not agent.retrieve_fn else
            "search_limit" if remaining else "search_errors" if failed else "search_plan_completed")
    if result["scope_requests"] and stop == "search_plan_completed":
        stop = "context_unresolved"
    result.update(retrieval_attempts=search_attempts, context_attempts=context_attempts,
                  evidence_attempts=attempts, best_attempt=search_attempts[-1]["attempt"],
                  search_coverage={"policy": POLICY, "query_plan": planned,
                    "plan_completed": not remaining and not failed,
                    "unexecuted_queries": remaining, "failed_queries": failed,
                    "examined_candidate_ids": [chunk_id(c) for c in pool if original_identity(c) in screened],
                    "supplement_ids": [chunk_id(c) for c in pool if original_identity(c) in supplements],
                    "agreement_exhaustive": False,
                    "note": "Search-plan completion is not full agreement reading or proof of absence."},
                  retrieval_summary={"search_rounds": search_rounds, "search_round_limit": search_limit,
                    "search_query_calls": query_calls, "context_batches": context_batches,
                    "context_batch_limit": 1, "context_hop_limit": 1,
                    "context_policy": CONTEXT_POLICY, "screening_schedule": "after_all_searches",
                    "relevance_evaluations": evaluations,
                    "screened_candidates": individual_calls,
                    "initial_originals": search_attempts[0]["new_results"],
                    "added_originals": sum(a["new_results"] for a in attempts[1:]),
                    "skipped_reevaluations": sum(not a["reassessed"] for a in attempts if a["kind"] != "search"),
                    "unexecuted_queries": len(remaining), "failed_queries": len(failed),
                    "supplements_to_judges": sum(original_identity(c) in supplements for c in kept()),
                    "replaced_fragments": len(result["article_replacements"]),
                    "metadata_containers": sum(bool(c.get("metadata", {}).get("structural_only")) for c in kept()),
                    "stop_reason": stop})
    return result
