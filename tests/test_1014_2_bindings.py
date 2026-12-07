"""Behavior checks: source facts are attached, judgments are never invented."""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from schema_to_workforce.agents import agents as module
from schema_to_workforce.agents.agents import CodingOption, DecomposeResult, JudgeAgent, RelevanceAgent, ResultAgent
from schema_to_workforce.rag.evidence_bindings import EvidenceBindings, format_model_evidence
from schema_to_workforce.rag.evidence_context import EvidenceContext, validate_evidence_groups
from schema_to_workforce.rag.evidence_scope import check_scope
from schema_to_workforce.utils.treaty_structure import parse_pages


def source_chunks():
    outline = parse_pages(["CHAPTER 8\nElectronic Commerce\nARTICLE 70\nScope\n"
        "This Chapter applies to measures affecting electronic commerce.\n"
        "ARTICLE 71\nGeneral Provisions\nIn the event of any inconsistency between this Chapter "
        "and Chapter 11, Chapter 11 shall prevail.\nARTICLE 82\nCooperation\n"
        "The Parties shall endeavour to share experiences on intellectual property in electronic commerce.\n"
        "CHAPTER 11\nIntellectual Property\nARTICLE 105\nScope\n"
        "This Chapter applies to intellectual property rights."], "binding-fixture.pdf")
    ctx = EvidenceContext()
    ctx._outline = lambda source: tuple(outline)
    return [ctx._as_chunk(next(s for s in outline if s.kind == "ARTICLE" and s.number == number))
            for number in ("71", "82")]


def explanation(bindings, selector, status="applies"):
    cid = bindings.resolve(selector)
    return {"chunk_id": selector, "status": status,
        "reasoning": "The operative provision inside Electronic Commerce establishes its relationship with intellectual property.",
        "references": [{"reference_id": label,
            "reasoning": "The source-resolved chapter reference identifies the applicable side of the priority rule."}
            for label, ref in bindings.reference_selectors[cid].items() if ref.get("required")]}


def selected_group(bindings, selectors, mode="any_one"):
    return {"sufficient": True, "support_mode": mode,
        "chunk_ids": selectors, "direct_chunk_ids": [selectors[0]],
        "reasoning": "The selected original operative rule answers the question in its verified scope.",
        "scope_checks": [explanation(bindings, selector) for selector in selectors],
        "connections": []}


def test_mechanical_fields_and_original_spacing_are_attached_without_mutating_sources():
    chunks = source_chunks()
    chunks[0]["content"] += "\nPDF  spacing remains unchanged."
    unchanged = deepcopy(chunks)
    bindings = EvidenceBindings(chunks)
    selected = selected_group(bindings, ["E1"])
    assert "quotes" not in selected
    assert "location_node_ids" not in selected["scope_checks"][0]
    assert "target_node_id" not in selected["scope_checks"][0]["references"][0]
    bound = bindings.output({"evidence_groups": [selected]})
    accepted, errors = validate_evidence_groups(bound, chunks)
    assert accepted and not errors
    scope = accepted[0]["scope_checks"][0]
    assert scope["chunk_id"] == chunks[0]["id"]
    assert scope["location_node_ids"] == [n["node_id"] for n in chunks[0]["metadata"]["hierarchy"]]
    assert scope["references"][0]["target_node_id"] == chunks[0]["metadata"]["scope_references"][0]["target_node_id"]
    assert accepted[0]["quotes"][0]["quote"] == chunks[0]["content"]
    assert scope["reasoning"] == selected["scope_checks"][0]["reasoning"]
    assert chunks == unchanged


@pytest.mark.parametrize("reason", [None, "", "  ", {}, 1])
def test_program_cannot_create_a_missing_scope_explanation(reason):
    chunks = source_chunks()
    bindings = EvidenceBindings(chunks)
    group = selected_group(bindings, ["E1"])
    group["scope_checks"][0]["reasoning"] = reason
    bound = bindings.output({"evidence_groups": [group]})
    accepted, errors = validate_evidence_groups(bound, chunks)
    assert not accepted and any("没有解释" in error for error in errors)


