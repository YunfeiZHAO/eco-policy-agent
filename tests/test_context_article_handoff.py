"""Article replacement and container metadata policy; controlled routing only."""
from collections import Counter
from copy import deepcopy

import pytest
from langchain_core.documents import Document

from schema_to_workforce.agents.agents import RelevanceAgent
from schema_to_workforce.rag.article_handoff import collapse_articles
from schema_to_workforce.rag.chunker import DocumentChunker
from schema_to_workforce.rag.evidence_context import EvidenceContext
from schema_to_workforce.utils.treaty_structure import parse_pages


def sources(text=None, source="delivery.pdf"):
    text = text or ("CHAPTER 1\nDigital Trade\nCHAPTER_INTRO_PRIVATE_TEXT shall apply to this Chapter.\n"
        "ARTICLE 1\nConsumer Protection\nEach Party shall maintain consumer protection laws for electronic commerce.\n"
        "Those laws must prevent fraudulent conduct and provide effective remedies.\n"
        "Government transactions are excluded from this consumer protection obligation.\n"
        "ARTICLE 2\nDefinitions\nCovered transactions means consumer purchases through electronic commerce.\n")
    outline = tuple(parse_pages([text], source))
    ctx = EvidenceContext([source])
    ctx._outline = lambda _: outline
    ctx._health = lambda _: {"checked": True, "page_count": 1, "suspect_pages": []}
    articles = [ctx._as_chunk(s) for s in outline if s.kind == "ARTICLE"]
    return ctx, outline, articles


def fragments(article):
    body = article["content"].split("\n\n", 1)[1]
    lines = body.splitlines()
    rows = []
    for i, text in enumerate(lines):
        item = deepcopy(article)
        item.update(id=f"fragment-{i}", content=text)
        item["metadata"]["context_complete"] = False
        rows.append(item)
    return rows


def collector(ctx, chunks, request_fn=None, retrieve=None, rounds=1):
    reads = []
    agent = RelevanceAgent.__new__(RelevanceAgent)
    agent.max_retries, agent.retrieve_fn = rounds, retrieve
    def screen(q, incoming, e):
        reads.extend(deepcopy(incoming))
        return {"chunks": [{"chunk_id": c["id"], "context_status": "sufficient", "reasoning": "Useful candidate."}
                           for c in incoming],
                "scope_requests": request_fn(incoming) if request_fn else []}
    agent.screen_candidates = screen
    result = agent.evaluate_with_retrieval("Consumer protection?", "", deepcopy(chunks), {"top_k": 5},
        context_expander=ctx.expand, scope_retriever=ctx.retrieve_scope)
    return result, reads


def continuation(chunk):
    return {"chunk_id": chunk["id"], "request_type": "continuation",
            "reason": "The retrieved fragment is incomplete; read its full Article before judging exceptions."}


def test_three_fragments_request_one_article_once_and_only_fulltext_is_delivered():
    ctx, _, articles = sources()
    children = fragments(articles[0])
    extracted, original = [], ctx._as_chunk
    def extract(section, *args, **kw):
        if section.kind == "ARTICLE":
            extracted.append(section.section_id)
        return original(section, *args, **kw)
    ctx._as_chunk = extract
    result, reads = collector(ctx, children, lambda cs: [continuation(c) for c in cs])
    assert extracted == [articles[0]["id"]]
    assert [c["id"] for c in reads] == [c["id"] for c in children]
    assert [c["content"] for c in result["best_chunks"]] == [articles[0]["content"]]
    assert result["article_replacements"] == {c["id"]: articles[0]["id"] for c in children}
    assert result["retrieval_summary"]["replaced_fragments"] == 3
    assert not result["scope_requests"]
    assert all(c.get("replaced_by") == articles[0]["id"] and not c["retained_for_judges"]
               for c in result["chunks"][:3])


def test_sufficient_fragment_is_not_automatically_expanded_to_its_article():
    ctx, _, articles = sources()
    child = fragments(articles[0])[0]
    ctx._as_chunk = lambda *a, **kw: pytest.fail("No whole Article was requested")
    result, reads = collector(ctx, [child])
    assert len(reads) == 1 and result["best_chunks"][0]["content"] == child["content"]
    assert not result["article_replacements"] and not result["context_attempts"]


