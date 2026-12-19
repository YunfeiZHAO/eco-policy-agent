"""Real pipeline, controlled model replies: only final Result verifies basis."""
from collections import Counter
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from schema_to_workforce.agents import agents as module, multi_agent_workflow as workflow
from schema_to_workforce.agents.agents import CodingOption, DecomposeResult, JudgeAgent
from schema_to_workforce.rag.coding_basis import VERIFICATION_POLICY
from schema_to_workforce.rag.evidence_context import EvidenceContext
from schema_to_workforce.rag.result_inputs import result_judge_handoff
from schema_to_workforce.utils.treaty_structure import parse_pages


def fixture(count=1, size=0):
    outline = tuple(parse_pages(["CHAPTER 8\nDigital Trade\n" + "\n".join(
        f"ARTICLE {i}\nRule {i}\nEach Party shall maintain consumer protection laws for electronic commerce. "
        + chr(64 + i) * size for i in range(1, count + 1))], "final-basis.pdf"))
    ctx = EvidenceContext(["final-basis.pdf"])
    ctx._outline = lambda _: outline
    chunks = [ctx._as_chunk(s) for s in outline if s.kind == "ARTICLE"]
    task = DecomposeResult(question="Does the agreement require consumer protection laws?",
        explanation="Read the operative obligation and any qualifications.",
        coding_scheme=[CodingOption(code="0", label="no"), CodingOption(code="1", label="soft"), CodingOption(code="2", label="hard")])
    return outline, chunks, task


def checks(count):
    return [{"chunk_id": f"E{i}", "status": "applies", "reasoning": "The source directly addresses consumer protection.",
             "references": []} for i in range(1, count + 1)]


def install(monkeypatch, reply):
    calls = []
    model = SimpleNamespace(evidence_input_budget=196608)
    class Chat:
        def __init__(self, system_message, model, **kwargs):
            self.system_message, self.model = system_message, model
        def step(self, prompt):
            role = self.system_message.role_name
            calls.append({"role": role, "prompt": str(prompt)})
            value = reply(role, str(prompt))
            return SimpleNamespace(msg=SimpleNamespace(content=value if isinstance(value, str) else json.dumps(value)))
    monkeypatch.setattr(module, "create_model", lambda *a, **kw: model)
    monkeypatch.setattr(module, "_source_agent", lambda **kw: Chat(**kw))
    return calls, model


@pytest.mark.parametrize("kind", ["accuracy", "compliance", "completeness"])
def test_each_judge_keeps_its_opinion_without_verifier_or_self_certification(monkeypatch, kind):
    _, chunks, task = fixture()
    payload = {"assigned_code": "2", "reasoning": "JUDGE_OWN_REASON", "scope_checks": checks(1),
        "basis_validation": {"status": "supported", "reason": "MODEL_CLAIMED_VERIFICATION"}, "code_validated": True}
    def reply(role, prompt):
        assert role.startswith("Judge Agent")
        return payload
    calls, _ = install(monkeypatch, reply)
    output = JudgeAgent(kind, "fixture").evaluate(task.question, {"chunks": chunks}, {}, task)
    assert len(calls) == 1 and output["assigned_code"] == "2"
    assert output["reasoning"] == "JUDGE_OWN_REASON"
    assert not output["code_validated"] and not output["code_withheld"]
    assert output["basis_verification"] == "not_run" and "basis_validation" not in output
    assert "MODEL_CLAIMED_VERIFICATION" in output["raw_model_output"]
    handoff = result_judge_handoff(output, chunks)
    assert handoff["assigned_code"] == "2" and handoff["reasoning"] == output["reasoning"]
    assert "basis_validation" not in handoff


def test_judge_local_quote_and_location_checks_still_record_errors_without_reanswering(monkeypatch):
    _, chunks, task = fixture()
    bad = checks(1)
    bad[0].update(basis_quote="Fabricated original text", location_node_ids=["wrong-node"])
    calls, _ = install(monkeypatch, lambda role, prompt: {"assigned_code": "2", "scope_checks": bad})
    output = JudgeAgent("accuracy", "fixture").evaluate(task.question, {"chunks": chunks}, {}, task)
    assert len(calls) == 1 and output["assigned_code"] == "2"
    assert output["scope_validation"] == "failed" and output["delivery_gaps"]
    assert "review_required" not in output and output["basis_verification"] == "not_run"
    assert output["scope_validation_errors"] and output["delivery_gaps"]


def test_unparsed_judge_reply_is_preserved_without_a_verifier_call(monkeypatch):
    _, chunks, task = fixture()
    calls, _ = install(monkeypatch, lambda role, prompt: "Unparsed judgment: source scope remains unclear.")
    output = JudgeAgent("accuracy", "fixture").evaluate(task.question, {"chunks": chunks}, {}, task)
    assert len(calls) == 1 and output["unparsed_reply"] == output["raw_model_output"]
    assert output["delivery_gaps"] and output["basis_verification"] == "not_run"