@pytest.mark.parametrize("mutation", ["missing_reference", "empty_reference_reason", "wrong_location", "wrong_target", "invented_quote", "unresolved", "not_applicable"])
def test_fact_binding_never_bypasses_semantic_scope_or_contradiction_checks(mutation):
    chunks = source_chunks()
    bindings = EvidenceBindings(chunks)
    group = selected_group(bindings, ["E1"])
    check = group["scope_checks"][0]
    if mutation == "missing_reference":
        check["references"] = check["references"][1:]
    elif mutation == "empty_reference_reason":
        check["references"][0]["reasoning"] = None
    elif mutation == "wrong_location":
        check["location_node_ids"] = ["invented-location"]
    elif mutation == "wrong_target":
        check["references"][0]["target_node_id"] = "invented-chapter"
    elif mutation == "invented_quote":
        check["basis_quote"] = "The Parties shall abolish all IP rules."
    else:
        check["status"] = mutation
    bound = bindings.output({"evidence_groups": [group]})
    assert not validate_evidence_groups(bound, chunks)[0]
    assert bound["evidence_groups"][0]["scope_checks"][0].get("status") == check["status"]


@pytest.mark.parametrize("unknown", ["E99", "invented-source", {"id": "E1"}, None])
def test_unknown_or_malformed_evidence_selection_is_not_guessed(unknown):
    chunks = source_chunks()
    bound = EvidenceBindings(chunks).output({"evidence_groups": [{
        "sufficient": True, "chunk_ids": [unknown], "direct_chunk_ids": [unknown]}]})
    assert not validate_evidence_groups(bound, chunks)[0]


def test_necessary_combination_gets_both_sources_but_still_requires_a_relationship():
    chunks = source_chunks()
    bindings = EvidenceBindings(chunks)
    group = selected_group(bindings, ["E1", "E2"], "combined")
    group["connections"] = [{"from_id": "E1", "to_id": "E2", "quote_chunk_id": "E1",
                             "relationship": "The priority rule applies from the same e-commerce chapter as the cooperation provision."}]
    accepted, errors = validate_evidence_groups(bindings.output({"evidence_groups": [group]}), chunks)
    assert accepted and not errors and len(accepted[0]["quotes"]) == 2
    assert accepted[0]["connections"][0]["quote"] == chunks[0]["content"]
    group["connections"][0]["relationship"] = ""
    assert not validate_evidence_groups(bindings.output({"evidence_groups": [group]}), chunks)[0]


def test_reference_request_aliases_bind_to_the_actual_source_reference():
    chunks = source_chunks()
    bindings = EvidenceBindings(chunks)
    bound = bindings.output({"scope_requests": [{"chunk_id": "E1", "reference_id": "R1", "reason": "Need its scope article."}]})
    reference = chunks[0]["metadata"]["scope_references"][0]
    request = bound["scope_requests"][0]
    assert request["chunk_id"] == chunks[0]["id"]
    assert request["reference_id"] == reference["reference_id"]
    assert request["target_node_id"] == reference["target_node_id"]


def test_invented_reference_cannot_pass_even_when_source_has_no_required_references():
    chunks = source_chunks()
    bindings = EvidenceBindings(chunks)
    group = selected_group(bindings, ["E2"])
    group["scope_checks"][0]["references"] = [{"reference_id": "R999",
        "reasoning": "This invented reference would falsely claim a relationship."}]
    accepted, errors = validate_evidence_groups(bindings.output({"evidence_groups": [group]}), chunks)
    assert not accepted and any("已知引用" in error for error in errors)


def test_single_passage_scorer_forwards_missing_explanation_without_reanswer(monkeypatch):
    chunk = source_chunks()[0]
    binding = EvidenceBindings([chunk])
    correct = explanation(binding, "E1")
    incomplete = deepcopy(correct)
    incomplete["references"][0]["reasoning"] = ""
    prompts = []
    responses = [incomplete, correct]
    class FakeChat:
        def __init__(self, **kwargs):
            pass
        def step(self, prompt):
            prompts.append(prompt)
            return SimpleNamespace(msg=SimpleNamespace(content=json.dumps({"score": 4, "scope_check": responses.pop(0)})))
    monkeypatch.setattr(module, "ChatAgent", FakeChat)
    evaluator = RelevanceAgent.__new__(RelevanceAgent)
    evaluator.model = object()
    evaluator._scoring_prompt = None
    result = evaluator._evaluate_chunk(0, "fixture", format_model_evidence([chunk]), "IP reconciliation?", "")
    assert len(prompts) == 1 and result["delivery_gaps"]
    assert check_scope(result["scope_check"], chunk)
    assert len(result["raw_model_attempts"]) == 1


