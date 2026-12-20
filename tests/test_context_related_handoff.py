"""Related originals reach judges even when supplementation or grouping fails."""
import json
from types import SimpleNamespace

import pytest

from schema_to_workforce.agents.agents import CodingOption, DecomposeResult, ResultAgent
from schema_to_workforce.rag.evidence_context import (
    EvidenceContext,
)
from schema_to_workforce.rag.evidence_bindings import EvidenceBindings
from schema_to_workforce.utils.treaty_structure import parse_pages

# Result reasoning in these fixtures is assumed; see conftest.assume_result_reasoning.
pytestmark = pytest.mark.assume_result_reasoning


def fixture():
    outline = parse_pages(["CHAPTER 1\nElectronic Commerce\nARTICLE 1\nConsumer Protection\n"
        "Each Party shall protect consumers against fraud in electronic commerce.\n"
        "ARTICLE 2\nDigital Scope\nThis Chapter is subject to Article 3.\n"
        "ARTICLE 3\nException\nNecessary privacy measures may qualify Article 2.\n"
        "ARTICLE 4\nShipping\nShips shall carry navigation equipment."], "handoff-fixture.pdf")
    ctx = EvidenceContext()
    ctx._outline = lambda _: tuple(outline)
    articles = {s.number: ctx._as_chunk(s) for s in outline if s.kind == "ARTICLE"}
    return ctx, articles


def assessment(chunk, status="applies"):
    binding = EvidenceBindings([chunk])
    return binding.scope({"chunk_id": "E1", "status": status,
        "reasoning": "Read the original operative provision in the Electronic Commerce chapter.",
        "references": [{"reference_id": alias, "reasoning": "This reference identifies the provision's scope."}
                       for alias, ref in binding.reference_selectors[chunk["id"]].items() if ref.get("required")]})


def test_missing_relevance_group_does_not_automatically_approve_a_citation():
    _, articles = fixture()
    agent = ResultAgent.__new__(ResultAgent)
    agent.prompt_template = ResultAgent.DEFAULT_PROMPT
    payload = {"final_code": "2", "scope_checks": [assessment(articles["1"])],
               "citations": [{"chunk_id": "E1", "role": "support"}]}
    agent.agent = SimpleNamespace(step=lambda p: SimpleNamespace(msg=SimpleNamespace(content=json.dumps(payload))))
    task = DecomposeResult(question="Consumer protection?", explanation="", coding_scheme=[CodingOption(code="2", label="hard")])
    output = agent.aggregate(task.question, [], {"chunks": [articles["1"]], "relevance": {"evidence_groups": []}}, task)
    assert output["assigned_code"] == "2" and output["model_proposed_code"] == "2"
    assert output["result_delivery_validation"] == "failed"  # Keep delivery audit separate from advisory logic result.
    assert any(e["kind"] == "missing_support_selection" for e in output["result_delivery_attempts"][0]["validation_errors"])


def test_result_selected_combination_still_requires_all_necessary_citations():
    _, articles = fixture()
    a, b = articles["2"], articles["3"]
    first = {"final_code": "1", "scope_checks": [assessment(a), assessment(b)],
        "citations": [{"chunk_id": "E1", "role": "support"}],
        "evidence_groups": [{"sufficient": True, "support_mode": "combined",
            "chunk_ids": ["E1", "E2"], "direct_chunk_ids": ["E1"],
            "reasoning": "Article 2 explicitly makes its scope subject to Article 3.",
            "connections": [{"from_id": "E1", "to_id": "E2", "quote_chunk_id": "E1",
                             "relationship": "Article 2 is subject to Article 3."}]}]}
    replies = iter([first, {"citations": [*first["citations"], {"chunk_id": "E2", "role": "context"}]}])
    agent = ResultAgent.__new__(ResultAgent)
    agent.prompt_template = ResultAgent.DEFAULT_PROMPT
    agent.agent = SimpleNamespace(step=lambda p: SimpleNamespace(msg=SimpleNamespace(content=json.dumps(next(replies)))))
    task = DecomposeResult(question="Does the exception qualify digital scope?", explanation="", coding_scheme=[CodingOption(code="1", label="yes")])
    output = agent.aggregate(task.question, [], {"chunks": [a, b], "relevance": {"evidence_groups": []}}, task)
    assert output["assigned_code"] == "1" and output["result_repair_count"] == 0
    assert output["delivery_gaps"]  # Missing report detail is kept separately from the reasoning review.
    assert output["result_delivery_attempts"][0]["validation_errors"]
    assert output["result_delivery_validation"] == "failed" and len(output["citations"]) == 1
