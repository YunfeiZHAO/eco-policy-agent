"""Result delivery repairs must preserve source and semantic validation."""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from schema_to_workforce.agents import agents as module
from schema_to_workforce.agents.agents import CodingOption, DecomposeResult, ResultAgent
from schema_to_workforce.rag.evidence_bindings import EvidenceBindings
from schema_to_workforce.rag.evidence_context import EvidenceContext
from schema_to_workforce.utils.context_budget import ContextBudgetExceeded
from schema_to_workforce.utils.treaty_structure import parse_pages

# Result reasoning in these fixtures is assumed; see conftest.assume_result_reasoning.
pytestmark = pytest.mark.assume_result_reasoning


def fixture(combined=False):
    outline = parse_pages(["CHAPTER 8\nElectronic Commerce\nARTICLE 70\nConsumer Protection\n"
        "Each Party shall maintain consumer protection laws for electronic commerce.\n"
        "ARTICLE 71\nCooperation\nThe Parties shall exchange information about consumer protection."], "result-fixture.pdf")
    source = EvidenceContext()
    chunks = [source._as_chunk(s) for s in outline if s.kind == "ARTICLE"]
    bindings = EvidenceBindings(chunks)
    ids = [c["id"] for c in chunks]
    groups = [{"chunk_ids": ids, "direct_chunk_ids": [ids[0]],
               "support_mode": "combined" if combined else "any_one"}]
    checks = [{"chunk_id": selector, "status": "applies",
               "reasoning": "The operative clause applies to consumer protection in electronic commerce.",
               "references": []} for selector in bindings.selectors]
    task = DecomposeResult(question="Consumer protection?", explanation="Code the actual obligation.",
        coding_scheme=[CodingOption(code=c, label=l) for c, l in
                       [("0", "no"), ("1", "soft"), ("2", "hard"), ("NA", "not applicable")]])
    return {"chunks": chunks, "relevance": {"evidence_groups": groups}}, task, checks


def with_support_selection(payload):
    """Citation fixtures supply Result's OWN group, never a Relevance fallback."""
    if isinstance(payload, dict) and payload.get("final_code", payload.get("assigned_code")) is not None:
        payload = deepcopy(payload)
        payload.setdefault("evidence_groups", [{"sufficient": True, "support_mode": "any_one",
            "chunk_ids": ["E1"], "direct_chunk_ids": ["E1"],
            "reasoning": "The original operative rule independently supports this fixture's code."}])
    return payload


def runner(responses, template=None):
    result = ResultAgent.__new__(ResultAgent)
    result.prompt_template = template or ResultAgent.DEFAULT_PROMPT
    prompts = []
    queue = iter(responses)

    def step(prompt):
        prompts.append(prompt)
        payload = with_support_selection(next(queue))
        if isinstance(payload, Exception):
            raise payload
        return SimpleNamespace(msg=SimpleNamespace(content=payload if isinstance(payload, str) else json.dumps(payload)))

    result.agent = SimpleNamespace(step=step)
    return result, prompts


@pytest.mark.parametrize("code", ["1", "2", "NA"])
def test_missing_citations_are_recorded_without_reanswering(code):
    context, task, checks = fixture()
    original = deepcopy(context)
    result, prompts = runner([{"final_code": code, "scope_checks": checks}])
    output = result.aggregate(task.question, [], context, task)
    assert output["assigned_code"] == output["final_code"] == str(code)
    assert len(prompts) == 1 and output["result_repair_count"] == 0
    assert output["review_required"] and not output["code_validated"]
    assert output["citations"] == [] and output["delivery_gaps"]
    assert any(g.get("validation_error", {}).get("kind") == "missing_citations" for g in output["delivery_gaps"])
    assert output["scope_checks"][0]["reasoning"] == checks[0]["reasoning"]
    assert context == original


