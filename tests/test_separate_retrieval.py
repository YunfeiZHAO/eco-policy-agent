"""Regression checks for actual increments, independent limits and source reuse."""
from copy import deepcopy

from schema_to_workforce.agents.agents import RelevanceAgent
from schema_to_workforce.rag.evidence_context import EvidenceContext
from schema_to_workforce.rag.retrieval_control import merge_originals
from schema_to_workforce.utils.treaty_structure import parse_pages


def chunk(cid):
    return {"id": cid, "content": f"Original provision {cid}.", "metadata": {"source": "test.pdf"}}


def agent_with(evaluate, retrieve=None):
    agent = RelevanceAgent.__new__(RelevanceAgent)
    agent.max_retries = 3
    agent.retrieve_fn, agent.evaluate = retrieve, evaluate
    return agent


def assessment(chunks, sufficient=False, requests=(), queries=()):
    return {"overall_sufficient": sufficient, "passed_chunks_count": len(chunks),
            "scope_requests": list(requests), "retry_queries": list(queries)}


def request(origin="A", target="D", kind="reference"):
    return {"chunk_id": origin, "target_node_id": target, "request_type": kind,
            "reason": "Read this original because it may qualify the operative rule."}


def test_two_context_batches_do_not_consume_three_search_rounds():
    seen, searches, supplements, events = [], [], [], []
    def evaluate(q, chunks, e):
        ids = {c["id"] for c in chunks}
        seen.append(ids)
        if "D" not in ids:
            return assessment(chunks, requests=[request()])
        if "E" not in ids:
            return assessment(chunks, requests=[request("D", "E")])
        if "B" not in ids:
            return assessment(chunks, queries=["find missing binding rule"])
        if "C" not in ids:
            return assessment(chunks, queries=["find missing exception"])
        return assessment(chunks, sufficient=True)
    def fetch(chunks, requests):
        supplements.append(requests)
        return [chunk(requests[0]["target_node_id"])]
    def search(**kwargs):
        searches.append(kwargs["query_override"])
        return [chunk("B" if len(searches) == 1 else "C")]
    result = agent_with(evaluate, search).evaluate_with_retrieval("q", "", [chunk("A")],
        {"top_k": 5}, scope_retriever=fetch, on_attempt=lambda a, *args: events.append(a), retrieval_policy="legacy_1019")
    assert len(supplements) == 2 and len(searches) == 2
    assert len(seen) == 5 and result["overall_sufficient"]
    assert len(result["retrieval_attempts"]) == 3 and len(result["context_attempts"]) == 2
    assert [a["kind"] for a in events] == ["search", "context", "context", "search", "search"]
    assert result["retrieval_summary"]["search_rounds"] == 3
    assert result["retrieval_summary"]["added_originals"] == 4
    assert {c["id"] for c in result["best_chunks"]} == {"A", "B", "C", "D", "E"}


def test_repeated_original_is_not_counted_as_new_or_reevaluated():
    seen = []
    def evaluate(q, chunks, e):
        seen.append(chunks)
        return assessment(chunks, requests=[request("A", "A")])
    result = agent_with(evaluate).evaluate_with_retrieval("q", "", [chunk("A")],
        {"top_k": 5}, scope_retriever=lambda *args: [chunk("A")], retrieval_policy="legacy_1019")
    assert len(seen) == 1
    record = result["context_attempts"][0]
    assert record["returned_count"] == 1 and record["new_results"] == 0
    assert record["reassessed"] is False
    assert result["retrieval_summary"]["skipped_reevaluations"] == 1


def test_duplicate_search_hits_do_not_repeat_evaluation_and_queries_are_deduplicated():
    seen, calls = [], []
    def evaluate(q, chunks, e):
        seen.append(chunks)
        return assessment(chunks, queries=[" Initial Query ", "new query", "NEW   QUERY"])
    def search(**kwargs):
        calls.append(kwargs)
        return [chunk("A"), chunk("A")]
    result = agent_with(evaluate, search).evaluate_with_retrieval("q", "", [chunk("A")],
        {"top_k": 5}, initial_query="initial query", retrieval_policy="legacy_1019")
    assert len(calls) == 1 and len(seen) == 1
    record = result["retrieval_attempts"][1]
    assert record["returned_count"] == 2 and record["new_results"] == 0
    assert record["reassessed"] is False


