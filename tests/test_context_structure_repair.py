"""Contextual structure repairs, source preservation, and saved-run replay; offline."""
from copy import deepcopy
import json
import os
from pathlib import Path

import pytest

from schema_to_workforce.rag.evidence_context import EvidenceContext
from schema_to_workforce.rag.evidence_scope import location_packet
from schema_to_workforce.utils.treaty_structure import parse_pages, read_outline


def context(pages):
    outline = tuple(parse_pages(pages, "structure-fixture.pdf"))
    ctx = EvidenceContext()
    ctx._outline = lambda _: outline
    ctx._health = lambda _: {"checked": True, "suspect_pages": []}
    return ctx, outline


@pytest.mark.parametrize("label", ["Annex V.", "Annex VII.", "Article 10-05."])
def test_wrapped_reference_does_not_cut_article_or_lose_chapter(label):
    ctx, outline = context(["CHAPTER VI\nProcurement\nARTICLE 6-01\nScope\n"
        "The applicable conditions are set out in\n" + label + "\n2. The conditions shall apply.\n"
        "ARTICLE 6-03\nOrigin\nProcurement covered by this Chapter shall use these rules."])
    articles = [s for s in outline if s.kind == "ARTICLE"]
    assert [s.number for s in articles] == ["6-01", "6-03"]
    assert label in articles[0].body
    ref = ctx._reference_records(articles[1], outline)[0]
    assert ref["status"] == "resolved" and ref["target_heading"] == "CHAPTER VI Procurement"


def test_true_punctuated_annex_heading_and_nested_part_are_preserved():
    _, outline = context(["CHAPTER I\nRules\nARTICLE 1\nScope\nA complete sentence.\n"
        "ANNEX V.\nGeneral Notes\nPart A\nFirst Offer\nThe first offer shall apply.\n"
        "Part B\nSecond Offer\nThe second offer shall apply."])
    part = next(s for s in outline if s.kind == "PART" and s.number == "B")
    assert [s.heading for s in part.ancestors] == ["ANNEX V"]


def test_part_can_contain_chapters_or_be_inside_a_chapter():
    _, outline = context(["PART I\nGeneral\nCHAPTER 1\nRules\nARTICLE 1\nScope\nA duty shall apply.\n"
        "CHAPTER 2\nOther Rules\nPART A\nFirst Group\nARTICLE 2\nDuty\nAnother duty shall apply."])
    article = next(s for s in outline if s.kind == "ARTICLE" and s.number == "2")
    assert [s.heading for s in article.ancestors] == ["PART I", "CHAPTER 2", "PART A"]


def test_next_top_level_part_can_start_with_articles_without_a_chapter():
    _, outline = context(["PART I\nGeneral\nCHAPTER 1\nRules\nARTICLE 1\nScope\nA duty shall apply.\n"
        "PART II\nOther Rules\nARTICLE 2\nDuty\nAnother duty shall apply."])
    assert [s.heading for s in outline[-1].ancestors] == ["PART II"]


def test_independent_annex_does_not_inherit_preceding_chapter():
    ctx, outline = context(["CHAPTER 1\nRules\nARTICLE 1\nScope\nThis Chapter covers services.\n"
        "ANNEX A\nIndependent Material\nPART B\nOffer\nThis Chapter shall apply."])
    part = outline[-1]
    assert part.metadata["chapter_heading"] == "" and not part.related_scopes
    assert ctx._reference_records(part, outline)[0]["status"] == "unresolved"


def test_explicit_annex_scope_link_and_catalogue_retrieval():
    ctx, outline = context(["CHAPTER VI\nProcurement\nARTICLE 6-01\nScope and Coverage\n"
        "This Chapter covers procurement subject to An nex VI.\nANNEX VI\nGeneral Notes\n"
        "PART A\nFirst Offer\nFirst offer conditions shall apply.\nPART B\nSecond Offer\n"
        "This Chapter applies subject to this Annex."])
    part = outline[-1]
    chunk = ctx.expand([{"id": "part-body", "content": part.text, "metadata": part.metadata}], "scope")[0]
    assert chunk["content"] == part.text
    packet = location_packet(chunk)
    assert packet["related_scopes"][0]["basis"]["quote"] == "This Chapter covers procurement subject to An nex VI."
    refs = {r["expression"].lower(): r for r in chunk["metadata"]["scope_references"]}
    assert refs["this chapter"]["target_heading"] == "CHAPTER VI Procurement"
    assert refs["this annex"]["target_heading"] == "ANNEX VI General Notes"
    got = ctx.retrieve_scope([chunk], [{"chunk_id": chunk["id"], "reference_id": refs[key]["reference_id"],
        "reason": "Read the explicitly referenced structure."} for key in ("this chapter", "this annex")])
    assert len(got) == 2 and all(c["metadata"]["structural_only"] for c in got)