def test_combined_group_missing_citation_is_recorded_without_selecting_it_for_model():
    context, task, checks = fixture(combined=True)
    first = {"final_code": "2", "scope_checks": checks,
        "evidence_groups": [{**context["relevance"]["evidence_groups"][0], "sufficient": True,
            "reasoning": "Both originals are necessary.",
            "connections": [{"from_id": "E1", "to_id": "E2", "quote_chunk_id": "E2",
                             "relationship": "Cooperation qualifies protection."}]}],
        "citations": [{"chunk_id": "E1", "role": "support"}]}
    result, prompts = runner([first])
    output = result.aggregate(task.question, [], context, task)
    assert output["assigned_code"] == "2" and output["result_repair_count"] == 0
    assert len(prompts) == 1 and len(output["citations"]) == 1
    assert output["result_delivery_validation"] == "failed"  # Selection omission is retained in the delivery audit.
    assert any(e["kind"] == "incomplete_coverage" for e in output["result_delivery_attempts"][0]["validation_errors"])


def test_independent_article_does_not_require_all_optional_context():
    context, task, checks = fixture()
    checks[1]["status"] = "not_applicable"
    result, prompts = runner([{"final_code": "2", "scope_checks": checks,
        "citations": [{"chunk_id": "E1", "role": "support"}]}])
    output = result.aggregate(task.question, [], context, task)
    assert output["assigned_code"] == "2" and len(prompts) == 1


@pytest.mark.parametrize("citation", [
    {"chunk_id": "E99", "role": "support"},
    {"chunk_id": "E1"},
    {"chunk_id": "E1", "role": "support", "quote": "Invented source quotation"},
    {"chunk_id": ["E1"], "role": "support"},
    "E1",
])
def test_invalid_citations_keep_the_code_and_mark_it_for_review(citation):
    context, task, checks = fixture()
    payload = {"final_code": "2", "scope_checks": checks, "citations": [citation]}
    result, prompts = runner([payload, payload, payload])
    output = result.aggregate(task.question, [], context, task)
    assert len(prompts) == 1 and output["result_repair_count"] == 0
    assert output["assigned_code"] == output["final_code"] == "2"
    assert output["coding_status"] == "coded" and output["review_required"]
    assert output["review_status"] in {"needs_review", "incomplete"} and not output["code_validated"]
    assert output["review_reasons"]
    assert output["delivery_gaps"] and output["unverified_citations"]
    assert output["model_proposed_code"] == "2" and output["citation_validation"] in {"needs_review", "incomplete"}
    assert output["citations"] == []


def test_role_is_required_for_actual_ids_too():
    context, task, checks = fixture()
    citation = {"chunk_id": context["chunks"][0]["id"]}
    first = {"final_code": "2", "scope_checks": checks, "citations": [citation]}
    result, _ = runner([first, {"citations": [{**citation, "role": "support"}]}])
    output = result.aggregate(task.question, [], context, task)
    assert output["result_repair_count"] == 0 and output["citation_validation"] == "incomplete"


def test_wrong_scope_cannot_be_repaired_by_merely_adding_citations():
    context, task, checks = fixture()
    checks[0]["location_node_ids"] = ["invented-location"]
    first = {"final_code": "2", "scope_checks": checks}
    repair = {"citations": [{"chunk_id": "E1", "role": "support"}]}
    result, _ = runner([first, repair, repair])
    output = result.aggregate(task.question, [], context, task)
    assert output["assigned_code"] == "2" and output["scope_validation_errors"]
    assert output["review_required"] and not output["code_validated"]


def test_model_can_withdraw_unsupported_code_without_synthetic_zero():
    context, task, checks = fixture()
    result, prompts = runner([{"final_code": None, "coding_status": "needs_review", "citations": [],
        "scope_checks": checks, "synthesis_reasoning": "The coverage clause is absent.",
        "review_gaps": [{"missing_material": "The coverage clause for protected consumer transactions is absent.",
            "why_material": "It determines whether the obligation covers the transactions in the question.",
            "affected_chunk_ids": ["E1"], "search_query": "consumer scope covered transactions"}]}])
    output = result.aggregate(task.question, [], context, task)
    assert output["assigned_code"] is None and output["final_code"] is None
    assert len(prompts) == 1 and output["result_repair_count"] == 0
    assert output["coding_status"] == "result_output_error"


