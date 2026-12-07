"""Complete Article originals and structural-only container supplements."""
from copy import deepcopy

import pytest

from schema_to_workforce.rag.evidence_context import EvidenceContext
from schema_to_workforce.utils.treaty_structure import parse_pages


def fixture():
    outline = parse_pages(["TITLE I\nTrade\nTITLE_INTRO_MUST_NOT_BE_EAGERLY_COPIED.\n"
        "CHAPTER 1\nDigital Trade\nCHAPTER_INTRO_MUST_NOT_BE_EAGERLY_COPIED.\n"
        "SECTION 1\nData Rules\nSECTION_INTRO_MUST_NOT_BE_EAGERLY_COPIED.\n"
        "ARTICLE 1\nTransfers\nThis Title, this Chapter and this Section cover data transfers, subject to Article 2 and Chapter 99.\n"
        "ARTICLE 2\nPrivacy Exceptions\n"
        + "Every qualification and condition must remain in the supplied original. " * 70
        + "\nFootnote: this exception has a final qualification."], "primary-context.pdf")
    ctx = EvidenceContext()
    ctx._outline = lambda _: tuple(outline)
    ctx._health = lambda _: {"checked": True, "suspect_pages": [], "page_count": 1}
    article = next(s for s in outline if s.kind == "ARTICLE" and s.number == "1")
    return ctx, outline, ctx._as_chunk(article)


@pytest.mark.parametrize("kind", ["TITLE", "CHAPTER", "SECTION"])
def test_large_reference_returns_structure_catalogue_not_descendant_bodies(kind):
    ctx, outline, seed = fixture()
    target = next(s for s in outline if s.kind == kind)
    fetched = ctx.retrieve_scope([seed], [{"chunk_id": seed["id"], "target_node_id": target.section_id,
        "reason": "Identify the container and its article directory before choosing the required rule."}])
    assert len(fetched) == 1
    item = fetched[0]
    assert item["metadata"]["structural_only"] and not item["metadata"]["context_complete"]
    assert "ARTICLE 2 Privacy Exceptions" in item["content"]
    assert "MUST_NOT_BE_EAGERLY_COPIED" not in item["content"]
    assert "Every qualification" not in item["content"]
    assert item["metadata"]["structure_catalogue"]
    # A real article remains separately retrievable from the directory.
    rule = next(s for s in outline if s.kind == "ARTICLE" and s.number == "2")
    result = ctx.retrieve_scope([item], [{"chunk_id": item["id"], "target_node_id": rule.section_id,
        "reason": "Read this exact exception because it can qualify the primary transfer rule."}])
    assert result[0]["content"] == rule.text


def test_cross_article_fetch_preserves_every_word_and_final_footnote():
    ctx, outline, seed = fixture()
    target = next(s for s in outline if s.kind == "ARTICLE" and s.number == "2")
    reference = next(r for r in seed["metadata"]["scope_references"] if r["expression"].casefold() == "article 2")
    result = ctx.retrieve_scope([seed], [{"chunk_id": seed["id"], "reference_id": reference["reference_id"],
        "reason": "This exception may affect the primary rule."}])
    assert result[0]["content"] == target.text
    assert result[0]["content"].endswith("Footnote: this exception has a final qualification.")
    assert result[0]["metadata"]["context_complete"]
    assert not result[0]["metadata"].get("structural_only")


def test_failed_external_reference_preserves_the_main_original():
    ctx, outline, seed = fixture()
    before = deepcopy(seed)
    reference = next(r for r in seed["metadata"]["scope_references"] if r["expression"].casefold() == "chapter 99")
    result = ctx.retrieve_scope([seed], [{"chunk_id": seed["id"], "reference_id": reference["reference_id"],
        "reason": "Check whether the external chapter qualifies the explicit main rule."}])
    assert not result and seed == before
    assert ctx.scope_requests[-1]["status"] == "unresolved"


def test_directory_never_certifies_that_the_container_has_been_read():
    ctx, outline, seed = fixture()
    chapter = next(s for s in outline if s.kind == "CHAPTER")
    directory = ctx._as_chunk(chapter)
    ctx.sources.add(seed["metadata"]["source"])
    snapshot = ctx.coverage_snapshot([seed, directory], "Digital Trade")
    scope = next(s for s in snapshot["scopes"] if s["scope_id"] == chapter.section_id)
    assert not scope["complete"]


def test_container_introduction_stays_unread_even_when_explicitly_requested():
    ctx, outline, seed = fixture()
    chapter = next(s for s in outline if s.kind == "CHAPTER")
    directory = ctx._as_chunk(chapter)
    request = {"chunk_id": seed["id"], "request_type": "container_text", "target_node_id": chapter.section_id,
        "reason": "The chapter introduction itself could impose an applicability limit; inspect its own wording."}
    result = ctx.retrieve_scope([seed, directory], [request])
    assert all(c["metadata"].get("structural_only") for c in result)
    assert all("CHAPTER_INTRO_MUST_NOT_BE_EAGERLY_COPIED" not in c["content"] for c in result)
    assert all("Every qualification" not in c["content"] for c in result)
    assert ctx.scope_requests[-1]["status"] == "metadata_only_body_unread"

