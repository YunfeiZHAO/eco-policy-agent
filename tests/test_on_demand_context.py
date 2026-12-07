"""Source-driven context requests, reassessment, and pre-API length guards."""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from schema_to_workforce.agents.agents import RelevanceAgent
from schema_to_workforce.rag.evidence_bindings import EvidenceBindings, format_model_evidence
from schema_to_workforce.rag.evidence_context import EvidenceContext
from schema_to_workforce.rag.evidence_scope import location_packet
from schema_to_workforce.utils.context_budget import (
    ContextBudgetExceeded, budgeted_step, conservative_size,
)
from schema_to_workforce.utils.model_utils import QwenWorkingModelType, ConservativeQwenCounter
from schema_to_workforce.utils.treaty_structure import parse_pages


def sources():
    outline = parse_pages(["CHAPTER 1\nElectronic Commerce\nARTICLE 1\nData Rule\n"
        "Each Party shall permit covered information transfers, subject to Article 3.\n"
        "ARTICLE 2\nUnrelated Shipping\nShips shall comply with Article 4.\n"
        "CHAPTER 2\nDefinitions and Exceptions\nARTICLE 3\nPrivacy Exception\n"
        "For Article 1, necessary privacy measures may restrict information transfers.\n"
        "ARTICLE 4\nDefinition\nCovered information means information transferred by electronic means.\n"], "on-demand.pdf")
    ctx = EvidenceContext()
    ctx._outline = lambda _: tuple(outline)
    articles = {s.number: ctx._as_chunk(s) for s in outline if s.kind == "ARTICLE"}
    return ctx, articles


def check(chunk):
    binding = EvidenceBindings([chunk])
    return binding.scope({"chunk_id": "E1", "status": "applies",
        "reasoning": "The original operative words establish the stated data rule or exception.",
        "references": [{"reference_id": alias,
            "reasoning": "This verified source reference determines the scope of the operative rule."}
            for alias, ref in binding.reference_selectors[chunk["id"]].items() if ref.get("required")]})


def group(a, b=None):
    chosen = [a] if b is None else [a, b]
    result = {"sufficient": True, "support_mode": "any_one" if b is None else "combined",
        "chunk_ids": [c["id"] for c in chosen], "direct_chunk_ids": [a["id"]],
        "quotes": [{"chunk_id": c["id"], "use_source_text": True} for c in chosen],
        "scope_checks": [check(c) for c in chosen], "connections": []}
    if b:
        result["connections"] = [{"from_id": a["id"], "to_id": b["id"],
            "quote": a["content"], "quote_chunk_id": a["id"],
            "relationship": "The direct rule explicitly makes itself subject to Article 3."}]
    return result


def test_preparation_keeps_exact_fragment_and_does_not_follow_a_visible_reference():
    ctx, articles = sources()
    fragment = deepcopy(articles["1"])
    fragment["id"] = "indexed-fragment"
    fragment["content"] = "covered information transfers, subject to Article 3."
    before = deepcopy(fragment)
    result = ctx.expand([fragment], "data exceptions")
    assert len(result) == 1 and result[0]["id"] == fragment["id"]
    assert result[0]["content"] == fragment["content"] and fragment == before
    assert result[0]["metadata"]["scope_references"][0]["target_node_id"] == articles["3"]["id"]
    assert not result[0]["metadata"]["scope_context"]
    assert result[0]["metadata"]["context_complete"] is False


def test_reference_fetch_returns_only_requested_article_with_separate_provenance():
    ctx, articles = sources()
    a = articles["1"]
    ref = a["metadata"]["scope_references"][0]
    result = ctx.retrieve_scope([a], [{"chunk_id": a["id"], "reference_id": ref["reference_id"],
        "reason": "Article 3 may limit the transfer duty and must be read before coding."}])
    assert [c["id"] for c in result] == [articles["3"]["id"]]
    assert result[0]["content"] == articles["3"]["content"]
    assert result[0]["metadata"]["context_for"] == [a["id"]]
    assert not result[0]["metadata"]["scope_context"]


def test_inline_reference_is_not_mistaken_for_the_source_article_on_the_same_page():
    ctx, articles = sources()
    prepared = ctx.expand([articles["1"]], "data transfers")[0]
    assert prepared["metadata"]["source_section_ids"] == [articles["1"]["id"]]
    assert prepared["metadata"]["section_id"] != articles["3"]["id"]


def test_already_supplied_target_reuses_its_original_chunk_id():
    ctx, articles = sources()
    a, b = articles["1"], deepcopy(articles["3"])
    b["id"] = "already-indexed-target"
    ref = a["metadata"]["scope_references"][0]
    fetched = ctx.retrieve_scope([a, b], [{"chunk_id": a["id"], "reference_id": ref["reference_id"],
        "reason": "Associate the already supplied exception with the rule that references it."}])
    assert len(fetched) == 1 and fetched[0]["id"] == b["id"]
    assert fetched[0]["content"] == b["content"]
    assert not b["metadata"].get("context_for")


