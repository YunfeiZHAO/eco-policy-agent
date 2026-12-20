"""Stage 2 retrieval controller: fixed query plan, one screening pass, one hop.

The controller only needs an object with ``max_retries``, ``retrieve_fn`` and
``screen_candidates``. Controlled screening replies test routing and coverage,
not coding accuracy. Agent-level screening is tested in test_relevance_*.
"""
from collections import Counter
from copy import deepcopy

from schema_to_workforce.rag.coverage_retrieval import (
    merge_originals, run_retrieval, search_plan, unfollowed_references,
)
from schema_to_workforce.rag.evidence_context import EvidenceContext, select_judge_candidates
from schema_to_workforce.utils.treaty_structure import parse_pages


def chunk(cid, content=None):
    return {"id": cid, "content": content or f"Original provision {cid}.",
            "metadata": {"source": "fixture.pdf"}}


class Screener:
    """Stand-in for RelevanceAgent: records every screened candidate."""

    def __init__(self, screen=None, retrieve=None, rounds=3):
        self.max_retries, self.retrieve_fn = rounds, retrieve
        self.screen, self.reads = screen, []

    def screen_candidates(self, q, chunks, e):
        self.reads.extend(c["id"] for c in chunks)
        if self.screen:
            return self.screen(q, chunks, e)
        return {"chunks": [{"chunk_id": c["id"], "score": 5, "judge_passed": True,
                            "context_status": "sufficient", "reasoning": "Useful source."}
                           for c in chunks], "overall_sufficient": True}


def evaluator(screen=None, retrieve=None, rounds=3):
    agent = Screener(screen, retrieve, rounds)
    return agent, agent.reads


def collect(agent, chunks, **kwargs):
    return run_retrieval(agent, "Data transfers?", "", chunks, {"top_k": 5}, **kwargs)


def requested(target="D", origin="A"):
    return {"chunk_id": origin, "target_node_id": target, "request_type": "reference",
            "reason": "This exception could qualify the operative rule."}


def test_positive_first_hit_does_not_stop_search_and_every_candidate_is_screened_once():
    calls = []
    def search(**kw):
        calls.append(kw)
        return [chunk("A"), chunk("B" if len(calls) < 3 else "C")]
    agent, reads = evaluator(retrieve=search)
    result = collect(agent, [chunk("A")])
    assert len(calls) == 3  # vector + BM25 + qualification searches
    assert Counter(reads) == Counter({"A": 1, "B": 1, "C": 1})
    assert {c["id"] for c in result["best_chunks"]} == {"A", "B", "C"}
    assert result["sufficiency_assessed"] is False and not result["bundle_evaluations"]
    assert result["retrieval_summary"]["stop_reason"] == "search_plan_completed"
    assert result["search_coverage"]["agreement_exhaustive"] is False
    assert {c["method_override"] for c in calls} == {"vector", "bm25", "hybrid"}
    assert all(c["program_search"] for c in calls)


def test_empty_round_and_all_unrelated_candidates_do_not_cancel_later_searches():
    calls = []
    def screen(q, chunks, e):
        return {"chunks": [{"chunk_id": c["id"], "context_status": "irrelevant",
                            "reasoning": "Unrelated shipping."} for c in chunks]}
    def search(**kw):
        calls.append(kw)
        return [] if len(calls) < 3 else [chunk("late")]
    agent, reads = evaluator(screen, search)
    result = collect(agent, [chunk("unrelated")])
    assert len(calls) == 3 and reads == ["unrelated", "late"]
    assert not result["best_chunks"]
    assert len(result["excluded_evidence_audit"]) == 2


def test_duplicate_excluded_hit_is_never_screened_again():
    def screen(q, chunks, e):
        return {"chunks": [{"chunk_id": "A", "context_status": "irrelevant",
                            "reasoning": "Unrelated source."}]}
    agent, reads = evaluator(screen, lambda **kw: [chunk("A")])
    result = collect(agent, [chunk("A")])
    assert reads == ["A"] and not result["best_chunks"]
    assert result["retrieval_summary"]["screened_candidates"] == 1


def test_search_candidates_are_screened_together_before_supplementation():
    def screen(q, chunks, e):
        assert [c["id"] for c in chunks] == ["A", "D"]
        return {"scope_requests": [requested()]}
    agent, reads = evaluator(screen, lambda **kw: [chunk("D"), chunk("A")])
    result = collect(agent, [chunk("A")], scope_retriever=lambda *args: [chunk("D")])
    assert reads == ["A", "D"]
    assert {c["id"] for c in select_judge_candidates(result, result["best_chunks"])} == {"A", "D"}
    assert result["context_attempts"][0]["screened_count"] == 0
    assert result["context_attempts"][0]["skip_reason"] == "supplement_direct_to_judges"
    assert not result["scope_requests"]


