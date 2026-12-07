"""Chapter aliases must resolve source hierarchy without fetching every article."""
from pathlib import Path

import pytest

from schema_to_workforce.rag.evidence_context import EvidenceContext
from schema_to_workforce.utils.treaty_structure import parse_pages, read_outline


@pytest.mark.parametrize("heading", ["CHAPTER 14 DIGITAL ECONOMY", "14 DIGITAL ECONOMY"])
def test_chapter_spellings_build_the_same_article_parent_and_references(heading):
    outline = parse_pages([f"ANNEX A\nReplacement\n{heading}\nARTICLE 1\nScope\n"
        "For the purposes of this Chapter, Chapter 14 covers digital trade.\n"
        "ARTICLE 2\nTransfers\nEach Party shall permit transfers."], "fixture.pdf")
    chapter = next(s for s in outline if s.kind == "CHAPTER")
    article = next(s for s in outline if s.kind == "ARTICLE" and s.number == "1")
    assert chapter.heading == "CHAPTER 14" and chapter.title == "DIGITAL ECONOMY"
    assert [s.kind for s in article.ancestors] == ["ANNEX", "CHAPTER"]
    assert article.metadata["parent_node_id"] == chapter.section_id
    ctx = EvidenceContext()
    ctx._outline = lambda _: tuple(outline)
    chunk = ctx._as_chunk(article)
    refs = chunk["metadata"]["scope_references"]
    assert {r["expression"] for r in refs} == {"this Chapter", "CHAPTER 14"}
    assert all(r["status"] == "resolved" and r["target_node_id"] == chapter.section_id for r in refs)
    fetched = ctx.retrieve_scope([chunk], [{"chunk_id": chunk["id"], "reference_id": refs[0]["reference_id"],
        "reason": "Read the referenced chapter heading before deciding applicability."}])
    assert len(fetched) == 1
    assert "Each Party shall permit transfers" not in fetched[0]["content"]
    assert len(fetched[0]["metadata"]["available_context_targets"]) == 2


def test_numbered_heading_across_page_break():
    outline = parse_pages(["ANNEX A\nReplacement\n14 DIGITAL ECONOMY",
        "ARTICLE 1\nScope\nThis Chapter applies to digital trade."], "fixture.pdf")
    article = next(s for s in outline if s.kind == "ARTICLE")
    assert article.metadata["chapter_heading"] == "CHAPTER 14 DIGITAL ECONOMY"
    assert article.ancestors[-1].container_page_end == 2


@pytest.mark.parametrize("body", [
    "14 THE PARTIES SHALL PERMIT TRANSFERS", "14 DIGITAL ECONOMY applies to services",
    "14. DIGITAL ECONOMY", "14 DIGITAL ECONOMY ... 6",
    "14 DIGITAL ECONOMY\nThe Parties shall cooperate.",
])
def test_numbered_prose_is_not_a_chapter(body):
    outline = parse_pages([f"ARTICLE 1\nScope\n{body}\nARTICLE 2\nCooperation\n"
                           "The Parties shall cooperate."], "fixture.pdf")
    assert not any(s.kind == "CHAPTER" for s in outline)


def test_contents_does_not_create_a_duplicate_numbered_chapter():
    outline = parse_pages(["TABLE OF CONTENTS\n14 DIGITAL ECONOMY\nARTICLE 1\nScope",
        "14 DIGITAL ECONOMY\nARTICLE 1\nScope\nThis Chapter applies to digital trade."], "fixture.pdf")
    assert len([s for s in outline if s.kind == "CHAPTER"]) == 1


def test_old_outline_ids_are_relocated_instead_of_binding_to_a_different_article():
    text = ("ANNEX A\nReplacement\n14 DIGITAL ECONOMY\nARTICLE 1\nScope\n"
        "This Chapter applies to digital trade.\nARTICLE 2\nTransfers\n"
        "Each Party shall permit transfers under this Chapter.")
    old = parse_pages([text.replace("14 DIGITAL ECONOMY", "Digital Economy replacement")], "fixture.pdf")
    original = next(s for s in old if s.kind == "ARTICLE" and s.number == "2")
    legacy = {"id": original.section_id, "content": original.body,
        "metadata": {**original.metadata, "location_metadata_version": "1013-location-v1"}}
    outline = parse_pages([text], "fixture.pdf")
    expected = next(s for s in outline if s.kind == "ARTICLE" and s.number == "2")
    assert original.section_id != expected.section_id
    ctx = EvidenceContext()
    ctx._outline = lambda _: tuple(outline)
    actual = ctx.expand([legacy], "transfers")[0]
    assert actual["metadata"]["source_section_ids"] == [expected.section_id]
    assert actual["metadata"]["article_heading"] == "ARTICLE 2"
    assert actual["metadata"]["chapter_heading"] == "CHAPTER 14 DIGITAL ECONOMY"
    assert actual["content"] == legacy["content"]


def test_real_pdf1_annex_a_has_chapter14_and_its_article_children():
    source = next((p for p in Path(__file__).resolve().parents if (p / "测试").is_dir()), Path(__file__).resolve().parents[2]) / "测试/1.pdf"
    if not source.exists():
        source = Path(__file__).resolve().parents[1] / "runs/pdf1_qwen_1024_v1_111/1.pdf"
    if not source.exists():
        pytest.skip("PDF 1 fixture unavailable")
    outline = read_outline(source)
    chapter = next(s for s in outline if s.kind == "CHAPTER" and s.number == "14")
    assert chapter.ancestors[-1].heading == "ANNEX A"
    articles = [s for s in outline if s.kind == "ARTICLE" and chapter in s.ancestors]
    assert len(articles) >= 20
    article23 = next(s for s in articles if s.number == "23")
    assert article23.metadata["chapter_heading"] == "CHAPTER 14 DIGITAL ECONOMY"
    ctx = EvidenceContext()
    refs = ctx._reference_records(next(s for s in articles if s.number == "1"), outline)
    assert any(r["expression"] == "this Chapter" and r["status"] == "resolved"
               and r["target_node_id"] == chapter.section_id for r in refs)