def test_definition_can_be_after_origin_but_must_define_the_exact_source_term():
    ctx, articles = sources()
    request = {"chunk_id": articles["1"]["id"], "request_type": "definition",
               "term": "covered information", "reason": "The definition determines which transfers the duty covers."}
    result = ctx.retrieve_scope([articles["1"]], [request])
    assert [c["id"] for c in result] == [articles["4"]["id"]]
    request["term"] = "unmentioned financial instrument"
    assert not ctx.retrieve_scope([articles["1"]], [request])
    assert ctx.scope_requests[-1]["status"] == "term_not_in_source"


def test_continuation_requires_an_incomplete_article_and_preserves_original_fragment():
    ctx, articles = sources()
    request = {"chunk_id": articles["1"]["id"], "request_type": "continuation",
               "reason": "Read the missing condition at the end of this article."}
    assert not ctx.retrieve_scope([articles["1"]], [request])
    fragment = deepcopy(articles["1"])
    fragment["id"] = "fragment"
    fragment["content"] = "Each Party shall permit covered information transfers,"
    fragment = ctx.expand([fragment], "data flow")[0]
    request["chunk_id"] = fragment["id"]
    fetched = ctx.retrieve_scope([fragment], [request])
    assert fetched[0]["content"] == articles["1"]["content"]
    assert fragment["content"].endswith(",")


def test_reference_or_definition_without_a_substantive_reason_is_not_executed():
    ctx, articles = sources()
    assert not ctx.retrieve_scope([articles["1"]], [{"chunk_id": articles["1"]["id"],
        "request_type": "definition", "term": "covered information"}])
    assert ctx.scope_requests[-1]["status"] == "missing_reason"


def test_contradictory_explicit_reference_target_is_rejected_not_repaired():
    ctx, articles = sources()
    a = articles["1"]
    ref = a["metadata"]["scope_references"][0]
    assert not ctx.retrieve_scope([a], [{"chunk_id": a["id"], "reference_id": ref["reference_id"],
        "target_node_id": articles["4"]["id"], "reason": "This contradicts the source-resolved reference."}])
    assert ctx.scope_requests[-1]["status"] == "contradictory_target"


def test_triage_fetch_reassessment_keeps_low_score_companion_and_excludes_irrelevant():
    ctx, articles = sources()
    a, b, unrelated = articles["1"], articles["3"], articles["2"]
    ref = a["metadata"]["scope_references"][0]
    agent = RelevanceAgent.__new__(RelevanceAgent)
    agent.max_retries = 3
    agent.retrieve_fn = lambda **_: pytest.fail("An exact reference must not trigger broad retrieval")
    read_sets, bundle_sets, requests = [], [], []
    def passage(index, source, text, question, explanation):
        current = text.chunks[0]
        ids = [c["id"] for c in text.chunks]
        read_sets.append(ids)
        status = "irrelevant" if current["id"] == unrelated["id"] else "sufficient"
        needs = current["id"] == a["id"] and b["id"] not in ids
        if needs:
            status = "needs_context"
        return {"index": index, "score": 1, "judge_passed": False,
            "reasoning": "Unrelated shipping rule." if status == "irrelevant" else "Read linked original data provisions.",
            "scope_check": check(current), "context_status": status,
            "context_requests": [{"chunk_id": a["id"], "reference_id": ref["reference_id"],
                "reason": "The referenced privacy exception could qualify the transfer duty."}] if needs else []}
    def bundle(question, explanation, chunks, judgments, **kwargs):
        bundle_sets.append([c["id"] for c in chunks])
        return {"evidence_groups": [group(a, b)] if b["id"] in {c["id"] for c in chunks} else []}
    def fetch(chunks, wanted):
        requests.extend(wanted)
        return ctx.retrieve_scope(chunks, wanted)
    agent._evaluate_chunk = passage
    agent._evaluate_bundle = bundle
    result = agent.evaluate_with_retrieval("data transfers", "", [a, unrelated], {"top_k": 5},
        context_expander=ctx.expand, scope_retriever=fetch, retrieval_policy="legacy_1019")
    assert result["overall_sufficient"] and len(result["retrieval_attempts"]) == 1
    assert len(result["context_attempts"]) == 1 and len(result["evidence_attempts"]) == 2
    assert len(requests) == 1 and requests[0]["chunk_id"] == a["id"]
    assert bundle_sets == [[a["id"]], [a["id"], b["id"]]]
    assert [a["id"], b["id"]] in read_sets
    assert all(c["id"] != unrelated["id"] for c in result["best_chunks"])
    assert result["excluded_evidence_audit"][0]["chunk_id"] == unrelated["id"]
    assert {c["chunk_id"] for c in result["evidence_groups"][0]["quotes"]} == {a["id"], b["id"]}