def test_new_relationship_reassesses_without_counting_existing_original_as_new():
    a, b, d = chunk("A"), chunk("B"), chunk("D")
    d["metadata"]["context_for"] = ["A"]
    seen = []
    def evaluate(q, chunks, e):
        seen.append(chunks)
        return assessment(chunks, sufficient=len(seen) > 1,
                          requests=[request("B")] if len(seen) == 1 else [])
    linked = deepcopy(d)
    linked["metadata"]["context_for"].append("B")
    result = agent_with(evaluate).evaluate_with_retrieval("q", "", [a, b, d],
        {"top_k": 5}, scope_retriever=lambda *args: [linked], retrieval_policy="legacy_1019")
    assert len(seen) == 2
    record = result["context_attempts"][0]
    assert record["new_results"] == 0 and record["reassessed"] is True
    assert result["best_chunks"][2]["metadata"]["context_for"] == ["A", "B"]
    assert d["metadata"]["context_for"] == ["A"]


def test_context_chain_continues_beyond_two_batches_and_retains_all_originals():
    calls = []
    def evaluate(q, chunks, e):
        done = len(chunks) == 7
        return assessment(chunks, sufficient=done,
            requests=[] if done else [request(chunks[-1]["id"], str(len(chunks)))])
    def fetch(chunks, requests):
        calls.append(requests)
        return [chunk(requests[0]["target_node_id"])]
    result = agent_with(evaluate).evaluate_with_retrieval("q", "", [chunk("A")],
        {"top_k": 5}, scope_retriever=fetch, retrieval_policy="legacy_1019")
    assert len(calls) == 6 and len(result["best_chunks"]) == 7
    assert result["retrieval_summary"]["context_batch_limit"] is None
    assert result["retrieval_summary"]["search_rounds"] == 1
    assert result["retrieval_summary"]["stop_reason"] == "evidence_sufficient"
    assert not result["scope_requests"]


def test_formal_search_limit_is_independent_and_reported():
    calls = []
    def search(**kwargs):
        calls.append(kwargs)
        return [chunk(str(len(calls)))]
    def evaluate(q, chunks, e):
        return assessment(chunks, queries=[f"search original {len(chunks)}"])
    result = agent_with(evaluate, search).evaluate_with_retrieval("q", "", [chunk("A")], {"top_k": 5}, retrieval_policy="legacy_1019")
    assert len(calls) == 2
    assert result["retrieval_summary"]["search_rounds"] == 3
    assert result["retrieval_summary"]["context_batches"] == 0
    assert result["retrieval_summary"]["stop_reason"] == "search_limit"


def test_failed_context_lookup_keeps_originals_and_allows_targeted_search():
    calls = []
    def evaluate(q, chunks, e):
        return assessment(chunks, sufficient=len(chunks) > 1,
            requests=[request()] if len(chunks) == 1 else [],
            queries=["locate actual missing exception"] if len(chunks) == 1 else [])
    def failed(*args):
        raise OSError("lookup unavailable")
    def search(**kwargs):
        calls.append(kwargs)
        return [chunk("D")]
    result = agent_with(evaluate, search).evaluate_with_retrieval("q", "", [chunk("A")],
        {"top_k": 5}, scope_retriever=failed, retrieval_policy="legacy_1019")
    assert len(calls) == 1 and result["overall_sufficient"]
    assert {c["id"] for c in result["best_chunks"]} == {"A", "D"}
    assert result["context_attempts"][0]["reassessed"] is False
    assert result["context_retrieval_outcomes"][0]["status"] == "lookup_error"


def test_complete_original_aliases_merge_but_fragments_do_not():
    a = chunk("indexed")
    a["metadata"].update(section_id="article-node", section_title="ARTICLE 1 Rule")
    a["content"] = "The full original rule."
    b = deepcopy(a)
    b["id"], b["content"] = "outline", "ARTICLE 1 Rule\n\nThe full original rule."
    b["metadata"]["context_for"] = ["B"]
    merged = merge_originals([a], [b])
    assert len(merged) == 1 and merged[0]["id"] == "indexed"
    assert merged[0]["metadata"]["context_for"] == ["B"]
    b["content"] = "The full"
    assert len(merge_originals([a], [b])) == 2