def test_unused_second_reply_cannot_change_the_first_code():
    context, task, checks = fixture()
    result, prompts = runner([{"assigned_code": "1", "scope_checks": checks},
        {"final_code": "2", "citations": [{"chunk_id": "E1", "role": "support"}]}])
    output = result.aggregate(task.question, [], context, task)
    assert output["assigned_code"] == output["final_code"] == "1"
    assert len(prompts) == 1 and output["review_required"]
    assert [a["model_proposed_code"] for a in output["result_delivery_attempts"]] == ["1"]


@pytest.mark.parametrize("first", ["not valid JSON", [], {"scope_checks": [], "citations": []}])
def test_invalid_or_incomplete_json_is_retained_without_reanswering(first):
    context, task, checks = fixture()
    result, prompts = runner([first])
    output = result.aggregate(task.question, [], context, task)
    assert output["assigned_code"] is None and output["result_repair_count"] == 0
    assert len(prompts) == 1 and output["delivery_gaps"]
    assert output["review_required"] and not output["code_validated"]


@pytest.mark.parametrize("exc,kind", [(ContextBudgetExceeded("too large"), "input_budget"), (RuntimeError("service unavailable"), "model_call_error")])
def test_initial_call_failure_is_recorded_without_inventing_a_code(exc, kind):
    context, task, checks = fixture()
    result, prompts = runner([exc])
    output = result.aggregate(task.question, [], context, task)
    assert output["assigned_code"] is None and len(prompts) == 1
    assert output["review_kind"] == kind and output["review_required"]
    assert output["result_delivery_attempts"][0]["call_error"]["kind"] == kind


def test_saved_legacy_example_removed_and_custom_instructions_preserved():
    context, task, checks = fixture()
    template = 'Custom coding instruction {question}\n==================================================\nOUTPUT FORMAT\n==================================================\n{"final_code":"LEGACY_EXAMPLE"}'
    result, prompts = runner([{"final_code": "2", "scope_checks": checks,
        "citations": [{"chunk_id": "E1", "role": "support"}]}], template)
    output = result.aggregate(task.question, [], context, task)
    assert output["assigned_code"] == "2"
    assert "LEGACY_EXAMPLE" not in prompts[0]
    assert "Custom coding instruction" in prompts[0]
    assert prompts[0].count(ResultAgent.OUTPUT_CONTRACT) == 1


def test_real_result_session_is_not_repeated_for_missing_fields(monkeypatch):
    context, task, checks = fixture()
    prompts, created = [], []
    replies = iter([{"final_code": "2", "scope_checks": checks},
                    {"citations": [{"chunk_id": "E1", "role": "support"}]}])
    class Chat:
        def __init__(self, system_message, model):
            self.system_message = system_message
            self.history = []
            created.append(self)
        def step(self, prompt):
            assert not self.history
            self.history.append(prompt)
            prompts.append(prompt)
            return SimpleNamespace(msg=SimpleNamespace(content=json.dumps(with_support_selection(next(replies)))))
    monkeypatch.setattr(module, "create_model", lambda key: object())
    monkeypatch.setattr(module, "ChatAgent", Chat)
    result = ResultAgent("fixture")
    output = result.aggregate(task.question, [], context, task)
    assert output["assigned_code"] == "2" and len(created) == 1
    assert len(prompts) == 1 and output["delivery_gaps"]
    for prompt in prompts:
        assert context["chunks"][0]["content"] in prompt
    assert ResultAgent.OUTPUT_CONTRACT not in created[0].system_message.content
    assert prompts[0].count(ResultAgent.OUTPUT_CONTRACT) == 1
    assert '"citations"' in prompts[0]


def test_missing_code_is_recorded_without_inventing_or_requesting_it():
    context, task, checks = fixture()
    first = {"scope_checks": checks, "citations": [{"chunk_id": "E1", "role": "support"}]}
    result, prompts = runner([first, {"final_code": "2"}])
    output = result.aggregate(task.question, [], context, task)
    assert len(prompts) == 1 and output["assigned_code"] is None
    assert any(g.get("validation_error", {}).get("kind") == "missing_code" for g in output["delivery_gaps"])


