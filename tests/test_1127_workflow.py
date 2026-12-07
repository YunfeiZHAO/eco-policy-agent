"""1127 routing and source-preservation contracts; no model/network calls."""
from copy import deepcopy

import pytest

from schema_to_workforce.agents.agents import RelevanceAgent
from schema_to_workforce.rag.article_handoff import collapse_articles
from schema_to_workforce.rag.evidence_context import EvidenceContext
from schema_to_workforce.utils.treaty_structure import heading_match, parse_pages


def context(text):
    outline = tuple(parse_pages([text], "1127-fixture.pdf"))
    ctx = EvidenceContext(["1127-fixture.pdf"])
    ctx._outline = lambda _: outline
    ctx._health = lambda _: {"checked": True, "suspect_pages": []}
    return ctx, outline


def run(initial, screen, retrieve=None, ctx=None, rounds=3):
    agent = RelevanceAgent.__new__(RelevanceAgent)
    agent.max_retries, agent.retrieve_fn, agent.screen_candidates = rounds, retrieve, screen
    return agent.evaluate_with_retrieval("Trade rule?", "", initial, {"top_k": 5},
        context_expander=ctx.expand if ctx else None, scope_retriever=ctx.retrieve_scope if ctx else None)


def chunk(cid):
    return {"id": cid, "content": f"Provision {cid}", "metadata": {"source": "fixture.pdf"}}


@pytest.mark.parametrize("heading,number", [
    ("Article 7-03", "7-03"), ("ARTICLE 7–03", "7-03"),
    ("article 7 ‑ 03", "7-03"), ("Art. 7.03: Services", "7.03"),
    ("Artículo 7-03", "7-03"), ("Artigo 12", "12"), ("Artikel IV", "IV"),
    ("ARTICLE １２．３", "12.3"), ("Article 12bis", "12BIS"),
    ("Article 7-03. Services", "7-03"), ("Article 12A", "12A"),
])
def test_heading_formats(heading, number):
    found = heading_match(heading)
    assert found and found.group(1).upper() == "ARTICLE" and found.group(2).upper() == number


@pytest.mark.parametrize("line", ["Article 7-03 shall apply.", "Article 7-03 of this Agreement",
    "Article 7–03 applies to services", "Article 2 referred to above"])
def test_inline_references_do_not_become_headings(line):
    assert heading_match(line) is None


def test_split_label_number_and_page_break():
    for pages in (["CHAPTER 7\nRules\nArt.\n7-03\nServices\nThe duty shall apply."],
                  ["CHAPTER 7\nRules\nArticle", "7-03\nServices\nThe duty shall apply."],
                  ["CHAPTER 7\nRules\nArticle 7-\n03\nServices\nThe duty shall apply."]):
        article = next(s for s in parse_pages(pages, "split.pdf") if s.kind == "ARTICLE")
        assert article.number == "7-03" and article.body == "The duty shall apply."


def test_original_reported_hyphenated_passage_is_not_replaced_by_chapter():
    text = ("CHAPTER 7\nOther Provisions\nAgreement on Technical Barrier s to Trade.\n"
        "Article 7-03\nSanitary and Phytosanitary Measures\nThe Parties confirm their rights and obligations relating to sanitary measures.\n"
        "Article 7-04\nServices\nThe Parties confirm their rights and obligations relating to trade in services.\n"
        "Article 7-05\nIntellectual Property\nThe Parties confirm their intellectual property rights.\n")
    ctx, outline = context(text)
    assert [s.number for s in outline if s.kind == "ARTICLE"] == ["7-03", "7-04", "7-05"]
    raw = {"id": "old-chapter-fragment", "content": text.split("Other Provisions\n")[1],
           "metadata": {**outline[0].metadata, "location_metadata_version": "1014-2-location-v2-numbered-chapters"}}
    prepared = ctx.expand([raw], "Services?")[0]
    assert prepared["content"] == raw["content"]
    assert prepared["metadata"]["article_location_status"] == "mixed"
    assert not prepared["metadata"]["article_completion_allowed"]
    assert not prepared["metadata"].get("structural_only")