def test_same_target_is_extracted_once_and_reused_across_origins_and_request_types():
    outline = parse_pages(["CHAPTER 1\nDigital Trade\nARTICLE 1\nRule One\n"
        "Information transfers are subject to Article 3.\nARTICLE 2\nRule Two\n"
        "Software transfers are subject to Article 3.\nARTICLE 3\nException\n"
        "Necessary measures may limit transfers."], "reuse.pdf")
    ctx = EvidenceContext()
    ctx._outline = lambda source: tuple(outline)
    a, b, d = [ctx._as_chunk(s) for s in outline if s.kind == "ARTICLE"]
    extracts = []
    original = ctx._as_chunk
    def extract(*args, **kwargs):
        extracts.append(args[0].section_id)
        return original(*args, **kwargs)
    ctx._as_chunk = extract
    requests = [request(a["id"], d["id"]), request(b["id"], d["id"], "scope")]
    fetched = ctx.retrieve_scope([a, b], requests)
    assert len(extracts) == 1 and len(fetched) == 1
    assert set(fetched[0]["metadata"]["context_for"]) == {a["id"], b["id"]}
    assert [e["status"] for e in ctx.scope_requests] == ["resolved", "reused"]
    assert not ctx.retrieve_scope([a, b, *fetched], [request(a["id"], d["id"], "scope")])
    assert len(extracts) == 1 and ctx.scope_requests[-1]["status"] == "already_available"


def test_no_change_in_scope_metadata_does_not_invent_new_originals():
    a = chunk("A")
    returned = deepcopy(a)
    returned["metadata"].update(fulfilled_context_requests=["another request"], retrieval_queries=["query"])
    seen = []
    def evaluate(q, chunks, e):
        seen.append(chunks)
        return assessment(chunks, requests=[request("A", "A")])
    result = agent_with(evaluate).evaluate_with_retrieval("q", "", [a], {"top_k": 5},
        scope_retriever=lambda *args: [returned], retrieval_policy="legacy_1019")
    assert len(seen) == 1 and result["context_attempts"][0]["new_results"] == 0


def linked_context(text):
    outline = parse_pages([text], "needed-chain.pdf")
    ctx = EvidenceContext(["needed-chain.pdf"])
    ctx._outline = lambda source: tuple(outline)
    ctx._health = lambda source: {"checked": True, "suspect_pages": []}
    return ctx, [ctx._as_chunk(s) for s in outline if s.kind == "ARTICLE"]


def test_real_reference_definition_exception_chain_is_read_to_the_end():
    ctx, originals = linked_context("CHAPTER 1\nDigital Trade\n"
        "ARTICLE 1\nData Rule\nProtected data shall flow subject to Article 8.1.\n"
        "ARTICLE 8.1\nConditions\nProtected data has the meaning in Article 1.2.\n"
        "ARTICLE 1.2\nDefinitions\nProtected data means business data except as provided in Article 1.3.\n"
        "ARTICLE 1.3\nExceptions\nGovernment data is excluded subject to Article 1.4.\n"
        "ARTICLE 1.4\nFurther Scope\nNational security data is excluded.")
    by_id, reads = {c["id"]: c for c in originals}, []
    def evaluate(q, chunks, e):
        reads.append([c["id"] for c in chunks])
        supplied = {c["id"] for c in chunks}
        requests = []
        for c in chunks:
            for ref in c["metadata"]["scope_references"]:
                if ref.get("target_node_id") not in supplied:
                    assert ref["target_node_id"] in by_id
                    requests.append({"chunk_id": c["id"], "reference_id": ref["reference_id"],
                                     "reason": "This referenced definition or exclusion affects the data rule."})
        return assessment(chunks, sufficient=not requests, requests=requests)
    result = agent_with(evaluate).evaluate_with_retrieval("Protected data flow?", "", [originals[0]],
        {"top_k": 5}, context_expander=ctx.expand, scope_retriever=ctx.retrieve_scope, retrieval_policy="legacy_1019")
    assert result["overall_sufficient"] and len(reads) == 5
    assert result["retrieval_summary"]["context_batches"] == 4
    assert {c["id"] for c in result["best_chunks"]} == set(by_id)
    assert all(c["content"] == by_id[c["id"]]["content"] for c in result["best_chunks"])


