"""Judge sources and gaps survive; search/resolver audits do not enter prompts."""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from schema_to_workforce.agents.agents import CodingOption, DecomposeResult, JudgeAgent
from schema_to_workforce.rag.evidence_bindings import EvidenceBindings
from schema_to_workforce.rag.evidence_context import EvidenceContext
from schema_to_workforce.rag.evidence_scope import validate_scope_checks
from schema_to_workforce.rag.judge_inputs import (
    format_judge_evidence, judge_context, judge_coverage, judge_handoff_facts,
)
from schema_to_workforce.utils.context_budget import conservative_size, ContextBudgetExceeded
from schema_to_workforce.utils.treaty_structure import parse_pages


def fixture():
    outline = tuple(parse_pages(["CHAPTER 1\nDigital Trade\n"
        "UNREAD_CONTAINER_INTRODUCTION.\nARTICLE 1\nData Transfers\n"
        "Each Party shall allow data transfers subject to Article 2.\n"
        "ARTICLE 2\nException\nNecessary privacy measures may qualify Article 1."], "judge-input.pdf"))
    ctx = EvidenceContext(["judge-input.pdf"])
    ctx._outline = lambda _: outline
    articles = [ctx._as_chunk(s) for s in outline if s.kind == "ARTICLE"]
    task = DecomposeResult(question="Are data transfers allowed?", explanation="Read obligations and exceptions.",
        coding_scheme=[CodingOption(code="0", label="no"), CodingOption(code="2", label="hard")])
    return ctx, outline, articles, task


def prompt(context, resolver=None, template=None, task=None):
    worker = JudgeAgent.__new__(JudgeAgent)
    worker.prompt_template = template or JudgeAgent.JUDGE_PROMPTS["accuracy"]
    task = task or fixture()[3]
    return worker._request(task.question, context, resolver or {}, task)[0]


def source_facts(text):
    return [json.loads(line[len("SOURCE FACTS: "):]) for line in text.splitlines() if line.startswith("SOURCE FACTS: ")]


def test_full_reports_query_plans_and_success_logs_do_not_enter_judge_prompt():
    _, _, chunks, task = fixture()
    resolver = {"cross_references": [{"quote": "RESOLVER_AUDIT_ONLY" * 10000}],
                "scope_requests": [{"reason": "RESOLVER_OPERATION_LOG"}]}
    context = {"chunks": chunks, "relevance": {"reasoning": "RELEVANCE_OPINION_ONLY"}, "resolver": resolver,
        "context_retrieval": {"context_hop_limit": 1,
            "search_coverage": {"query_plan": [{"query": "SEARCH_TEXT_ONLY" * 10000}],
                "unexecuted_queries": [{"query": "UNEXECUTED_TEXT_ONLY"}], "failed_queries": [], "plan_completed": False},
            "outcomes": [{"chunk_id": chunks[0]["id"], "status": "resolved", "reason": "SUCCESS_LOG_ONLY"}],
            "article_replacements": {"INTERNAL_CHILD_ONLY": chunks[0]["id"]}}}
    before = deepcopy(context)
    text = prompt(context, resolver, task=task)
    for marker in ("RESOLVER_AUDIT_ONLY", "RESOLVER_OPERATION_LOG", "RELEVANCE_OPINION_ONLY", "SEARCH_TEXT_ONLY",
                   "UNEXECUTED_TEXT_ONLY", "SUCCESS_LOG_ONLY", "INTERNAL_CHILD_ONLY", "query_plan", "article_replacements"):
        assert marker not in text
    assert '"unexecuted_query_count":1' in text
    assert task.question in text and task.explanation in text and "2: hard" in text
    assert context == before
    assert all(text.count(c["content"]) == 1 for c in chunks)


@pytest.mark.parametrize("field", ["pending_requests", "unfollowed_references", "missing_evidence",
    "delivery_gaps", "article_handoff_notes", "unread_container_bodies"])
def test_every_concrete_gap_category_survives_without_raw_replies(field):
    _, _, chunks, _ = fixture()
    item = {"chunk_id": chunks[0]["id"], "message": "MATERIAL_GAP_MARKER", "target_node_id": "unread-article-3",
            "raw_reply": "RAW_REPLY_ONLY" * 2000, "field": "scope_check.reasoning", "stage": "relevance"}
    text = prompt({"chunks": chunks, "context_retrieval": {field: [item, deepcopy(item)]}})
    assert text.count("MATERIAL_GAP_MARKER") == 1
    assert "unread-article-3" in text and "scope_check.reasoning" in text
    assert "RAW_REPLY_ONLY" not in text


