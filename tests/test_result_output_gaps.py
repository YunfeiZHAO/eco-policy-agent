"""Incomplete output travels with originals; it never triggers a re-answer."""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from schema_to_workforce.agents import agents as module
from schema_to_workforce.agents.agents import CodingOption, DecomposeResult, JudgeAgent, RelevanceAgent, ResultAgent
from schema_to_workforce.rag.delivery_gaps import DELIVERY_POLICY
from schema_to_workforce.rag.evidence_bindings import format_model_evidence
from schema_to_workforce.rag.evidence_context import EvidenceContext
from schema_to_workforce.rag.result_inputs import result_context, result_judge_handoff
from schema_to_workforce.utils.treaty_structure import parse_pages


def fixture():
    sections = parse_pages(["CHAPTER 1\nDigital Trade\nARTICLE 1\nConsumers\n"
        "Each Party shall protect consumers in electronic commerce.\n"
        "ARTICLE 2\nException\nGovernment transactions are excluded."], "gaps.pdf")
    ctx = EvidenceContext()
    chunks = [ctx._as_chunk(s) for s in sections if s.kind == "ARTICLE"]
    task = DecomposeResult(question="Are consumers protected?", explanation="Read exceptions as well.",
        coding_scheme=[CodingOption(code="0", label="no"), CodingOption(code="2", label="yes")])
    return chunks, task


def install(monkeypatch, reply):
    calls, created, checks = [], [], []
    class Chat:
        def __init__(self, system_message, model, **kwargs):
            self.system_message, self.history = system_message, []
            created.append(self)
        def step(self, prompt):
            calls.append(prompt)
            self.history.append(prompt)
            value = reply(len(calls)) if callable(reply) else reply
            if isinstance(value, Exception):
                raise value
            return SimpleNamespace(msg=SimpleNamespace(content=value if isinstance(value, str) else json.dumps(value)))
    def basis(*args, **kwargs):
        checks.append(args)
        from schema_to_workforce.rag.coding_basis import fixed_checks, combine_review
        candidate, context, task, _ = args
        sample = deepcopy(candidate)
        sample.setdefault("synthesis_reasoning", "Fixture reasoning assumption; actual source records are checked.")
        return combine_review(fixed_checks(sample, context.get("chunks", []), task),
                              {"status": "no_concern", "reason": "Controlled reasoning fixture."})
    monkeypatch.setattr(module, "ChatAgent", Chat)
    monkeypatch.setattr(module, "create_model", lambda *a, **kw: object())
    monkeypatch.setattr(module, "_assess_coding_basis", basis)
    return calls, created, checks


@pytest.mark.parametrize("reply", [
    {"score": 4, "context_status": "needs_context", "scope_check": {"chunk_id": "E1", "status": "applies"}},
    {"context_status": "irrelevant"},
    {"score": "bad", "reasoning": "May qualify the rule."},
    "not JSON", [],
])
def test_relevance_partial_reply_is_returned_once_and_candidate_survives(monkeypatch, reply):
    chunks, task = fixture()
    calls, _, _ = install(monkeypatch, reply)
    agent = RelevanceAgent.__new__(RelevanceAgent)
    agent.model, agent._scoring_prompt = object(), None
    agent.max_retries, agent.retrieve_fn = 1, None
    result = agent.evaluate_with_retrieval(task.question, task.explanation, [chunks[0]], {"top_k": 5})
    assert len(calls) == 1
    assert result["best_chunks"][0]["content"] == chunks[0]["content"]
    assert result["delivery_gaps"] and result["has_judge_candidates"]
    assert result["chunks"][0]["raw_model_attempts"]
    assert "ALL required fields on the first response" in calls[0]
    if not isinstance(reply, dict):
        assert result["delivery_gaps"][0]["raw_reply"] == (reply if isinstance(reply, str) else json.dumps(reply))
    elif isinstance(reply.get("scope_check"), dict):
        assert any(g["field"] == "reasoning" for g in result["delivery_gaps"])
        assert not any(g["field"] == "scope_check.reasoning" for g in result["delivery_gaps"])


def test_transport_retry_has_a_fresh_conversation_and_does_not_retry_incomplete_reply(monkeypatch):
    chunks, task = fixture()
    calls, created, _ = install(monkeypatch, lambda count: OSError("offline") if count == 1 else {"score": 4})
    agent = RelevanceAgent.__new__(RelevanceAgent)
    agent.model, agent._scoring_prompt = object(), None
    result = agent._evaluate_chunk(0, "gaps.pdf", format_model_evidence(chunks[:1]), task.question, task.explanation)
    assert len(calls) == 2 and len(created) == 2
    assert all(len(chat.history) == 1 for chat in created)
    assert result["delivery_gaps"] and len(result["raw_model_attempts"]) == 1


