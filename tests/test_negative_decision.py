"""A negative finding needs checked source coverage; a review needs a real gap."""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from schema_to_workforce.agents.agents import CodingOption, DecomposeResult, RelevanceAgent, ResultAgent
from schema_to_workforce.rag.evidence_bindings import EvidenceBindings
from schema_to_workforce.rag.evidence_context import EvidenceContext, select_judge_candidates
from schema_to_workforce.rag.evidence_scope import check_scope
from schema_to_workforce.utils.treaty_structure import parse_pages


def fixture():
    source = "negative-fixture.pdf"
    outline = parse_pages(["CHAPTER 1\nElectronic Commerce\nARTICLE 1\nCustoms Duties\n"
        "Neither Party shall impose customs duties on electronic transmissions.\n"
        "ARTICLE 2\nDefinitions\nElectronic transmission means a transmission made using electromagnetic means.\n"
        "CHAPTER 2\nTransport\nARTICLE 3\nShipping\nShips shall carry navigation equipment."], source)
    ctx = EvidenceContext([source])
    ctx._outline = lambda _: tuple(outline)
    ctx._health = lambda _: {"checked": True, "page_count": 1, "suspect_pages": []}
    chunks = [ctx._as_chunk(s) for s in outline if s.kind == "ARTICLE"]
    chapter = next(s for s in outline if s.kind == "CHAPTER" and s.number == "1")
    task = DecomposeResult(question="Does the customs moratorium explicitly cover content?",
        explanation="Code yes only if content is expressly covered by the electronic-commerce provision.",
        coding_scheme=[CodingOption(code="0", label="no"), CodingOption(code="1", label="yes")])
    return ctx, chunks, chapter, task


def checks(chunks, status="applies"):
    bindings = EvidenceBindings(chunks)
    return [{"chunk_id": selector, "status": status,
             "reasoning": "This original defines or sets the electronic-transmission customs rule in the requested chapter.",
             "references": []} for selector in bindings.selectors]


def zero_payload(chunks, chapter):
    return {"final_code": "0", "scope_checks": checks(chunks), "evidence_groups": [],
        "citations": [{"chunk_id": f"E{i}", "role": "context"} for i in range(1, len(chunks) + 1)],
        "negative_assessment": {"basis": "verified_absence", "scope_ids": [chapter.section_id],
            "scope_reason": "The codebook asks about the wording and definition of this chapter's electronic-transmission customs rule.",
            "reasoning": "The complete customs rule and transmission definition have been read; neither expressly mentions content.",
            "checked_chunk_ids": [f"E{i}" for i in range(1, len(chunks) + 1)],
            "checked_expressions": ["content", "content of electronic transmissions"], "material_gaps": []}}


def result_agent(replies):
    agent = ResultAgent.__new__(ResultAgent)
    agent.prompt_template = ResultAgent.DEFAULT_PROMPT
    prompts, queue = [], iter(replies)
    def step(prompt):
        prompts.append(prompt)
        return SimpleNamespace(msg=SimpleNamespace(content=json.dumps(next(queue))))
    agent.agent = SimpleNamespace(step=step)
    return agent, prompts


def context(ctx, chunks, task):
    return {"chunks": chunks, "relevance": {"evidence_groups": []},
            "verification_coverage": ctx.coverage_snapshot(chunks, task.question, task.explanation)}


def test_complete_negative_scope_accepts_zero_without_an_affirmative_group():
    ctx, chunks, chapter, task = fixture()
    originals = deepcopy(chunks[:2])
    payload = zero_payload(originals, chapter)
    agent, prompts = result_agent([payload])
    result = agent.aggregate(task.question, [], context(ctx, originals, task), task)
    assert result["assigned_code"] == "0" and result["absence_verified"]
    assert result["citation_validation"] == "passed" and not result["evidence_groups"]
    assert len(prompts) == 1 and len(result["citations"]) == 2
    assert originals == chunks[:2]


