"""Source-preserving handoffs, fresh repairs and genuinely bounded staged reads."""
from copy import deepcopy
import json
import re
from types import SimpleNamespace

import pytest
from camel.messages import BaseMessage
from camel.types import RoleType

from schema_to_workforce.agents import agents as module
from schema_to_workforce.agents.agents import CodingOption, DecomposeResult, JudgeAgent, ResultAgent, RelevanceAgent
from schema_to_workforce.rag.evidence_bindings import EvidenceBindings
from schema_to_workforce.rag.evidence_context import EvidenceContext
from schema_to_workforce.rag.prompt_payloads import (
    compact_evidence_payload, judge_handoff, restricted_coverage, partition_originals,
)
from schema_to_workforce.utils.context_budget import conservative_size, ContextBudgetExceeded
from schema_to_workforce.utils.treaty_structure import parse_pages


def sources(size=100):
    outline = parse_pages(["CHAPTER 1\nDigital Trade\n" + "\n".join(
        f"ARTICLE {i}\nRule {i}\nEach Party shall protect consumers. " + chr(64+i) * size
        for i in range(1, 4))], "packet-fixture.pdf")
    ctx = EvidenceContext()
    return [ctx._as_chunk(s) for s in outline if s.kind == "ARTICLE"]


def task():
    return DecomposeResult(question="Are consumers protected?", explanation="Read mandatory obligations.",
        coding_scheme=[CodingOption(code="0", label="no"), CodingOption(code="2", label="hard")])


def supplied(prompt):
    return re.findall(r"\[Chunk \d+; ID=([^;\]]+)", prompt)


def checks(ids):
    return [{"chunk_id": cid, "status": "applies", "reasoning": "The operative rule covers the question.",
             "references": []} for cid in ids]


def install_chat(monkeypatch, responder):
    created = []
    class Chat:
        def __init__(self, system_message, model):
            self.system_message, self.model = system_message, model
            self.history = [{"role": "system", "content": system_message.content}]
            self.memory = SimpleNamespace(get_context=lambda: (list(self.history), 0))
            self.prompts = []
            created.append(self)
        def step(self, prompt):
            assert conservative_size([*self.history, {"role": "user", "content": prompt}]) <= self.model.evidence_input_budget
            self.prompts.append(prompt)
            payload = responder(self, prompt)
            raw = json.dumps(payload)
            self.history.extend([{"role": "user", "content": prompt}, {"role": "assistant", "content": raw}])
            return SimpleNamespace(msg=SimpleNamespace(content=raw))
    monkeypatch.setattr(module, "_source_agent", lambda **kwargs: Chat(**kwargs))
    return Chat, created


def make_agent(cls, chat, budget, template=None):
    agent = cls.__new__(cls)
    agent.model = SimpleNamespace(evidence_input_budget=budget)
    system = BaseMessage(role_name="test", role_type=RoleType.ASSISTANT, meta_dict=None, content="Test system.")
    agent.agent = chat(system, agent.model)
    agent.prompt_template = template or (ResultAgent.DEFAULT_PROMPT if cls is ResultAgent else "Judge {question}\n{validated_chunks}")
    if cls is JudgeAgent:
        agent.judge_type = "accuracy"
    return agent


def test_large_relevance_bundle_reads_every_original_in_bounded_packets(monkeypatch):
    chunks = sources(22000)
    def respond(chat, prompt):
        ids = supplied(prompt)
        assert '"complete": true' not in prompt
        assert "INDIVIDUAL_JUDGMENT_SHOULD_NOT_APPEAR" not in prompt
        return {"evidence_groups": [{"sufficient": True, "support_mode": "any_one",
            "chunk_ids": [ids[0]], "direct_chunk_ids": [ids[0]],
            "scope_checks": checks([ids[0]]), "connections": [],
            "reasoning": "This original independently requires consumer protection."}],
            "negative_assessment": {"basis": "verified_absence", "scope_ids": ["whole"]}}
    _, created = install_chat(monkeypatch, respond)
    agent = RelevanceAgent.__new__(RelevanceAgent)
    # Leave room for the complete instructions while still forcing separate
    # packets; the mock checks the actual full-message size for every call.
    agent.model = SimpleNamespace(evidence_input_budget=60000)
    coverage = {"scopes": [{"scope_id": "whole", "kind": "AGREEMENT", "complete": True,
        "covered_chunk_ids": [c["id"] for c in chunks]}]}
    agent._coverage_snapshot = deepcopy(coverage)
    result = agent._evaluate_bundle(task().question, task().explanation, chunks,
        [{"reasoning": "INDIVIDUAL_JUDGMENT_SHOULD_NOT_APPEAR"}])
    actual = [prompt for chat in created for prompt in chat.prompts]
    assert len(actual) >= 2
    assert all(any(c["content"] in prompt for prompt in actual) for c in chunks)
    assert result["bundle_input_policy"] == "all_originals_read_in_bounded_packets"
    assert {cid for packet in result["packet_evaluations"] for cid in packet["chunk_ids"]} == {c["id"] for c in chunks}
    assert result["negative_assessment"] is None
    assert agent._coverage_snapshot == coverage