def test_normalization_is_idempotent_and_retains_failed_and_rejected_lookups():
    _, _, chunks, _ = fixture()
    raw = {"chunks": chunks, "context_retrieval": {"article_replacements": {"old-child": chunks[0]["id"]},
        "outcomes": [{"chunk_id": "old-child", "status": "unresolved", "reason": "Target cannot be located."}],
        "rejected_requests": [{"chunk_id": "unknown-origin", "status": "origin_not_screened", "reason": "Unserved direct request."}],
        "individual_evaluation_errors": ["Candidate assessment unavailable."]}}
    first = judge_handoff_facts(raw, chunks)
    second = judge_handoff_facts({"context_retrieval": first}, chunks)
    assert first == second
    assert {v["chunk_id"] for v in first["lookup_gaps"]} == {chunks[0]["id"], "unknown-origin"}
    assert len(first["lookup_gaps"]) == 2 and first["processing_gaps"]


def test_receipts_keep_complete_scope_ids_and_counts_without_missing_id_or_target_catalogues():
    _, _, chunks, _ = fixture()
    snapshot = {"scopes": [{"scope_id": "chapter-1", "kind": "CHAPTER", "heading": "Digital Trade",
        "source": "judge-input.pdf", "complete": False, "required_unit_count": 5002,
        "covered_chunk_ids": [c["id"] for c in chunks], "missing_section_ids": [f"MISSING_ID_{i}" for i in range(5000)],
        "source_health": {"checked": True, "suspect_pages": [8]}}],
        "article_targets": [{"heading": "TARGET_CATALOGUE_ONLY" * 5000}]}
    before = deepcopy(snapshot)
    compact = judge_coverage(snapshot, chunks)
    text = json.dumps(compact)
    assert compact["scopes"][0]["missing_unit_count"] == 5000
    assert compact["scopes"][0]["source_health"]["suspect_pages"] == [8]
    assert "TARGET_CATALOGUE_ONLY" not in text and "MISSING_ID_" not in text
    assert snapshot == before and len(text) < 1500
    snapshot["scopes"][0].update(complete=True, required_unit_count=2, missing_section_ids=[])
    whole = judge_coverage(snapshot, chunks)["scopes"][0]
    partial = judge_coverage(snapshot, chunks[:1])["scopes"][0]
    assert whole["scope_id"] == "chapter-1" and whole["complete"]
    assert not partial["complete"] and partial["missing_unit_count"] == 1


def test_evidence_selectors_locations_and_original_text_still_validate_against_full_sources():
    _, _, chunks, _ = fixture()
    before = deepcopy(chunks)
    text = format_judge_evidence(chunks)
    facts = source_facts(text)
    assert text.chunks is chunks and chunks == before
    assert all(text.count(c["content"]) == 1 for c in chunks)
    assert [f["chunk_id"] for f in facts] == [c["id"] for c in chunks]
    assert all(f["hierarchy"] and f["pages"] for f in facts)
    assert all(f["references"][0]["target_complete"] for f in facts)
    binding = EvidenceBindings(chunks)
    checks = binding.output({"scope_checks": [{"chunk_id": f["selector"], "status": "applies",
        "reasoning": "The operative rule and its exception apply to the question.",
        "references": [{"reference_id": ref["selector"], "reasoning": "This reference qualifies the rule."}
                       for ref in f.get("references", [])]} for f in facts]})["scope_checks"]
    valid, errors = validate_scope_checks(checks, chunks, {c["id"] for c in chunks}, require_support=False)
    assert not errors and valid == {c["id"] for c in chunks}


def test_container_delivers_structure_once_without_a_navigation_catalogue_or_intro():
    ctx, outline, chunks, _ = fixture()
    container = ctx._as_chunk(next(s for s in outline if s.kind == "CHAPTER"))
    container["content"] += "\nUNNEEDED_CATALOGUE_ROWS" * 5000
    text = format_judge_evidence([container, chunks[0]])
    assert "Digital Trade" in text and "STRUCTURE METADATA ONLY" in text
    assert "UNNEEDED_CATALOGUE_ROWS" not in text and "UNREAD_CONTAINER_INTRODUCTION" not in text
    assert chunks[0]["content"] in text
    assert '"container_body_provided":false' in text


