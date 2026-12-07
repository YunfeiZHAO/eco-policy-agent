"""Behavior regressions for the five authorized changes; no API calls."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from schema_to_workforce.agents import multi_agent_workflow as workflow
from schema_to_workforce.agents.agents import CodingOption, DecomposeResult, RelevanceAgent, ResultAgent
from schema_to_workforce.rag.evidence_context import (
    EVIDENCE_VERSION, EvidenceContext, format_evidence, select_evidence, validate_evidence_groups,
)
from schema_to_workforce.utils.treaty_structure import parse_pages, read_outline
from schema_to_workforce.rag.chunker import ChunkingStrategy, DocumentChunker
from schema_to_workforce.utils.pdf_parser import PDFParser

WORKSPACE = next((p for p in Path(__file__).resolve().parents if (p / "测试").is_dir()), Path(__file__).resolve().parents[2])


def evidence(cid, text, article="", **meta):
    return {"id": cid, "content": text, "metadata": {"source": "fixture.pdf",
        "article_heading": article, "section_path": [article] if article else [], **meta}}


def single_group(chunk):
    return {"sufficient": True, "chunk_ids": [chunk["id"]], "direct_chunk_ids": [chunk["id"]],
            "quotes": [{"chunk_id": chunk["id"], "quote": chunk["content"]}], "connections": []}


def pair_group(a, b):
    return {"sufficient": True, "chunk_ids": [a["id"], b["id"]], "direct_chunk_ids": [a["id"]],
        "quotes": [{"chunk_id": c["id"], "quote": c["content"]} for c in (a, b)],
        "connections": [{"from_id": a["id"], "to_id": b["id"], "quote_chunk_id": b["id"],
                         "quote": b["content"], "relationship": "explicit applicability to Article 1"}]}


def no_evidence(**kwargs):
    return {"overall_sufficient": False, "passed_chunks_count": 0, "total_chunks_count": 0,
            "evidence_groups": [], "chunks": [], "evidence_version": EVIDENCE_VERSION,
            "missing_evidence": ["data-flow obligation and applicable exception"],
            "retry_queries": ["cross border information transfer applicable exceptions"]}


def test_cross_page_continuation_and_inline_reference_do_not_change_scope():
    outline = parse_pages([
        "TITLE IV\nTRADE IN SERVICES AND ELECTRONIC COMMERCE\nCHAPTER 6\nELECTRONIC COMMERCE\n"
        "ARTICLE 163\nRegulatory Dialogue\n1. The Parties shall maintain a dialogue.",
        "EU/CO/PE/en 203\n2. The Parties shall exchange legislation.\n"
        "Annex VII (List of Commitments) shall apply.\nARTICLE 164\nProtection of Personal Data\n"
        "The Parties shall endeavour to maintain regulations.\n"
        "ARTICLE 165\nPaperless Trading\nThe Parties shall endeavour to provide documents."
    ], "fixture.pdf")
    articles = {s.number: s for s in outline if s.kind == "ARTICLE"}
    assert "exchange legislation" in articles["163"].body
    assert "Annex VII" in articles["163"].body
    assert "exchange legislation" not in articles["164"].body
    assert "documents" not in articles["164"].body
    assert articles["163"].page_end == 2
    assert articles["164"].metadata["title_heading"].startswith("TITLE IV")
    assert "CHAPTER 6 ELECTRONIC COMMERCE" in articles["164"].section_path


def test_old_mixed_chunk_shows_separate_articles_without_source_pdf():
    chunk = evidence("mixed", "2. The Parties shall cooperate.\n\nARTICLE 164 Protection of Personal Data\n"
        "The Parties shall endeavour to protect data.\n\nARTICLE 165 Paperless Trading\n"
        "The Parties shall endeavour to use electronic documents.")
    text = format_evidence([chunk])
    assert text.count("SEPARATE ARTICLE") == 2
    assert "ID=mixed" in text
    assert "Location: unresolved" in text


def test_exception_keywords_do_not_automatically_add_unrequested_articles():
    source = "fixture.pdf"
    outline = parse_pages(["CHAPTER 6\nElectronic Commerce\nARTICLE 1\nData Transfers\n"
        "Each Party shall permit information transfers.\nCHAPTER 15\nExceptions\n"
        "ARTICLE 2\nGeneral Exceptions\nNothing in this Agreement prevents necessary privacy measures."], source)
    seed = next(s for s in outline if s.kind == "ARTICLE" and s.number == "1")
    ctx = EvidenceContext()
    ctx._outline = lambda _: tuple(outline)
    result = ctx.expand([{"id": "flow", "content": seed.text, "metadata": seed.metadata}],
                        "Are data transfers subject to exceptions?")
    assert len(result) == 1 and result[0]["id"] == "flow"
    assert result[0]["content"] == seed.text
    assert not any(c["metadata"].get("article_heading") == "ARTICLE 2" for c in result)


def test_bundle_uses_a_set_evaluation_prompt_instead_of_single_chunk_scoring(monkeypatch):
    import schema_to_workforce.agents.agents as agents_module
    chunk = evidence("flow", "Each Party shall permit information transfers.")
    captured = []
    class FakeChat:
        def __init__(self, system_message, model):
            captured.append(system_message.content)
        def step(self, prompt):
            captured.append(prompt)
            return SimpleNamespace(msg=SimpleNamespace(content=json.dumps({
                "evidence_groups": [single_group(chunk)], "missing_evidence": [], "retry_queries": []})))
    monkeypatch.setattr(agents_module, "ChatAgent", FakeChat)
    agent = RelevanceAgent.__new__(RelevanceAgent)
    agent.model = object()
    result = agent._evaluate_bundle("data flows", "", [chunk], [])
    assert "not scoring a single passage" in captured[0]
    assert "SCORING SCALE" not in captured[0]
    assert "ID=flow" in captured[1]
    assert validate_evidence_groups(result, [chunk])[0]


def test_real_pdf4_restores_title_and_financial_sector_scope():
    outline = read_outline(WORKSPACE / "测试/4.pdf")
    articles = {s.number: s for s in outline if s.kind == "ARTICLE"}
    assert articles["157"].metadata["title_heading"].startswith("TITLE IV")
    assert any("FINANCIAL SERVICES" in p for p in articles["157"].section_path)
    assert any("CHAPTER 6 ELECTRONIC COMMERCE" in p for p in articles["164"].section_path)
    assert "such cooperation" in articles["163"].body
    assert "such cooperation" not in articles["164"].body
    assert "pr ivacy" in articles["167"].body  # preserve pypdf's original spacing
    assert "necessary to secure compliance" in articles["167"].body
    assert articles["167"].page_num == 205


def test_real_pdf4_chunking_does_not_drop_articles_inside_short_parent_sections():
    docs = PDFParser().parse(WORKSPACE / "测试/4.pdf")
    chunks = DocumentChunker(strategy=ChunkingStrategy.HIERARCHICAL,
        chunk_size=700, chunk_overlap=120).chunk_document(docs)
    expected = {d.metadata["article_heading"] for d in docs if d.metadata.get("article_heading")}
    retained = {c.metadata["article_heading"] for c in chunks if c.metadata.get("article_heading")}
    assert retained == expected
    assert "ARTICLE 167" in retained
    assert "ARTICLE 164" in retained
    assert "ARTICLE 157" in retained


def test_real_pdf4_old_retrieval_is_preserved_without_eager_exception_expansion():
    run = json.loads((WORKSPACE / "测试/pdf4_hierarchical_700_120_deepseek_frontend_settings_20260807_115406/13_2_1_6.json").read_text())
    raw = run["stages"]["retriever"]["output"]["results"]
    assert not any("ARTICLE 167" in c["content"] for c in raw)
    ctx = EvidenceContext()
    expanded = ctx.expand(raw, run["decompose"]["question"], run["decompose"]["explanation"])
    assert [(c["id"], c["content"]) for c in expanded] == [(c["id"], c["content"]) for c in raw]
    assert all(not c["metadata"].get("scope_context") for c in expanded)
    assert not any(c["metadata"].get("article_heading") == "ARTICLE 167" for c in expanded)


def test_real_pdf3_targeted_search_finds_computing_location_rule():
    ctx = EvidenceContext([str(WORKSPACE / "测试/3.pdf")])
    results = ctx.search("location of computing facilities use or locate condition for conducting business")
    assert results
    assert any("Location of Computing Facilities" in c["content"] for c in results)
    assert all(c["metadata"]["retrieval_queries"] for c in results)


def test_real_pdf5_chapter_reference_list_uses_actual_chapters_not_contents():
    source = WORKSPACE / "测试/5.pdf"
    outline = read_outline(source)
    seed = next(s for s in outline if s.kind == "ARTICLE" and s.number == "71")
    ctx = EvidenceContext()
    expanded = ctx.expand([{"id": "old-seed", "content": seed.text, "metadata": seed.metadata}],
                         "Is electronic commerce reconciled with intellectual property?")
    resolved = {l.get("reference"): l.get("resolved_title") for l in ctx.links if l["status"] == "resolved"}
    titles = {l["resolved_title"] for l in ctx.links if l["status"] == "resolved"}
    assert titles >= {"Trade in Goods", "Trade in Services", "Investment", "Intellectual Property"}
    assert len(expanded) == 1 and expanded[0]["content"] == seed.text
    ref = next(r for r in expanded[0]["metadata"]["scope_references"] if r.get("resolved_title") == "Intellectual Property")
    fetched = ctx.retrieve_scope(expanded, [{"chunk_id": "old-seed", "reference_id": ref["reference_id"],
        "reason": "Need the explicitly referenced IP chapter heading to identify the priority rule's target."}])
    assert len(fetched) == 1 and fetched[0]["metadata"]["chapter_heading"] == "CHAPTER 11 Intellectual Property"
    assert not fetched[0]["metadata"]["article_heading"]


def test_reference_list_resolves_chapter_titles_and_relevant_articles(tmp_path, monkeypatch):
    source = str(tmp_path / "agreement.pdf")
    outline = parse_pages(["CHAPTER 2\nMarket Access\nARTICLE 2.1\nGoods\nTrade in goods.\n"
        "CHAPTER 6\nFinancial Services\nARTICLE 6.1\nData Processing\nFinancial services.\n"
        "CHAPTER 9\nElectronic Commerce\nARTICLE 9.1\nRelation to Other Chapters\n"
        "In the event of any inconsistency between this Chapter and Chapter 2, 6, 9 or 11, "
        "the Chapter other than this Chapter shall prevail to the extent of the inconsistency.\n"
        "CHAPTER 11\nIntellectual Property\nARTICLE 11.1\nCopyright\nCopyright protects intellectual property."], source)
    ctx = EvidenceContext()
    monkeypatch.setattr(ctx, "_outline", lambda _: tuple(outline))
    seed = next(s for s in outline if s.number == "9.1")
    expanded = ctx.expand([{"id": "seed", "content": seed.text, "metadata": seed.metadata}],
        "Does electronic commerce reconcile intellectual property?")
    links = ctx.report()["cross_references"]
    assert {l["resolved_title"] for l in links if l["status"] == "resolved"} >= {
        "Market Access", "Financial Services", "Electronic Commerce", "Intellectual Property"}
    assert len(expanded) == 1
    assert not any(c["metadata"].get("article_heading") == "ARTICLE 11.1" for c in expanded)


def test_external_gats_reference_does_not_resolve_to_local_article():
    source = "fixture.pdf"
    outline = parse_pages(["CHAPTER 1\nServices\nARTICLE 1\nScope\n"
        "Article XIV of the GATS applies mutatis mutandis.\n"
        "ARTICLE XIV\nUnrelated Local Article\nThis is a different local rule."], source)
    ctx = EvidenceContext()
    ctx._outline = lambda _: tuple(outline)
    seed = next(s for s in outline if s.kind == "ARTICLE" and s.number == "1")
    ctx.expand([{"id": "seed", "content": seed.text, "metadata": seed.metadata}], "exceptions")
    assert any(l["status"] == "external_reference" for l in ctx.links)
    assert not any(l.get("resolved_title") == "Unrelated Local Article" for l in ctx.links)


def test_score3_auxiliary_evidence_is_retained_when_combination_is_sufficient():
    a = evidence("flow", "Each Party shall permit cross-border transfer of information.", "ARTICLE 1")
    b = evidence("exception", "Article 1 is subject to necessary privacy protection measures.", "ARTICLE 2")
    agent = RelevanceAgent.__new__(RelevanceAgent)
    agent._evaluate_chunk = lambda index, source, content, question, explanation: {
        "index": index, "source": source, "score": 3, "judge_passed": False,
        "evidence_role": "supplementary", "reasoning": "requires related provision", "confidence": "medium"}
    agent._evaluate_bundle = lambda *args: {"evidence_groups": [pair_group(a, b)], "missing_evidence": []}
    evaluation = agent.evaluate("Are data transfers subject to exceptions?", [a, b])
    assert evaluation["overall_sufficient"] is True
    assert all(c["individually_passed"] is False for c in evaluation["chunks"])
    selected = select_evidence(evaluation, [a, b])
    assert [(c["id"], c["evidence_role"]) for c in selected] == [
        ("flow", "direct"), ("exception", "supplementary")]


def test_generic_privacy_article_cannot_supply_an_unconnected_data_flow_exception():
    a = evidence("flow", "Each Party shall permit cross-border transfer of information.", "ARTICLE 1")
    b = evidence("privacy", "The Parties shall endeavour to protect personal data.", "ARTICLE 164")
    group = pair_group(a, b)
    group["connections"] = []
    accepted, errors = validate_evidence_groups({"evidence_groups": [group]}, [a, b])
    assert accepted == []
    assert "connection" in errors[0]


@pytest.mark.parametrize("mutation", ["invented_id", "invented_quote", "string_boolean"])
def test_evidence_group_validation_rejects_unverifiable_claims(mutation):
    a = evidence("real", "Each Party shall permit cross-border transfer of information.", "ARTICLE 1")
    group = single_group(a)
    if mutation == "invented_id":
        group["chunk_ids"] = ["missing"]
    elif mutation == "invented_quote":
        group["quotes"][0]["quote"] = "All data transfers are unrestricted under Article 1."
    else:
        group["sufficient"] = "false"
    accepted, _ = validate_evidence_groups({"evidence_groups": [group]}, [a])
    assert accepted == []


def test_independent_relevance_evidence_survives_another_bad_quote():
    soft = evidence("soft", "The Parties shall endeavour to maintain personal data regulations.")
    hard = evidence("hard", "Each Party shall adopt adequate safeguards for personal data.")
    group = {"sufficient": True, "support_mode": "any_one",
        "chunk_ids": ["soft", "hard"], "direct_chunk_ids": ["soft", "hard"],
        "quotes": [{"chunk_id": "soft", "quote": "The Parties shall endeavour... regulations."},
                   {"chunk_id": "hard", "quote": hard["content"]}]}
    accepted, errors = validate_evidence_groups({"evidence_groups": [group]}, [soft, hard])
    assert accepted[0]["chunk_ids"] == ["hard"]
    assert accepted[0]["direct_chunk_ids"] == ["hard"]
    assert errors and "soft" in errors[0]
    assert select_evidence({"evidence_groups": accepted}, [soft, hard])[0]["id"] == "hard"


def test_explicit_source_selection_copies_original_pdf_spacing():
    article = evidence("privacy", "Each Party shall adopt adequate safeguards for the right to pr ivacy.")
    group = single_group(article)
    group["quotes"] = [{"chunk_id": "privacy", "use_source_text": True}]
    accepted, errors = validate_evidence_groups({"evidence_groups": [group]}, [article])
    assert not errors
    assert accepted[0]["quotes"][0]["quote"] == article["content"]
    assert accepted[0]["quotes"][0]["quote_origin"] == "original_chunk"
    group["chunk_ids"] = group["direct_chunk_ids"] = ["invented"]
    group["quotes"] = [{"chunk_id": "invented", "use_source_text": True}]
    assert not validate_evidence_groups({"evidence_groups": [group]}, [article])[0]


def test_combined_relevance_group_still_requires_all_necessary_quotes():
    flow = evidence("flow", "Each Party shall permit cross-border transfer of information.")
    exception = evidence("exception", "Article 1 is subject to necessary privacy protection measures.")
    group = pair_group(flow, exception)
    group["support_mode"] = "combined"
    group["quotes"][1]["quote"] = "Necessary privacy... measures."
    assert not validate_evidence_groups({"evidence_groups": [group]}, [flow, exception])[0]


def test_relevance_quote_failure_is_repaired_against_same_sources_without_rag():
    article = evidence("privacy", "Each Party shall adopt adequate safeguards for personal data.")
    agent = RelevanceAgent.__new__(RelevanceAgent)
    agent.max_retries = 3
    agent.retrieve_fn = lambda **_: pytest.fail("Citation error must not become a PDF search")
    agent._evaluate_chunk = lambda index, *args: {"index": index, "score": 5,
        "judge_passed": True, "evidence_role": "direct", "reasoning": "direct original rule"}
    calls = []
    def bundle(question, explanation, chunks, judgments, repair_errors=None):
        calls.append(repair_errors)
        group = single_group(article)
        group["quotes"] = [{"chunk_id": "privacy", "use_source_text": True}] if repair_errors else [
            {"chunk_id": "privacy", "quote": "Each Party shall adopt... safeguards."}]
        return {"evidence_groups": [group], "missing_evidence": [], "raw_model_output": "saved reply"}
    agent._evaluate_bundle = bundle
    result = agent.evaluate_with_retrieval("personal data protection", "", [article], {"top_k": 5}, retrieval_policy="legacy_1019")
    assert result["overall_sufficient"]
    assert result["chunks"][0]["retained_for_judges"]
    assert calls[0] is None and calls[1]
    assert len(result["retrieval_attempts"]) == 1
    assert len(result["bundle_evaluations"]) == 2
    assert result["bundle_evaluations"][0]["validation_errors"]


def test_unrepaired_relevance_quotes_are_reported_as_validation_not_missing_evidence():
    article = evidence("privacy", "Each Party shall adopt adequate safeguards for personal data.")
    agent = RelevanceAgent.__new__(RelevanceAgent)
    agent.max_retries = 3
    agent.retrieve_fn = lambda **_: pytest.fail("Validation errors must not enter retrieval queries")
    agent._evaluate_chunk = lambda index, *args: {"index": index, "score": 5, "judge_passed": True}
    group = single_group(article)
    group["quotes"][0]["quote"] = "Each Party shall adopt... safeguards."
    agent._evaluate_bundle = lambda *args, **kwargs: {"evidence_groups": [group],
        "missing_evidence": ["Every retained chunk requires a verbatim quote found in its source text."]}
    result = agent.evaluate_with_retrieval("personal data protection", "", [article], {"top_k": 5}, retrieval_policy="legacy_1019")
    assert not result["overall_sufficient"]
    assert result["validation_blocked"]
    assert result["missing_evidence"] == []
    assert result["validation_errors"]
    assert "privacy" in result["chunks"][0]["retention_reason"]
    assert len(result["retrieval_attempts"]) == 1


def test_retry_changes_query_and_keeps_earlier_auxiliary_chunk():
    a = evidence("earlier", "Article 1 is subject to necessary privacy protection measures.")
    b = evidence("later", "Each Party shall permit cross-border transfer of information.")
    queries = []
    seen = []
    agent = RelevanceAgent.__new__(RelevanceAgent)
    agent.max_retries = 3
    def retrieve(**params):
        queries.append(params["query_override"])
        return [b]
    def evaluate(question, chunks, explanation):
        seen.append([c["id"] for c in chunks])
        if any(c["id"] == "later" for c in chunks):
            return {"overall_sufficient": True, "passed_chunks_count": 2,
                    "evidence_groups": [pair_group(b, a)]}
        return no_evidence()
    agent.retrieve_fn = retrieve
    agent.evaluate = evaluate
    result = agent.evaluate_with_retrieval("data-flow exceptions", "", [a], {"top_k": 5}, retrieval_policy="legacy_1019")
    assert queries and queries[0] == "cross border information transfer applicable exceptions"
    assert seen == [["earlier"], ["earlier", "later"]]
    assert {c["id"] for c in result["best_chunks"]} == {"earlier", "later"}
    assert result["retrieval_attempts"][1]["queries"] == queries


@pytest.mark.parametrize("empty_initial,legacy_cache", [(False, False), (True, False), (False, True)])
def test_workflow_never_sends_rejected_chunks_to_judges(monkeypatch, empty_initial, legacy_cache):
    query_calls = []
    rejected = evidence("rejected", "The Parties shall cooperate on paperless trading.")
    class FakeRag:
        indexed_docs = []
        def set_hybrid_alpha(self, value):
            pass
        def query(self, query, **kwargs):
            query_calls.append(query)
            return [] if empty_initial and len(query_calls) == 1 else [rejected]
    class FakeDecompose:
        def __init__(self, *args):
            pass
        def decompose(self, query):
            return DecomposeResult(question=query, explanation="data transfers and exceptions", coding_scheme=[
                CodingOption(code="0", label="no"), CodingOption(code="1", label="yes")])
    class FakeRelevance(RelevanceAgent):
        def __init__(self, *args, retrieve_fn=None, **kwargs):
            self.retrieve_fn = retrieve_fn
            self.max_retries = 3
        def screen_candidates(self, question, chunks, explanation=""):
            return {"chunks": [{"chunk_id": c["id"], "context_status": "irrelevant",
                                "reasoning": "Fixture: unrelated source."} for c in chunks]}
    def forbidden(*args, **kwargs):
        raise AssertionError("Judge must not be called without relevant evidence")
    monkeypatch.setattr(workflow, "DecomposeAgent", FakeDecompose)
    monkeypatch.setattr(workflow, "RelevanceAgent", FakeRelevance)
    monkeypatch.setattr(workflow, "JudgeAgent", forbidden)
    class EmptyResult:
        def __init__(self, *args, **kwargs): pass
        def aggregate(self, query, judges, context, task):
            assert not judges and not context["chunks"]
            return {"assigned_code": None, "final_code": None, "null_reason": "no_relevant_evidence",
                    "coding_status": "no_relevant_evidence", "answer": "No relevant evidence was supplied."}
    monkeypatch.setattr(workflow, "ResultAgent", EmptyResult)
    pipeline = workflow.MultiAgentPipeline(rag_pipeline=FakeRag())
    cached = {"decompose": {"output": FakeDecompose().decompose("data-flow exceptions").model_dump()},
              "retriever": {"output": {"results": [rejected]}},
              "relevance": {"output": {"overall_sufficient": False, "best_chunks": [rejected]}},
              "judges": {"output": [{"assigned_code": 1}]}}
    result = pipeline.run_pipeline("data-flow exceptions", from_step=5 if legacy_cache else 0,
                                   cached_stages=cached if legacy_cache else None)
    assert result["success"] is True
    assert result["assigned_code"] is None
    assert result["coding_status"] == "no_relevant_evidence"
    assert result["stages"]["judges"]["status"] == "skipped"
    assert result["stages"]["result"]["output"]["final_code"] is None
    assert query_calls  # includes targeted retrieval even when the first RAG returned nothing
    if legacy_cache:
        assert "legacy" in result["cache_notice"]


@pytest.mark.parametrize("invalid", [False, True])
def test_result_requires_real_citations_for_complete_evidence_group(invalid):
    a = evidence("flow", "Each Party shall permit cross-border transfer of information.", "ARTICLE 1")
    group = single_group(a)
    payload = {"final_code": "2", "final_answer": "yes", "confidence": "high", "scope_checks": [],
        "evidence_groups": [single_group(a)],
        "citations": [{"chunk_id": "flow", "quote": "An invented quotation which is absent." if invalid else a["content"], "role": "support"}]}
    agent = ResultAgent.__new__(ResultAgent)
    agent.prompt_template = ResultAgent.DEFAULT_PROMPT
    agent.agent = SimpleNamespace(step=lambda prompt: SimpleNamespace(msg=SimpleNamespace(content=json.dumps(payload))))
    decompose = DecomposeResult(question="data transfers", explanation="", coding_scheme=[CodingOption(code="2", label="hard")])
    result = agent.aggregate("data transfers", [], {"chunks": [a], "relevance": {"evidence_groups": [group]}}, decompose)
    assert result["assigned_code"] == "2"
    assert result["coding_status"] == "coded"
    assert result["review_required"] is invalid
    assert result["code_validated"] is not invalid
    if invalid:
        assert result["model_proposed_code"] == "2"
        assert "invented quotation" in result["raw_model_output"]
        assert result["citation_validation_errors"]


def test_one_supporting_citation_is_enough_among_five_independent_articles():
    chunks = [evidence(f"article-{i}", f"Each Party shall adopt privacy safeguards under provision {i}.", f"ARTICLE {i}")
              for i in range(1, 6)]
    group = {"sufficient": True, "support_mode": "any_one",
        "chunk_ids": [c["id"] for c in chunks], "direct_chunk_ids": [c["id"] for c in chunks],
        "quotes": [{"chunk_id": c["id"], "quote": c["content"]} for c in chunks], "connections": []}
    payload = {"final_code": "2", "final_answer": "yes", "confidence": "high", "scope_checks": [],
        "evidence_groups": [single_group(chunks[1])],
        "citations": [{"chunk_id": chunks[1]["id"], "quote": chunks[1]["content"], "role": "support"}]}
    agent = ResultAgent.__new__(ResultAgent)
    agent.prompt_template = ResultAgent.DEFAULT_PROMPT
    agent.agent = SimpleNamespace(step=lambda _: SimpleNamespace(msg=SimpleNamespace(content=json.dumps(payload))))
    decompose = DecomposeResult(question="data protection", explanation="", coding_scheme=[CodingOption(code="2", label="hard")])
    result = agent.aggregate("data protection", [], {"chunks": chunks, "relevance": {"evidence_groups": [group]}}, decompose)
    assert result["assigned_code"] == "2"
    assert len(result["citations"]) == 1
    assert result["citation_validation"] == "passed"


def test_required_exception_cannot_be_omitted_but_other_context_is_not_mandatory():
    from schema_to_workforce.rag.evidence_context import citation_supports_group
    flow = evidence("flow", "Each Party shall permit cross-border data transfers.", "ARTICLE 1")
    exception = evidence("exception", "Article 1 is subject to necessary privacy measures.", "ARTICLE 2")
    group = pair_group(flow, exception)
    group["support_mode"] = "combined"
    assert citation_supports_group(group, {"flow"}) is False
    assert citation_supports_group(group, {"flow", "exception"}, {"flow"}) is True
    single = {"support_mode": "any_one", "chunk_ids": ["flow"], "direct_chunk_ids": ["flow"]}
    assert citation_supports_group(single, {"flow"}, set()) is False


def test_unverified_extra_citation_does_not_block_valid_main_support():
    main = evidence("main", "Each Party shall adopt adequate privacy safeguards.", "ARTICLE 1")
    payload = {"final_code": "2", "final_answer": "yes", "confidence": "high", "scope_checks": [],
        "evidence_groups": [single_group(main)],
        "citations": [{"chunk_id": "main", "quote": main["content"], "role": "support"},
                      {"chunk_id": "unknown", "quote": "An optional context quote which is not in the evidence.", "role": "context"}]}
    agent = ResultAgent.__new__(ResultAgent)
    agent.prompt_template = ResultAgent.DEFAULT_PROMPT
    agent.agent = SimpleNamespace(step=lambda _: SimpleNamespace(msg=SimpleNamespace(content=json.dumps(payload))))
    decompose = DecomposeResult(question="data protection", explanation="", coding_scheme=[CodingOption(code="2", label="hard")])
    result = agent.aggregate("data protection", [], {"chunks": [main], "relevance": {"evidence_groups": [single_group(main)]}}, decompose)
    assert result["assigned_code"] == "2"
    assert len(result["citations"]) == 1
    assert result["citation_warnings"]


def test_full_workflow_excludes_explicitly_unrelated_evidence_and_keeps_final_citations(monkeypatch):
    direct = evidence("flow", "Each Party shall permit cross-border transfer of information.", "ARTICLE 1")
    unrelated = evidence("other", "The Parties shall cooperate on paperless trading.", "ARTICLE 2")
    judge_inputs = []
    # This original regression isolates filtering/citations with fixture.pdf;
    # real source-backed scope enrichment is covered in test_1013_scope.py.
    monkeypatch.setattr(workflow.EvidenceContext, "expand", lambda self, chunks, *args: chunks)
    class FakeRag:
        indexed_docs = []
        def set_hybrid_alpha(self, value):
            pass
        def query(self, *args, **kwargs):
            return [direct, unrelated]
    class OfflineRelevance(RelevanceAgent):
        def __init__(self, *args, retrieve_fn=None, **kwargs):
            self.retrieve_fn = retrieve_fn
            self.max_retries = 3
        def _evaluate_chunk(self, index, source, content, question, explanation):
            return {"index": index, "score": 5 if "ID=flow" in content else 1,
                        "judge_passed": "ID=flow" in content, "reasoning": "offline response",
                        "context_status": "sufficient" if "ID=flow" in content else "irrelevant"}
        def _evaluate_bundle(self, *args):
            return {"evidence_groups": [single_group(direct)], "missing_evidence": []}
    class OfflineJudge:
        def __init__(self, *args, **kwargs):
            pass
        def evaluate(self, query, context, *args):
            judge_inputs.append([c["id"] for c in context["chunks"]])
            return {"assigned_code": 2, "reasoning": "mandatory transfer rule"}
    class OfflineResult(ResultAgent):
        def __init__(self, *args, **kwargs):
            self.prompt_template = self.DEFAULT_PROMPT
            response = {"final_code": "2", "final_answer": "yes", "confidence": "high", "scope_checks": [],
                "evidence_groups": [single_group(direct)],
                "citations": [{"chunk_id": direct["id"], "quote": direct["content"], "role": "support"}]}
            self.agent = SimpleNamespace(step=lambda _: SimpleNamespace(msg=SimpleNamespace(content=json.dumps(response))))
    monkeypatch.setattr(workflow, "RelevanceAgent", OfflineRelevance)
    monkeypatch.setattr(workflow, "JudgeAgent", OfflineJudge)
    monkeypatch.setattr(workflow, "ResultAgent", OfflineResult)
    decompose = DecomposeResult(question="Does the agreement allow data transfers?", explanation="",
        coding_scheme=[CodingOption(code="0", label="no"), CodingOption(code="2", label="hard")])
    result = workflow.MultiAgentPipeline(FakeRag()).run_pipeline(decompose.question,
        from_step=1, cached_stages={"decompose": {"output": decompose.model_dump()}})
    assert result["success"] is True
    assert judge_inputs == [["flow"], ["flow"], ["flow"]]
    assert result["assigned_code"] == "2"
    assert result["citations"][0]["chunk_id"] == "flow"
    assert result["stages"]["result"]["output"]["citation_validation"] == "passed"


def test_uploaded_source_is_kept_for_later_cross_chapter_context(tmp_path, monkeypatch):
    import asyncio
    import io
    from fastapi import UploadFile
    from schema_to_workforce.backend.routes import databases
    captured = []
    class FakePipeline:
        def index_documents(self, paths):
            captured.extend(paths)
            return {"chunked": 1, "errors": []}
    monkeypatch.setattr(databases, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(databases, "get_or_create_pipeline", lambda _: FakePipeline())
    source = b"%PDF source must remain available for context lookup"
    result = asyncio.run(databases.index_documents("fixture-db", [UploadFile(filename="4.pdf", file=io.BytesIO(source))]))
    assert result["chunked"] == 1
    assert len(captured) == 1
    assert captured[0].read_bytes() == source
