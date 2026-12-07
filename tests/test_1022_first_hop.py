"""Direct Relevance requests only; controlled replies, no inference calls."""
from copy import deepcopy

import pytest

from schema_to_workforce.agents.agents import RelevanceAgent
from schema_to_workforce.rag.evidence_context import EvidenceContext
from schema_to_workforce.utils.treaty_structure import parse_pages


def fixture(text):
    outline = tuple(parse_pages([text], "first-hop.pdf"))
    ctx = EvidenceContext(["first-hop.pdf"])
    ctx._outline = lambda _: outline
    ctx._health = lambda _: {"checked": True, "page_count": 1, "suspect_pages": []}
    articles = [ctx._as_chunk(s) for s in outline if s.kind == "ARTICLE"]
    return ctx, outline, articles


def request(origin, target):
    return {"chunk_id": origin["id"], "request_type": "reference", "target_node_id": target["id"],
            "reason": "Read the directly referenced qualification before coding."}


def run(ctx, initial, requests, search=None, rounds=3):
    agent = RelevanceAgent.__new__(RelevanceAgent)
    agent.max_retries, agent.retrieve_fn = rounds, search
    reads = []
    def screen(q, cs, e):
        reads.extend(c["id"] for c in cs)
        return {"chunks": [{"chunk_id": c["id"], "context_status": "needs_context", "reasoning": "Useful candidate."}
                           for c in cs], "scope_requests": requests(cs)}
    agent.screen_candidates = screen
    result = agent.evaluate_with_retrieval("Data transfers?", "", deepcopy(initial), {"top_k": 5},
        context_expander=ctx.expand, scope_retriever=ctx.retrieve_scope)
    return result, reads


def test_twelve_level_chain_executes_only_the_requested_first_hop():
    ctx, _, articles = fixture("\n".join(f"ARTICLE {i}\nRule {i}\n" +
        (f"Data shall flow subject to Article {i + 1}." if i < 13 else "Data shall be protected.")
        for i in range(1, 14)))
    result, reads = run(ctx, articles[:1], lambda cs: [request(cs[0], articles[1])], search=lambda **kw: [])
    assert reads == [articles[0]["id"]]
    assert [c["id"] for c in result["best_chunks"]] == [c["id"] for c in articles[:2]]
    assert result["retrieval_summary"]["search_rounds"] == 3
    assert result["retrieval_summary"]["context_batches"] == 1
    assert result["retrieval_summary"]["context_hop_limit"] == 1
    assert all(not a["reassessed"] for a in result["context_attempts"])
    assert any(r["target_node_id"] == articles[2]["id"] and r["status"] == "beyond_first_hop"
               and r["potential_dependency"] for r in result["unfollowed_references"])


def test_continuation_fulltext_does_not_start_a_reference_lookup():
    ctx, _, articles = fixture("ARTICLE 1\nData\nData shall flow.\nThe duty is subject to Article 2.\n"
                              "ARTICLE 2\nException\nTransfers may be restricted.")
    child = deepcopy(articles[0])
    child.update(id="fragment", content="Data shall flow.")
    child["metadata"]["context_complete"] = False
    result, reads = run(ctx, [child], lambda cs: [{"chunk_id": cs[0]["id"], "request_type": "continuation",
        "reason": "Read the remainder of this incomplete Article."}])
    assert reads == ["fragment"]
    assert [c["id"] for c in result["best_chunks"]] == [articles[0]["id"]]
    assert result["article_replacements"] == {"fragment": articles[0]["id"]}
    assert len(result["context_attempts"]) == 1
    assert result["unfollowed_references"][0]["target_node_id"] == articles[1]["id"]


def test_even_operative_dependency_is_not_fetched_without_relevance_request():
    ctx, _, articles = fixture("ARTICLE 1\nData\nTransfers are subject to Article 2.\n"
                              "ARTICLE 2\nException\nTransfers may be restricted.")
    result, _ = run(ctx, articles[:1], lambda cs: [])
    assert not result["context_attempts"]
    assert result["unfollowed_references"][0]["status"] == "not_requested_by_relevance"


