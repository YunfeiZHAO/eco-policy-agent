"""Generic coverage contracts: independent of any one PDF or article number."""
from pathlib import Path

import pytest
from langchain_core.documents import Document
from schema_to_workforce.rag.chunk_coverage import ChunkCoverageError, audit_chunks, prepare_sections
from schema_to_workforce.rag.chunker import ChunkingStrategy, DocumentChunker
from schema_to_workforce.utils.pdf_parser import PDFParser

WORKSPACE = next((p for p in Path(__file__).resolve().parents if (p / "测试").is_dir()), Path(__file__).resolve().parents[2])


def section(title, body, level):
    return Document(page_content=body, metadata={"source": "generic.pdf",
        "section_title": title, "section_level": level})


@pytest.mark.parametrize("strategy", list(ChunkingStrategy))
@pytest.mark.parametrize("overlap", [0, 12])
def test_every_parsed_character_is_preserved_across_all_strategies(strategy, overlap):
    docs = [section("TITLE I", "Parent introduction with unique substantive words.", 0),
        section("CHAPTER A", "Chapter introduction establishes the applicable scope.", 1),
        section("SUBSECTION B", "Subsection requirements apply to the rules below.", 2),
        section("Rule Alpha", "The recipient must retain account records. " * 15 + "Unique alpha closing obligation.", 3),
        section("Rule Beta", "The supplier must protect confidentiality. " * 12 + "Unique beta closing prohibition.", 3),
        section("APPENDIX Z", "An independent appendix contains a distinct final requirement.", 0)]
    chunker = DocumentChunker(strategy=strategy, chunk_size=180, chunk_overlap=overlap)
    chunks = chunker.chunk_document(docs)
    report = audit_chunks(prepare_sections(docs), chunks)
    assert report["complete"] is True
    assert report["expected_sections"] == report["covered_sections"] == len(docs)
    assert report["missing_spans"] == []


def test_dropped_descendant_is_detected_before_returning_chunks(monkeypatch):
    docs = [section("Parent", "A short parent introduction.", 0),
            section("Child", "The child contains indispensable substantive content.", 1)]
    chunker = DocumentChunker(chunk_size=700, chunk_overlap=120)
    original = chunker._chunk_prepared
    monkeypatch.setattr(chunker, "_chunk_prepared", lambda prepared: original(prepared[:1]))
    with pytest.raises(ChunkCoverageError, match="coverage failed"):
        chunker.chunk_document(docs)


def test_existing_heading_does_not_hide_lost_body_text():
    docs = [section("Rule Alpha", "A substantive obligation at the end must remain present.", 1)]
    chunker = DocumentChunker(chunk_size=700, chunk_overlap=120)
    chunks = chunker.chunk_document(docs)
    chunks[0].content = "Rule Alpha"  # The ID/heading still exists, but the obligation was lost.
    report = audit_chunks(prepare_sections(docs), chunks)
    assert report["complete"] is False
    assert report["errors"]
    assert report["missing_spans"]


@pytest.mark.parametrize("number", range(1, 7))
def test_real_agreements_preserve_all_parsed_sections_and_body_text(number):
    docs = PDFParser().parse(WORKSPACE / f"测试/{number}.pdf")
    chunker = DocumentChunker(strategy=ChunkingStrategy.HIERARCHICAL, chunk_size=700, chunk_overlap=120)
    chunks = chunker.chunk_document(docs)
    report = audit_chunks(prepare_sections(docs), chunks)
    assert report["complete"] is True
    assert report["expected_sections"] == report["covered_sections"]
    assert report["missing_spans"] == []


def test_no_extractable_body_cannot_be_reported_as_a_successful_index():
    chunker = DocumentChunker()
    with pytest.raises(ChunkCoverageError, match="No extracted text"):
        chunker.chunk_document([section("Scanned PDF", "   ", 0)])


def test_coverage_failure_stops_embedding_and_does_not_mark_source_indexed(monkeypatch, tmp_path):
    from types import SimpleNamespace
    from schema_to_workforce.rag.pipeline import RAGPipeline
    docs = [section("Parent", "The parent introduction.", 0),
            section("Child", "The indispensable child obligation.", 1)]
    chunker = DocumentChunker()
    original = chunker._chunk_prepared
    monkeypatch.setattr(chunker, "_chunk_prepared", lambda prepared: original(prepared[:1]))
    pipeline = RAGPipeline.__new__(RAGPipeline)
    pipeline.chunker = chunker
    pipeline.indexed_docs = set()
    pipeline._doc_chain = SimpleNamespace(invoke=lambda _: chunker.chunk_document(docs))
    embedded = []
    pipeline._embed_store_chain = SimpleNamespace(invoke=lambda chunks: embedded.append(chunks))
    stats = pipeline.index_documents([tmp_path / "any.pdf"])
    assert stats["errors"] and "coverage failed" in stats["errors"][0]
    assert stats["embedded"] == 0
    assert embedded == []
    assert pipeline.indexed_docs == set()


def test_api_returns_error_instead_of_success_when_coverage_fails(monkeypatch, tmp_path):
    import asyncio
    import io
    from types import SimpleNamespace
    from fastapi import HTTPException, UploadFile
    from schema_to_workforce.backend.routes import databases
    monkeypatch.setattr(databases, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(databases, "get_or_create_pipeline", lambda _: SimpleNamespace(
        index_documents=lambda _: {"errors": ["Chunk coverage failed: missing child body"], "embedded": 0}))
    with pytest.raises(HTTPException) as error:
        asyncio.run(databases.index_documents("any-db", [UploadFile(filename="any.pdf", file=io.BytesIO(b"source"))]))
    assert error.value.status_code == 422
    assert "coverage failed" in error.value.detail