def test_empty_code_cannot_be_resolved_to_first_label():
    context, task, checks = fixture()
    payload = {"final_code": "", "scope_checks": checks,
               "citations": [{"chunk_id": "E1", "role": "support"}]}
    result, _ = runner([payload, payload, payload])
    output = result.aggregate(task.question, [], context, task)
    assert output["assigned_code"] == "" and output["model_proposed_code"] == ""


def test_valid_code_with_model_declared_uncertainty_remains_primary_even_when_checks_pass():
    context, task, checks = fixture()
    result, _ = runner([{"final_code": "2", "scope_checks": checks,
        "review_required": True, "review_reasons": ["The exception's reach requires human interpretation."],
        "citations": [{"chunk_id": "E1", "role": "support"}]}])
    output = result.aggregate(task.question, [], context, task)
    assert output["assigned_code"] == output["final_code"] == "2"
    assert output["assigned_label"] == "hard" and output["coding_status"] == "coded"
    assert output["result_delivery_validation"] == "passed" and output["review_required"]
    assert not output["code_validated"]
    assert output["review_reasons"] == ["The exception's reach requires human interpretation."]
    assert output["final_answer"] == ""  # Never manufacture a Result explanation.


def test_fully_checked_code_has_no_review_flag():
    context, task, checks = fixture()
    result, _ = runner([{"final_code": "2", "scope_checks": checks,
        "citations": [{"chunk_id": "E1", "role": "support"}]}])
    output = result.aggregate(task.question, [], context, task)
    assert output["assigned_code"] == "2" and not output["review_required"]
    assert output["review_status"] == "trusted" and output["code_validated"]
    assert output["review_reasons"] == []


def test_no_model_reply_does_not_invent_a_code():
    context, task, _ = fixture()
    result, _ = runner([RuntimeError("service unavailable")])
    output = result.aggregate(task.question, [], context, task)
    assert output["assigned_code"] is None and output["final_code"] is None
    assert output["review_required"] and not output["code_validated"]


def test_out_of_scheme_code_is_not_published_as_a_reviewed_answer():
    context, task, checks = fixture()
    payload = {"final_code": "99", "scope_checks": checks,
        "citations": [{"chunk_id": "E1", "role": "support"}]}
    result, _ = runner([payload, payload, payload])
    output = result.aggregate(task.question, [], context, task)
    assert output["assigned_code"] == "99" and output["review_required"]
    assert any("允许选项" in reason for reason in output["review_reasons"])


def disagreement_fixture(context, resolved=False):
    judges = [{"assigned_code": value, "reasoning": "The original has an operative consumer protection provision."}
              for value in (2, 2, 1)]
    report = {"status": "resolved" if resolved else "unresolved",
        "resolution_reason": "The mandatory shall rule controls the codebook strength." if resolved
            else "The scope of the mandatory duty versus the soft cooperation rule remains contested.",
        "positions": [{"judge_id": f"J{i}", "code": str(value),
            "assessment": "rejected" if resolved and value == 1 else "supported",
            "evidence_chunk_ids": ["E1" if value == 2 else "E2"],
            "reasoning": "This question covers the mandatory shall rule, so optional cooperation does not lower the code." if resolved
                else "This supplied provision supports this interpretation of the question's scope."}
            for i, value in enumerate((2, 2, 1), 1)]}
    return judges, report


@pytest.mark.parametrize("reported_status", ["unresolved", "resolved"])
def test_supported_competing_codes_force_review_without_erasing_a_checked_code(reported_status):
    context, task, checks = fixture()
    judges, report = disagreement_fixture(context)
    report["status"] = reported_status
    payload = {"final_code": "2", "review_required": False, "scope_checks": checks,
               "citations": [{"chunk_id": "E1", "role": "support"}], "disagreement_review": report}
    result, prompts = runner([payload])
    output = result.aggregate(task.question, judges, context, task)
    assert output["assigned_code"] == "2" and output["coding_status"] == "coded"
    assert output["post_review"]["status"] == "trusted"  # Stubbed logic reviewer found no defect; disagreement remains an audit fact.
    assert output["judge_disagreement"]
    assert output["citation_validation"] == output["result_delivery_validation"] == "passed"
    assert output["judge_disagreement"]["status"] == "unresolved"
    assert output["disagreement_review"]["positions"][-1]["evidence_chunk_ids"] == [context["chunks"][1]["id"]]
    assert len(prompts) == 1 and output["judge_disagreement"]["review_reasons"]