def test_failed_context_request_is_recorded_without_re_screening_or_dropping_source():
    calls = []
    def screen(q, chunks, e):
        return {"scope_requests": [requested()]}
    def fetch(*args):
        calls.append(args)
        raise OSError("missing original")
    agent, reads = evaluator(screen)
    result = collect(agent, [chunk("A")], scope_retriever=fetch)
    assert len(calls) == 1 and reads == ["A"]
    assert result["best_chunks"][0]["id"] == "A"
    assert result["scope_requests"] == [requested()]
    assert result["context_retrieval_outcomes"][0]["status"] == "lookup_error"


def test_search_supplies_target_before_the_single_context_batch():
    calls = []
    def screen(q, chunks, e):
        return {"scope_requests": [requested()]} if chunks[0]["id"] == "A" else {}
    def fetch(chunks, wanted):
        calls.append(wanted)
        d = next((c for c in chunks if c["id"] == "D"), None)
        return [{**d, "metadata": {**d["metadata"], "context_for": ["A"]}}] if d else []
    agent, reads = evaluator(screen, lambda **kw: [chunk("D")])
    result = collect(agent, [chunk("A")], scope_retriever=fetch)
    assert len(calls) == 1 and Counter(reads) == Counter({"A": 1, "D": 1})
    assert not result["scope_requests"]
    assert result["context_attempts"][-1]["reassessed"] is False


def context(text):
    outline = tuple(parse_pages([text], "fixture.pdf"))
    ctx = EvidenceContext(["fixture.pdf"])
    ctx._outline = lambda _: outline
    ctx._health = lambda _: {"checked": True, "page_count": 1, "suspect_pages": []}
    return ctx, [ctx._as_chunk(s) for s in outline if s.kind == "ARTICLE"]


def test_relevance_requested_first_hop_stops_before_next_dependency():
    ctx, originals = context("CHAPTER 1\nDigital Trade\n"
        "ARTICLE 1\nData Rule\nData shall flow subject to Article 2.\n"
        "ARTICLE 2\nDefinition\nData has the meaning in Article 3.\n"
        "ARTICLE 3\nException\nAn exception shall apply pursuant to Article 1.")
    agent, reads = evaluator(lambda q, cs, e: {"scope_requests": [requested(originals[1]["id"], originals[0]["id"])]})
    result = collect(agent, [originals[0]], context_expander=ctx.expand,
                     scope_retriever=ctx.retrieve_scope)
    assert reads == [originals[0]["id"]]
    assert len(result["best_chunks"]) == 2 and len(result["context_attempts"]) == 1
    assert all(not a["reassessed"] for a in result["context_attempts"])
    assert not result["scope_requests"]
    assert {c["content"] for c in result["best_chunks"]} == {c["content"] for c in originals[:2]}
    assert any(r["target_node_id"] == originals[2]["id"] and r["status"] == "beyond_first_hop"
               for r in result["unfollowed_references"])


def test_program_does_not_expand_every_mentioned_reference():
    ctx, originals = context("ARTICLE 1\nData\nData shall flow subject to Article 2.\n"
        "See Article 3 for information.\nARTICLE 2\nException\nPrivacy may restrict data.\n"
        "ARTICLE 3\nOther Rule\nOther text.")
    deferred = unfollowed_references([originals[0]])
    assert any(r["expression"] == "ARTICLE 2" and r["potential_dependency"] for r in deferred)
    assert any(r["expression"] == "ARTICLE 3" for r in deferred)
    agent, _ = evaluator()
    result = collect(agent, [originals[0]], context_expander=ctx.expand, scope_retriever=ctx.retrieve_scope)
    assert len(result["best_chunks"]) == 1 and not result["context_attempts"]
    assert result["unfollowed_references"]


def test_container_request_does_not_automatically_read_catalogue_articles():
    ctx, originals = context("CHAPTER 1\nData\nARTICLE 1\nTransfer Rule\n"
        "Transfers are subject to Chapter 2.\nCHAPTER 2\nLimits\n"
        "ARTICLE 2\nScope of Application\nThis Chapter shall apply to covered data.\n"
        "ARTICLE 3\nShips\nShips carry equipment.")
    agent, reads = evaluator(lambda q, cs, e: {"scope_requests": [{"chunk_id": originals[0]["id"],
        "request_type": "reference", "reference_id": next(r["reference_id"]
            for r in originals[0]["metadata"]["scope_references"] if r["expression"] == "CHAPTER 2"),
        "reason": "Locate the referenced Chapter; its scope could qualify the rule."}]})
    result = collect(agent, [originals[0]], context_expander=ctx.expand, scope_retriever=ctx.retrieve_scope)
    assert reads == [originals[0]["id"]]
    assert originals[1]["id"] not in {c["id"] for c in result["best_chunks"]}
    assert originals[2]["id"] not in {c["id"] for c in result["best_chunks"]}
    assert any(c["metadata"].get("structural_only") for c in result["best_chunks"])