def test_scope_mention_that_excludes_annex_does_not_establish_ownership():
    ctx, outline = context(["CHAPTER 1\nRules\nARTICLE 1\nScope\n"
        "This Chapter does not apply to measures set out in Annex A.\n"
        "ANNEX A\nOther Rules\nThis Chapter shall apply."])
    assert not outline[-1].related_scopes
    assert ctx._reference_records(outline[-1], outline)[0]["status"] == "unresolved"


def test_stale_catalogue_is_regenerated_with_new_ids():
    ctx, outline = context(["CHAPTER 1\nRules\nARTICLE 1\nScope\nA binding duty shall apply."])
    old = ctx._as_chunk(outline[0])
    old["metadata"]["location_metadata_version"] = "old"
    old["content"] = old["content"].replace(outline[1].section_id, "old-ordinal")
    actual = ctx.expand([old], "scope")[0]
    assert "old-ordinal" not in actual["content"]
    assert outline[1].section_id in actual["content"]


def test_main_chapter_resumes_after_annex_block():
    _, outline = context(["CHAPTER VI\nProcurement\nARTICLE 6-01\nScope\nA duty shall apply.\n"
        "ANNEX I\nNotes\nPART B\nOffer\nAn offer shall apply.\n"
        "CHAPTER VII\nWTO Rights\nARTICLE 7-01\nRule\nThe Parties confirm their obligations."])
    assert [s.heading for s in outline[-1].ancestors] == ["CHAPTER VII"]


def test_repeated_part_b_is_bound_by_text_and_page_not_name():
    ctx, outline = context(["ANNEX I\nEntities\nPart B\nOffer\nThe entity list shall apply.",
        "ANNEX II\nServices\nPart B\nOffer\nThe services list shall apply to this Annex."])
    part = outline[-1]
    raw = {"id": "old-part", "content": part.text, "metadata": {"source": "structure-fixture.pdf", "page_num": 2,
        "location_metadata_version": "old", "source_section_ids": [s.section_id for s in outline if s.kind == "PART"]}}
    actual = ctx.expand([raw], "services")[0]
    assert actual["content"] == raw["content"]
    assert actual["metadata"]["source_section_ids"] == [part.section_id]
    assert actual["metadata"]["location_status"] == "verified"
    assert actual["metadata"]["article_location_status"] != "mixed"
    refs = actual["metadata"]["scope_references"]
    assert all(r["status"] == "resolved" for r in refs)


def test_identical_text_in_two_locations_is_ambiguous_not_mixed():
    ctx, _ = context(["ARTICLE 1\nFirst\nThe same duty shall apply to the Parties.\n"
        "ARTICLE 2\nSecond\nThe same duty shall apply to the Parties."])
    raw = {"id": "ambiguous", "content": "The same duty shall apply to the Parties.",
           "metadata": {"source": "structure-fixture.pdf"}}
    actual = ctx.expand([raw], "duty")[0]
    assert actual["metadata"]["article_location_status"] == "ambiguous"
    assert not actual["metadata"]["article_completion_allowed"]
    assert actual["content"] == raw["content"]


def test_suspected_boundary_disables_completion_without_discarding_text():
    ctx, outline = context(["ARTICLE 1\nScope\nAn unfinished explanation\nAnnex V.\n2. Conditions shall apply."])
    raw = {"id": "uncertain", "content": outline[0].body, "metadata": outline[0].metadata}
    actual = ctx.expand([raw], "scope")[0]
    assert actual["metadata"]["location_status"] == "uncertain"
    assert actual["metadata"]["location_reviews"]
    assert not actual["metadata"]["article_completion_allowed"]
    assert actual["content"] == raw["content"]