def test_all_searches_finish_before_one_screen_and_context_batch():
    events = []
    def retrieve(**kwargs):
        events.append("search")
        return [chunk(str(len(events)))]
    def screen(q, chunks, e):
        events.append("screen")
        assert events == ["search", "search", "search", "screen"]
        assert len(chunks) == 4
        return {}
    result = run([chunk("A")], screen, retrieve)
    assert result["retrieval_summary"]["search_rounds"] == 3
    assert result["retrieval_summary"]["relevance_evaluations"] == 1
    assert [a["kind"] for a in result["evidence_attempts"]] == ["search", "search", "search", "screening"]


def test_final_search_full_article_prevents_earlier_fragment_screening():
    ctx, outline = context("ARTICLE 1\nRule\nA necessary binding duty applies.\nA final qualification also applies.")
    article = ctx._as_chunk(outline[0])
    fragment = {**deepcopy(article), "id": "fragment", "content": "A necessary binding duty applies."}
    fragment["metadata"]["context_complete"] = False
    seen = []
    def screen(q, chunks, e):
        seen.extend(c["id"] for c in chunks)
        return {}
    result = run([fragment], screen, lambda **kwargs: [article], ctx)
    assert seen == [article["id"]]
    assert result["article_replacements"] == {"fragment": article["id"]}


def test_multiple_fragments_only_extract_one_full_article_without_rescreen():
    ctx, outline = context("ARTICLE 1\nRule\nFirst required duty shall apply.\nSecond required duty shall apply.")
    full = ctx._as_chunk(outline[0])
    children = [{"id": str(i), "content": line, "metadata": {**full["metadata"], "context_complete": False}}
                for i, line in enumerate(outline[0].body.splitlines())]
    extracts, screens = [], []
    original = ctx._as_chunk
    def extract(section, *args, **kwargs):
        extracts.append(section.section_id)
        return original(section, *args, **kwargs)
    ctx._as_chunk = extract
    def screen(q, chunks, e):
        screens.append(len(chunks))
        return {"scope_requests": [{"chunk_id": c["id"], "request_type": "continuation", "reason": "Read the full rule."} for c in chunks]}
    result = run(children, screen, ctx=ctx, rounds=1)
    assert extracts == [full["id"]] and screens == [2]
    assert result["best_chunks"][0]["content"] == full["content"]
    assert len(result["best_chunks"]) == 1 and not result["scope_requests"]
    assert [x["status"] for x in result["context_retrieval_outcomes"]] == ["resolved", "reused"]


def test_unlocated_original_is_kept_and_completion_flag_is_nonblocking():
    ctx, outline = context("CHAPTER 7\nRules\nAn operative rule shall remain available.")
    raw = {"id": "raw", "content": outline[0].body, "metadata": outline[0].metadata}
    result = run([raw], lambda *a: {"scope_requests": [{"chunk_id": "raw", "request_type": "continuation", "reason": "Need the whole Article."}]}, ctx=ctx)
    assert result["best_chunks"][0]["content"] == raw["content"]
    assert not result["scope_requests"] and not result["missing_evidence"]
    assert result["has_judge_candidates"] and not result["validation_blocked"]
    assert result["article_location_reviews"][0]["message"] == "无法确定所属 Article"
    assert result["article_location_reviews"][0]["blocking"] is False


def test_mixed_chunk_not_completed_even_with_explicit_continuation_target():
    ctx, outline = context("CHAPTER 1\nRules\nARTICLE 1\nA\nThe first operative provision shall apply.\n"
        "CHAPTER 2\nOther\nARTICLE 2\nB\nThe second operative provision shall apply.")
    articles = [s for s in outline if s.kind == "ARTICLE"]
    raw = {"id": "mixed", "content": "\n".join(s.text for s in articles), "metadata": {"source": "1127-fixture.pdf"}}
    result = run([raw], lambda *a: {"scope_requests": [{"chunk_id": "mixed", "request_type": "continuation",
        "target_node_id": articles[0].section_id, "reason": "Complete one of these Articles."}]}, ctx=ctx)
    assert [c["content"] for c in result["best_chunks"]] == [raw["content"]]
    assert not result["article_replacements"] and not result["scope_requests"]
    combined, aliases, _ = collapse_articles([result["best_chunks"][0], *[ctx._as_chunk(s) for s in articles]])
    assert "mixed" in {c["id"] for c in combined} and not aliases


