"""Unresolved, source-backed minority positions require a human review."""
from copy import deepcopy

import pytest

from schema_to_workforce.rag.evidence_bindings import EvidenceBindings
from schema_to_workforce.rag.judge_disagreement import assess_judge_disagreement


CHUNKS = [{"id": "hard", "content": "Each Party shall maintain consumer protection laws."},
          {"id": "soft", "content": "The Parties endeavour to cooperate on consumer protection."}]
SCHEME = {"0", "1", "2", "NA"}


def judges(codes=(2, 2, 1)):
    return [{"assigned_code": code, "agent": f"Judge {i}"} for i, code in enumerate(codes, 1)]


def report(resolved=False):
    return {"status": "resolved" if resolved else "unresolved",
            "resolution_reason": "The general soft provision and sectoral hard obligation have unresolved scope differences.",
            "positions": [{"judge_id": f"J{i}", "code": str(code),
                "assessment": "rejected" if resolved and code == 1 else "supported",
                "evidence_chunk_ids": ["soft" if code == 1 else "hard"],
                "reasoning": "The applicable mandatory shall obligation determines the hard code." if resolved
                    else "The original supports this interpretation of the obligation and its scope."}
                for i, code in enumerate((2, 2, 1), 1)]}


def assess(value, codes=(2, 2, 1)):
    return assess_judge_disagreement({"assigned_code": "2", "disagreement_review": value}, judges(codes), CHUNKS, SCHEME)


@pytest.mark.parametrize("codes", [(2, 2, 2), (2, None, 2), (None, None, None), (2, 99, 2)])
def test_no_disagreement_does_not_require_an_extra_report(codes):
    audit = assess(None, codes)
    assert not audit["detected"] and not audit["review_required"] and not audit["errors"]


def test_missing_report_is_not_an_implicitly_resolved_disagreement():
    audit = assess(None)
    assert audit["detected"] and audit["review_required"]
    assert audit["errors"][0]["kind"] == "missing_disagreement_review"


def test_minoritys_supported_code_requires_review_even_when_model_claims_resolution():
    value = report()
    value["status"] = "resolved"
    audit = assess(value)
    assert audit["status"] == "unresolved" and audit["review_required"]
    assert audit["supported_codes"] == ["1", "2"] and audit["errors"] == []


def test_codebook_based_resolution_can_clear_the_disagreement_flag():
    audit = assess(report(True))
    assert audit["status"] == "resolved" and not audit["review_required"]
    assert audit["supported_codes"] == ["2"] and not audit["errors"]


def test_uncertain_minority_is_not_silently_discarded():
    value = report(True)
    value["positions"][-1]["assessment"] = "uncertain"
    audit = assess(value)
    assert audit["status"] == "unresolved" and audit["review_required"]


@pytest.mark.parametrize("mutation,kind", [
    (lambda r: r["positions"].pop(), "incomplete_disagreement_positions"),
    (lambda r: r["positions"].append(deepcopy(r["positions"][0])), "invalid_disagreement_judge"),
    (lambda r: r["positions"][-1].update(judge_id="J4"), "invalid_disagreement_judge"),
    (lambda r: r["positions"][-1].update(code="2"), "changed_disagreement_code"),
    (lambda r: r["positions"][-1].update(evidence_chunk_ids=["invented"]), "invalid_disagreement_sources"),
    (lambda r: r["positions"][0].update(evidence_chunk_ids=[]), "unsupported_disagreement_position"),
    (lambda r: r["positions"][-1].update(reasoning=""), "unexplained_disagreement_position"),
    (lambda r: r.update(resolution_reason=""), "missing_disagreement_reason"),
    (lambda r: r.update(status=[]), "invalid_disagreement_status"),
    (lambda r: r["positions"][-1].update(assessment=[]), "invalid_disagreement_assessment"),
    (lambda r: r["positions"][-1].update(evidence_chunk_ids=[[]]), "invalid_disagreement_sources"),
])
def test_report_cannot_change_the_judges_or_fake_their_sources(mutation, kind):
    value = report(True)
    mutation(value)
    audit = assess(value)
    assert audit["review_required"]
    assert kind in {e["kind"] for e in audit["errors"]}


def test_resolution_cannot_select_a_code_with_no_supported_position():
    value = report(True)
    audit = assess_judge_disagreement({"assigned_code": "1", "disagreement_review": value}, judges(), CHUNKS, SCHEME)
    assert audit["review_required"]
    assert audit["errors"][0]["kind"] == "unjustified_disagreement_resolution"


def test_bindings_resolve_only_source_identifiers_without_inventing_any_reasoning():
    raw = {"disagreement_review": report()}
    for position in raw["disagreement_review"]["positions"]:
        position["evidence_chunk_ids"] = ["E2" if position["code"] == "1" else "E1"]
    unchanged = deepcopy(raw)
    bound = EvidenceBindings(CHUNKS).output(raw)
    assert raw == unchanged
    assert bound["disagreement_review"]["positions"][-1]["evidence_chunk_ids"] == ["soft"]
    assert bound["disagreement_review"]["resolution_reason"] == raw["disagreement_review"]["resolution_reason"]
    assert bound["disagreement_review"]["positions"][0]["reasoning"] == raw["disagreement_review"]["positions"][0]["reasoning"]


def test_source_objects_and_judges_are_not_modified():
    values = judges()
    originals = deepcopy((values, CHUNKS))
    assess_judge_disagreement({"assigned_code": "2", "disagreement_review": report()}, values, CHUNKS, SCHEME)
    assert (values, CHUNKS) == originals


@pytest.mark.parametrize("content", [None, "", "   "])
def test_an_empty_source_cannot_support_a_position(content):
    chunks = deepcopy(CHUNKS)
    chunks[0]["content"] = content
    audit = assess_judge_disagreement({"assigned_code": "2", "disagreement_review": report()}, judges(), chunks, SCHEME)
    assert audit["review_required"]
    assert "invalid_disagreement_sources" in {error["kind"] for error in audit["errors"]}