@pytest.mark.parametrize("failure", ["missing_definition", "truncated_text", "missing_citation", "invented_quote", "unresolved_scope", "invented_scope"])
def test_partial_or_unverified_material_keeps_model_zero_but_never_certifies_absence(failure):
    ctx, chunks, chapter, task = fixture()
    supplied = deepcopy(chunks[:2])
    if failure == "missing_definition":
        supplied = supplied[:1]
    if failure == "truncated_text":
        supplied[0]["content"] = supplied[0]["content"][:40]
        supplied[0]["metadata"]["context_complete"] = True  # A flag cannot forge source coverage.
    payload = zero_payload(supplied, chapter)
    if failure == "missing_citation":
        payload["citations"] = payload["citations"][:1]
    if failure == "invented_quote":
        payload["citations"][1]["quote"] = "A fabricated source sentence that is not present."
    if failure == "unresolved_scope":
        payload["scope_checks"][0]["status"] = "unresolved"
    if failure == "invented_scope":
        payload["negative_assessment"]["scope_ids"] = ["model-says-everything-was-checked"]
    agent, prompts = result_agent([payload, payload, payload])
    result = agent.aggregate(task.question, [], context(ctx, supplied, task), task)
    assert result["assigned_code"] == "0" and result["model_proposed_code"] == "0"
    assert not result["code_withheld"]  # Partial coverage is no longer a generic review trigger.
    assert not result["absence_verified"] and len(prompts) == 1


def test_source_extraction_gaps_prevent_a_complete_negative_receipt():
    ctx, chunks, chapter, task = fixture()
    ctx._health = lambda _: {"checked": True, "page_count": 1, "suspect_pages": [1]}
    receipt = next(s for s in ctx.coverage_snapshot(chunks[:2])["scopes"] if s["scope_id"] == chapter.section_id)
    assert not receipt["complete"] and receipt["source_health"]["suspect_pages"] == [1]


def test_explicit_negative_zero_uses_its_actual_prohibitory_rule():
    ctx, chunks, chapter, task = fixture()
    task.question = "Does the agreement permit customs duties on electronic transmissions?"
    supplied = chunks[:1]
    payload = {"final_code": "0", "scope_checks": checks(supplied),
        "citations": [{"chunk_id": "E1", "role": "support"}],
        "evidence_groups": [{"sufficient": True, "support_mode": "any_one", "chunk_ids": ["E1"],
            "direct_chunk_ids": ["E1"], "reasoning": "The rule expressly prohibits customs duties, answering NO.", "connections": []}],
        "negative_assessment": {"basis": "explicit_negative", "scope_reason": "This is the operative electronic-transmission customs rule.",
            "reasoning": "Neither Party shall impose customs duties is an explicit prohibition, not a search miss.", "material_gaps": []}}
    agent, _ = result_agent([payload])
    result = agent.aggregate(task.question, [], context(ctx, supplied, task), task)
    assert result["assigned_code"] == "0" and result["citation_validation"] == "passed"
    assert not result["absence_verified"]


def test_a_complete_scope_does_not_automatically_assign_zero_or_override_yes():
    ctx, chunks, chapter, task = fixture()
    task.question = "Does the agreement prohibit customs duties on electronic transmissions?"
    payload = {"final_code": "1", "scope_checks": checks(chunks[:2]),
        "citations": [{"chunk_id": "E1", "role": "support"}],
        "evidence_groups": [{"sufficient": True, "support_mode": "any_one", "chunk_ids": ["E1"],
            "direct_chunk_ids": ["E1"], "reasoning": "The original expressly prohibits electronic-transmission customs duties.", "connections": []}]}
    agent, _ = result_agent([payload])
    result = agent.aggregate(task.question, [], context(ctx, chunks[:2], task), task)
    assert result["assigned_code"] == "1" and not result["absence_verified"]


def test_negative_check_with_an_explicit_material_gap_is_not_accepted():
    ctx, chunks, chapter, task = fixture()
    payload = zero_payload(chunks[:2], chapter)
    payload["negative_assessment"]["material_gaps"] = ["A definition outside this chapter could change the meaning."]
    agent, _ = result_agent([payload, payload, payload])
    result = agent.aggregate(task.question, [], context(ctx, chunks[:2], task), task)
    assert result["assigned_code"] == "0" and result["review_required"]
    assert not result["absence_verified"]
    assert any(e["kind"] == "result_declared_gap" for e in result["post_review"]["issues"])


