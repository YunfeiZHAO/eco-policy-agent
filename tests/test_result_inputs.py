"""Final coding never receives or inherits retrieval's proposed interpretation."""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from schema_to_workforce.agents import agents as module
from schema_to_workforce.agents.agents import CodingOption, DecomposeResult, ResultAgent
from schema_to_workforce.rag.evidence_context import EvidenceContext
from schema_to_workforce.rag.result_inputs import result_context, result_judge_handoff
from schema_to_workforce.utils.treaty_structure import parse_pages


def case():
    text = ("CHAPTER 14\nDIGITAL ECONOMY\nARTICLE 5\nCustoms Duties\n"
        "1. Neither Party shall impose customs duties on electronic transmissions.\n"
        "2. For greater certainty, paragraph 1 shall not preclude a Party from imposing "
        "internal taxes, fees or other charges on content transmitted electronically, "
        "provided that such taxes, fees or charges are imposed in a manner consistent with this Agreement.\n"
        "ARTICLE 6\nScope\nThe Parties distinguish internal charges from customs duties.\n"
        "ARTICLE 7\nUnexamined Topic\nUNEXAMINED_ORIGINAL_SHOULD_NOT_BE_SENT.")
    ctx = EvidenceContext()
    chunks = [ctx._as_chunk(s) for s in parse_pages([text], "fees.pdf") if s.kind == "ARTICLE"]
    task = DecomposeResult(
        question="Does the provision prohibiting the imposition of customs duties on electronic transmissions mention the non-imposition of ‘fees or other charges’ in addition to customs duties?",
        explanation="Coded only if customs-related ‘fees or other charges’ are explicitly mentioned. A Party shall not impose a customs duty, fee, or charge.",
        coding_scheme=[CodingOption(code="0", label="no"), CodingOption(code="1", label="yes")])
    checks = [{"chunk_id": c["id"], "status": "applies",
        "reasoning": "Read the original permission and the distinction between charges.", "references": []}
        for c in chunks[:2]]
    judges = [{"agent": "strict", "assigned_code": "0", "answer": "no",
        "reasoning": "JUDGE_NEGATIVE_REASON: permission to impose is not non-imposition.",
        "scope_checks": checks}, {"agent": "contextual", "assigned_code": "1", "answer": "yes",
        "reasoning": "JUDGE_POSITIVE_REASON: the words are present.", "scope_checks": checks[:1]}]
    context = {"chunks": chunks, "relevance": {"overall_sufficient": True,
        "evidence_groups": [{"sufficient": True, "support_mode": "any_one",
            "chunk_ids": [chunks[0]["id"]], "direct_chunk_ids": [chunks[0]["id"]],
            "reasoning": "RELEVANCE_POISON: terms present therefore code 1."}]},
        "resolver": {"reasoning": "RESOLVER_POISON"},
        "context_retrieval": {"missing_evidence": ["RETRIEVAL_POISON"]},
        "verification_coverage": {"scopes": [{"scope_id": "all", "complete": True,
            "covered_chunk_ids": [c["id"] for c in chunks]}]}}
    judges[1]["basis_validation"] = {"reason": "OTHER_MODEL_VERDICT_POISON"}
    chunks[0]["evidence_role"] = "RELEVANCE_ROLE_POISON"
    return context, task, judges, checks


def run(monkeypatch, context, task, judges, payload, template=None):
    calls = []
    def step(prompt):
        calls.append(prompt)
        return SimpleNamespace(msg=SimpleNamespace(content=json.dumps(payload)))
    monkeypatch.setattr(module, "_assess_coding_basis", lambda *a, **kw: {
        "status": "trusted", "reason": "Controlled primary-rule fixture.", "proofs": []})
    agent = ResultAgent.__new__(ResultAgent)
    agent.prompt_template = template or ResultAgent.DEFAULT_PROMPT
    agent.agent = SimpleNamespace(step=step)
    return agent.aggregate("SHORTENED QUERY MUST NOT REPLACE THE TASK", judges, context, task), calls


