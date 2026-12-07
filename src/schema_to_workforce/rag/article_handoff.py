"""Replace contained retrieval fragments with a single available full Article.

This changes delivery, never the index or the immutable screening audit.
Different files and ambiguous/mixed source locations must not be conflated.
"""
from copy import deepcopy
import json
import re

from .evidence_context import chunk_id, normalized_quote

ARTICLE_HANDOFF_POLICY = "1127-article-handoff-v2-single-article-only"


def _array(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (ValueError, TypeError):
            return []
    return value if isinstance(value, list) else []


def article_key(chunk):
    """A unique parent from source metadata, not a guessed article number."""
    meta = chunk.get("metadata", {})
    source = str(meta.get("source") or chunk.get("source") or "")
    if (not source or meta.get("structural_only") or not meta.get("article_heading")
            or meta.get("article_completion_allowed") is False
            or meta.get("location_status") == "mixed") :
        return None
    ids = {p.get("section_id") for p in _array(meta.get("source_locations")) if isinstance(p, dict)}
    ids.update(_array(meta.get("source_section_ids")))
    if meta.get("section_id"):
        ids.add(meta["section_id"])
    ids.discard(None)
    ids.discard("")
    return (source, next(iter(ids))) if len(ids) == 1 else None


def _body(chunk):
    text = normalized_quote(chunk.get("content", ""))
    heading = normalized_quote(chunk.get("metadata", {}).get("section_title", ""))
    return text[len(heading):].strip() if heading and text.startswith(heading + " ") else text


def _contained(fragment, parent):
    """Also accept the two source blocks created by word-overlap prepending."""
    whole = normalized_quote(parent.get("content", ""))
    parts = [normalized_quote(p) for p in re.split(r"\n\s*\n", str(fragment.get("content", ""))) if p.strip()]
    return bool(parts) and all(p in whole for p in parts)


def collapse_articles(chunks):
    """Return delivered originals, old-ID aliases and conservative audit notes."""
    parents, conflicts = {}, set()
    for chunk in chunks:
        key = article_key(chunk)
        if key and chunk.get("metadata", {}).get("context_complete") is True:
            if key in parents and _body(parents[key]) != _body(chunk):
                conflicts.add(key)
            else:
                parents.setdefault(key, chunk)
    aliases, notes = {}, []
    for chunk in chunks:
        key = article_key(chunk)
        parent = parents.get(key)
        if parent is None or key in conflicts or chunk_id(chunk) == chunk_id(parent):
            continue
        if _contained(chunk, parent):
            aliases[chunk_id(chunk)] = chunk_id(parent)
        else:
            notes.append({"kind": "fragment_not_contained", "chunk_id": chunk_id(chunk),
                "parent_chunk_id": chunk_id(parent),
                "message": "片段文字未能完整对应候选全文，保留片段并标记，避免误删材料。"})
    for source, sid in sorted(conflicts):
        notes.append({"kind": "conflicting_full_articles", "source": source, "section_id": sid,
                      "message": "同一条文存在不同的全文记录，不猜测替换。"})
    delivered = [deepcopy(c) for c in chunks if chunk_id(c) not in aliases]
    by_id = {chunk_id(c): c for c in delivered}
    for child in chunks:
        parent_id = aliases.get(chunk_id(child))
        if not parent_id:
            continue
        meta, child_meta = by_id[parent_id]["metadata"], child.get("metadata", {})
        meta["replaces_chunk_ids"] = list(dict.fromkeys([*meta.get("replaces_chunk_ids", []), chunk_id(child)]))
        for field in ("context_for", "origin_chunk_ids", "retrieval_queries", "fulfilled_context_requests"):
            meta[field] = list(dict.fromkeys([*_array(meta.get(field)), *_array(child_meta.get(field))]))
    for chunk in delivered:
        meta = chunk["metadata"]
        meta["context_for"] = list(dict.fromkeys(aliases.get(cid, cid) for cid in _array(meta.get("context_for"))
                                                if aliases.get(cid, cid) != chunk_id(chunk)))
    return delivered, aliases, notes