def test_bundle_prompt_excludes_prior_scores_and_reasons_but_preserves_audit(monkeypatch):
    chunks = source_chunks()
    bindings = EvidenceBindings(chunks)
    seen = []
    class FakeChat:
        def __init__(self, system_message, model):
            seen.append(system_message.content)
        def step(self, prompt):
            seen.append(prompt)
            return SimpleNamespace(msg=SimpleNamespace(content=json.dumps({"evidence_groups": [selected_group(bindings, ["E1"])]})))
    monkeypatch.setattr(module, "ChatAgent", FakeChat)
    evaluator = RelevanceAgent.__new__(RelevanceAgent)
    evaluator.model = object()
    evaluator._scoring_prompt = None
    def negative(index, *args):
        return {"index": index, "score": 1, "judge_passed": False,
                "reasoning": "ANCHOR_POISON_do_not_accept_anything", "scope_check": explanation(EvidenceBindings([chunks[index]]), "E1")}
    evaluator._evaluate_chunk = negative
    evaluated = evaluator.evaluate("IP reconciliation?", chunks, "Could include non-impairment. Coded only if e-commerce is explicit.")
    assert evaluated["overall_sufficient"]
    assert "ANCHOR_POISON" not in "\n".join(seen)
    assert "coded only if" in "\n".join(seen)
    assert "not a mandatory list of phrases" in "\n".join(seen)
    assert evaluated["chunks"][0]["score"] == 1
    assert evaluated["chunks"][0]["reasoning"].startswith("ANCHOR_POISON")
    assert evaluated["chunks"][0]["retained_for_judges"]
    assert evaluated["bundle_input_policy"] == "original_passages_only_no_individual_judgments"


def test_judge_and_result_attach_physical_fields_and_citations(monkeypatch):
    chunks = source_chunks()[:1]
    binding = EvidenceBindings(chunks)
    task = DecomposeResult(question="IP reconciliation?", explanation="Could include non-impairment.", coding_scheme=[CodingOption(code="2", label="hard")])
    checks = [explanation(binding, "E1")]
    context = {"chunks": chunks, "relevance": {"evidence_groups": binding.output({"evidence_groups": [selected_group(binding, ["E1"])]})["evidence_groups"]}}
    judge = JudgeAgent.__new__(JudgeAgent)
    judge.judge_type = "accuracy"
    judge.prompt_template = "Custom judge {question}"
    judge.agent = SimpleNamespace(step=lambda p: SimpleNamespace(msg=SimpleNamespace(content=json.dumps({"assigned_code": "2", "scope_checks": checks}))))
    judged = judge.evaluate(task.question, context, {}, task)
    assert judged["scope_validation"] == "passed"
    assert judged["scope_checks"][0]["basis_quote"] == chunks[0]["content"]
    result = ResultAgent.__new__(ResultAgent)
    result.prompt_template = ResultAgent.DEFAULT_PROMPT
    payload = {"final_code": "2", "scope_checks": checks, "evidence_groups": [selected_group(binding, ["E1"])],
        "citations": [{"chunk_id": "E1", "role": "support"}]}
    result.agent = SimpleNamespace(step=lambda p: SimpleNamespace(msg=SimpleNamespace(content=json.dumps(payload))))
    final = result.aggregate(task.question, [judged], context, task)
    assert final["assigned_code"] == "2" and final["citation_validation"] == "passed"
    assert final["citations"][0]["quote"] == chunks[0]["content"]
    payload["scope_checks"][0]["references"][0]["reasoning"] = ""
    blocked = result.aggregate(task.question, [judged], context, task)
    assert blocked["assigned_code"] == "2" and blocked["result_delivery_validation"] == "failed"
    assert blocked["delivery_gaps"]  # Missing repeated explanation stays in audit; it does not veto Result.


def test_program_does_not_choose_a_citation_role_for_the_model():
    chunk = source_chunks()[0]
    citation = EvidenceBindings([chunk]).output({"citations": [{"chunk_id": "E1"}]})["citations"][0]
    assert citation["binding_error"] and "role" not in citation
