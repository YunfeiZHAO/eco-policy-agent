"""1022 default behavior: broad fixed searches, no old-original re-screening.

Controlled model replies test routing and coverage, not coding accuracy.
"""
from collections import Counter
from copy import deepcopy

import pytest

from schema_to_workforce.agents.agents import RelevanceAgent, CodingOption, DecomposeResult
from schema_to_workforce.agents import multi_agent_workflow as workflow
from schema_to_workforce.rag.coverage_retrieval import unfollowed_references, search_plan
from schema_to_workforce.rag.evidence_context import EvidenceContext, select_judge_candidates
from schema_to_workforce.utils.treaty_structure import parse_pages


def chunk(cid, content=None):
    return {"id": cid, "content": content or f"Original provision {cid}.",
            "metadata": {"source": "fixture.pdf"}}


def evaluator(screen=None, retrieve=None, rounds=3):
    agent = RelevanceAgent.__new__(RelevanceAgent)
    agent.max_retries, agent.retrieve_fn = rounds, retrieve
    reads = []
    def screen_candidates(q, chunks, e):
        reads.extend(c["id"] for c in chunks)
        if screen:
            return screen(q, chunks, e)
        return {"chunks": [{"chunk_id": c["id"], "score": 5, "judge_passed": True,
                            "context_status": "sufficient", "reasoning": "Useful source."}
                           for c in chunks], "overall_sufficient": True}
    agent.screen_candidates = screen_candidates
    return agent, reads


def collect(agent, chunks, **kwargs):
    return agent.evaluate_with_retrieval("Data transfers?", "", chunks, {"top_k": 5}, **kwargs)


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
    result = agent.evaluate_with_retrieval("Data?", "Privacy rules; exceptions; application scope.",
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


def test_default_screening_never_calls_evidence_set_evaluator():
    agent = RelevanceAgent.__new__(RelevanceAgent)
    agent.max_retries, agent.retrieve_fn = 1, None
    reads = []
    def individual(index, source, text, question, explanation):
        reads.append(text.chunks[0]["id"])
        return {"index": index, "score": 1, "judge_passed": False,
                "context_status": "sufficient", "reasoning": "Useful contrary provision."}
    agent._evaluate_chunk = individual
    agent._evaluate_bundle = lambda *a, **kw: pytest.fail("1022 must not approve evidence sets")
    result = collect(agent, [chunk("A")])
    assert reads == ["A"] and result["has_judge_candidates"]
    assert not result["bundle_evaluations"]


def test_search_plan_is_deterministic_and_preserves_each_codebook_facet():
    explanation = "Privacy safeguards; Cross-border obligations; Exceptions for government data."
    plan = search_plan("Data transfers?", explanation)
    assert plan == search_plan("Data transfers?", explanation)
    assert any(t["purpose"] == "qualifications" for t in plan)
    for clause in explanation.split(";"):
        assert any(clause.strip() in t["query"] for t in plan)


@pytest.mark.parametrize("initial_failure,route_failure", [(False, False), (True, False), (False, True)])
def test_real_workflow_sends_late_exception_and_supplement_to_every_judge(monkeypatch, initial_failure, route_failure):
    a, b, d, x = (chunk(c) for c in ("A", "B", "D", "X"))
    calls, judge_inputs, screened = [], [], []
    class Rag:
        indexed_docs = []
        def set_hybrid_alpha(self, value):
            pass
        def query(self, query, **kwargs):
            calls.append(kwargs)
            if initial_failure and len(calls) == 1 or route_failure and len(calls) > 1:
                raise OSError("Fixture index failure")
            return [a, x] if len(calls) == 1 else [a, b]
    class Relevance(RelevanceAgent):
        def __init__(self, *a, retrieve_fn=None, **kw):
            self.retrieve_fn, self.max_retries = retrieve_fn, 3
        def screen_candidates(self, q, chunks, e=""):
            screened.extend(c["id"] for c in chunks)
            return {"chunks": [{"chunk_id": c["id"], "context_status":
                "irrelevant" if c["id"] == "X" else "sufficient", "reasoning": "Fixture judgment."}
                for c in chunks], "scope_requests": [requested()] if any(c["id"] == "A" for c in chunks) else []}
    class Context(EvidenceContext):
        def search(self, *args, **kwargs):
            return [b] if route_failure else []
        def retrieve_scope(self, chunks, requests):
            return [d]
    class Judge:
        def __init__(self, *a, **kw):
            pass
        def evaluate(self, q, context, *a):
            judge_inputs.append(deepcopy(context))
            return {"assigned_code": "0", "reasoning": "The late exception qualifies the rule."}
    class Result:
        def __init__(self, *a, **kw):
            pass
        def aggregate(self, q, judges, context, *a):
            assert {c["id"] for c in context["chunks"]} == {"A", "B", "D"}
            return {"assigned_code": "0", "answer": "Controlled fixture."}
    monkeypatch.setattr(workflow, "RelevanceAgent", Relevance)
    monkeypatch.setattr(workflow, "EvidenceContext", Context)
    monkeypatch.setattr(workflow, "JudgeAgent", Judge)
    monkeypatch.setattr(workflow, "ResultAgent", Result)
    task = DecomposeResult(question="Data transfers?", explanation="",
        coding_scheme=[CodingOption(code="0", label="no"), CodingOption(code="1", label="yes")])
    result = workflow.MultiAgentPipeline(Rag()).run_pipeline(task.question, from_step=1,
        cached_stages={"decompose": {"output": task.model_dump()}})
    assert result["success"], result.get("error")
    assert Counter(screened) == Counter({"A": 1, "B": 1} if initial_failure else {"A": 1, "B": 1, "X": 1})
    assert len(judge_inputs) == 3 and len(calls) == 4
    assert all({c["id"] for c in item["chunks"]} == {"A", "B", "D"} for item in judge_inputs)
    assert all(item["context_retrieval"]["search_status"] for item in judge_inputs)
    assert all("relevance" not in item and "resolver" not in item for item in judge_inputs)
    if initial_failure:
        assert result["stages"]["relevance"]["output"]["retrieval_summary"]["initial_search_failed"]
        assert result["stages"]["retriever"]["output"]["search_errors"]
    if route_failure:
        coverage = result["stages"]["relevance"]["output"]["search_coverage"]
        assert len(coverage["failed_queries"]) == 3 and not coverage["plan_completed"]
        assert all(t["status"] == "partial" for t in coverage["failed_queries"])
