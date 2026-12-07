"""Related originals reach judges even when supplementation or grouping fails."""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from schema_to_workforce.agents import multi_agent_workflow as workflow
from schema_to_workforce.agents.agents import CodingOption, DecomposeResult, RelevanceAgent, ResultAgent
from schema_to_workforce.rag.evidence_context import (
    EvidenceContext, JUDGE_HANDOFF_POLICY, select_judge_candidates,
)
from schema_to_workforce.rag.evidence_bindings import EvidenceBindings
from schema_to_workforce.utils.treaty_structure import parse_pages
from schema_to_workforce.utils.context_budget import ContextBudgetExceeded


def fixture():
    outline = parse_pages(["CHAPTER 1\nElectronic Commerce\nARTICLE 1\nConsumer Protection\n"
        "Each Party shall protect consumers against fraud in electronic commerce.\n"
        "ARTICLE 2\nDigital Scope\nThis Chapter is subject to Article 3.\n"
        "ARTICLE 3\nException\nNecessary privacy measures may qualify Article 2.\n"
        "ARTICLE 4\nShipping\nShips shall carry navigation equipment."], "handoff-fixture.pdf")
    ctx = EvidenceContext()
    ctx._outline = lambda _: tuple(outline)
    articles = {s.number: ctx._as_chunk(s) for s in outline if s.kind == "ARTICLE"}
    return ctx, articles


def assessment(chunk, status="applies"):
    binding = EvidenceBindings([chunk])
    return binding.scope({"chunk_id": "E1", "status": status,
        "reasoning": "Read the original operative provision in the Electronic Commerce chapter.",
        "references": [{"reference_id": alias, "reasoning": "This reference identifies the provision's scope."}
                       for alias, ref in binding.reference_selectors[chunk["id"]].items() if ref.get("required")]})


def evaluator(articles, bundle_error=False):
    agent = RelevanceAgent.__new__(RelevanceAgent)
    agent.max_retries = 3
    agent.retrieve_fn = None
    def individual(index, source, content, question, explanation):
        chunk = content.chunks[0]
        number = next(k for k, c in articles.items() if c["id"] == chunk["id"])
        status = "irrelevant" if number == "4" else "needs_context" if number == "2" else "sufficient"
        return {"index": index, "score": 5 if number == "1" else 1,
                "judge_passed": number == "1", "reasoning": "Original provision relevant to this question." if number != "4" else "Unrelated shipping rule.",
                "context_status": status, "scope_check": assessment(chunk),
                "context_requests": [{"chunk_id": chunk["id"], "request_type": "continuation",
                    "reason": "Inspect the source's remaining scope qualification."}] if number == "2" else []}
    calls = []
    def bundle(question, explanation, chunks, judgments, **kwargs):
        calls.append([c["id"] for c in chunks])
        return {"evidence_groups": [], "evaluation_error": "set evaluation unavailable" if bundle_error else None}
    agent._evaluate_chunk, agent._evaluate_bundle = individual, bundle
    return agent, calls


@pytest.mark.parametrize("lookup", ["already_complete", "empty", "exception"])
def test_all_related_candidates_preserved_after_lookup_failure(lookup):
    ctx, articles = fixture()
    originals = [articles["1"], articles["2"], articles["4"]]
    unchanged = deepcopy(originals)
    agent, bundle_calls = evaluator(articles)
    def failed_lookup(chunks, requests):
        if lookup == "exception":
            raise RuntimeError("source temporarily unavailable")
        return []
    result = agent.evaluate_with_retrieval("Consumer protection?", "", originals, {"top_k": 5},
        context_expander=ctx.expand,
        scope_retriever=ctx.retrieve_scope if lookup == "already_complete" else failed_lookup, retrieval_policy="legacy_1019")
    handed = select_judge_candidates(result, result["best_chunks"])
    assert [c["id"] for c in handed] == [articles["1"]["id"], articles["2"]["id"]]
    assert bundle_calls and not result["evidence_groups"] and result["has_judge_candidates"]
    assert all(c["retained_for_judges"] for c in result["chunks"] if c["chunk_id"] != articles["4"]["id"])
    assert result["context_retrieval_outcomes"]
    assert originals == unchanged
    assert [c["content"] for c in handed] == [articles["1"]["content"], articles["2"]["content"]]