def test_fulltext_already_in_retrieval_prevents_child_screening_and_another_fetch():
    ctx, _, articles = sources()
    children = fragments(articles[0])
    ctx._as_chunk = lambda *a, **kw: pytest.fail("Full Article already supplied")
    result, reads = collector(ctx, [*children, articles[0]])
    assert [c["id"] for c in reads] == [articles[0]["id"]]
    assert len(result["best_chunks"]) == 1 and not result["context_attempts"]


def test_late_fragments_covered_by_fulltext_do_not_trigger_relevance_again():
    ctx, _, articles = sources()
    children = fragments(articles[0])
    result, reads = collector(ctx, [articles[0]], retrieve=lambda **kw: deepcopy(children), rounds=3)
    assert [c["id"] for c in reads] == [articles[0]["id"]]
    assert [c["id"] for c in result["best_chunks"]] == [articles[0]["id"]]
    assert set(result["article_replacements"]) == {c["id"] for c in children}
    assert all(not a["reassessed"] for a in result["retrieval_attempts"])
    assert result["retrieval_summary"]["screened_candidates"] == 1


def test_later_full_article_replaces_fragment_before_the_single_relevance_call():
    ctx, _, articles = sources()
    child = fragments(articles[0])[0]
    result, reads = collector(ctx, [child], retrieve=lambda **kw: [articles[0]], rounds=3)
    assert [c["id"] for c in reads] == [articles[0]["id"]]
    assert result["article_replacements"] == {child["id"]: articles[0]["id"]}
    assert [c["content"] for c in result["best_chunks"]] == [articles[0]["content"]]


def test_real_size_and_word_overlap_fragments_are_replaced_without_losing_source():
    text = ("ARTICLE 1\nConsumer Protection\n" + " ".join(f"condition{i:04d}" for i in range(180)))
    ctx, outline, articles = sources(text)
    docs = [Document(page_content=s.body or s.text, metadata=s.metadata) for s in outline]
    small = DocumentChunker(chunk_size=700, chunk_overlap=120).chunk_document(docs)
    children = [{"id": c.chunk_id, "content": c.content, "metadata": c.metadata} for c in small]
    assert len(children) >= 3 and any(len(c["content"]) > 700 for c in children)
    result, reads = collector(ctx, children, lambda cs: [continuation(cs[0])])
    assert len(reads) == len(children)
    assert [c["content"] for c in result["best_chunks"]] == [articles[0]["content"]]
    assert len(result["article_replacements"]) == len(children)


def test_references_and_links_are_rebound_when_origin_fragment_becomes_full_article():
    ctx, _, articles = sources("ARTICLE 1\nRule\nThe duty is subject to Article 2.\nMore operative words.\n"
                              "ARTICLE 2\nException\nThis exception is subject to Article 1.")
    child = fragments(articles[0])[0]
    result, reads = collector(ctx, [child], lambda cs: [continuation(cs[0]),
        {"chunk_id": cs[0]["id"], "request_type": "reference", "target_node_id": articles[1]["id"],
         "reason": "Read the exception directly referenced by this retrieved passage."}])
    assert len(reads) == 1 and len(result["best_chunks"]) == 2
    assert not result["scope_requests"]
    by_id = {c["id"]: c for c in result["best_chunks"]}
    assert articles[0]["id"] in by_id[articles[1]["id"]]["metadata"]["context_for"]
    assert child["id"] not in by_id[articles[1]["id"]]["metadata"]["context_for"]


@pytest.mark.parametrize("different", ["file", "chapter"])
def test_identical_article_number_in_another_file_or_chapter_does_not_replace_child(different):
    _, _, articles = sources()
    child = fragments(articles[0])[0]
    full = deepcopy(articles[0])
    full["id"] = "other-article"
    if different == "file":
        full["metadata"]["source"] = "other.pdf"
    else:
        full["metadata"]["section_id"] = "other-chapter-article-1"
    delivered, aliases, _ = collapse_articles([child, full])
    assert len(delivered) == 2 and not aliases