def test_unresolved_direct_request_is_not_mislabeled_as_unrequested_or_retried():
    ctx, _, articles = fixture("ARTICLE 1\nData\nTransfers are subject to Article 2.")
    ref = next(r for r in articles[0]["metadata"]["scope_references"] if r["expression"] == "ARTICLE 2")
    result, _ = run(ctx, articles, lambda cs: [{"chunk_id": cs[0]["id"], "request_type": "reference",
        "reference_id": ref["reference_id"], "reason": "Read the exception directly referenced here."}],
        search=lambda **kw: [])
    assert len(result["context_attempts"]) == 1
    assert result["scope_requests"]
    assert result["unfollowed_references"][0]["status"] == "first_hop_unresolved"


def test_search_roots_request_their_first_hops_in_one_combined_batch():
    ctx, _, articles = fixture("ARTICLE 1\nData\nTransfers are subject to Article 2.\n"
        "ARTICLE 2\nException\nLimits are subject to Article 3.\n"
        "ARTICLE 3\nOther Rule\nProtection is subject to Article 4.\n"
        "ARTICLE 4\nDefinition\nProtected data means consumer information.")
    def wanted(cs):
        return [request(c, articles[1] if c["id"] == articles[0]["id"] else articles[3]) for c in cs]
    result, reads = run(ctx, articles[:1], wanted, search=lambda **kw: [articles[2]])
    assert reads == [articles[0]["id"], articles[2]["id"]]
    assert {c["id"] for c in result["best_chunks"]} == {c["id"] for c in articles}
    assert result["retrieval_summary"]["context_batches"] == 1
    assert not any(r["target_node_id"] == articles[2]["id"] for r in result["unfollowed_references"])


def test_later_screen_cannot_use_a_supplement_as_a_new_request_origin():
    ctx, _, articles = fixture("ARTICLE 1\nData\nTransfers are subject to Article 2.\n"
        "ARTICLE 2\nException\nLimits are subject to Article 4.\n"
        "ARTICLE 3\nOther\nData protection duties.\nARTICLE 4\nDefinition\nData means consumer information.")
    result, reads = run(ctx, articles[:1], lambda cs: [request(articles[0], articles[1]), request(articles[1], articles[3])],
        search=lambda **kw: [articles[2]])
    assert reads == [articles[0]["id"], articles[2]["id"]]
    assert len(result["context_attempts"]) == 1
    assert articles[1]["id"] in {c["id"] for c in result["best_chunks"]}
    assert articles[3]["id"] not in {c["id"] for c in result["best_chunks"]}
    assert result["rejected_context_requests"][0]["status"] == "origin_not_screened"


@pytest.mark.parametrize("cycle", [False, True])
def test_multiple_direct_targets_are_fetched_in_one_batch_without_recursive_followup(cycle):
    ctx, _, articles = fixture("ARTICLE 1\nData\nTransfers are subject to Articles 2 and 3.\n"
        "ARTICLE 2\nException\n" + ("Limits are subject to Article 1." if cycle else "Privacy may restrict transfers.") +
        "\nARTICLE 3\nDefinition\nData means consumer information.")
    result, _ = run(ctx, articles[:1], lambda cs: [request(cs[0], a) for a in articles[1:]])
    assert len(result["context_attempts"]) == 1 and len(result["best_chunks"]) == 3