def test_all_explicitly_unrelated_candidates_stop_without_a_bundle_or_search():
    _, articles = sources()
    a = articles["2"]
    agent = RelevanceAgent.__new__(RelevanceAgent)
    agent.max_retries = 3
    agent.retrieve_fn = lambda **_: pytest.fail("No explicit missing-source query was issued")
    agent._evaluate_chunk = lambda index, *args: {"index": index, "score": 1,
        "judge_passed": False, "context_status": "irrelevant", "reasoning": "This shipping rule is unrelated.",
        "scope_check": check(a)}
    agent._evaluate_bundle = lambda *args, **kwargs: pytest.fail("Clearly unrelated sources must not enter the set")
    result = agent.evaluate_with_retrieval("personal data", "", [a], {"top_k": 5}, retrieval_policy="legacy_1019")
    assert not result["overall_sufficient"] and len(result["retrieval_attempts"]) == 1


def test_targeted_search_keeps_top_k_and_does_not_search_missing_evidence_prose():
    _, articles = sources()
    a, b = articles["1"], articles["3"]
    calls = []
    agent = RelevanceAgent.__new__(RelevanceAgent)
    agent.max_retries = 3
    def retrieve(**params):
        calls.append(params)
        return [b]
    def evaluate(question, chunks, explanation):
        enough = any(c["id"] == b["id"] for c in chunks)
        return {"overall_sufficient": enough, "passed_chunks_count": int(enough),
                "missing_evidence": ["Long narrative explanation must not become another search."],
                "retry_queries": [] if enough else ["Article 3 privacy exception", "Article 1 referenced exception"]}
    agent.retrieve_fn, agent.evaluate = retrieve, evaluate
    result = agent.evaluate_with_retrieval("data transfers", "", [a],
        {"top_k": 5, "score_threshold": 0.2, "hybrid_alpha": 0.5}, retrieval_policy="legacy_1019")
    assert result["overall_sufficient"] and len(calls) == 2
    assert all(c["top_k"] == 5 and c["score_threshold"] == 0.2 for c in calls)
    assert [c["query_override"] for c in calls] == ["Article 3 privacy exception", "Article 1 referenced exception"]


def test_same_missing_source_request_is_not_executed_repeatedly():
    ctx, articles = sources()
    a = articles["1"]
    ref = a["metadata"]["scope_references"][0]
    requests = []
    agent = RelevanceAgent.__new__(RelevanceAgent)
    agent.max_retries = 3
    agent.retrieve_fn = lambda **_: pytest.fail("A repeated source request must not fall back to broad search")
    agent.evaluate = lambda *args: {"overall_sufficient": False, "passed_chunks_count": 0,
        "scope_requests": [{"chunk_id": a["id"], "reference_id": ref["reference_id"],
            "reason": "The exception is necessary to interpret the data rule."}], "missing_evidence": []}
    def fetch(chunks, wanted):
        requests.extend(wanted)
        return ctx.retrieve_scope(chunks, wanted)
    result = agent.evaluate_with_retrieval("data transfers", "", [a], {"top_k": 5}, scope_retriever=fetch, retrieval_policy="legacy_1019")
    assert not result["overall_sufficient"] and len(requests) == 1
    assert len(result["retrieval_attempts"]) == 1
    assert len(result["context_attempts"]) == 1 and len(result["evidence_attempts"]) == 2


def test_shared_context_is_lossless_and_never_changes_sources():
    _, articles = sources()
    chunks = [articles["1"], articles["2"]]
    node = {"node_id": "context", "text": "original scope wording " * 100,
            "source": "on-demand.pdf", "page_num": 1}
    for c in chunks:
        c["metadata"]["scope_context"] = [deepcopy(node)]
    before = deepcopy(chunks)
    formatted = format_model_evidence(chunks)
    assert formatted.count(node["text"]) == 1 and '"$context"' in formatted
    assert all(c["content"] in formatted for c in chunks)
    assert chunks == before
    lines = formatted.splitlines()
    table = json.loads(lines[next(i for i, line in enumerate(lines) if line.startswith("SHARED SOURCE FACTS:")) + 1])
    def restore(value):
        if isinstance(value, dict):
            if set(value) == {"$context"}:
                return restore(table[value["$context"]])
            return {k: restore(v) for k, v in value.items()}
        return [restore(v) for v in value] if isinstance(value, list) else value
    packets = [json.loads(line.split(": ", 1)[1]) for line in lines if line.startswith("Source location metadata: ")]
    assert [restore(p) for p in packets] == [location_packet(c) for c in chunks]


def test_full_history_is_checked_and_oversize_never_reaches_the_api():
    calls = []
    agent = SimpleNamespace(memory=SimpleNamespace(get_context=lambda: ([{"role": "system", "content": "x" * 900}], 0)),
        step=lambda prompt: calls.append(prompt))
    model = SimpleNamespace(evidence_input_budget=1000)
    with pytest.raises(ContextBudgetExceeded):
        budgeted_step(agent, "y" * 200, model)
    assert calls == []


def test_conservative_counter_handles_unicode_and_model_has_finite_window():
    messages = [{"role": "user", "content": "中文 original source"}]
    assert ConservativeQwenCounter().count_tokens_from_messages(messages) >= len(messages[0]["content"].encode())
    assert QwenWorkingModelType("qwen3.6-27b").token_limit == 245760
    assert conservative_size(messages) < 196608
