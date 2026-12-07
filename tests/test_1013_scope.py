"""Source-backed metadata, reference retrieval, and scope validation regressions."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from langchain_core.documents import Document

from schema_to_workforce.agents.agents import CodingOption, DecomposeResult, JudgeAgent, RelevanceAgent, ResultAgent
from schema_to_workforce.rag.chunker import ChunkingStrategy, DocumentChunker
from schema_to_workforce.rag.evidence_context import EvidenceContext, format_evidence, validate_evidence_groups
from schema_to_workforce.rag.evidence_scope import array, check_scope, location_packet
from schema_to_workforce.rag.vector_store import _sanitize_metadata
from schema_to_workforce.utils.treaty_structure import parse_pages, read_outline

WORKSPACE = next((p for p in Path(__file__).resolve().parents if (p / "测试").is_dir()), Path(__file__).resolve().parents[2])


def context_fixture():
    outline = parse_pages(["TITLE IV\nServices and Electronic Commerce\nCHAPTER 6\nElectronic Commerce\n"
        "ARTICLE 160\nScope of Application\nThis Chapter applies to trade conducted by electronic means.\n"
        "SECTION 1\nInformation Transfers\nARTICLE 161\nData Transfers\n"
        "Each Party shall permit transfers under this Chapter and this Section.\n"
        "CHAPTER 7\nExceptions\nARTICLE 167\nGeneral Exceptions\n"
        "Nothing in this Title and Title V prevents necessary measures to protect personal data.\n"
        "TITLE V\nCurrent Payments and Capital Movements\nARTICLE 168\nPayments\n"
        "The Parties shall permit payments."], "fixture.pdf")
    ctx = EvidenceContext()
    ctx._outline = lambda source: tuple(outline)
    return ctx, outline


def scope_check(chunk, status="applies"):
    packet = location_packet(chunk)
    nodes = packet["hierarchy"] + [n for part in packet["source_locations"] for n in part["hierarchy"]]
    return {"chunk_id": chunk["id"], "location_node_ids": list(dict.fromkeys(n["node_id"] for n in nodes)),
        "status": status, "reasoning": "The source hierarchy identifies the containing title; the operative wording determines its applicability.",
        "basis_use_source_text": True,
        "references": [{"reference_id": r["reference_id"], "target_node_id": r["target_node_id"],
            "reasoning": "The operative this-container reference points to this verified source node."}
            for r in packet["resolved_references"] if r["required"]]}


def group_for(*chunks, mode="any_one"):
    return {"sufficient": True, "support_mode": mode,
        "chunk_ids": [c["id"] for c in chunks], "direct_chunk_ids": [c["id"] for c in chunks],
        "quotes": [{"chunk_id": c["id"], "use_source_text": True} for c in chunks],
        "scope_checks": [scope_check(c) for c in chunks], "connections": []}


def test_this_chapter_and_section_are_resolved_without_fetching_their_text():
    ctx, outline = context_fixture()
    section = next(s for s in outline if s.kind == "ARTICLE" and s.number == "161")
    seed = ctx._as_chunk(section)
    expanded = ctx.expand([seed], "data transfers")
    refs = seed["metadata"]["scope_references"]
    assert {(r["expression"], r["target_heading"]) for r in refs} == {
        ("this Chapter", "CHAPTER 6 Electronic Commerce"), ("this Section", "SECTION 1 Information Transfers")}
    assert len(expanded) == 1 and expanded[0]["id"] == seed["id"]
    assert not any(c["metadata"].get("article_heading") == "ARTICLE 160" for c in expanded)
    assert not any(c["metadata"].get("article_heading") == "ARTICLE 168" for c in expanded)
    assert not check_scope(scope_check(seed), seed)


def test_real_pdf4_this_title_maps_to_iv_and_title_v_is_an_additional_scope():
    ctx = EvidenceContext()
    outline = read_outline(WORKSPACE / "测试/4.pdf")
    article = next(s for s in outline if s.kind == "ARTICLE" and s.number == "167")
    chunk = ctx._as_chunk(article)
    refs = chunk["metadata"]["scope_references"]
    assert all(r["target_heading"].startswith("TITLE IV ") for r in refs if r["expression"].lower() == "this title")
    assert all(r["target_heading"].startswith("TITLE V ") for r in refs if r["expression"] == "TITLE V")
    assert chunk["metadata"]["scope_context"] == []
    fetched = ctx.retrieve_scope([chunk], [{"chunk_id": chunk["id"],
        "reference_id": next(r["reference_id"] for r in refs if r["expression"].lower() == "this title"),
        "reason": "Need the explicitly referenced Title IV heading to check the applicable container."}])
    assert len(fetched) == 1 and fetched[0]["metadata"]["section_title"].startswith("TITLE IV ")
    title_node = fetched[0]["metadata"]["hierarchy"][-1]
    assert title_node["container_page_end"] >= article.page_end
    assert not any(c["metadata"].get("article_heading") for c in fetched)
    assert not check_scope(scope_check(chunk), chunk)


@pytest.mark.parametrize("strategy", list(ChunkingStrategy))
def test_all_chunk_strategies_preserve_every_fragment_location_through_store_serialization(strategy):
    _, outline = context_fixture()
    docs = [Document(page_content=s.body or s.text, metadata=s.metadata) for s in outline]
    chunks = DocumentChunker(strategy=strategy, chunk_size=400, chunk_overlap=50).chunk_document(docs)
    by_id = {s.section_id: s for s in outline}
    for chunk in chunks:
        stored = _sanitize_metadata(chunk.metadata)
        packet = location_packet({"id": chunk.chunk_id, "metadata": stored})
        assert packet["source_locations"]
        for fragment in packet["source_locations"]:
            assert fragment["hierarchy"] == by_id[fragment["section_id"]].metadata["hierarchy"]
        if len({f["section_id"] for f in packet["source_locations"]}) > 1:
            assert packet["status"] == "mixed" and not packet["hierarchy"]
        else:
            assert packet["hierarchy"] == packet["source_locations"][0]["hierarchy"]


def test_relevance_requests_scope_by_reference_id_without_semantic_search():
    ctx, outline = context_fixture()
    source = next(s for s in outline if s.kind == "ARTICLE" and s.number == "161")
    chunk = ctx._as_chunk(source)
    reference = chunk["metadata"]["scope_references"][0]
    agent = RelevanceAgent.__new__(RelevanceAgent)
    agent.max_retries = 3
    agent.retrieve_fn = lambda **kwargs: pytest.fail("Known scope node should be fetched directly")
    seen = []
    def evaluate(question, chunks, explanation):
        seen.append([c["metadata"]["section_title"] for c in chunks])
        sufficient = any(c["metadata"].get("article_heading") == "ARTICLE 160" for c in chunks)
        container = next((c for c in chunks if c["metadata"].get("section_title") == "CHAPTER 6 Electronic Commerce"), None)
        scope = next(s for s in outline if s.kind == "ARTICLE" and s.number == "160")
        request = ({"chunk_id": container["id"], "target_node_id": scope.section_id,
                    "reason": "Read the advertised chapter scope provision to determine its actual coverage."}
                   if container else {"chunk_id": chunk["id"], "reference_id": reference["reference_id"],
                    "reason": "Identify the explicitly referenced chapter before selecting its scope article."})
        return {"overall_sufficient": sufficient, "passed_chunks_count": int(sufficient),
            "total_chunks_count": len(chunks), "scope_requests": [] if sufficient else [request],
            "missing_evidence": []}
    agent.evaluate = evaluate
    result = agent.evaluate_with_retrieval("data transfers", "", [chunk], {"top_k": 5}, scope_retriever=ctx.retrieve_scope, retrieval_policy="legacy_1019")
    assert result["overall_sufficient"] and len(seen) == 3
    assert ctx.scope_requests[0]["status"] == "resolved"
    assert "ARTICLE 160 Scope of Application" not in seen[1]
    assert "ARTICLE 160 Scope of Application" in seen[2]


def test_scope_request_cannot_invent_a_different_title():
    ctx, outline = context_fixture()
    chunk = ctx._as_chunk(next(s for s in outline if s.kind == "ARTICLE" and s.number == "161"))
    unrelated = next(s for s in outline if s.kind == "TITLE" and s.number == "V")
    assert not ctx.retrieve_scope([chunk], [{"chunk_id": chunk["id"], "target_node_id": unrelated.section_id,
        "reason": "This claimed target must be rejected because the source has no such reference."}])
    assert ctx.scope_requests[0]["status"] == "unresolved"


@pytest.mark.parametrize("mutation", ["missing_check", "wrong_location", "wrong_reference", "invented_basis", "unresolved"])
def test_relevance_cannot_pass_on_keywords_without_verified_scope(mutation):
    ctx, outline = context_fixture()
    chunk = ctx._as_chunk(next(s for s in outline if s.kind == "ARTICLE" and s.number == "167"))
    group = group_for(chunk)
    check = group["scope_checks"][0]
    if mutation == "missing_check":
        group["scope_checks"] = []
    elif mutation == "wrong_location":
        check["location_node_ids"] = ["invented-financial-services"]
    elif mutation == "wrong_reference":
        check["references"][0]["target_node_id"] = "wrong-title"
    elif mutation == "invented_basis":
        check.pop("basis_use_source_text")
        check["basis_quote"] = "All electronic commerce privacy rules are unrestricted."
    else:
        check["status"] = "unresolved"
    accepted, errors = validate_evidence_groups({"evidence_groups": [group]}, [chunk])
    assert not accepted and errors


def test_one_independent_scope_valid_article_survives_optional_scope_failure():
    ctx, outline = context_fixture()
    a, b = [ctx._as_chunk(next(s for s in outline if s.kind == "ARTICLE" and s.number == number))
            for number in ("161", "167")]
    group = group_for(a, b)
    group["scope_checks"][1]["references"][0]["target_node_id"] = "wrong-title"
    accepted, errors = validate_evidence_groups({"evidence_groups": [group]}, [a, b])
    assert accepted[0]["direct_chunk_ids"] == [a["id"]] and errors
    group["support_mode"] = "combined"
    assert not validate_evidence_groups({"evidence_groups": [group]}, [a, b])[0]


def test_all_three_agents_receive_full_metadata_and_output_scope_even_with_custom_prompts(monkeypatch):
    import schema_to_workforce.agents.agents as module
    ctx, outline = context_fixture()
    chunk = ctx._as_chunk(next(s for s in outline if s.kind == "ARTICLE" and s.number == "167"))
    checks = [scope_check(chunk)]
    prompts = []
    class FakeChat:
        def __init__(self, system_message, model):
            self.system = system_message.content
        def step(self, prompt):
            prompts.append(self.system + "\n" + prompt)
            payload = {"score": 5, "reasoning": "source based", "scope_check": scope_check(chunk),
                "evidence_groups": [group_for(chunk)]}
            return SimpleNamespace(msg=SimpleNamespace(content=json.dumps(payload)))
    monkeypatch.setattr(module, "ChatAgent", FakeChat)
    relevance = RelevanceAgent.__new__(RelevanceAgent)
    relevance.model = object()
    relevance._scoring_prompt = "Custom relevance prompt"
    individual = relevance._evaluate_chunk(0, "fixture.pdf", format_evidence([chunk]), "privacy exceptions", "")
    assert not check_scope(individual["scope_check"], chunk)
    bundle = relevance._evaluate_bundle("privacy exceptions", "", [chunk], [individual])
    assert validate_evidence_groups(bundle, [chunk])[0]
    task = DecomposeResult(question="privacy exceptions", explanation="", coding_scheme=[CodingOption(code="2", label="hard")])
    judge = JudgeAgent.__new__(JudgeAgent)
    judge.judge_type = "accuracy"
    judge.prompt_template = "Custom judge prompt {question}"
    judge.agent = SimpleNamespace(step=lambda p: (prompts.append(p) or
        SimpleNamespace(msg=SimpleNamespace(content=json.dumps({"assigned_code": "2", "scope_checks": checks})))))
    context = {"chunks": [chunk], "relevance": {"evidence_groups": [group_for(chunk)]}}
    judged = judge.evaluate(task.question, context, ctx.report(), task)
    assert judged["scope_validation"] == "passed"
    result_agent = ResultAgent.__new__(ResultAgent)
    result_agent.prompt_template = "Custom result prompt {question}"
    result_agent.agent = SimpleNamespace(step=lambda p: (prompts.append(p) or SimpleNamespace(msg=SimpleNamespace(content=json.dumps({
        "final_code": "2", "scope_checks": checks, "citations": [{"chunk_id": chunk["id"], "quote": chunk["content"], "role": "support"}]})))))
    result = result_agent.aggregate(task.question, [judged], context, task)
    assert result["assigned_code"] == "2" and result["scope_validation"] == "passed"
    for prompt in prompts:
        assert "Source location metadata:" in prompt or "SOURCE FACTS:" in prompt
        assert any(rule in prompt for rule in ("MANDATORY LOCATION AND SCOPE CHECK",
            "RELEVANCE FILTER AND FIRST-HOP CONTEXT", "SELECTED-SOURCE APPLICABILITY"))
        assert "TITLE IV Services and Electronic Commerce" in prompt and "TITLE V Current Payments" in prompt
        assert chunk["metadata"]["scope_references"][0]["reference_id"] in prompt


def test_result_rejects_wrong_scope_even_with_a_valid_original_citation():
    ctx, outline = context_fixture()
    chunk = ctx._as_chunk(next(s for s in outline if s.kind == "ARTICLE" and s.number == "167"))
    check = scope_check(chunk)
    check["references"][0]["target_node_id"] = "wrong-title"
    payload = {"final_code": "2", "scope_checks": [check],
        "citations": [{"chunk_id": chunk["id"], "quote": chunk["content"], "role": "support"}]}
    agent = ResultAgent.__new__(ResultAgent)
    agent.prompt_template = ResultAgent.DEFAULT_PROMPT
    agent.agent = SimpleNamespace(step=lambda _: SimpleNamespace(msg=SimpleNamespace(content=json.dumps(payload))))
    task = DecomposeResult(question="privacy exceptions", explanation="", coding_scheme=[CodingOption(code="2", label="hard")])
    result = agent.aggregate(task.question, [], {"chunks": [chunk], "relevance": {"evidence_groups": [group_for(chunk)]}}, task)
    assert result["assigned_code"] == "2" and result["model_proposed_code"] == "2"
    assert result["review_required"] and not result["code_validated"]
    assert result["scope_validation_errors"]


def test_real_financial_service_section_is_preserved_as_its_own_level():
    outline = read_outline(WORKSPACE / "测试/4.pdf")
    article = next(s for s in outline if s.kind == "ARTICLE" and s.number == "157")
    assert [n["kind"] for n in article.metadata["hierarchy"]] == ["TITLE", "CHAPTER", "SECTION", "ARTICLE"]
    assert "FINANCIAL SERVICES" in article.metadata["section_heading"]
    assert article.metadata["parent_node_id"] == article.ancestors[-1].section_id


def test_unresolved_scope_is_an_honest_judge_assessment_but_cannot_support_a_positive_code():
    ctx, outline = context_fixture()
    chunk = ctx._as_chunk(next(s for s in outline if s.kind == "ARTICLE" and s.number == "167"))
    check = scope_check(chunk, status="unresolved")
    assert not check_scope(check, chunk, require_support=False)
    assert check_scope(check, chunk, require_support=True)


def test_malformed_location_ids_fail_validation_without_crashing_workflow():
    ctx, outline = context_fixture()
    chunk = ctx._as_chunk(next(s for s in outline if s.kind == "ARTICLE" and s.number == "167"))
    check = scope_check(chunk)
    check["location_node_ids"] = [{"node_id": "nested-object"}]
    assert check_scope(check, chunk)


def test_stale_mixed_chunk_preserves_text_without_trusting_unverifiable_locations():
    ctx, outline = context_fixture()
    articles = [s for s in outline if s.kind == "ARTICLE" and s.number in {"161", "167"}]
    chunk = {"id": "mixed", "content": "An abbreviated fragment without article headings.",
        "metadata": {"source": "fixture.pdf", "page_num": 999, "location_status": "mixed",
            "source_locations": [{"section_id": s.section_id, "hierarchy": s.metadata["hierarchy"]} for s in articles]}}
    expanded = ctx.expand([chunk], "privacy data transfers")
    assert len(expanded) == 1 and expanded[0]["id"] == "mixed"
    assert expanded[0]["content"] == chunk["content"]
    assert expanded[0]["metadata"]["source_locations"] == []
    assert expanded[0]["metadata"]["location_status"] == "unresolved"