def test_single_oversized_relevance_original_is_not_truncated_or_sent(monkeypatch):
    chunks = sources(50000)[:1]
    def respond(*args):
        pytest.fail("An oversized complete original must not reach the API")
    _, created = install_chat(monkeypatch, respond)
    agent = RelevanceAgent.__new__(RelevanceAgent)
    agent.model = SimpleNamespace(evidence_input_budget=20000)
    before = deepcopy(chunks)
    result = agent._evaluate_bundle(task().question, task().explanation, chunks, [])
    assert result["input_budget_exceeded"] is True
    assert not any(chat.prompts for chat in created)
    assert chunks == before


def test_model_packet_removes_only_duplicate_program_material_and_keeps_legal_assessments():
    chunks = sources()
    result = EvidenceBindings(chunks).output({"assigned_code": "2", "scope_checks": checks([chunks[0]["id"]]),
        "review_required": True, "review_reasons": ["External exception must be checked"],
        "review_gaps": [{"missing_material": "External chapter", "why_material": "May limit the obligation"}]})
    result["raw_model_output"] = "LOCAL_AUDIT_ONLY"
    original = deepcopy(result)
    packet = judge_handoff(result, chunks)
    assert result == original
    assert "raw_model_output" not in packet and "evidence_bindings" not in packet
    assert packet["scope_checks"][0]["basis_use_source_text"] is True
    assert "basis_quote" not in packet["scope_checks"][0]
    for key in ("assigned_code", "review_gaps"):
        assert packet[key] == result[key]
    assert "review_required" not in packet and "review_reasons" not in packet
    assert packet["uncertainties"] == result["review_reasons"]
    wrong = {"chunk_id": chunks[0]["id"], "basis_quote": "Fabricated source text", "basis_origin": "original_chunk"}
    assert compact_evidence_payload(wrong, chunks)["basis_quote"] == "Fabricated source text"
    assert compact_evidence_payload({"chunk_id": []}, chunks) == {"chunk_id": []}


def test_judge_missing_scope_is_recorded_without_a_second_dialogue(monkeypatch):
    chunks = sources(43000)[:1]
    calls = []
    def respond(agent, prompt):
        ids = supplied(prompt)
        result = {"assigned_code": "2", "scope_checks": checks(ids)}
        if not calls:
            result["scope_checks"][0]["location_node_ids"] = ["wrong-node"]
        calls.append(prompt)
        return result
    chat, created = install_chat(monkeypatch, respond)
    agent = make_agent(JudgeAgent, chat, 90000)
    output = agent.evaluate(task().question, {"chunks": chunks}, {}, task())
    assert len(calls) == 1 and len(created) == 1
    assert all(prompt.count(chunks[0]["content"]) == 1 for prompt in calls)
    assert output["delivery_gaps"] and output["provided_chunk_ids"] == [chunks[0]["id"]]
    assert output["assigned_code"] == "2" and output["scope_validation"] == "failed"
    assert len(output["judge_delivery_attempts"]) == 1 and "wrong-node" in output["initial_raw_model_output"]
    assert all(len(c.history) == 3 for c in created)
    assert all(audit["sent"] for audit in output["input_budget_audit"])


def test_result_sends_original_once_but_keeps_full_judges_in_local_objects(monkeypatch):
    chunks = sources(3000)[:1]
    binding = EvidenceBindings(chunks)
    judges = [binding.output({"assigned_code": "2", "scope_checks": checks([chunks[0]["id"]])}) for _ in range(3)]
    for judge in judges:
        judge["raw_model_output"] = "LOCAL_AUDIT_ONLY"
    unchanged = deepcopy(judges)
    def respond(agent, prompt):
        assert prompt.count(chunks[0]["content"]) == 1
        assert "LOCAL_AUDIT_ONLY" not in prompt
        return {"final_code": "2", "scope_checks": checks(supplied(prompt)),
            "citations": [{"chunk_id": "E1", "role": "support"}],
            "evidence_groups": [{"sufficient": True, "support_mode": "any_one", "chunk_ids": ["E1"],
                "direct_chunk_ids": ["E1"], "reasoning": "The mandatory rule directly protects consumers."}]}
    chat, _ = install_chat(monkeypatch, respond)
    agent = make_agent(ResultAgent, chat, 196608)
    output = agent.aggregate(task().question, judges, {"chunks": chunks}, task())
    assert judges == unchanged and output["assigned_code"] == "2" and output["code_validated"]


