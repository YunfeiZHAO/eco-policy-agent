"""1022 default behavior: broad fixed searches, no old-original re-screening.

Controlled model replies test routing and coverage, not coding accuracy.
"""
from collections import Counter
from copy import deepcopy

import pytest

from schema_to_workforce.agents.agents import RelevanceAgent, CodingOption, DecomposeResult
from schema_to_workforce.agents import multi_agent_workflow as workflow
from schema_to_workforce.rag.evidence_context import EvidenceContext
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


def context(text):
    outline = tuple(parse_pages([text], "fixture.pdf"))
    ctx = EvidenceContext(["fixture.pdf"])
    ctx._outline = lambda _: outline
    ctx._health = lambda _: {"checked": True, "page_count": 1, "suspect_pages": []}
    return ctx, [ctx._as_chunk(s) for s in outline if s.kind == "ARTICLE"]


def test_default_screening_never_calls_evidence_set_evaluator():
    agent = RelevanceAgent.__new__(RelevanceAgent)
    agent.max_retries, agent.retrieve_fn = 1, None
    reads = []
    def individual(index, source, text, question, explanation):
        reads.append(text.chunks[0]["id"])
        return {"index": index, "score": 1, "judge_passed": False,
                "context_status": "sufficient", "reasoning": "Useful contrary provision."}
    agent._evaluate_chunk = individual
    result = collect(agent, [chunk("A")])
    assert reads == ["A"] and result["has_judge_candidates"]
    assert not result["bundle_evaluations"]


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
