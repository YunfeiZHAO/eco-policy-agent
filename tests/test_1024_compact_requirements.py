"""Compact reports preserve source selection, material limits and final verification."""
from collections import Counter
from copy import deepcopy
import json

import pytest

from schema_to_workforce.agents import agents as module, multi_agent_workflow as workflow
from schema_to_workforce.agents.agents import RelevanceAgent, ResultAgent
from schema_to_workforce.rag.compact_requirements import REQUIREMENTS_VERSION
from schema_to_workforce.rag.evidence_bindings import format_model_evidence
from schema_to_workforce.rag.evidence_context import EvidenceContext
from test_1022_output_gaps import fixture, install
from test_1022_result_only_basis import fixture as pipeline_case, install as pipeline_install, checks


def relevance(monkeypatch, payload):
    chunks, task = fixture()
    calls, created, _ = install(monkeypatch, payload)
    agent = RelevanceAgent.__new__(RelevanceAgent)
    agent.model, agent._scoring_prompt = object(), None
    agent.max_retries, agent.retrieve_fn = 1, None
    result = agent.evaluate_with_retrieval(task.question, task.explanation, chunks[:1], {"top_k": 5})
    return result, calls, created, chunks


def result_payload():
    return {"final_code": "2", "synthesis_reasoning": "The mandatory consumer-protection law answers the question.",
        "citations": [{"chunk_id": "E1", "role": "support"}],
        "scope_checks": [{"chunk_id": "E1", "status": "applies",
            "reasoning": "The operative obligation covers electronic-commerce consumers.", "references": []}],
        "evidence_groups": [{"sufficient": True, "support_mode": "any_one", "chunk_ids": ["E1"],
            "direct_chunk_ids": ["E1"], "reasoning": "This Article imposes the required protection."}],
        "review_gaps": []}


@pytest.mark.parametrize("status", ["sufficient", "needs_context"])
def test_compact_relevance_is_complete_without_score_scope_or_duplicate_gap(monkeypatch, status):
    payload = {"context_status": status, "reasoning": "Relevant operative consumer-protection provision.",
        "context_requests": []}
    if status == "needs_context":
        payload["context_requests"] = [{"chunk_id": "E1", "request_type": "continuation",
            "reason": "The rest of this Article is needed to establish its transaction coverage."}]
    output, calls, created, chunks = relevance(monkeypatch, payload)
    item = output["chunks"][0]
    assert len(calls) == 1 and not item["delivery_gaps"]
    assert output["best_chunks"][0]["content"] == chunks[0]["content"]
    assert item["score"] is None and item["scope_check"] is None
    assert not item["missing_evidence"]
    assert "NEGATIVE CODING AND MATERIAL-GAP RULES" not in created[0].system_message.content
    assert "MANDATORY LOCATION AND SCOPE CHECK" not in created[0].system_message.content
    assert "no separate scope report" in calls[0]
    if status == "needs_context":
        assert output["scope_requests"][0]["reason"] == payload["context_requests"][0]["reason"]


@pytest.mark.parametrize("reason,excluded", [("This is unrelated to electronic commerce.", True), ("", False)])
def test_irrelevance_still_needs_an_explicit_model_reason(monkeypatch, reason, excluded):
    output, calls, _, _ = relevance(monkeypatch,
        {"context_status": "irrelevant", "reasoning": reason, "context_requests": []})
    assert bool(output["excluded_evidence_audit"]) is excluded
    assert bool(output["best_chunks"]) is not excluded
    assert len(calls) == 1


def test_legacy_fabricated_location_is_still_reported(monkeypatch):
    output, _, _, _ = relevance(monkeypatch, {"context_status": "sufficient", "reasoning": "Useful provision.",
        "context_requests": [], "scope_check": {"chunk_id": "E1", "location_node_ids": ["fabricated"]}})
    assert output["chunks"][0]["scope_validation_errors"]
    assert output["best_chunks"]  # A delivery issue is not a substantive irrelevance judgment.


def test_unused_original_needs_no_report_but_is_still_read(monkeypatch):
    chunks, task = fixture()
    payload = result_payload()
    calls, created, verifiers = install(monkeypatch, payload)
    output = ResultAgent("fixture").aggregate(task.question, [], {"chunks": chunks}, task)
    assert output["result_delivery_validation"] == "passed" and output["code_validated"]
    assert output["assigned_code"] == "2" and len(output["scope_checks"]) == 1
    assert len(calls) == 1 and len(verifiers) == 1
    assert all(c["content"] in calls[0] for c in chunks)
    assert output["final_answer"] == output["code_explanation"] == payload["synthesis_reasoning"]
    assert "key_supporting_evidence" not in json.loads(output["raw_model_output"])
    assert output["requirements_version"] == REQUIREMENTS_VERSION
    assert ResultAgent.OUTPUT_CONTRACT not in created[0].system_message.content
    assert calls[0].count(ResultAgent.OUTPUT_CONTRACT) == 1