def test_judge_packets_do_not_start_per_packet_basis_checks(monkeypatch):
    _, chunks, task = fixture(3, size=24000)
    calls, model = install(monkeypatch, lambda role, prompt: {"assigned_code": "2", "scope_checks": checks(1)})
    model.evidence_input_budget = 65000
    output = JudgeAgent("accuracy", "fixture").evaluate(task.question, {"chunks": chunks}, {}, task)
    assert len(output["batch_assessments"]) >= 2
    assert len(calls) == len(output["batch_assessments"])
    assert all(call["role"].startswith("Judge Agent") for call in calls)
    assert output["basis_verification"] == "not_run" and not output["code_validated"]
    assert set(output["assessed_chunk_ids"]) == {c["id"] for c in chunks}


def pipeline_fixture(monkeypatch, final_code="2", verdict="supported"):
    """Return actual step() counts through the complete production pipeline."""
    outline, chunks, task = fixture(6)
    received = []
    codes = {"accuracy": "2", "compliance": "1", "completeness": "0"}
    def reply(role, prompt):
        if role == "Input Decomposer":
            return task.model_dump()
        if role == "Relevance Evaluator":
            return {"score": 5, "context_status": "sufficient", "reasoning": "Useful original.",
                    "scope_check": checks(1)[0], "context_requests": []}
        if role.startswith("Judge Agent"):
            kind = next(k for k in codes if k in role)
            return {"assigned_code": codes[kind], "reasoning": f"JUDGE_REASON_{kind}", "scope_checks": checks(6)}
        if role == "Result Aggregator":
            assert all(f"JUDGE_REASON_{kind}" in prompt for kind in codes)
            assert all(f'"assigned_code":"{code}"' in prompt for code in codes.values())
            received.append(prompt)
            return {"final_code": final_code, "synthesis_reasoning": "The selected operative original supports this fixture decision.",
                "null_reason": "missing_required_material" if final_code is None else None, "scope_checks": checks(6),
                "citations": [{"chunk_id": "E1", "role": "support"}],
                "evidence_groups": [{"sufficient": True, "support_mode": "any_one", "chunk_ids": ["E1"],
                    "direct_chunk_ids": ["E1"], "reasoning": "The mandatory law requirement answers the question."}]}
        assert role == "Result Reasoning Reviewer"
        if verdict == "unsupported":
            return {"status": "concern", "reason": "Controlled unsupported final interpretation.",
                    "claims": [], "missing_key_facts": ["Required operative support."], "external_assumptions": []}
        return {"status": "no_concern", "reason": "The original imposes the stated obligation.",
            "claims": [{"claim": "Consumer protection laws are required.", "why_supports": "Shall maintain is mandatory.",
                "sources": [{"chunk_id": "E1", "use_source_text": True}]}],
            "missing_key_facts": [], "external_assumptions": [], "absence_scope_ids": []}
    calls, _ = install(monkeypatch, reply)
    class Context(EvidenceContext):
        def _outline(self, source):
            return outline
        def _health(self, source):
            return {"checked": True, "page_count": 1, "suspect_pages": []}
        def search(self, *args, **kw):
            return []
    class Rag:
        indexed_docs = []
        def set_hybrid_alpha(self, value):
            pass
        def query(self, *args, **kw):
            return deepcopy(chunks)
    monkeypatch.setattr(workflow, "EvidenceContext", Context)
    output = workflow.MultiAgentPipeline(Rag()).run_pipeline(task.question, global_model="fixture")
    assert output["success"], output.get("error")
    assert len(received) == 1
    return output, Counter(call["role"] for call in calls)


@pytest.mark.parametrize("verdict", ["supported", "unsupported"])
def test_complete_pipeline_calls_final_verifier_once_and_preserves_all_judge_positions(monkeypatch, verdict):
    output, calls = pipeline_fixture(monkeypatch, verdict=verdict)
    assert calls == {"Input Decomposer": 1, "Relevance Evaluator": 6, "Judge Agent (accuracy)": 1,
        "Judge Agent (compliance)": 1, "Judge Agent (completeness)": 1, "Result Aggregator": 1, "Result Reasoning Reviewer": 1}
    assert sum(calls.values()) == 12
    judges = output["stages"]["judges"]["output"]
    assert [j["assigned_code"] for j in judges] == ["2", "1", "0"]
    assert all(j["basis_verification"] == "not_run" and not j["code_validated"] for j in judges)
    assert output["basis_verification_policy"] == VERIFICATION_POLICY
    if verdict == "supported":
        assert output["assigned_code"] == "2" and output["post_review"]["status"] == "trusted"
    else:
        assert output["assigned_code"] == "2" and not output["code_withheld"]
        assert output["post_review"]["status"] == "needs_review"


def test_result_null_reason_is_also_audited_without_changing_null(monkeypatch):
    output, calls = pipeline_fixture(monkeypatch, final_code=None)
    assert calls["Result Reasoning Reviewer"] == 1 and sum(calls.values()) == 12
    assert output["assigned_code"] is None