def test_judge_missing_scope_explanation_keeps_code_and_all_originals_for_result(monkeypatch):
    chunks, task = fixture()
    calls, _, checks = install(monkeypatch, {"assigned_code": "2",
        "scope_checks": [{"chunk_id": "E1", "status": "applies"}]})
    agent = JudgeAgent("accuracy", "fixture")
    output = agent.evaluate(task.question, {"chunks": chunks}, {}, task)
    assert len(calls) == 1 and not checks
    # A Judge delivers an opinion; only the Final Result's post-review sets review status.
    assert output["assigned_code"] == "2" and "review_required" not in output
    assert output["delivery_gaps"] and len(output["judge_delivery_attempts"]) == 1
    clean = result_context({"chunks": chunks}, [output])
    assert [c["content"] for c in clean["chunks"]] == [c["content"] for c in chunks]
    packet = result_judge_handoff(output, chunks)
    assert packet["delivery_gaps"] == output["delivery_gaps"]
    assert packet["scope_checks"][0].get("reasoning") in (None, "")


def test_relevance_gap_records_reach_the_next_judge_prompt(monkeypatch):
    chunks, task = fixture()
    calls, _, _ = install(monkeypatch, lambda count: {"score": 4} if count == 1 else {"assigned_code": "2"})
    relevance = RelevanceAgent.__new__(RelevanceAgent)
    relevance.model, relevance._scoring_prompt = object(), None
    relevance.max_retries, relevance.retrieve_fn = 1, None
    collected = relevance.evaluate_with_retrieval(task.question, task.explanation, chunks[:1], {"top_k": 5})
    context = {"chunks": collected["best_chunks"],
               "context_retrieval": {"delivery_gaps": collected["delivery_gaps"]}}
    result = JudgeAgent("accuracy", "fixture").evaluate(task.question, context, {}, task)
    assert len(calls) == 2 and '"stage":"relevance"' in calls[1]
    assert chunks[0]["content"] in calls[1] and result["assigned_code"] == "2"


def test_result_reads_judge_gaps_and_unexplained_exception_without_relevance_opinions(monkeypatch):
    chunks, task = fixture()
    calls, _, _ = install(monkeypatch, {"final_code": "2", "citations": []})
    judge = {"assigned_code": "2", "scope_checks": [{"chunk_id": chunks[0]["id"], "reasoning": "Primary rule."}],
        "delivery_gaps": [{"stage": "judge", "field": "scope_checks", "chunk_id": chunks[1]["id"],
                           "message": "EXCEPTION_EXPLANATION_MISSING"}]}
    context = {"chunks": chunks, "relevance": {"reasoning": "RELEVANCE_POISON"}}
    output = ResultAgent("fixture").aggregate(task.question, [judge], context, task)
    assert len(calls) == 1 and all(c["content"] in calls[0] for c in chunks)
    assert "EXCEPTION_EXPLANATION_MISSING" in calls[0] and "RELEVANCE_POISON" not in calls[0]
    assert output["assigned_code"] == "2" and output["review_required"]
    assert output["result_repair_count"] == 0 and output["delivery_gaps"]


@pytest.mark.parametrize("citation", [{"chunk_id": "E99", "role": "support"},
    {"chunk_id": "E1", "role": "support", "quote": "Fabricated legal requirement."}])
def test_invalid_source_is_retained_in_audit_and_never_becomes_verified_citation(monkeypatch, citation):
    chunks, task = fixture()
    calls, _, _ = install(monkeypatch, {"final_code": "2", "citations": [citation]})
    output = ResultAgent("fixture").aggregate(task.question, [], {"chunks": chunks}, task)
    assert len(calls) == 1 and not output["citations"]
    assert output["unverified_citations"] and output["delivery_gaps"]
    assert not output["code_validated"] and output["review_required"]
    assert output["output_delivery_policy"] == DELIVERY_POLICY


def test_partial_judge_output_gaps_do_not_mutate_original_inputs():
    chunks, _ = fixture()
    before = deepcopy(chunks)
    judge = {"scope_checks": [{"chunk_id": chunks[0]["id"]}],
             "delivery_gaps": [{"stage": "judge", "message": "Unexplained source."}]}
    clean = result_context({"chunks": chunks}, [judge])
    assert len(clean["chunks"]) == 2 and chunks == before


def test_staged_reader_omissions_keep_packet_originals_without_rereading(monkeypatch):
    chunks, task = fixture()
    calls, _, _ = install(monkeypatch, {"assessments": [], "selected_chunk_ids": [],
                                      "required_chunk_ids": [], "unresolved_issues": []})
    agent = ResultAgent("fixture")
    agent.model = SimpleNamespace(evidence_input_budget=1000000)
    staged, audit = agent._stage_originals(task.question, {"chunks": chunks}, task)
    assert len(calls) == 1 and len(staged["chunks"]) == 2
    assert audit["delivery_gaps"] and staged["staged_findings"][0]["delivery_gaps"]
    assert [c["content"] for c in staged["chunks"]] == [c["content"] for c in chunks]