def test_all_search_rounds_share_one_direct_supplement_batch():
    ctx, _, articles = fixture("\n".join(f"ARTICLE {i}\nRule {i}\n" +
        (f"Data rule {i} is subject to Article {i + 1}." if i % 2 else f"Data qualification {i}.")
        for i in range(1, 7)))
    calls = []
    def search(**kw):
        calls.append(kw)
        return [articles[2] if len(calls) <= 2 else articles[4]]
    targets = {articles[i]["id"]: articles[i + 1] for i in (0, 2, 4)}
    result, reads = run(ctx, articles[:1], lambda cs: [request(c, targets[c["id"]]) for c in cs], search)
    summary = result["retrieval_summary"]
    assert summary["search_rounds"] == 3
    assert summary["context_batches"] == summary["context_batch_limit"] == 1
    assert reads == [articles[i]["id"] for i in (0, 2, 4)]
    assert len(result["best_chunks"]) == 6


def test_judge_missing_next_article_records_review_without_starting_lookup(monkeypatch):
    from schema_to_workforce.agents import multi_agent_workflow as workflow
    from schema_to_workforce.agents.agents import CodingOption, DecomposeResult, JudgeAgent
    ctx, outline, articles = fixture("ARTICLE 1\nData\nTransfers are subject to Article 2.\n"
        "ARTICLE 2\nException\nLimits are subject to Article 3.\n"
        "ARTICLE 3\nDefinition\nCovered data means consumer information.")
    lookups, judge_inputs, reads = [], [], []
    class Context(EvidenceContext):
        def _outline(self, source):
            return outline
        def _health(self, source):
            return {"checked": True, "page_count": 1, "suspect_pages": []}
        def search(self, *args, **kwargs):
            return []
        def retrieve_scope(self, chunks, wanted):
            lookups.extend(deepcopy(wanted))
            return super().retrieve_scope(chunks, wanted)
    class Rag:
        indexed_docs = []
        def set_hybrid_alpha(self, value):
            pass
        def query(self, *args, **kwargs):
            return deepcopy(articles[:1])
    class Relevance(RelevanceAgent):
        def __init__(self, *args, retrieve_fn=None, **kwargs):
            self.max_retries, self.retrieve_fn = 3, retrieve_fn
        def screen_candidates(self, q, cs, explanation):
            reads.extend(c["id"] for c in cs)
            return {"scope_requests": [request(cs[0], articles[1])]}
    gap = {"missing_material": "ARTICLE 3", "why_material": "Its definition determines the scope of the exception."}
    class Judge:
        def __init__(self, *args, **kwargs):
            pass
        def evaluate(self, query, context, resolver, task):
            worker = JudgeAgent.__new__(JudgeAgent)
            worker.prompt_template = "{question}\n{validated_chunks}"
            prompt, _ = worker._request(query, context, resolver, task)
            assert '"context_hop_limit":1' in prompt and "ARTICLE 3" in prompt
            assert "No Judge request starts another lookup" in prompt
            assert articles[2]["content"] not in prompt
            judge_inputs.append(deepcopy(context))
            return {"assigned_code": None, "review_required": True, "review_gaps": [gap],
                    "scope_requests": [request(articles[1], articles[2])]}
    class Result:
        def __init__(self, *args, **kwargs):
            pass
        def aggregate(self, query, judges, context, task):
            assert all(j["review_gaps"] == [gap] for j in judges)
            return {"assigned_code": None, "answer": "Necessary definition is unread.",
                    "review_required": True, "review_gaps": [gap]}
    monkeypatch.setattr(workflow, "EvidenceContext", Context)
    monkeypatch.setattr(workflow, "RelevanceAgent", Relevance)
    monkeypatch.setattr(workflow, "JudgeAgent", Judge)
    monkeypatch.setattr(workflow, "ResultAgent", Result)
    task = DecomposeResult(question="Data transfers?", explanation="",
        coding_scheme=[CodingOption(code="1", label="yes")])
    result = workflow.MultiAgentPipeline(Rag()).run_pipeline(task.question, from_step=1,
        cached_stages={"decompose": {"output": task.model_dump()}})
    assert result["success"], result.get("error")
    assert reads == [articles[0]["id"]] and len(lookups) == 1 and len(judge_inputs) == 3
    assert result["assigned_code"] is None and result["review_gaps"] == [gap]