def test_mixed_article_fragment_is_not_discarded_when_only_one_parent_is_available():
    _, _, articles = sources()
    child = fragments(articles[0])[0]
    child["metadata"]["source_section_ids"] = [c["id"] for c in articles]
    delivered, aliases, _ = collapse_articles([child, articles[0]])
    assert len(delivered) == 2 and not aliases


def test_unmatched_fragment_text_is_retained_and_flagged_instead_of_silently_deleted():
    _, _, articles = sources()
    child = fragments(articles[0])[0]
    child["content"] += " A clause not present in this full Article."
    delivered, aliases, notes = collapse_articles([child, articles[0]])
    assert len(delivered) == 2 and not aliases
    assert notes[0]["kind"] == "fragment_not_contained"


def test_plain_article_mention_is_recorded_without_fetching_its_body():
    ctx, _, articles = sources("ARTICLE 1\nRule\nConsumer laws protect online purchases.\nSee Article 2 for information.\n"
                              "ARTICLE 2\nOther\nOther provisions apply.")
    child = fragments(articles[0])[-1]
    result, _ = collector(ctx, [child])
    assert not result["context_attempts"] and result["unfollowed_references"]
    assert all(c["id"] != articles[1]["id"] for c in result["best_chunks"])


@pytest.mark.parametrize("intro_reference", [False, True])
def test_chapter_request_for_navigation_returns_only_metadata_not_child_bodies(intro_reference):
    text = ("CHAPTER 1\nDigital Trade\nCHAPTER_INTRO_PRIVATE_TEXT. See Article 2 for information.\n"
        "ARTICLE 1\nConsumers\nEach Party shall protect online consumers.\nMore conditions apply.\n"
        "ARTICLE 2\nException\nOther exceptions apply.") if intro_reference else None
    ctx, outline, articles = sources(text)
    chapter = next(s for s in outline if s.kind == "CHAPTER")
    child = fragments(articles[0])[0]
    result, _ = collector(ctx, [child], lambda cs: [{"chunk_id": cs[0]["id"],
        "target_node_id": chapter.section_id, "request_type": "scope", "reason": "Locate chapter headings only."}])
    directory = next(c for c in result["best_chunks"] if c["metadata"].get("structural_only"))
    assert "CHAPTER_INTRO_PRIVATE_TEXT" not in directory["content"]
    assert all(c["content"] not in directory["content"] for c in articles)
    assert len(result["best_chunks"]) == 2 and result["unread_container_bodies"]


def test_explicit_container_body_request_is_terminal_unread_even_after_new_search_hits():
    ctx, outline, articles = sources()
    chapter = next(s for s in outline if s.kind == "CHAPTER")
    child = fragments(articles[0])[0]
    def request(cs):
        return [{"chunk_id": child["id"], "target_node_id": chapter.section_id,
            "request_type": "container_text", "reason": "The chapter introduction could qualify the rule."}] if cs[0]["id"] == child["id"] else []
    result, _ = collector(ctx, [child], request, retrieve=lambda **kw: [articles[1]], rounds=3)
    blocked = [r for r in ctx.scope_requests if r.get("status") == "metadata_only_body_unread"]
    assert len(blocked) == 1 and result["scope_requests"]
    assert all("CHAPTER_INTRO_PRIVATE_TEXT" not in c["content"] for c in result["best_chunks"])


def test_indexed_container_body_is_preserved_for_relevance():
    ctx, outline, _ = sources()
    chapter = next(s for s in outline if s.kind == "CHAPTER")
    raw = {"id": "old-indexed-chapter", "content": chapter.text, "metadata": chapter.metadata}
    result, reads = collector(ctx, [raw])
    assert len(reads) == 1 and reads[0]["content"] == raw["content"]
    assert not result["best_chunks"][0]["metadata"].get("structural_only")
    assert result["article_location_reviews"][0]["blocking"] is False