def test_circular_reference_reuses_originals_and_terminates_without_a_batch_limit():
    ctx, originals = linked_context("CHAPTER 1\nDigital Trade\n"
        "ARTICLE 1\nRule\nThe duty is subject to Article 2.\n"
        "ARTICLE 2\nException\nThis exception applies to Article 1.")
    a, b = originals
    reads, extracts = [], []
    original = ctx._as_chunk
    def extract(*args, **kwargs):
        extracts.append(args[0].section_id)
        return original(*args, **kwargs)
    ctx._as_chunk = extract
    def evaluate(q, chunks, e):
        reads.append(chunks)
        if len(reads) == 1:
            requests = [request(a["id"], b["id"])]
        elif len(reads) == 2:
            requests = [request(b["id"], a["id"])]
        else:
            requests = [request(a["id"], b["id"], "scope")]
        return assessment(chunks, requests=requests)
    result = agent_with(evaluate).evaluate_with_retrieval("q", "", [a], {"top_k": 5},
        context_expander=ctx.expand, scope_retriever=ctx.retrieve_scope, retrieval_policy="legacy_1019")
    assert extracts == [b["id"]] and len(reads) == 3
    assert len(result["context_attempts"]) == 3
    assert result["context_attempts"][-1]["reassessed"] is False
    assert ctx.scope_requests[-1]["status"] == "already_available"
    assert len(result["best_chunks"]) == 2


def test_unresolved_reference_is_recorded_once_and_does_not_drop_the_source():
    ctx, originals = linked_context("CHAPTER 1\nDigital Trade\n"
        "ARTICLE 1\nRule\nThe duty is subject to Article 99.")
    a = originals[0]
    wanted = {"chunk_id": a["id"], "reference_id": a["metadata"]["scope_references"][0]["reference_id"],
              "reason": "Article 99 could limit this duty but is absent from the supplied source."}
    reads = []
    def evaluate(q, chunks, e):
        reads.append(chunks)
        return assessment(chunks, requests=[wanted])
    result = agent_with(evaluate).evaluate_with_retrieval("q", "", [a], {"top_k": 5},
        context_expander=ctx.expand, scope_retriever=ctx.retrieve_scope, retrieval_policy="legacy_1019")
    assert len(reads) == 1 and len(result["context_attempts"]) == 1
    assert result["context_retrieval_outcomes"][0]["status"] == "unresolved"
    assert result["scope_requests"] == [wanted]
    assert result["best_chunks"][0]["content"] == a["content"]


def test_failed_request_can_retry_when_a_new_search_supplies_new_original_clues():
    calls = []
    def evaluate(q, chunks, e):
        linked = any("A" in c.get("metadata", {}).get("context_for", []) for c in chunks)
        return assessment(chunks, sufficient=linked, requests=[] if linked else [request()],
                          queries=[] if linked else ["locate missing target original"])
    def fetch(chunks, wanted):
        calls.append(wanted)
        target = next((c for c in chunks if c["id"] == "D"), None)
        return [] if target is None else [{**target, "metadata": {**target["metadata"], "context_for": ["A"]}}]
    result = agent_with(evaluate, lambda **kwargs: [chunk("D")]).evaluate_with_retrieval(
        "q", "", [chunk("A")], {"top_k": 5}, scope_retriever=fetch, retrieval_policy="legacy_1019")
    assert len(calls) == 2 and result["overall_sufficient"]
    assert result["retrieval_summary"]["search_rounds"] == 2
    assert result["context_attempts"][0]["reassessed"] is False
    assert result["context_attempts"][1]["new_results"] == 0
    assert result["context_attempts"][1]["reassessed"] is True