def test_full_provision_does_not_certify_an_unread_chapter_or_agreement():
    ctx, chunks, chapter, task = fixture()
    snapshot = ctx.coverage_snapshot(chunks[:1])
    assert next(s for s in snapshot["scopes"] if s["scope_id"] == chunks[0]["id"])["complete"]
    assert not next(s for s in snapshot["scopes"] if s["scope_id"] == chapter.section_id)["complete"]
    assert not next(s for s in snapshot["scopes"] if s["kind"] == "AGREEMENT")["complete"]


def test_generic_review_is_retained_with_its_missing_explanation():
    ctx, chunks, chapter, task = fixture()
    supplied = chunks[:1]
    vague = {"final_code": None, "citations": [], "scope_checks": checks(supplied),
             "synthesis_reasoning": "Insufficient evidence."}
    patch = {"model_proposed_code": "0", "review_gaps": [{
        "missing_material": "The electronic-transmission definition in Article 2 is not supplied.",
        "why_material": "That definition could expressly include content and change the answer to yes.",
        "affected_chunk_ids": ["E1"], "search_query": "Article 2 electronic transmission definition content"}]}
    agent, prompts = result_agent([vague, patch])
    result = agent.aggregate(task.question, [], context(ctx, supplied, task), task)
    assert result["assigned_code"] is None and result["model_proposed_code"] is None
    assert result["review_required"] and not result["code_validated"]
    assert result["result_delivery_validation"] == "failed" and len(prompts) == 1
    assert result["delivery_gaps"]
    assert any(e["kind"] == "missing_material_gap" for e in result["result_delivery_attempts"][0]["validation_errors"])


def test_program_does_not_invent_zero_when_model_cannot_explain_its_review():
    ctx, chunks, chapter, task = fixture()
    vague = {"final_code": None, "citations": [], "scope_checks": checks(chunks[:2]),
             "review_gaps": [{"missing_material": "not found", "why_material": "insufficient evidence"}]}
    agent, _ = result_agent([vague, vague, vague])
    result = agent.aggregate(task.question, [], context(ctx, chunks[:2], task), task)
    assert result["assigned_code"] is None and result["model_proposed_code"] is None
    assert result["result_delivery_validation"] == "failed"
    assert any(e["kind"] == "generic_material_gap" for e in result["result_delivery_attempts"][-1]["validation_errors"])


def test_unrelated_top_k_triggers_model_targeted_verification_and_retains_negative_checks():
    ctx, chunks, chapter, task = fixture()
    agent = RelevanceAgent.__new__(RelevanceAgent)
    agent.max_retries = 3
    calls, bundles = [], []
    def retrieve(**kwargs):
        calls.append(kwargs)
        return deepcopy(chunks[:2])
    def evaluate_chunk(index, source, text, question, explanation):
        chunk = text.chunks[0]
        unrelated = chunk["id"] == chunks[2]["id"]
        bound = EvidenceBindings([chunk])
        return {"index": index, "score": 1 if unrelated else 2, "judge_passed": False,
            "reasoning": "Shipping navigation is unrelated." if unrelated else "Examine the complete customs provision or definition for the requested absence check.",
            "context_status": "irrelevant" if unrelated else "sufficient",
            "scope_check": bound.scope(checks([chunk], "not_applicable" if unrelated else "applies")[0]),
            "context_requests": []}
    def bundle(question, explanation, originals, judgments, **kwargs):
        bundles.append([c["id"] for c in originals])
        return {"evidence_groups": [], "retry_queries": [] if originals else ["electronic transmission customs duties content definition"]}
    agent.retrieve_fn, agent._evaluate_chunk, agent._evaluate_bundle = retrieve, evaluate_chunk, bundle
    result = agent.evaluate_with_retrieval(task.question, task.explanation, [chunks[2]], {"top_k": 5},
        context_expander=ctx.expand, scope_retriever=ctx.retrieve_scope, retrieval_policy="legacy_1019")
    assert bundles[0] == [] and len(calls) == 1 and calls[0]["top_k"] == 5
    handed = select_judge_candidates(result, result["best_chunks"])
    assert [c["id"] for c in handed] == [c["id"] for c in chunks[:2]]
    assert [c["content"] for c in handed] == [c["content"] for c in chunks[:2]]


