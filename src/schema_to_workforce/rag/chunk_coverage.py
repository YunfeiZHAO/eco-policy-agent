"""Verify that chunking preserves every non-whitespace character of parsed sections."""
from __future__ import annotations

import hashlib
import re
from langchain_core.documents import Document

PREPROCESSING_VERSION = "1013-chunking-v1"


class ChunkCoverageError(ValueError):
    pass


def prepare_sections(documents: list[Document]) -> list[Document]:
    result = []
    for index, doc in enumerate(documents):
        text = doc.page_content.strip()
        if not text:
            continue
        meta = dict(doc.metadata)
        section_id = meta.get("section_id") or "section:" + hashlib.sha256(
            f"{meta.get('source', '')}:{index}:{text}".encode()).hexdigest()[:20]
        meta["section_id"] = section_id
        meta["_coverage_parts"] = [{"section_id": section_id,
            "text_start": 0, "text_end": len(text), "source_start": 0}]
        result.append(Document(page_content=text, metadata=meta))
    return result


def shift_parts(parts: list[dict], offset: int) -> list[dict]:
    return [{**p, "text_start": p["text_start"] + offset, "text_end": p["text_end"] + offset} for p in parts]


def fragment_spans(parts: list[dict], start: int, length: int) -> list[dict]:
    if start < 0:
        raise ChunkCoverageError("Splitter did not provide a valid source position.")
    result = []
    for p in parts:
        left, right = max(start, p["text_start"]), min(start + length, p["text_end"])
        if left < right:
            result.append({"section_id": p["section_id"],
                "start": p["source_start"] + left - p["text_start"],
                "end": p["source_start"] + right - p["text_start"]})
    return result


def _compact(text: str) -> str:
    return re.sub(r"\s+", "", text)


def audit_chunks(documents: list[Document], chunks: list) -> dict:
    expected = {str(d.metadata["section_id"]): d.page_content for d in documents}
    intervals = {key: [] for key in expected}
    errors = []
    if len(expected) != len(documents):
        errors.append("Duplicate section IDs in parsed input.")
    for chunk in chunks:
        compact_chunk = _compact(chunk.content)
        for span in chunk.metadata.get("source_spans", []):
            key, start, end = span["section_id"], span["start"], span["end"]
            if key not in expected or not 0 <= start < end <= len(expected[key]):
                errors.append(f"Invalid source span in {chunk.chunk_id}.")
                continue
            fragment = _compact(expected[key][start:end])
            if fragment and fragment not in compact_chunk:
                errors.append(f"Declared source text is absent from {chunk.chunk_id} ({key}).")
                continue
            intervals[key].append((start, end))
    missing = []
    for key, text in expected.items():
        cursor = 0
        for start, end in sorted(intervals[key]):
            if start > cursor and text[cursor:start].strip():
                missing.append({"section_id": key, "start": cursor, "end": start,
                                "excerpt": text[cursor:start][:100]})
            cursor = max(cursor, end)
        if text[cursor:].strip():
            missing.append({"section_id": key, "start": cursor, "end": len(text), "excerpt": text[cursor:][:100]})
    return {"complete": bool(expected) and not missing and not errors,
            "preprocessing_version": PREPROCESSING_VERSION,
            "expected_sections": len(expected),
            "covered_sections": sum(bool(intervals[key]) for key in expected),
            "source_characters": sum(len(t) for t in expected.values()),
            "chunk_count": len(chunks), "missing_spans": missing, "errors": errors,
            "checked_stage": "parsed_sections_to_chunks"}