def test_unlocated_chunk_can_still_request_article_and_chapter_references():
    ctx, outline = context("CHAPTER 7\nRules\nA chapter introduction remains original.\n"
        "ARTICLE 7-03\nRule\nA binding obligation shall apply.\nCHAPTER 8\nExceptions\n"
        "The chapter introduction shall not be fetched.\nARTICLE 8-01\nException\nA specific exception shall apply.")
    target = next(s for s in outline if s.kind == "ARTICLE" and s.number == "8-01")
    chapter = next(s for s in outline if s.kind == "CHAPTER" and s.number == "8")
    raw = {"id": "unknown", "content": "Unmapped passage: subject to Article 8–01 and Chapter 8.", "metadata": {"source": "1127-fixture.pdf"}}
    def screen(q, chunks, e):
        assert chunks[0]["content"] == raw["content"]
        return {"scope_requests": [{"chunk_id": "unknown", "request_type": "reference", "target_node_id": t.section_id,
            "reason": "Read this directly referenced qualification."} for t in (target, chapter)]}
    result = run([raw], screen, ctx=ctx)
    contents = {c["id"]: c["content"] for c in result["best_chunks"]}
    assert contents["unknown"] == raw["content"] and contents[target.section_id] == target.text
    assert "STRUCTURE CATALOGUE" in contents[chapter.section_id]
    assert "introduction shall not be fetched" not in contents[chapter.section_id]
    assert not result["scope_requests"]


def test_location_flag_is_not_forwarded_as_a_required_lookup_gap():
    from schema_to_workforce.rag.judge_inputs import judge_context
    ctx, outline = context("CHAPTER 7\nRules\nAn operative rule shall remain available.")
    raw = {"id": "raw", "content": outline[0].body, "metadata": outline[0].metadata}
    result = run([raw], lambda *a: {"scope_requests": [{"chunk_id": "raw", "request_type": "continuation", "reason": "Need the Article."}]}, ctx=ctx)
    handoff = judge_context(result["best_chunks"], result, {}, {})
    assert not handoff["context_retrieval"].get("lookup_gaps")
    assert not handoff["context_retrieval"].get("pending_requests")
    assert result["article_location_reviews"]


def test_complete_workflow_keeps_code_with_unlocated_prose(monkeypatch):
    from schema_to_workforce.agents import multi_agent_workflow as workflow
    from schema_to_workforce.agents.agents import CodingOption, DecomposeResult
    _, outline = context("CHAPTER 7\nRules\nThe Parties shall maintain consumer protection laws.")
    raw = {"id": "raw", "content": outline[0].body, "metadata": outline[0].metadata}
    class Context(EvidenceContext):
        def _outline(self, source): return outline
        def _health(self, source): return {"checked": True, "suspect_pages": []}
        def search(self, *args, **kwargs): return []
    class Rag:
        indexed_docs = []
        def set_hybrid_alpha(self, value): pass
        def query(self, *args, **kwargs): return [deepcopy(raw)]
    class Relevance(RelevanceAgent):
        def __init__(self, *args, retrieve_fn=None, **kwargs):
            self.max_retries, self.retrieve_fn = 3, retrieve_fn
        def screen_candidates(self, q, chunks, e):
            assert chunks[0]["content"] == raw["content"]
            return {}
    class Judge:
        def __init__(self, *args, **kwargs): pass
        def evaluate(self, query, evidence, resolver, task):
            assert evidence["chunks"][0]["content"] == raw["content"]
            return {"assigned_code": "1"}
    class Result:
        def __init__(self, *args, **kwargs): pass
        def aggregate(self, query, judges, evidence, task):
            assert evidence["chunks"][0]["content"] == raw["content"]
            return {"assigned_code": "1", "answer": "The original provides the duty.", "review_required": False}
    for name, value in (("EvidenceContext", Context), ("RelevanceAgent", Relevance), ("JudgeAgent", Judge), ("ResultAgent", Result)):
        monkeypatch.setattr(workflow, name, value)
    task = DecomposeResult(question="Consumer protection?", explanation="", coding_scheme=[CodingOption(code="1", label="yes")])
    result = workflow.MultiAgentPipeline(Rag()).run_pipeline(task.question, from_step=1,
        cached_stages={"decompose": {"output": task.model_dump()}})
    assert result["success"] and result["assigned_code"] == "1"
    assert result["review_required"] is False and result["article_location_reviews"]