@pytest.mark.parametrize("custom", [False, True])
def test_result_gets_exact_task_judge_positions_and_originals_without_upstream_opinions(monkeypatch, custom):
    context, task, judges, checks = case()
    before = deepcopy((context, judges))
    payload = {"final_code": None, "scope_checks": checks, "citations": [],
        "review_gaps": [{"missing_material": "Unresolved interpretation",
            "why_material": "The two positions answer different legal questions.",
            "affected_chunk_ids": [context["chunks"][0]["id"]]}]}
    output, calls = run(monkeypatch, context, task, judges, payload,
        "Custom formatting without any input slots." if custom else None)
    for prompt in calls:
        original = prompt.split("COMPLETE ORIGINAL TASK (authoritative; do not shorten or reinterpret):\n")[1].splitlines()[0]
        assert json.loads(original) == task.model_dump()
        assert "JUDGE_NEGATIVE_REASON" in prompt and "JUDGE_POSITIVE_REASON" in prompt
        assert "RELEVANCE_POISON" not in prompt and "RESOLVER_POISON" not in prompt
        assert "RETRIEVAL_POISON" not in prompt and "OTHER_MODEL_VERDICT_POISON" not in prompt
        assert "RELEVANCE_ROLE_POISON" not in prompt
        assert "UNEXAMINED_ORIGINAL_SHOULD_NOT_BE_SENT" not in prompt
        assert "SHORTENED QUERY MUST NOT REPLACE THE TASK" not in prompt
        assert all(c["content"] in prompt for c in context["chunks"][:2])
        assert "negation, an operative action, actor, object, scope, condition or exception" in prompt
    assert (context, judges) == before
    assert output["result_input_audit"]["relevance_assessments_forwarded"] is False
    assert output["result_input_audit"]["original_chunk_ids"] == [c["id"] for c in context["chunks"][:2]]


def test_relevance_group_cannot_approve_result_or_reappear_in_repairs(monkeypatch):
    context, task, _, checks = case()
    payload = {"final_code": "1", "scope_checks": checks,
        "citations": [{"chunk_id": context["chunks"][0]["id"], "role": "support"}],
        "evidence_groups": []}
    output, calls = run(monkeypatch, context, task, [], payload)
    assert len(calls) == 1 and output["result_delivery_validation"] == "failed"
    assert output["assigned_code"] == "1"  # Delivery report does not veto Result.
    assert any(e["kind"] == "missing_support_selection" for e in output["result_delivery_attempts"][0]["validation_errors"])
    assert all("RELEVANCE_POISON" not in prompt for prompt in calls)
    assert output["delivery_gaps"]


def test_result_can_select_negative_code_against_positive_relevance(monkeypatch):
    context, task, judges, checks = case()
    cid = context["chunks"][0]["id"]
    # This test isolates delivery. The model's semantic verdict is controlled;
    # it is not a claim that a live model will always judge the clause correctly.
    payload = {"final_code": "0", "scope_checks": checks,
        "citations": [{"chunk_id": cid, "role": "support"}],
        "evidence_groups": [{"sufficient": True, "support_mode": "any_one",
            "chunk_ids": [cid], "direct_chunk_ids": [cid],
            "reasoning": "The clause preserves permission; the requested non-imposition is not established."}],
        "negative_assessment": {"basis": "explicit_negative", "scope_reason": "The complete duty provision.",
            "reasoning": "Paragraph 2 preserves imposing fees rather than prohibiting them.",
            "checked_chunk_ids": [cid], "checked_expressions": ["shall not preclude", "fees"], "material_gaps": []}}
    output, calls = run(monkeypatch, context, task, judges[:1], payload)
    assert len(calls) == 1 and output["assigned_code"] == "0"
    assert output["result_delivery_validation"] == "passed" and output["code_validated"]


def test_nested_judge_readings_keep_counterevidence_and_cannot_certify_unread_scope():
    context, _, judges, _ = case()
    packet = {"assigned_code": None, "batch_assessments": judges}
    clean = result_context(context, [packet])
    assert "relevance" not in clean and "context_retrieval" not in clean and "resolver" not in clean
    assert not clean["verification_coverage"]["scopes"][0]["complete"]
    assert context["verification_coverage"]["scopes"][0]["complete"]
    assert "OTHER_MODEL_VERDICT_POISON" not in json.dumps(result_judge_handoff(packet, clean["chunks"]))