def test_retrieved_original_alias_is_counted_and_screened_once():
    a = chunk("indexed", "The complete original.")
    a["metadata"].update(section_id="node", section_title="ARTICLE 1 Rule", context_complete=True)
    b = deepcopy(a)
    b.update(id="outline", content="ARTICLE 1 Rule\n\nThe complete original.")
    agent, reads = evaluator(retrieve=lambda **kw: [b])
    result = collect(agent, [a])
    assert reads == ["indexed"] and len(result["best_chunks"]) == 1
    assert result["retrieval_summary"]["added_originals"] == 0


def test_container_introduction_stays_metadata_only_without_recursive_scope_lookup():
    ctx, originals = context("CHAPTER 1\nData\nARTICLE 1\nTransfer Rule\n"
        "Transfers are subject to Chapter 2.\nCHAPTER 2\nLimits\n"
        "This Chapter shall apply only to covered information.\n"
        "ARTICLE 2\nScope of Application\nCovered information excludes government data.\n"
        "ARTICLE 3\nShips\nShips carry equipment.")
    agent, reads = evaluator(lambda q, cs, e: {"scope_requests": [{"chunk_id": originals[0]["id"],
        "request_type": "reference", "reference_id": next(r["reference_id"]
            for r in originals[0]["metadata"]["scope_references"] if r["expression"] == "CHAPTER 2"),
        "reason": "Locate the referenced Chapter to understand scope."}]})
    result = collect(agent, [originals[0]], context_expander=ctx.expand, scope_retriever=ctx.retrieve_scope)
    container = next(c for c in result["best_chunks"] if c["metadata"].get("structural_only"))
    assert "This Chapter shall apply only" not in container["content"]
    assert container["metadata"]["container_body_provided"] is False
    assert originals[0]["id"] in container["metadata"]["context_for"]
    assert originals[1]["id"] not in {c["id"] for c in result["best_chunks"]}
    assert originals[2]["id"] not in {c["id"] for c in result["best_chunks"]}
    assert reads == [originals[0]["id"]]
    assert result["unread_container_bodies"]


def test_ranked_lexical_lookup_can_skip_previously_seen_top_hits():
    ctx, originals = context("ARTICLE 1\nData Privacy\nData privacy protection.\n"
        "ARTICLE 2\nData\nData transfers are permitted.")
    got = ctx.search("data privacy", top_k=1)
    more = ctx.search("data privacy", top_k=1, exclude_ids=[got[0]["id"]])
    assert more and more[0]["id"] != got[0]["id"]


def test_budget_stop_reports_unexecuted_queries_without_claiming_complete_coverage():
    agent, _ = evaluator(retrieve=lambda **kw: [], rounds=2)
    result = run_retrieval(agent, "Data?", "Privacy rules; exceptions; application scope.",
        [chunk("A")], {"top_k": 5})
    assert result["retrieval_summary"]["stop_reason"] == "search_limit"
    assert result["search_coverage"]["unexecuted_queries"]
    assert result["search_coverage"]["plan_completed"] is False
    assert result["search_coverage"]["agreement_exhaustive"] is False


def test_search_failure_retains_sources_and_is_not_reported_as_plan_completion():
    def fail(**kw):
        raise RuntimeError("index unavailable")
    agent, _ = evaluator(retrieve=fail)
    result = collect(agent, [chunk("A")])
    assert result["best_chunks"] and result["search_coverage"]["failed_queries"]
    assert result["retrieval_summary"]["stop_reason"] == "search_errors"


def test_search_plan_is_deterministic_and_preserves_each_codebook_facet():
    explanation = "Privacy safeguards; Cross-border obligations; Exceptions for government data."
    plan = search_plan("Data transfers?", explanation)
    assert plan == search_plan("Data transfers?", explanation)
    assert any(t["purpose"] == "qualifications" for t in plan)
    for clause in explanation.split(";"):
        assert any(clause.strip() in t["query"] for t in plan)


def request(origin="A", target="D", kind="reference"):
    return {"chunk_id": origin, "target_node_id": target, "request_type": kind,
            "reason": "Read this original because it may qualify the operative rule."}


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