def test_bundle_failure_does_not_remove_related_originals():
    _, articles = fixture()
    agent, _ = evaluator(articles, bundle_error=True)
    output = agent.evaluate("Consumer protection?", [articles["1"], articles["2"], articles["4"]])
    assert output["evaluation_error"]
    assert {c["id"] for c in select_judge_candidates(output, list(articles.values()))} == {
        articles["1"]["id"], articles["2"]["id"]}


def test_successful_supplement_is_also_delivered_even_with_empty_evidence_groups():
    ctx, articles = fixture()
    agent, _ = evaluator(articles)
    requested = False
    def fetch(chunks, requests):
        nonlocal requested
        requested = True
        return [{**articles["3"], "metadata": {**articles["3"]["metadata"], "context_for": [articles["2"]["id"]]}}]
    result = agent.evaluate_with_retrieval("Consumer protection?", "", [articles["1"], articles["2"]],
        {"top_k": 5}, context_expander=ctx.expand, scope_retriever=fetch, retrieval_policy="legacy_1019")
    assert requested
    assert {c["id"] for c in select_judge_candidates(result, result["best_chunks"])} == {
        articles[n]["id"] for n in ("1", "2", "3")}


@pytest.mark.parametrize("one_judge_over_budget", [False, True])
def test_three_judges_and_real_result_run_with_unresolved_optional_context(monkeypatch, one_judge_over_budget):
    ctx, articles = fixture()
    original = [articles["1"], articles["2"], articles["4"]]
    relevance, _ = evaluator(articles)
    evaluated = relevance.evaluate_with_retrieval("Consumer protection?", "", original, {"top_k": 5},
        context_expander=ctx.expand, scope_retriever=ctx.retrieve_scope, retrieval_policy="legacy_1019")
    assert not evaluated["evidence_groups"]
    judges_seen, result_prompts = [], []
    class Rag:
        indexed_docs = []
        def set_hybrid_alpha(self, value):
            pass
        def query(self, *a, **kw):
            return deepcopy(original)
    class Relevance:
        def __init__(self, *a, **kw):
            pass
        def evaluate_with_retrieval(self, **kw):
            return deepcopy(evaluated)
    class Judge:
        def __init__(self, *a, **kw):
            self.kind = a[0]
        def evaluate(self, query, context, *a):
            judges_seen.append(deepcopy(context))
            if one_judge_over_budget and self.kind == "accuracy":
                raise ContextBudgetExceeded("A single required original cannot fit this judge's budget.")
            return {"assigned_code": "2", "reasoning": "Article 1 is independently sufficient; Article 2 is unresolved."}
    class Result(ResultAgent):
        def __init__(self, *a, **kw):
            self.prompt_template = self.DEFAULT_PROMPT
            checks = [{**assessment(articles["1"]), "chunk_id": "E1"},
                      {**assessment(articles["2"], "unresolved"), "chunk_id": "E2"}]
            payload = {"final_code": "2", "scope_checks": checks,
                "citations": [{"chunk_id": "E1", "role": "support"}],
                "evidence_groups": [{"sufficient": True, "support_mode": "any_one",
                    "chunk_ids": ["E1"], "direct_chunk_ids": ["E1"], "reasoning": "Article 1 independently prohibits consumer fraud.", "connections": []}]}
            def step(prompt):
                result_prompts.append(prompt)
                return SimpleNamespace(msg=SimpleNamespace(content=json.dumps(payload)))
            self.agent = SimpleNamespace(step=step)
    monkeypatch.setattr(workflow, "RelevanceAgent", Relevance)
    monkeypatch.setattr(workflow, "JudgeAgent", Judge)
    monkeypatch.setattr(workflow, "ResultAgent", Result)
    task = DecomposeResult(question="Consumer protection?", explanation="Read operative measures.",
        coding_scheme=[CodingOption(code="0", label="no"), CodingOption(code="2", label="hard")])
    output = workflow.MultiAgentPipeline(Rag()).run_pipeline(task.question, from_step=1,
        cached_stages={"decompose": {"output": task.model_dump()}})
    assert output["success"] and output["assigned_code"] == "2"
    assert output["review_required"] is False and output["code_validated"] is True
    assert output["review_status"] == "trusted"
    assert output["judge_disagreement"] == output["stages"]["result"]["output"]["judge_disagreement"]
    assert len(judges_seen) == 3 and len(result_prompts) == 1
    for context in judges_seen:
        assert [c["id"] for c in context["chunks"]] == [articles["1"]["id"], articles["2"]["id"]]
        assert "outcomes" not in context["context_retrieval"]
    assert "source_already_complete" not in result_prompts[0]
    assert "CANDIDATE HANDOFF" not in result_prompts[0]
    assert not output["result_input_audit"]["relevance_assessments_forwarded"]
    assert output["stages"]["result"]["output"]["evidence_groups"]
    if one_judge_over_budget:
        assert output["stages"]["judges"]["output"][0]["review_kind"] == "input_budget"