def test_missing_pdf_preserves_indexed_body_with_location_review():
    ctx, outline, _ = sources()
    chapter = next(s for s in outline if s.kind == "CHAPTER")
    raw = {"id": "old-chapter", "content": chapter.text, "metadata": chapter.metadata}
    ctx._outline = lambda _: ()
    prepared = ctx.expand([raw], "Consumer protection?")
    assert prepared[0]["content"] == raw["content"]
    assert not prepared[0]["metadata"].get("structural_only")
    assert prepared[0]["metadata"]["article_location_reviews"][0]["message"] == "无法确定所属 Article"


def test_cached_full_original_is_reused_without_another_extraction():
    ctx, _, articles = sources()
    ctx.expand([articles[0]], "Consumer protection?")
    child = fragments(articles[0])[0]
    ctx._as_chunk = lambda *a, **kw: pytest.fail("Previously supplied full Article should be reused")
    result = ctx.retrieve_scope([child], [continuation(child)])
    assert result[0]["content"] == articles[0]["content"]
    assert ctx.scope_requests[-1]["status"] == "reused"


def test_full_article_replaces_children_in_every_judge_and_result_input(monkeypatch):
    from schema_to_workforce.agents import multi_agent_workflow as workflow
    from schema_to_workforce.agents.agents import CodingOption, DecomposeResult, JudgeAgent
    _, outline, articles = sources()
    children = fragments(articles[0])
    reads, extractions, judge_inputs, result_inputs = [], [], [], []
    class Context(EvidenceContext):
        def _outline(self, source):
            return outline
        def _health(self, source):
            return {"checked": True, "page_count": 1, "suspect_pages": []}
        def search(self, *args, **kw):
            return []
        def _as_chunk(self, section, *args, **kwargs):
            if section.kind == "ARTICLE":
                extractions.append(section.section_id)
            return super()._as_chunk(section, *args, **kwargs)
    class Rag:
        indexed_docs = []
        def set_hybrid_alpha(self, value):
            pass
        def query(self, *args, **kwargs):
            return deepcopy(children)
    class Relevance(RelevanceAgent):
        def __init__(self, *args, retrieve_fn=None, **kwargs):
            self.max_retries, self.retrieve_fn = 3, retrieve_fn
        def screen_candidates(self, q, incoming, explanation):
            reads.extend(c["id"] for c in incoming)
            return {"chunks": [{"chunk_id": c["id"], "context_status": "needs_context", "reasoning": "Read complete conditions."}
                               for c in incoming], "scope_requests": [continuation(c) for c in incoming]}
    class Judge:
        def __init__(self, *args, **kwargs):
            pass
        def evaluate(self, query, context, resolver, task):
            worker = JudgeAgent.__new__(JudgeAgent)
            worker.prompt_template = "{question}\n{validated_chunks}"
            prompt, _ = worker._request(query, context, resolver, task)
            assert prompt.count(articles[0]["content"]) == 1
            assert "[Chunk 1; ID=fragment-" not in prompt
            judge_inputs.append(deepcopy(context["chunks"]))
            return {"assigned_code": "2", "reasoning": "Controlled routing fixture.",
                    "provided_chunk_ids": [c["id"] for c in context["chunks"]]}
    class Result:
        def __init__(self, *args, **kwargs):
            pass
        def aggregate(self, query, judges, context, task):
            result_inputs.extend(deepcopy(context["chunks"]))
            return {"assigned_code": "2", "answer": "Controlled routing fixture."}
    monkeypatch.setattr(workflow, "EvidenceContext", Context)
    monkeypatch.setattr(workflow, "RelevanceAgent", Relevance)
    monkeypatch.setattr(workflow, "JudgeAgent", Judge)
    monkeypatch.setattr(workflow, "ResultAgent", Result)
    task = DecomposeResult(question="Consumer protection?", explanation="",
        coding_scheme=[CodingOption(code="2", label="yes")])
    output = workflow.MultiAgentPipeline(Rag()).run_pipeline(task.question, from_step=1,
        cached_stages={"decompose": {"output": task.model_dump()}})
    assert output["success"], output.get("error")
    assert Counter(reads) == Counter(c["id"] for c in children)
    assert extractions == [articles[0]["id"]] and len(judge_inputs) == 3
    assert all([c["content"] for c in rows] == [articles[0]["content"]] for rows in judge_inputs)
    assert [c["content"] for c in result_inputs] == [articles[0]["content"]]