def test_single_source_huge_audit_no_longer_causes_budget_failure_or_extra_model_call():
    _, _, chunks, task = fixture()
    context = {"chunks": chunks[:1], "context_retrieval": {"search_coverage": {
        "query_plan": [{"query": "UNNEEDED_QUERY" * 100000}], "plan_completed": False}}}
    resolver = {"scope_requests": [{"reason": "UNNEEDED_RESOLVER_LOG" * 100000}]}
    worker = JudgeAgent.__new__(JudgeAgent)
    worker.prompt_template, worker.judge_type = JudgeAgent.JUDGE_PROMPTS["accuracy"], "accuracy"
    worker.model = SimpleNamespace(evidence_input_budget=40000)
    calls = []
    def step(text):
        assert conservative_size([{"role": "system", "content": ""}, {"role": "user", "content": text}]) < 40000
        calls.append(text)
        return SimpleNamespace(msg=SimpleNamespace(content='{"assigned_code":null,"scope_checks":[]}'))
    worker.agent = SimpleNamespace(step=step)
    result = worker.evaluate(task.question, context, resolver, task)
    assert len(calls) == 1 and chunks[0]["content"] in calls[0]
    assert len(result["judge_delivery_attempts"]) == 1


def test_packet_specific_gaps_and_cross_packet_references_are_explicit():
    _, _, chunks, _ = fixture()
    context = {"chunks": chunks[:1], "_judge_known_chunks": chunks, "context_retrieval": {
        "delivery_gaps": [{"chunk_id": chunks[0]["id"], "message": "FIRST_PACKET_GAP"},
                          {"chunk_id": chunks[1]["id"], "message": "SECOND_PACKET_GAP"},
                          {"message": "GLOBAL_GAP"}, {"chunk_id": "ambiguous-source", "message": "UNKNOWN_SOURCE_GAP"}]}}
    text = prompt(context)
    assert all(marker in text for marker in ("FIRST_PACKET_GAP", "GLOBAL_GAP", "UNKNOWN_SOURCE_GAP"))
    assert "SECOND_PACKET_GAP" not in text and chunks[1]["content"] not in text
    refs = source_facts(text)[0]["references"]
    assert refs[0]["target_in_another_packet"] and not refs[0]["target_complete"]


def test_custom_prompt_cannot_omit_question_explanation_or_originals():
    _, _, chunks, task = fixture()
    text = prompt({"chunks": chunks}, template="Use the institutional interpretation perspective.", task=task)
    assert task.question in text and task.explanation in text
    assert "0: no" in text and "2: hard" in text
    assert all(c["content"] in text for c in chunks)


def test_source_errors_keep_unavailability_even_without_delivered_chunks_but_drop_stack_traces():
    _, _, chunks, _ = fixture()
    resolver = {"source_errors": {"judge-input.pdf": "PRIVATE_TRACE_AND_ERROR_LOG" * 5000,
                                 "no-delivered-chunks.pdf": "OTHER_ERROR_LOG"}}
    text = prompt({"chunks": chunks}, resolver)
    assert "source_unavailable" in text
    assert "PRIVATE_TRACE_AND_ERROR_LOG" not in text and "OTHER_ERROR_LOG" not in text
    assert "no-delivered-chunks.pdf" in text


def test_no_fixed_gap_limit_discards_unread_evidence():
    _, _, chunks, _ = fixture()
    gaps = [{"chunk_id": chunks[0]["id"], "target_node_id": f"unread-{i}", "message": f"GAP_{i:04d}"} for i in range(150)]
    text = prompt({"chunks": chunks, "context_retrieval": {"unfollowed_references": gaps}})
    assert all(f"GAP_{i:04d}" in text for i in range(150))


def test_runtime_context_keeps_local_audits_unchanged_but_does_not_forward_them():
    _, _, chunks, _ = fixture()
    relevance = {"scope_requests": [{"chunk_id": chunks[0]["id"], "reason": "Read necessary definition.",
        "target_node_id": "article-3"}], "context_hop_limit": 1,
        "context_retrieval_outcomes": [{"status": "unresolved", "chunk_id": chunks[0]["id"]}],
        "search_coverage": {"query_plan": [{"query": "LOCAL_ONLY_QUERY"}], "plan_completed": False},
        "screening_batches": [{"raw_reply": "LOCAL_ONLY_REPLY"}]}
    resolver = {"scope_requests": [{"reason": "LOCAL_ONLY_OPERATION"}]}
    before = deepcopy((relevance, resolver))
    clean = judge_context(chunks, relevance, resolver, {})
    assert set(clean) == {"chunks", "verification_coverage", "judge_input_version", "context_retrieval"}
    assert "LOCAL_ONLY" not in json.dumps(clean)
    assert clean["context_retrieval"]["pending_requests"] and clean["context_retrieval"]["lookup_gaps"]
    assert (relevance, resolver) == before