def test_verification_fetches_only_advertised_individual_originals():
    ctx, chunks, chapter, task = fixture()
    snapshot = ctx.coverage_snapshot([chunks[0]], task.question, task.explanation)
    target = chunks[1]["id"]
    assert target in {t["target_node_id"] for t in snapshot["article_targets"]}
    got = ctx.retrieve_scope([], [{"request_type": "verification", "target_node_id": target,
        "reason": "The missing definition can determine whether the moratorium covers content."}])
    assert len(got) == 1 and got[0]["content"] == chunks[1]["content"]
    for bad in (chapter.section_id, "invented-node"):
        assert not ctx.retrieve_scope([], [{"request_type": "verification", "target_node_id": bad,
            "reason": "Need source verification."}])


def test_verification_requests_are_bounded_to_three_originals_per_round():
    outline = parse_pages(["CHAPTER 1\nElectronic Commerce\n" + "\n".join(
        f"ARTICLE {i}\nVerification Rule {i}\nThis original supplies verification text for electronic transmissions."
        for i in range(1, 7))], "bounded-verification.pdf")
    ctx = EvidenceContext(["bounded-verification.pdf"])
    ctx._outline = lambda _: tuple(outline)
    ctx._health = lambda _: {"checked": True, "page_count": 1, "suspect_pages": []}
    ids = [s.section_id for s in outline if s.kind == "ARTICLE"]
    agent = RelevanceAgent.__new__(RelevanceAgent)
    agent.max_retries, agent.retrieve_fn = 2, None
    agent.evaluate = lambda q, chunks, e: {"overall_sufficient": bool(chunks), "passed_chunks_count": len(chunks),
        "total_chunks_count": len(chunks), "missing_evidence": [], "scope_requests": [] if chunks else [
            {"request_type": "verification", "target_node_id": sid,
             "reason": "Read this named original to determine the scope of the electronic-transmission rule."} for sid in ids]}
    result = agent.evaluate_with_retrieval("Verification electronic transmissions", "", [], {"top_k": 5},
        context_expander=ctx.expand, scope_retriever=ctx.retrieve_scope, retrieval_policy="legacy_1019")
    assert len(result["best_chunks"]) == 3
    assert len(ctx.scope_requests) == 3
    assert all(c["metadata"]["article_heading"].startswith("ARTICLE ") for c in result["best_chunks"])


def material_reference_fixture():
    outline = parse_pages(["CHAPTER 1\nElectronic Commerce\nARTICLE 1\nCustoms Duties\n"
        "Neither Party shall impose customs duties on electronic transmissions.\n"
        "The rules for physical shipments remain subject to Chapter 99."], "reference-fixture.pdf")
    ctx = EvidenceContext()
    ctx._outline = lambda _: tuple(outline)
    chunk = ctx._as_chunk(next(s for s in outline if s.kind == "ARTICLE"))
    binding = EvidenceBindings([chunk])
    ref = next(alias for alias, r in binding.reference_selectors[chunk["id"]].items() if r.get("required"))
    return chunk, binding, ref


def test_non_material_reference_needs_independent_original_basis_and_reason():
    chunk, binding, ref = material_reference_fixture()
    assessment = {"chunk_id": "E1", "status": "applies", "reasoning": "The independent sentence supplies the electronic-transmission rule.",
        "references": [{"reference_id": ref, "material_to_decision": False,
            "reasoning": "This cross-reference governs only physical shipments.",
            "why_not_material": "The preceding electronic-transmission prohibition is stated independently of the physical-shipment rule.",
            "independent_quote": "Neither Party shall impose customs duties on electronic transmissions."}]}
    assert not check_scope(binding.scope(assessment), chunk)
    for field in ("why_not_material", "independent_quote"):
        bad = deepcopy(assessment)
        bad["references"][0].pop(field)
        assert check_scope(binding.scope(bad), chunk)
    bad = deepcopy(assessment)
    bad["references"][0]["independent_quote"] = "The rules for physical shipments remain subject to Chapter 99."
    assert check_scope(binding.scope(bad), chunk)


def test_material_unresolved_reference_still_blocks_reliance():
    chunk, binding, ref = material_reference_fixture()
    assessment = binding.scope({"chunk_id": "E1", "status": "applies", "reasoning": "The scope depends on the referenced chapter.",
        "references": [{"reference_id": ref, "material_to_decision": True,
                        "reasoning": "The missing chapter determines applicability."}]})
    assert any("CHAPTER 99" in reason for reason in check_scope(assessment, chunk))