def test_missing_relevance_group_does_not_automatically_approve_a_citation():
    _, articles = fixture()
    agent = ResultAgent.__new__(ResultAgent)
    agent.prompt_template = ResultAgent.DEFAULT_PROMPT
    payload = {"final_code": "2", "scope_checks": [assessment(articles["1"])],
               "citations": [{"chunk_id": "E1", "role": "support"}]}
    agent.agent = SimpleNamespace(step=lambda p: SimpleNamespace(msg=SimpleNamespace(content=json.dumps(payload))))
    task = DecomposeResult(question="Consumer protection?", explanation="", coding_scheme=[CodingOption(code="2", label="hard")])
    output = agent.aggregate(task.question, [], {"chunks": [articles["1"]], "relevance": {"evidence_groups": []}}, task)
    assert output["assigned_code"] == "2" and output["model_proposed_code"] == "2"
    assert output["result_delivery_validation"] == "failed"  # Keep delivery audit separate from advisory logic result.
    assert any(e["kind"] == "missing_support_selection" for e in output["result_delivery_attempts"][0]["validation_errors"])


def test_existing_independent_group_does_not_skip_requested_supplement_attempt():
    _, articles = fixture()
    agent, _ = evaluator(articles)
    a, b = articles["1"], articles["2"]
    agent._evaluate_bundle = lambda *a_, **kw: {"evidence_groups": [{
        "sufficient": True, "support_mode": "any_one", "chunk_ids": [a["id"]],
        "direct_chunk_ids": [a["id"]], "quotes": [{"chunk_id": a["id"], "use_source_text": True}],
        "scope_checks": [assessment(a)], "connections": []}]}
    calls = []
    def fetch(chunks, requests):
        calls.extend(requests)
        return []
    output = agent.evaluate_with_retrieval("Consumer protection?", "", [a, b], {"top_k": 5}, scope_retriever=fetch, retrieval_policy="legacy_1019")
    assert output["overall_sufficient"] and len(calls) == 1
    assert [c["id"] for c in select_judge_candidates(output, output["best_chunks"])] == [a["id"], b["id"]]


def test_result_selected_combination_still_requires_all_necessary_citations():
    _, articles = fixture()
    a, b = articles["2"], articles["3"]
    first = {"final_code": "1", "scope_checks": [assessment(a), assessment(b)],
        "citations": [{"chunk_id": "E1", "role": "support"}],
        "evidence_groups": [{"sufficient": True, "support_mode": "combined",
            "chunk_ids": ["E1", "E2"], "direct_chunk_ids": ["E1"],
            "reasoning": "Article 2 explicitly makes its scope subject to Article 3.",
            "connections": [{"from_id": "E1", "to_id": "E2", "quote_chunk_id": "E1",
                             "relationship": "Article 2 is subject to Article 3."}]}]}
    replies = iter([first, {"citations": [*first["citations"], {"chunk_id": "E2", "role": "context"}]}])
    agent = ResultAgent.__new__(ResultAgent)
    agent.prompt_template = ResultAgent.DEFAULT_PROMPT
    agent.agent = SimpleNamespace(step=lambda p: SimpleNamespace(msg=SimpleNamespace(content=json.dumps(next(replies)))))
    task = DecomposeResult(question="Does the exception qualify digital scope?", explanation="", coding_scheme=[CodingOption(code="1", label="yes")])
    output = agent.aggregate(task.question, [], {"chunks": [a, b], "relevance": {"evidence_groups": []}}, task)
    assert output["assigned_code"] == "1" and output["result_repair_count"] == 0
    assert output["delivery_gaps"]  # Missing report detail is kept separately from the reasoning review.
    assert output["result_delivery_attempts"][0]["validation_errors"]
    assert output["result_delivery_validation"] == "failed" and len(output["citations"]) == 1