def test_oversized_judge_reads_every_unchanged_candidate_in_bounded_packets(monkeypatch):
    chunks = sources(24000)
    original = deepcopy(chunks)
    seen = []
    def respond(agent, prompt):
        ids = supplied(prompt)
        seen.extend(ids)
        return {"assigned_code": "2", "scope_checks": checks(ids)}
    chat, _ = install_chat(monkeypatch, respond)
    agent = make_agent(JudgeAgent, chat, 65000)
    output = agent.evaluate(task().question, {"chunks": chunks}, {}, task())
    assert chunks == original and set(seen) == {c["id"] for c in chunks}
    assert output["assigned_code"] is None and len(output["batch_assessments"]) >= 2
    assert output["assessed_chunk_ids"] == [c["id"] for c in chunks]


def test_staged_result_reads_all_candidates_and_rereads_cross_packet_dependencies(monkeypatch):
    chunks = sources(24000)
    first, _, last = [c["id"] for c in chunks]
    source_seen, final_prompts = [], []
    def respond(agent, prompt):
        ids = supplied(prompt)
        if prompt.startswith("STAGED ORIGINAL READING"):
            source_seen.extend(ids)
            selected = [cid for cid in ids if cid in {first, last}]
            return {"assessments": [{"chunk_id": cid, "reasoning": "Read the full original and retain necessary qualifications."} for cid in ids],
                "selected_chunk_ids": selected, "required_chunk_ids": [last] if first in ids else [],
                "unresolved_issues": ["External application question still needs review."]}
        final_prompts.append(prompt)
        assert set(ids) == {first, last}
        assert chunks[0]["content"] in prompt and chunks[2]["content"] in prompt
        return {"final_code": "2", "review_required": True,
            "review_reasons": ["External application question still needs review."],
            "scope_checks": checks(ids), "citations": [{"chunk_id": first, "role": "support"}],
            "evidence_groups": [{"sufficient": True, "support_mode": "any_one", "chunk_ids": [first],
                "direct_chunk_ids": [first], "reasoning": "This original independently requires consumer protection."}]}
    chat, _ = install_chat(monkeypatch, respond)
    agent = make_agent(ResultAgent, chat, 80000)
    output = agent.aggregate(task().question, [], {"chunks": chunks}, task())
    assert set(source_seen) == {c["id"] for c in chunks} and len(final_prompts) == 1
    assert output["assigned_code"] == "2" and output["review_required"]
    assert set(output["staged_input_review"]["reread_chunk_ids"]) == {first, last}
    assert output["staged_input_review"]["all_read_chunk_ids"] == [c["id"] for c in chunks]


def test_partial_packet_receipt_cannot_certify_a_whole_chapter_negative():
    chunks = sources()
    snapshot = {"scopes": [{"scope_id": "chapter", "complete": True, "covered_chunk_ids": [c["id"] for c in chunks]}]}
    reduced = restricted_coverage(snapshot, chunks[:1])
    assert not reduced["scopes"][0]["complete"]
    assert snapshot["scopes"][0]["complete"]


def test_a_single_oversized_original_is_not_truncated_or_silently_skipped():
    chunks = sources(200)[:1]
    with pytest.raises(ContextBudgetExceeded, match="single original"):
        partition_originals(chunks, lambda packet: False)


@pytest.mark.parametrize("invented", [False, True])
def test_staged_selection_cannot_invent_sources_or_turn_no_selection_into_zero(monkeypatch, invented):
    chunks = sources(24000)
    unchanged = deepcopy(chunks)
    def respond(agent, prompt):
        assert prompt.startswith("STAGED ORIGINAL READING")
        return {"assessments": [{"chunk_id": cid, "reasoning": "No independently sufficient basis in this packet."}
                                for cid in supplied(prompt)],
            "selected_chunk_ids": [], "required_chunk_ids": ["fabricated-source"] if invented else [],
            "unresolved_issues": ["The required provision was not located."]}
    chat, _ = install_chat(monkeypatch, respond)
    agent = make_agent(ResultAgent, chat, 80000)
    result = agent.aggregate(task().question, [], {"chunks": chunks}, task())
    assert chunks == unchanged and result["assigned_code"] is None and result["review_required"]
    assert result["review_kind"] == "input_budget" and result["staged_input_review"]["reader_calls"]