@pytest.mark.parametrize("text,expected", [
    ("against the other Part y on grounds substantially equivalent to these grounds.", False),
    ("Each Part y shall notify the other Party.", False),
    ("The requirements set out in Part Y shall apply.", True),
    ("The requirements set out in Part y shall apply.", True),
])
def test_split_party_is_not_a_reference_but_real_unresolved_part_y_is(text, expected):
    ctx, outline = context(["ARTICLE 1\nDisputes\n" + text])
    assert bool(ctx._reference_records(outline[0], outline)) is expected
    assert outline[0].body == text


def test_existing_part_y_is_never_removed_by_split_word_rule():
    ctx, outline = context(["PART Y\nRequirements\nARTICLE 1\nRule\nEach Part y shall apply."])
    refs = ctx._reference_records(outline[-1], outline)
    assert refs[0]["status"] == "resolved"


def test_split_digits_and_wrapped_citation_keep_distinct_real_articles():
    _, outline = context(["Article 1 0-04\nWTO Disputes\nThe consultations occur under\nArticle 10-05.\n"
        "2. Each Part y shall notify the other Party.\nArticle 1 0-05\nConsultations\nThe Parties shall consult."])
    assert [s.number for s in outline] == ["10-04", "10-05"]
    assert "2. Each Part y" in outline[0].body


@pytest.fixture(scope="module")
def real_source():
    """Israel–Mexico PDF and saved runs from a local data folder (private)."""
    root = Path(os.environ.get("POLICY_FIXTURE_ROOT", Path(__file__).resolve().parents[1]))
    files = list((root / "data/uploads").glob("*Israel_Mexico*"))
    if not files:
        pytest.skip("Original Israel–Mexico PDF unavailable")
    return root, files[0], read_outline(files[0])


@pytest.mark.private_data
def test_reported_pdf_has_correct_four_targets_and_no_party_reference(real_source):
    _, _, outline = real_source
    ctx = EvidenceContext()
    chapter = next(s for s in outline if s.kind == "CHAPTER" and s.number == "VI")
    annex = next(s for s in outline if s.kind == "ANNEX" and s.number == "VI")
    for number in ("6-03", "6-22"):
        article = next(s for s in outline if s.kind == "ARTICLE" and s.number == number)
        ref = next(r for r in ctx._reference_records(article, outline) if r["expression"].lower() == "this chapter")
        assert ref["target_node_id"] == chapter.section_id
    part = next(s for s in outline if s.kind == "PART" and s.number == "B" and annex in s.ancestors)
    refs = {r["expression"].lower(): r for r in ctx._reference_records(part, outline)}
    assert refs["this annex"]["target_node_id"] == annex.section_id
    assert refs["this chapter"]["target_node_id"] == chapter.section_id
    article = next(s for s in outline if s.kind == "ARTICLE" and s.number == "10-04")
    assert "Part y" in article.body
    assert not any(r["expression"].lower() == "part y" for r in ctx._reference_records(article, outline))


@pytest.mark.private_data
def test_saved_chunks_are_relocated_without_mutating_originals(real_source):
    root, _, _ = real_source
    history = root / "data/databases/9a00abab/query_history.json"
    if not history.exists():
        pytest.skip("Saved run unavailable")
    rec = next(r for r in json.loads(history.read_text()) if r["query_id"] == "d5bff18f5d9c")
    chunks = rec["workflow_output"]["stages"]["relevance"]["output"]["best_chunks"]
    selected = [c for c in chunks if c["id"].endswith(("chunk-499", "chunk-306", "chunk-408"))]
    before = deepcopy(selected)
    ctx = EvidenceContext()
    result = ctx.expand(selected, "TRIPS")
    assert selected == before
    assert len(result) == 3
    for raw, actual in zip(selected, result):
        assert actual["content"] == raw["content"]
        assert len(actual["metadata"]["source_section_ids"]) == 1
        refs = [r for r in actual["metadata"]["scope_references"] if r["expression"].lower() in ("this annex", "this chapter")]
        assert refs and all(r["status"] == "resolved" for r in refs)
        requests = [{"chunk_id": actual["id"], "reference_id": r["reference_id"],
                     "reason": "Verify the reported reference."} for r in refs]
        fetched = ctx.retrieve_scope([actual], requests)
        assert len(fetched) == len(refs)
        assert all(c["metadata"]["structural_only"] for c in fetched)