def test_explained_rejection_of_a_minority_can_pass_without_review():
    context, task, checks = fixture()
    judges, report = disagreement_fixture(context, resolved=True)
    result, _ = runner([{"final_code": "2", "scope_checks": checks, "disagreement_review": report,
                         "citations": [{"chunk_id": "E1", "role": "support"}]}])
    output = result.aggregate(task.question, judges, context, task)
    assert output["assigned_code"] == "2" and not output["review_required"] and output["code_validated"]
    assert output["judge_disagreement"]["status"] == "resolved"


def test_missing_disagreement_report_is_recorded_without_reanswering():
    context, task, checks = fixture()
    original = deepcopy(context)
    judges, report = disagreement_fixture(context, resolved=True)
    result, prompts = runner([{"final_code": "2", "scope_checks": checks,
        "citations": [{"chunk_id": "E1", "role": "support"}]}, {"disagreement_review": report}])
    output = result.aggregate(task.question, judges, context, task)
    assert len(prompts) == 1 and output["assigned_code"] == "2"
    assert output["post_review"]["status"] == "trusted"  # Stubbed logic reviewer found no defect; disagreement remains an audit fact.
    assert output["judge_disagreement"]["status"] == "assessment_missing"
    assert context["chunks"][0]["content"] in prompts[0] and context == original


def test_report_missing_without_repairs_keeps_code_and_pending_disagreement_without_false_citation_failure():
    context, task, checks = fixture()
    judges, _ = disagreement_fixture(context)
    payload = {"final_code": "2", "scope_checks": checks, "citations": [{"chunk_id": "E1", "role": "support"}]}
    result, prompts = runner([payload, payload, payload])
    output = result.aggregate(task.question, judges, context, task)
    assert len(prompts) == 1 and output["assigned_code"] == "2"
    assert output["post_review"]["status"] == "trusted"  # Stubbed logic reviewer found no defect; disagreement remains an audit fact.
    assert output["judge_disagreement"]
    assert output["result_delivery_validation"] == "failed"
    assert output["citation_validation"] == "passed" and not output["citation_validation_errors"]
    assert output["judge_disagreement"]["status"] == "assessment_missing"


def test_unanimous_judges_do_not_add_a_disagreement_review_requirement():
    context, task, checks = fixture()
    result, prompts = runner([{"final_code": "2", "scope_checks": checks,
        "citations": [{"chunk_id": "E1", "role": "support"}]}])
    output = result.aggregate(task.question, [{"assigned_code": 2}] * 3, context, task)
    assert len(prompts) == 1 and output["code_validated"] and not output["review_required"]
    assert not output["judge_disagreement"]["detected"]


def test_custom_prompt_cannot_hide_the_minority_argument_or_replace_actual_judge_ids():
    context, task, checks = fixture()
    judges, report = disagreement_fixture(context, resolved=True)
    judges[-1]["reasoning"] = "MINORITY_ARGUMENT: the cooperation clause only promises best efforts."
    judges[-1]["judge_id"] = "J1"  # A model cannot overwrite the program's stable ID.
    result, prompts = runner([{"final_code": "2", "scope_checks": checks, "disagreement_review": report,
        "citations": [{"chunk_id": "E1", "role": "support"}]}], template="Read the originals: {validated_chunks}")
    output = result.aggregate(task.question, judges, context, task)
    assert output["assigned_code"] == "2" and output["judge_disagreement"]["status"] == "resolved"
    assert "MINORITY_ARGUMENT" in prompts[0] and '"judge_id":"J3"' in prompts[0]
    assert prompts[0].count("JUDGE DISAGREEMENT REVIEW (mandatory when Judge codes differ):") == 1
