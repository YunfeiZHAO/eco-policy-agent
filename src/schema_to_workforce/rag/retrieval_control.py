"""Separate search budgets from context lookups and assess changed evidence only."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import logging

from .evidence_context import chunk_id, context_request_key, merge_chunks, normalized_quote
from .evidence_scope import location_packet

logger = logging.getLogger(__name__)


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


def evidence_signature(chunks):
    """Ignore bookkeeping, but include originals, applicability facts and links."""
    facts = [{"id": chunk_id(c), "original": original_identity(c),
              "location": location_packet(c),
              "complete": c.get("metadata", {}).get("context_complete", False),
              "context_for": sorted(set(c.get("metadata", {}).get("context_for", [])) - {chunk_id(c)})}
             for c in chunks]
    encoded = json.dumps(sorted(facts, key=lambda c: c["id"]), ensure_ascii=False,
                         sort_keys=True, default=str)
    return hashlib.sha256(encoded.encode()).hexdigest()


def run_retrieval(agent, question, explanation, initial_chunks, initial_params,
                  on_attempt=None, context_expander=None, scope_retriever=None,
                  initial_query=None):
    search_limit = max(1, int(agent.max_retries))
    candidates = merge_originals(initial_chunks)
    evaluated_chunks, attempts, search_attempts, context_attempts = [], [], [], []
    context_outcomes, excluded_audit = [], []
    agent._context_outcomes = context_outcomes
    owner = getattr(scope_retriever, "__self__", None)
    coverage_fn = getattr(owner, "coverage_snapshot", None)
    query_key = lambda q: " ".join(q.casefold().split())
    executed_queries = {query_key(initial_query)} if initial_query else set()
    executed_requests, seen_originals = {}, set()
    search_rounds, context_batches, evaluations, search_query_calls = 1, 0, 0, 1
    params, eval_result = dict(initial_params), {}
    last_signature = None
    stop_reason = "no_new_requests_or_queries"

    def assess(kind, returned, queries=(), requests=(), errors=()):
        nonlocal candidates, evaluated_chunks, eval_result, evaluations, last_signature
        candidates = merge_originals(candidates, returned)
        prepared = context_expander(candidates, question, explanation) if context_expander else candidates
        prepared = merge_originals(prepared)
        identities = {original_identity(c) for c in prepared}
        new_ids = [chunk_id(c) for c in prepared if original_identity(c) not in seen_originals]
        seen_originals.update(identities)
        signature = evidence_signature(prepared)
        changed = last_signature != signature
        if changed:
            evaluated_chunks = prepared
            if callable(coverage_fn):
                try:
                    agent._coverage_snapshot = coverage_fn(prepared, question, explanation)
                except Exception as exc:
                    agent._coverage_snapshot = {"scopes": [], "article_targets": [],
                                               "error_type": type(exc).__name__}
            eval_result = agent.evaluate(question, prepared, explanation)
            evaluations += 1
            excluded = set(eval_result.get("excluded_chunk_ids", []))
            excluded_audit.extend({"chunk_id": c["chunk_id"], "reasoning": c.get("reasoning", "")}
                                  for c in eval_result.get("chunks", []) if c.get("chunk_id") in excluded)
            candidates = [c for c in prepared if chunk_id(c) not in excluded]
            # Already rejected originals need not trigger a second evaluation merely
            # because the active candidate list now excludes them.
            last_signature = evidence_signature(candidates)
        record = {"attempt": len(attempts), "kind": kind, "search_round": search_rounds,
                  "context_batch": context_batches, "params": dict(params),
                  "queries": list(queries), "requested_context": list(requests),
                  "num_results": len(prepared), "returned_count": len(returned),
                  "new_results": len(new_ids), "new_chunk_ids": new_ids,
                  "reassessed": changed, "skip_reason": None if changed else "no_new_original_or_relation",
                  "passed_count": eval_result.get("passed_chunks_count", 0),
                  "sufficient": bool(eval_result.get("overall_sufficient")),
                  "scope_requests": deepcopy(eval_result.get("scope_requests", [])),
                  "missing_evidence": deepcopy(eval_result.get("missing_evidence", [])),
                  "errors": list(errors)}
        attempts.append(record)
        (search_attempts if kind == "search" else context_attempts).append(record)
        if on_attempt:
            on_attempt(record, eval_result, prepared)

    assess("search", initial_chunks, [initial_query] if initial_query else [])
    while True:
        if eval_result.get("validation_blocked") and not eval_result.get("has_judge_candidates"):
            stop_reason = "validation_blocked_without_candidates"
            break
        pending, keys, verifications = [], set(), 0
        clues = evidence_signature(candidates)
        for raw in eval_result.get("scope_requests", []) or []:
            if not isinstance(raw, dict):
                continue
            request = dict(raw)
            request.setdefault("request_type", "reference")
            key = context_request_key(request)
            previous_request = executed_requests.get(key)
            if key in keys or previous_request and (
                    previous_request["fulfilled"] or previous_request["clues"] == clues):
                continue
            if request.get("request_type") == "verification":
                if verifications >= 3:
                    continue
                verifications += 1
            pending.append(request)
            keys.add(key)
        # There is no total context-batch limit. Only justified requests from
        # the current assessment are followed; the same request is not repeated.
        if pending and scope_retriever:
            context_batches += 1
            for key in keys:
                executed_requests[key] = {"clues": clues, "fulfilled": False}
            previous = len(getattr(owner, "scope_requests", []))
            errors, reported = [], []
            try:
                returned = scope_retriever(evaluated_chunks, pending)
                reported = getattr(owner, "scope_requests", [])[previous:]
                context_outcomes.extend(reported or [{"requests": pending,
                    "status": "returned_originals" if returned else "no_original_returned",
                    "retrieved_ids": [chunk_id(c) for c in returned]}])
            except Exception as exc:
                returned = []
                errors = [{"kind": "context_lookup_error", "error_type": type(exc).__name__}]
                context_outcomes.append({"requests": pending, "status": "lookup_error", **errors[0]})
                logger.warning("Context lookup failed; keeping originals: %s", type(exc).__name__)
            successful = {"resolved", "reused", "already_available", "source_already_complete"}
            for index, request in enumerate(pending):
                key = context_request_key(request)
                if len(reported) == len(pending):
                    fulfilled = reported[index].get("status") in successful
                else:
                    fulfilled = any(key in c.get("metadata", {}).get("fulfilled_context_requests", [])
                        or request.get("target_node_id") in {
                            chunk_id(c), c.get("metadata", {}).get("section_id")}
                        and request.get("target_node_id") is not None for c in returned)
                executed_requests[key]["fulfilled"] = fulfilled
            assess("context", returned, requests=pending, errors=errors)
            continue
        unresolved = [r for r in eval_result.get("scope_requests", []) or [] if isinstance(r, dict)
            and not executed_requests.get(context_request_key({"request_type": "reference", **r}), {}).get("fulfilled")]
        if eval_result.get("overall_sufficient") and not pending:
            stop_reason = "context_unresolved" if unresolved else "evidence_sufficient"
            break
        proposed = eval_result.get("retry_queries", [])
        queries, selected = [], set()
        for q in proposed if isinstance(proposed, list) else []:
            if isinstance(q, str) and q.strip():
                key = query_key(q)
                if key not in executed_queries and key not in selected:
                    queries.append(q.strip())
                    selected.add(key)
            if len(queries) >= 2:
                break
        if queries and agent.retrieve_fn and search_rounds < search_limit:
            search_rounds += 1
            returned, errors = [], []
            for query in queries:
                executed_queries.add(query_key(query))
                search_query_calls += 1
                try:
                    batch = deepcopy(agent.retrieve_fn(**params, query_override=query))
                    for c in batch:
                        c.setdefault("metadata", {}).setdefault("retrieval_queries", []).append(query)
                    returned.extend(batch)
                except Exception as exc:
                    errors.append({"kind": "search_error", "query": query,
                                   "error_type": type(exc).__name__})
                    logger.warning("Targeted search failed: %s", type(exc).__name__)
            assess("search", returned, queries=queries, errors=errors)
            continue
        stop_reason = ("search_limit" if queries and agent.retrieve_fn and search_rounds >= search_limit
                       else "context_unresolved" if unresolved
                       else "no_new_requests_or_queries")
        break
    return {**eval_result, "retrieval_attempts": search_attempts,
            "context_attempts": context_attempts, "evidence_attempts": attempts,
            "best_attempt": search_attempts[-1]["attempt"], "best_chunks": evaluated_chunks,
            "excluded_evidence_audit": excluded_audit, "context_retrieval_outcomes": context_outcomes,
            "verification_coverage": getattr(agent, "_coverage_snapshot", {}),
            "retrieval_strategy": "separate_search_and_context_with_change_detection",
            "retrieval_summary": {"search_rounds": search_rounds, "search_round_limit": search_limit,
                "search_query_calls": search_query_calls, "context_batches": context_batches,
                "context_batch_limit": None, "relevance_evaluations": evaluations,
                "initial_originals": search_attempts[0]["new_results"],
                "added_originals": sum(a["new_results"] for a in attempts[1:]),
                "skipped_reevaluations": sum(not a["reassessed"] for a in attempts),
                "stop_reason": stop_reason}}