def test_selected_exception_still_requires_its_own_applicability(monkeypatch):
    chunks, task = fixture()
    payload = result_payload()
    payload["citations"].append({"chunk_id": "E2", "role": "context"})
    calls, _, _ = install(monkeypatch, payload)
    output = ResultAgent("fixture").aggregate(task.question, [], {"chunks": chunks}, task)
    assert output["scope_validation_errors"]  # Audit retained; semantic reviewer decides its significance.
    assert output["result_delivery_validation"] == "failed" and len(calls) == 1


def test_material_unresolved_reference_is_not_waived(monkeypatch):
    chunks, task = fixture()
    chunks[0]["metadata"]["scope_references"] = [{"reference_id": "required-ref", "expression": "Article 9",
        "required": True, "status": "unresolved", "target_node_id": None}]
    calls, _, _ = install(monkeypatch, result_payload())
    output = ResultAgent("fixture").aggregate(task.question, [], {"chunks": chunks}, task)
    assert any("Article 9" in error for error in output["scope_validation_errors"])
    assert output["assigned_code"] == "2" and len(calls) == 1


def test_zero_does_not_require_legacy_full_scope_examination(monkeypatch):
    chunks, task = fixture()
    payload = result_payload()
    payload["final_code"] = "0"
    calls, _, _ = install(monkeypatch, payload)
    output = ResultAgent("fixture").aggregate(task.question, [], {"chunks": chunks}, task)
    errors = output["result_delivery_attempts"][0]["validation_errors"]
    assert not any(e["kind"] == "missing_negative_assessment" for e in errors)
    assert not output.get("absence_verified") and output["assigned_code"] == "0" and len(calls) == 1


def test_complete_pipeline_keeps_same_call_roles_with_compact_relevance_and_result(monkeypatch):
    outline, chunks, task = pipeline_case(6)
    def reply(role, prompt):
        if role == "Input Decomposer":
            return task.model_dump()
        if role == "Relevance Evaluator":
            return {"context_status": "sufficient", "reasoning": "Relevant consumer-protection rule.", "context_requests": []}
        if role.startswith("Judge Agent"):
            return {"assigned_code": "2", "reasoning": "The operative law is mandatory.", "scope_checks": checks(6)}
        if role == "Result Aggregator":
            assert all(c["content"] in prompt for c in chunks)
            return result_payload()
        assert role == "Result Reasoning Reviewer"
        return {"status": "no_concern", "reason": "The supplied operative text imposes consumer-protection laws.",
            "claims": [{"claim": "Consumer protection is mandatory.", "why_supports": "Shall maintain creates an obligation.",
                "sources": [{"chunk_id": "E1", "use_source_text": True}]}],
            "missing_key_facts": [], "external_assumptions": [], "absence_scope_ids": []}
    calls, _ = pipeline_install(monkeypatch, reply)
    class Context(EvidenceContext):
        def _outline(self, source):
            return outline
        def _health(self, source):
            return {"checked": True, "page_count": 1, "suspect_pages": []}
        def search(self, *args, **kwargs):
            return []
    class Rag:
        indexed_docs = []
        def set_hybrid_alpha(self, value):
            pass
        def query(self, *args, **kwargs):
            return deepcopy(chunks)
    monkeypatch.setattr(workflow, "EvidenceContext", Context)
    result = workflow.MultiAgentPipeline(Rag()).run_pipeline(task.question, global_model="fixture")
    assert result["success"] and result["assigned_code"] == "2" and result["code_validated"]
    assert result["confidence"] is None  # Optional display fields are not fabricated.
    assert Counter(c["role"] for c in calls) == {"Input Decomposer": 1, "Relevance Evaluator": 6,
        "Judge Agent (accuracy)": 1, "Judge Agent (compliance)": 1, "Judge Agent (completeness)": 1,
        "Result Aggregator": 1, "Result Reasoning Reviewer": 1}
    assert result["stages"]["relevance"]["output"]["retrieval_summary"]["search_rounds"] == 3
