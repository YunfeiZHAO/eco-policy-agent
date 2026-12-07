"""Small, traceable context expansion and evidence validation for the demo."""
from __future__ import annotations

from collections import Counter
from dataclasses import replace
from pathlib import Path
import hashlib
import math
import re

from schema_to_workforce.utils.treaty_structure import (HEADING, TreatySection, read_outline, read_source_health,
    heading_match, NUMBER_PATTERN, normalize_structure_text)
from schema_to_workforce.rag.evidence_scope import LOCATION_VERSION, location_packet, validate_scope_checks, array

EVIDENCE_VERSION = "1127-evidence-v2-contextual-structure"
JUDGE_HANDOFF_POLICY = "all_non_irrelevant_candidates"
CONTAINER_KINDS = {"CHAPTER", "SECTION", "TITLE", "PART", "MODULE", "ANNEX", "SCHEDULE"}
STOPWORDS = set("the a an of to in and or for with on as by is are be shall each party parties "
                "agreement include provisions does question explanation coding criteria context "
                "this that any it its such their which not no yes measure measures".split())


def tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z]+|\d+(?:\.\d+)*", text.lower())
            if t not in STOPWORDS and len(t) > 1}


def chunk_id(chunk: dict) -> str:
    value = chunk.get("id") or chunk.get("metadata", {}).get("chunk_id")
    if value:
        return str(value)
    identity = str(chunk.get("metadata", {}).get("source", "")) + "\n" + str(chunk.get("content", ""))
    return "evidence:" + hashlib.sha256(identity.encode()).hexdigest()[:16]


def context_request_key(request: dict) -> str:
    """Identify a source request independently of wording or transient selectors."""
    import json
    return json.dumps({k: request.get(k) for k in
        ("chunk_id", "request_type", "reference_id", "target_node_id", "term")},
        ensure_ascii=False, sort_keys=True)


def merge_chunks(*batches: list[dict]) -> list[dict]:
    merged: dict[str, dict] = {}
    for batch in batches:
        for raw in batch:
            item = {**raw, "id": chunk_id(raw), "metadata": dict(raw.get("metadata", {}))}
            key = item["id"]
            if key in merged:
                old = merged[key]
                previous_meta = old["metadata"]
                if old["metadata"].get("structural_only") and not item["metadata"].get("structural_only"):
                    # A requested container introduction replaces its heading
                    # catalogue under the same source ID; preserve provenance.
                    old = merged[key] = {**item, "metadata": {
                        **previous_meta, **item["metadata"], "structural_only": False}}
                for field in ("origin_chunk_ids", "context_for", "retrieval_queries", "fulfilled_context_requests"):
                    old["metadata"][field] = list(dict.fromkeys(
                        previous_meta.get(field, []) + item["metadata"].get(field, [])))
            else:
                merged[key] = item
    return list(merged.values())


def normalized_quote(text: str) -> str:
    return re.sub(r"\s+", " ", str(text)).strip().casefold()


def quote_exists(quote: str, content: str) -> bool:
    return bool(quote and len(normalized_quote(quote)) >= 12
                and normalized_quote(quote) in normalized_quote(content))


def _locate_original(content: str, meta: dict, outline, current: bool):
    """Locate text, not all sections sharing a label. Ambiguity is not a mixed span."""
    def contained(section):
        whole = normalized_quote(section.text)
        parts = [normalized_quote(p) for p in re.split(r"\n\s*\n", content) if p.strip()]
        return bool(parts) and all(part in whole for part in parts)

    candidates = list(outline)
    try:
        first, last = int(meta.get("page_num", 0)), int(meta.get("page_end") or meta.get("page_num", 0))
    except (TypeError, ValueError):
        first = last = 0
    if first > 0 and last >= first:
        candidates = [s for s in candidates if s.page_num <= last and s.page_end >= first]
    ids = {meta.get("section_id"), *array(meta.get("source_section_ids"))} if current else set()
    if current:
        ids.update(p.get("section_id") for p in array(meta.get("source_locations")) if isinstance(p, dict))
    known = [s for s in candidates if s.section_id in ids]
    exact = [s for s in candidates if contained(s)]
    if len(exact) == 1:
        return exact, "verified", ["exact_source_text", "source_page_range" if first else "unique_source_text"]
    if len(exact) > 1:
        located = [s for s in exact if s in known]
        if len(located) == 1:
            return located, "verified", ["exact_source_text", "current_source_span"]
        return [], "ambiguous", ["identical_text_at_multiple_source_locations"]
    # Separate unique text pieces establish real multi-section provenance.
    pieces = [normalized_quote(p) for p in content.splitlines() if len(normalized_quote(p)) >= 24]
    supported = {}
    ambiguous = False
    for piece in pieces:
        matches = [s for s in candidates if piece in normalized_quote(s.text)]
        if len(matches) == 1:
            supported[matches[0].section_id] = matches[0]
        elif len(matches) > 1:
            ambiguous = True
    if len(supported) > 1:
        return list(supported.values()), "mixed", ["distinct_source_text_spans"]
    if len(known) > 1:
        # Current ingest spans are explicit provenance, unlike repeated headings.
        return known, "mixed", ["current_source_spans"]
    if len(supported) == 1:
        return list(supported.values()), "uncertain", ["partial_source_text_match"]
    return [], "ambiguous" if ambiguous else "unresolved", ["source_location_not_unique"]


def _split_party_reference(body: str, match, outline) -> bool:
    """Exclude a demonstrated extraction artifact; preserve real/missing Part Y refs."""
    if match.group(1) != "Part" or match.group(2) != "y":
        return False
    if any(s.kind == "PART" and s.number == "Y" for s in outline):
        return False
    before, after = body[max(0, match.start() - 35):match.start()], body[match.end():match.end() + 40]
    return bool(re.search(r"\b(?:the other|each|either|neither|a)\s+$", before, re.I)
                and re.match(r"\s+(?:on\s+grounds|shall|may|must|has|is|agrees|undertakes|of\s+its)\b", after, re.I))


def format_evidence(chunks: list[dict], *, location_packets=None) -> str:
    """Do not imply that adjacent articles share an obligation."""
    blocks = []
    for i, chunk in enumerate(chunks, 1):
        meta = chunk.get("metadata", {})
        path = meta.get("section_path", [])
        if isinstance(path, str):
            # Old vector-store metadata serializes arrays as JSON.
            import json
            try:
                path = json.loads(path)
            except (ValueError, TypeError):
                path = [path]
        location = " > ".join(str(x) for x in path)
        header = (f"[Chunk {i}; ID={chunk_id(chunk)}; role={chunk.get('evidence_role', 'candidate')}]\n"
            f"Source: {meta.get('source', chunk.get('source', 'Unknown'))}\n"
            f"Pages: {meta.get('page_num', '?')}–{meta.get('page_end', meta.get('page_num', '?'))}\n"
            f"Location: {location or 'unresolved'}\n")
        import json
        packet = location_packet(chunk) if location_packets is None else location_packets[i - 1]
        header += "Source location metadata: " + json.dumps(packet, ensure_ascii=False, separators=(",", ":")) + "\n"
        if meta.get("context_for"):
            header += f"Retrieved as context for: {meta['context_for']} (relationship requires verification)\n"
        content = str(chunk.get("content", "")).strip()
        # Also protects old mixed chunks whose source PDF is unavailable.
        segments = re.split(r"(?im)(?=^\s*ARTICLE\s+(?:\d+(?:\.\d+)*|[IVXLCDM]+)\b)", content)
        segments = [x.strip() for x in segments if x.strip()]
        if len(segments) > 1:
            content = "\n\n[SEPARATE ARTICLE / UNASSIGNED CONTINUATION; do not merge legal effects]\n\n".join(segments)
        blocks.append(header + content)
    return "\n\n".join(blocks) or "No validated evidence was provided."


class EvidenceContext:
    """Read source PDFs, supplement complete articles, and follow explicit references."""

    def __init__(self, sources: list[str] | None = None):
        self.sources = set(sources or [])
        self.errors: dict[str, str] = {}
        self.links: list[dict] = []
        self.expansions: list[dict] = []
        self.scope_requests: list[dict] = []
        self.verification_targets: set[str] = set()
        self._available_articles: dict[tuple[str, str], dict] = {}

    def _health(self, source: str) -> dict:
        try:
            return read_source_health(source)
        except Exception as exc:
            return {"checked": False, "suspect_pages": [], "error_type": type(exc).__name__}

    def coverage_snapshot(self, chunks: list[dict], question: str = "", explanation: str = "") -> dict:
        """Describe actually supplied full originals and advertised exact targets.

        A heading catalogue, lexical scan or model claim does not certify a read
        scope. A scope is complete only when ALL its nonempty source sections
        are in the supplied evidence and its relevant pages extracted cleanly.
        """
        from schema_to_workforce.rag.coding_decision import DECISION_VERSION
        scopes, targets = [], []
        words = tokens(question + " " + explanation)
        for source in sorted(self.sources):
            outline = self._outline(source)
            if not outline:
                continue
            health = self._health(source)
            complete = {}
            for section in outline:
                for chunk in chunks:
                    meta = chunk.get("metadata", {})
                    if str(meta.get("source", chunk.get("source", ""))) != source:
                        continue
                    if (chunk_id(chunk) == section.section_id or meta.get("section_id") == section.section_id
                            or section.section_id in meta.get("source_section_ids", [])):
                        if not meta.get("structural_only") and normalized_quote(chunk.get("content", "")) in {
                                normalized_quote(section.text), normalized_quote(section.body)} and section.body.strip():
                            complete[section.section_id] = chunk_id(chunk)
                            break
            known_nodes = {node.get("node_id") for c in chunks for node in location_packet(c)["hierarchy"]
                           if isinstance(node, dict)}
            ranked = sorted(outline, key=lambda s: len(words & tokens(s.heading + " " + s.title)), reverse=True)
            advertised = [s for s in ranked if s.kind == "ARTICLE" and words & tokens(s.heading + " " + s.title)][:16]
            selected = [s for s in outline if s.section_id in known_nodes]
            selected += [s for s in ranked if s.kind in {"CHAPTER", "MODULE", "TITLE", "PART", "SECTION"}
                         and words & tokens(s.heading + " " + s.title)][:6]
            selected += advertised
            selected = list({s.section_id: s for s in selected}.values())
            # The agreement scope stays explicit; no parser or Top-K result is
            # allowed to silently replace an agreement-wide question by a chapter.
            agreement_id = "agreement:" + hashlib.sha256(source.encode()).hexdigest()[:12]
            selections = [(agreement_id, "AGREEMENT", Path(source).name, list(outline), 1, health.get("page_count", 0))]
            for section in selected:
                descendants = [s for s in outline if section.section_id == s.section_id
                               or any(a.section_id == section.section_id for a in s.ancestors)]
                selections.append((section.section_id, section.kind, f"{section.heading} {section.title}".strip(),
                                   descendants, section.page_num, section.container_page_end or section.page_end))
            for sid, kind, heading, members, start, end in selections:
                units = [s for s in members if s.body.strip()]
                missing = [s for s in units if s.section_id not in complete]
                affected_pages = [p for p in health.get("suspect_pages", []) if start <= p <= end]
                healthy = health.get("checked") is True and not affected_pages
                scopes.append({"scope_id": sid, "kind": kind, "heading": heading, "source": source,
                    "complete": bool(units) and not missing and healthy,
                    "required_unit_count": len(units),
                    "covered_chunk_ids": list(dict.fromkeys(complete[s.section_id] for s in units if s.section_id in complete)),
                    "missing_section_ids": [s.section_id for s in missing],
                    "source_health": {"checked": health.get("checked", False), "suspect_pages": affected_pages}})
                # Advertise only individual articles. A request never expands
                # all descendants or copies an entire chapter into a prompt.
                advertised.extend(s for s in missing[:12] if s.kind == "ARTICLE" and kind != "AGREEMENT")
            for section in list({s.section_id: s for s in advertised}.values())[:40]:
                targets.append({"target_node_id": section.section_id,
                    "heading": f"{section.heading} {section.title}".strip(), "source": source,
                    "page_num": section.page_num})
                self.verification_targets.add(section.section_id)
        return {"version": DECISION_VERSION, "scopes": scopes, "article_targets": targets}

    def _outline(self, source: str) -> tuple[TreatySection, ...]:
        try:
            return read_outline(source)
        except Exception as exc:
            self.errors[source] = f"Source context unavailable: {type(exc).__name__}: {exc}"
            return ()

    def _as_chunk(self, section: TreatySection, origin: str = "", reason: str = "complete_article", *, include_container_text: bool = False) -> dict:
        meta = section.metadata
        outline = self._outline(section.source)
        references = self._reference_records(section, outline)
        self.links.extend(references)
        meta["scope_references"] = references
        # Locations/reference targets are facts. Do not eagerly fetch their text.
        meta["scope_context"] = []
        # The compatibility flag never authorizes container body delivery.
        structural = section.kind in CONTAINER_KINDS
        text = section.text
        if section.kind != "ARTICLE":
            meta["available_context_targets"] = [
                {"node_id": s.section_id, "heading": f"{s.heading} {s.title}".strip()}
                for s in outline if s.kind == "ARTICLE"
                and any(a.section_id == section.section_id for a in s.ancestors)]
        if structural:
            meta.update(container_body_available=bool(section.body.strip()),
                        container_body_provided=False, container_policy="metadata_only")
            catalogue = [{"node_id": s.section_id, "kind": s.kind,
                "heading": f"{s.heading} {s.title}".strip(),
                "parent_node_id": s.ancestors[-1].section_id if s.ancestors else None,
                "page_num": s.page_num}
                for s in outline if any(a.section_id == section.section_id for a in s.ancestors)]
            meta["structure_catalogue"] = catalogue
            meta["structural_only"] = True
            text = f"{section.heading} {section.title}".strip()
            text += "\n\nSTRUCTURE CATALOGUE (headings only; not operative text):\n" + "\n".join(
                item["node_id"] + " | " + item["heading"] for item in catalogue)
        meta.update({"chunk_id": section.section_id, "context_reason": reason,
                     "origin_chunk_ids": [origin] if origin else [],
                     "context_for": [origin] if origin else [],
                     "article_completion_allowed": section.kind == "ARTICLE" and not section.structure_reviews,
                     "context_complete": not structural and not section.structure_reviews})
        return {"id": section.section_id, "content": text, "metadata": meta}

    def expand(self, chunks: list[dict], question: str, explanation: str = "") -> list[dict]:
        """Locate sources without changing retrieved text or expanding containers."""
        completed = []
        for chunk in chunks:
            meta = dict(chunk.get("metadata", {}))
            content = str(chunk.get("content", ""))
            source = str(meta.get("source") or chunk.get("source") or "")
            if source:
                self.sources.add(source)
            outline = self._outline(source) if source else ()
            current = meta.get("location_metadata_version") == LOCATION_VERSION
            if not current:
                # Never reuse ordinal IDs after the outline parser changes.
                for field in ("section_id", "source_section_ids", "source_locations", "hierarchy",
                              "parent_node_id", "section_path", "article_heading", "article_title",
                              "scope_references", "source_spans", "title_heading", "chapter_heading",
                              "section_heading", "annex_heading", "section_title", "source_range",
                              "related_scopes", "location_basis", "location_reviews", "available_context_targets"):
                    meta.pop(field, None)
                meta["location_status"] = "unresolved"
            meta["scope_context"] = []
            meta["location_metadata_version"] = LOCATION_VERSION
            # Already generated reference catalogues remain catalogues. Indexed
            # prose is never converted merely because it has a container label.
            if meta.get("structural_only") and "STRUCTURE CATALOGUE" in content:
                if not current:
                    label = normalized_quote(content.splitlines()[0])
                    targets = [s for s in outline if s.kind in CONTAINER_KINDS
                               and normalized_quote(f"{s.heading} {s.title}") == label
                               and (not meta.get("page_num") or str(s.page_num) == str(meta["page_num"]))]
                    if len(targets) == 1:
                        completed.append(self._as_chunk(targets[0], reason="refreshed_structure_catalogue"))
                        continue
                    meta["location_reviews"] = [{"code": "stale_catalogue_unresolved",
                        "message": "旧目录无法唯一对应新结构，不用旧节点编号补取。"}]
                    meta["context_complete"] = False
                    meta["article_completion_allowed"] = False
                completed.append({**chunk, "metadata": meta})
                continue
            for field in ("structural_only", "container_policy", "container_body_provided"):
                meta.pop(field, None)

            matches, location_status, basis = _locate_original(content, meta, outline, current)
            articles = [s for s in matches if s.kind == "ARTICLE"]
            single = (len(matches) == len(articles) == 1 and location_status == "verified"
                      and not articles[0].structure_reviews)
            mixed = location_status == "mixed"
            if single:
                pages = {k: meta[k] for k in ("page_num", "page_end") if k in meta}
                meta.update(articles[0].metadata)
                meta.update(pages)
                meta["source_locations"] = []
                meta["context_complete"] = normalized_quote(content) in {
                    normalized_quote(articles[0].text), normalized_quote(articles[0].body)}
            else:
                meta["context_complete"] = False
                meta["article_heading"], meta["article_title"] = "", ""
                if mixed:
                    meta.pop("section_id", None)
                    meta.pop("parent_node_id", None)
                    meta.pop("related_scopes", None)
                    meta["hierarchy"], meta["section_path"] = [], []
                    for field in ("title_heading", "chapter_heading", "section_heading", "annex_heading"):
                        meta[field] = ""
                    meta["source_locations"] = [{"section_id": s.section_id,
                        "hierarchy": s.metadata["hierarchy"], "source": s.source,
                        "page_num": s.page_num, "page_end": s.page_end} for s in matches]
                elif len(matches) == 1:
                    meta["source_locations"] = []
                    meta.update({k: v for k, v in matches[0].metadata.items()
                                 if k not in {"article_heading", "article_title", "page_num", "page_end"}})
                else:
                    for field in ("section_id", "parent_node_id", "section_title", "related_scopes"):
                        meta.pop(field, None)
                    meta["hierarchy"], meta["section_path"], meta["source_locations"] = [], [], []
                    for field in ("title_heading", "chapter_heading", "section_heading", "annex_heading"):
                        meta[field] = ""
            meta["source_section_ids"] = [s.section_id for s in matches]
            meta["location_status"] = "uncertain" if any(s.structure_reviews for s in matches) else location_status
            meta["location_basis"] = basis
            meta["location_reviews"] = [review for s in matches for review in s.structure_reviews]
            meta["article_location_status"] = "single" if single else "mixed" if mixed else "ambiguous" if location_status == "ambiguous" else "unresolved"
            meta["article_completion_allowed"] = single
            meta["article_location_reviews"] = [] if single else [{
                "code": "mixed_source_chunk" if mixed else "article_ambiguous" if location_status == "ambiguous" else "article_unresolved",
                "message": "跨Article或章节的chunk，保留原文" if mixed else "无法确定所属 Article",
                "blocking": False}]
            # Explicit references are still available even when the source
            # passage cannot be assigned to one Article.
            origins = matches or [TreatySection(source, -1, "PREAMBLE", "", "", "", content, 0, 0, [])]
            references = []
            for section in origins:
                full_refs = self._reference_records(section, outline)
                for ref in self._reference_records(replace(section, body=content), outline):
                    ref = next((r for r in full_refs if (r["expression"], r["target_node_id"], r["status"]) ==
                        (ref["expression"], ref["target_node_id"], ref["status"])), ref)
                    references.append(ref)
            meta["scope_references"] = list({r["reference_id"]: r for r in references}.values())
            self.links.extend(meta["scope_references"])
            item = {**chunk, "metadata": meta}
            completed.append(item)
            if single and meta["context_complete"]:
                self._available_articles[(source, articles[0].section_id)] = item
        return merge_chunks(completed)

    def catalogue_only(self, chunks):
        """Compatibility helper: originals are preserved; only _as_chunk builds catalogues."""
        return merge_chunks(chunks)

    @staticmethod
    def _scope_node(section: TreatySection, outline=()) -> dict:
        return {"node_id": section.section_id, "heading": f"{section.heading} {section.title}".strip(),
                "source": section.source, "page_num": section.page_num, "page_end": section.page_end,
                "hierarchy": section.metadata["hierarchy"], "text": section.text,
                "container_pages": [section.page_num, section.container_page_end or section.page_end],
                "children": [{"node_id": s.section_id, "heading": f"{s.heading} {s.title}".strip(),
                    "kind": s.kind, "page_num": s.page_num, "hierarchy": s.metadata["hierarchy"]}
                    for s in outline if s.kind != "ARTICLE" and s.ancestors
                    and s.ancestors[-1].section_id == section.section_id]}

    @staticmethod
    def _scope_articles(target: TreatySection, outline) -> list[TreatySection]:
        # Bounded scope/application context, never the entire chapter.
        return [s for s in outline if s.kind == "ARTICLE"
                and any(a.section_id == target.section_id for a in s.ancestors)
                and re.search(r"\b(?:scope|coverage|application|relation to other)\b", s.title, re.I)][:3]

    def _reference_records(self, section: TreatySection, outline) -> list[dict]:
        records = []
        mentions = []
        body = normalize_structure_text(section.body)
        for match in re.finditer(r"\bthis\s+(Title|Chapter|Section|Part|Module|Annex|Schedule)\b", body, re.I):
            kind = match.group(1).upper()
            targets = [s for s in reversed([*section.ancestors, section]) if s.kind == kind][:1]
            if not targets:
                linked = {link["node_id"] for link in section.related_scopes
                          if link["kind"] == kind and link["status"] == "verified"}
                targets = [s for s in outline if s.section_id in linked]
            mentions.append((match.start(), match.group(0), targets, True, False))
        pattern = re.compile(r"\b(Articles?|Chapters?|Titles?|Parts?|Modules?|Sections?|Annex(?:es)?|Schedules?)\s+"
            + r"(" + NUMBER_PATTERN + r"(?:\s*(?:,|and|or)\s*" + NUMBER_PATTERN + r")*)(?=\s|[),.;:]|$)", re.I)
        for match in pattern.finditer(body):
            if _split_party_reference(body, match, outline):
                continue
            kind = match.group(1).upper()
            kind = "ANNEX" if kind.startswith("ANNEX") else kind.rstrip("S")
            ids = re.findall(NUMBER_PATTERN, match.group(2), re.I)
            # GATT/GATS/TRIPS article references must not be resolved against local articles.
            surrounding = body[max(0, match.start()-35):match.end()+65]
            if kind == "ARTICLE" and re.search(r"(?:of\s+(?:the\s+)?(?:GATT|GATS|TRIPS)|(?:GATT|GATS|TRIPS)\s+Articles?)", surrounding, re.I):
                mentions.append((match.start(), match.group(0), [], False, True))
                continue
            for number in ids:
                targets = [s for s in outline if s.kind == kind and s.number == number.upper()]
                if kind in {"PART", "SECTION", "ARTICLE"} and len(targets) > 1:
                    parent_ids = {s.section_id for s in [*section.ancestors, section]}
                    local = [s for s in targets if s.section_id == section.section_id
                             or (s.ancestors and s.ancestors[-1].section_id in parent_ids)]
                    if len(local) == 1:
                        targets = local
                if kind in {"ARTICLE", "SECTION"} and len(targets) > 1:
                    scoped = [s for s in targets if s.metadata.get("title_heading") == section.metadata.get("title_heading")
                        and s.metadata.get("chapter_heading") == section.metadata.get("chapter_heading")]
                    targets = scoped if len(scoped) == 1 else targets
                mentions.append((match.start(), f"{kind} {number}", targets,
                                 kind in {"TITLE", "PART", "CHAPTER", "MODULE", "SECTION"}, False))
        for offset, expression, targets, required, external in mentions:
            target = targets[0] if len(targets) == 1 else None
            digest = hashlib.sha256(f"{section.section_id}:{offset}:{expression}".encode()).hexdigest()[:14]
            records.append({"reference_id": "ref:" + digest, "expression": expression,
                "from_id": section.section_id, "reference": expression, "quote": expression,
                "required": required, "status": "external_reference" if external else
                    "resolved" if target else "ambiguous" if targets else "unresolved",
                "target_node_id": target.section_id if target else None,
                "to_id": target.section_id if target else None,
                "target_heading": f"{target.heading} {target.title}".strip() if target else None,
                "resolved_title": target.title if target else None})
        distinct = {}
        for record in records:
            key = (record["expression"].casefold(), record.get("target_node_id"), record["status"])
            distinct.setdefault(key, record)
        return list(distinct.values())

    def _references(self, section: TreatySection, outline: tuple[TreatySection, ...], requested: set[str]) -> list[dict]:
        results = []
        for record in self._reference_records(section, outline):
            self.links.append(record)
            target = next((s for s in outline if s.section_id == record.get("target_node_id")), None)
            if target:
                results.append(self._as_chunk(target, section.section_id, "explicit_reference"))
                for scope in self._scope_articles(target, outline):
                    results.append(self._as_chunk(scope, section.section_id, "referenced_scope_article"))
                if target.kind != "ARTICLE":
                    # Only relevant articles from the referenced chapter; do not inject entire chapters.
                    descendants = [s for s in outline if s.kind == "ARTICLE"
                        and any(a.section_id == target.section_id for a in s.ancestors)]
                    ranked = sorted(descendants, key=lambda s: len(requested & tokens(s.text)), reverse=True)
                    for item in ranked[:3]:
                        if requested & tokens(item.text):
                            results.append(self._as_chunk(item, target.section_id, "referenced_chapter_article"))
        return results

    def search(self, query: str, top_k: int = 4, exclude_ids=()) -> list[dict]:
        """Targeted lexical supplement over original articles, requiring no re-embedding."""
        excluded = set(exclude_ids)
        sections = [s for source in sorted(self.sources) for s in self._outline(source)
                    if s.kind == "ARTICLE" and s.section_id not in excluded]
        words = tokens(query)
        if not words or not sections:
            return []
        term_sets = [tokens(s.text) for s in sections]
        frequency = Counter(t for ts in term_sets for t in ts)
        ranked = []
        for section, terms in zip(sections, term_sets):
            shared = words & terms
            if not shared:
                continue
            score = sum(math.log(1 + len(sections) / (1 + frequency[t])) for t in shared)
            score += sum(2 for t in words & tokens(section.title))
            ranked.append((score, section))
        results = []
        for score, section in sorted(ranked, key=lambda x: x[0], reverse=True)[:top_k]:
            item = self._as_chunk(section, reason="targeted_source_search")
            item["metadata"]["retrieval_queries"] = [query]
            item["score"] = score
            results.append(item)
        return results

    def retrieve_scope(self, chunks: list[dict], requests: list[dict]) -> list[dict]:
        """Fetch only an explicitly justified missing source, never a whole chapter."""
        by_id = {chunk_id(c): c for c in chunks}
        results = []

        def supply(section, origin, reason, request):
            # Validate the requested target before this function is called. Reuse
            # an available full original across request types and source chunks.
            existing = next((c for c in [*chunks, *results] if
                (chunk_id(c) == section.section_id
                 or c.get("metadata", {}).get("section_id") == section.section_id)
                and ((c.get("metadata", {}).get("structural_only") and section.kind in CONTAINER_KINDS)
                     or normalized_quote(c.get("content", "")) in {
                         normalized_quote(section.text), normalized_quote(section.body)})), None)
            present = existing is not None
            if existing is None and section.kind == "ARTICLE":
                cached = self._available_articles.get((section.source, section.section_id))
                if cached and normalized_quote(cached.get("content", "")) in {
                        normalized_quote(section.text), normalized_quote(section.body)}:
                    existing = cached
            if existing:
                linked = set(existing.get("metadata", {}).get("context_for", []))
                if present and (not origin or origin == chunk_id(existing) or origin in linked):
                    return None, "already_available", chunk_id(existing)
                item = {**existing, "metadata": dict(existing.get("metadata", {}))}
                item["metadata"]["context_for"] = list(dict.fromkeys([
                    *existing.get("metadata", {}).get("context_for", []),
                    *([origin] if origin and origin != chunk_id(existing) else [])]))
                status = "reused"
            else:
                item = self._as_chunk(section, origin or "", reason)
                status = "resolved"
            item["metadata"]["fulfilled_context_requests"] = list(dict.fromkeys([
                *item["metadata"].get("fulfilled_context_requests", []), context_request_key(request)]))
            item["metadata"]["context_request_reason"] = request["reason"]
            item["metadata"]["context_request_origin"] = request.get("request_origin", "relevance")
            if section.kind == "ARTICLE":
                self._available_articles[(section.source, section.section_id)] = item
            results.append(item)
            return item, status, chunk_id(item)

        for request in requests if isinstance(requests, list) else []:
            if not isinstance(request, dict):
                continue
            if not isinstance(request.get("reason"), str) or not request["reason"].strip():
                self.scope_requests.append({**request, "status": "missing_reason"})
                continue
            origin = request.get("chunk_id")
            seed = by_id.get(origin)
            if request.get("request_type") == "verification":
                target_id = request.get("target_node_id")
                if not isinstance(target_id, str) or target_id not in self.verification_targets:
                    self.scope_requests.append({**request, "status": "unadvertised_verification_target"})
                    continue
                target = next((s for source in sorted(self.sources) for s in self._outline(source)
                               if s.section_id == target_id and s.kind == "ARTICLE"), None)
                if target is None:
                    self.scope_requests.append({**request, "status": "unresolved_verification_target"})
                    continue
                item, status, cid = supply(target, None, "requested_verification", request)
                self.scope_requests.append({**request, "status": status, "target_node_id": target_id,
                    "target_heading": f"{target.heading} {target.title}".strip(),
                    "retrieved_ids": [cid] if item else [], "available_ids": [cid]})
                continue
            if not seed:
                self.scope_requests.append({**request, "status": "unknown_chunk"})
                continue
            meta = seed.get("metadata", {})
            outline = self._outline(str(meta.get("source", "")))
            # A legacy chunk ID can contain an obsolete outline ordinal.
            source_ids = {meta.get("section_id"), *array(meta.get("source_section_ids", []))}
            source_ids.update(p.get("section_id") for p in location_packet(seed)["source_locations"]
                              if isinstance(p, dict))
            sections = [s for s in outline if s.section_id in source_ids]
            kind = request.get("request_type", "reference")
            selected = []
            if kind == "continuation":
                if meta.get("article_completion_allowed") is False:
                    self.scope_requests.append({**request, "status": "article_completion_not_allowed",
                        "nonblocking": True, "message": "保留原chunk；无法唯一定位Article或跨结构，不扩取全文。"})
                    continue
                if len(sections) != 1 or sections[0].kind != "ARTICLE":
                    self.scope_requests.append({**request, "status": "ambiguous_continuation", "nonblocking": True})
                    continue
                if meta.get("context_complete") is True:
                    self.scope_requests.append({**request, "status": "source_already_complete"})
                    continue
                selected = [s for s in sections if s.kind == "ARTICLE"]
                # An ambiguous multi-article chunk needs an explicit target.
                target_id = request.get("target_node_id")
                if target_id:
                    selected = [s for s in selected if s.section_id == target_id]
                if len(selected) != 1:
                    self.scope_requests.append({**request, "status": "ambiguous_continuation"})
                    continue
            elif kind == "definition":
                term = request.get("term", "")
                if (not isinstance(term, str) or not 2 <= len(term.strip()) <= 120
                        or normalized_quote(term) not in normalized_quote(seed.get("content", ""))):
                    self.scope_requests.append({**request, "status": "term_not_in_source"})
                    continue
                # Search for an actual definition of this exact term, not
                # broad topical similarity. Preserve complete source articles.
                literal_term = r"\s+".join(re.escape(part) for part in term.split())
                pattern = re.compile(r"(?<!\w)[\"“]?" + literal_term
                    + r"[\"”]?\s*(?:means\b|shall mean\b|refers to\b|is defined\b|:)", re.I)
                selected = [s for s in outline if s.kind == "ARTICLE" and pattern.search(s.body)]
                if request.get("target_node_id"):
                    selected = [s for s in selected if s.section_id == request["target_node_id"]]
                if len(selected) != 1:
                    self.scope_requests.append({**request, "status": "unresolved_definition" if not selected else "ambiguous_definition",
                        "candidate_targets": [{"node_id": s.section_id, "heading": s.heading} for s in selected]})
                    continue
            elif kind not in {"reference", "scope", "container_text"}:
                self.scope_requests.append({**request, "status": "unknown_request_type"})
                continue
            if selected:
                targets = selected
            else:
                targets = []
            allowed = {a.section_id for s in sections for a in [*s.ancestors, s]}
            reference_origins = sections or [TreatySection(str(meta.get("source", "")), -1,
                "PREAMBLE", "", "", "", seed.get("content", ""), 0, 0, [])]
            refs = [r for s in reference_origins for r in self._reference_records(s, outline)]
            allowed.update(r["target_node_id"] for r in refs if r.get("target_node_id"))
            # A fetched container exposes a small catalogue of its scope
            # articles; reading those originals still requires a new request.
            for s in sections:
                if s.kind != "ARTICLE":
                    allowed.update(a.section_id for a in outline
                                   if any(parent.section_id == s.section_id for parent in a.ancestors))
            target_id = request.get("target_node_id")
            if request.get("reference_id"):
                asserted_target = target_id
                target_id = next((r["target_node_id"] for r in refs
                    if r["reference_id"] == request["reference_id"]), None)
                if target_id is None:
                    visible_refs = location_packet(seed)["resolved_references"]
                    visible = next((r for r in visible_refs if r.get("reference_id") == request["reference_id"]), {})
                    verified = next((r for r in refs if r.get("expression") == visible.get("expression")
                                     and r.get("target_node_id") == visible.get("target_node_id")), None)
                    target_id = verified.get("target_node_id") if verified else None
                if asserted_target and target_id and asserted_target != target_id:
                    self.scope_requests.append({**request, "status": "contradictory_target"})
                    continue
            target = next((s for s in outline if s.section_id == target_id and target_id in allowed), None)
            if kind == "container_text" and target and target.kind == "ARTICLE":
                self.scope_requests.append({**request, "status": "not_a_container"})
                continue
            if kind == "container_text" and target:
                item, status, cid = supply(target, origin, "container_metadata_only", request)
                self.scope_requests.append({**request, "status": "metadata_only_body_unread",
                    "target_node_id": target.section_id, "available_ids": [cid],
                    "retrieved_ids": [cid] if item else [],
                    "reason_unread": "Chapter/Section等仅提供metadata；自身引言正文未读取，不能据此推断适用范围。"})
                continue
            if not targets and not target:
                self.scope_requests.append({**request, "status": "unresolved"})
                continue
            targets = targets or [target]
            supplied = [supply(s, origin, "requested_" + kind, request) for s in targets]
            statuses = [status for _, status, _ in supplied]
            status = "resolved" if "resolved" in statuses else "reused" if "reused" in statuses else "already_available"
            self.scope_requests.append({**request, "status": status,
                "target_node_id": targets[0].section_id,
                "target_heading": f"{targets[0].heading} {targets[0].title}".strip(),
                "retrieved_ids": [cid for item, _, cid in supplied if item],
                "available_ids": [cid for _, _, cid in supplied]})
        return merge_chunks(results)

    def report(self) -> dict:
        import json
        def unique(items):
            seen = set()
            kept = []
            for item in items:
                key = json.dumps(item, sort_keys=True)
                if key not in seen:
                    kept.append(item)
                    seen.add(key)
            return kept
        return {"evidence_version": EVIDENCE_VERSION, "expansions": unique(self.expansions),
                "cross_references": unique(self.links), "source_errors": self.errors,
                "scope_requests": unique(self.scope_requests),
                "scope": "Locations are from PDF headings. Candidate links are not proof of applicability."}


def fallback_queries(question: str, missing_evidence: list[str]) -> list[str]:
    text = " ".join([question, *missing_evidence]).lower()
    queries = list(missing_evidence[:2])
    if any(x in text for x in ("localis", "localiz", "computing", "location")):
        queries.append('location of computing facilities use or locate condition for conducting business')
    if any(x in text for x in ("least restrictive", "proportiona", "exception")):
        queries.append('general exceptions necessary to secure compliance privacy personal data')
    if any(x in text for x in ("intellectual property", "inconsistency", "prevail")):
        queries.append('electronic commerce inconsistency chapter intellectual property shall prevail')
    if not queries:
        queries.append(question + ' operative obligation scope conditions exceptions')
    return list(dict.fromkeys(q for q in queries if q.strip()))[:3]


def validate_evidence_groups(payload: dict, chunks: list[dict]) -> tuple[list[dict], list[str]]:
    """Reject invented IDs/quotes and disconnected multi-article combinations."""
    by_id = {chunk_id(c): c for c in chunks}
    accepted = []
    errors = []
    raw_groups = payload.get("evidence_groups", [])
    if not isinstance(raw_groups, list):
        return [], ["Evidence groups must be an array."]
    for group in raw_groups:
        if not isinstance(group, dict) or group.get("sufficient") is not True:
            continue
        ids = group.get("chunk_ids", [])
        primary = group.get("direct_chunk_ids", [])
        quotes = group.get("quotes", [])
        if (not isinstance(ids, list) or not isinstance(primary, list)
            or not all(isinstance(x, str) for x in ids + primary)
            or not ids or not primary or not set(primary) <= set(ids) or not set(ids) <= by_id.keys()):
            errors.append("Evidence group lacks valid direct evidence IDs.")
            continue
        if not isinstance(quotes, list):
            errors.append("Quotes must be an array.")
            continue
        valid_quotes = []
        for q in quotes:
            if not isinstance(q, dict) or q.get("chunk_id") not in ids:
                continue
            source_text = by_id[q["chunk_id"]].get("content", "")
            # The model can select an entire source passage by ID. Copy it here
            # rather than asking the model to reproduce PDF extraction spacing.
            if q.get("use_source_text") is True:
                q = {**q, "quote": source_text, "quote_origin": "original_chunk"}
            if quote_exists(q.get("quote", ""), source_text):
                valid_quotes.append(q)
        quoted_ids = {q["chunk_id"] for q in valid_quotes}
        for cid in ids:
            if cid not in quoted_ids:
                errors.append(f"原文引用未通过核对：{cid}（缺少引用，或引用不是该段连续原文）。")
        mode = group.get("support_mode")
        if mode not in {"any_one", "combined"}:
            mode = "any_one" if set(ids) == set(primary) and not group.get("connections") else "combined"
        if mode == "any_one":
            # Independent alternatives are checked separately. A malformed
            # optional quotation must not veto a valid direct article.
            primary = [cid for cid in primary if cid in quoted_ids]
            if not primary:
                continue
            ids = [cid for cid in ids if cid in quoted_ids]
        elif quoted_ids != set(ids):
            # These clauses are necessary together; partial support cannot
            # establish their applicability, definition, or exception.
            continue
        edges = {key: {key} for key in ids}
        for a in ids:
            for b in ids:
                ma, mb = by_id[a].get("metadata", {}), by_id[b].get("metadata", {})
                if a != b and ma.get("source") == mb.get("source") and ma.get("article_heading") == mb.get("article_heading") and ma.get("article_heading") and (
                    ma.get("section_id", ma.get("section_path")) == mb.get("section_id", mb.get("section_path"))):
                    edges[a].add(b)
        connections = []
        for link in group.get("connections", []):
            if not isinstance(link, dict):
                continue
            a, b, quoted = link.get("from_id"), link.get("to_id"), link.get("quote_chunk_id")
            if (a in edges and b in edges and quoted in ids
                and isinstance(link.get("relationship"), str) and link["relationship"].strip()
                and quote_exists(
                    link.get("quote", ""), by_id[quoted].get("content", ""))):
                edges[a].add(b)
                edges[b].add(a)
                connections.append(link)
        reachable = set(primary)
        while True:
            expanded = reachable | {b for a in reachable for b in edges[a]}
            if expanded == reachable:
                break
            reachable = expanded
        if mode == "combined" and reachable != set(ids):
            errors.append("Supplementary articles lack a quoted connection to direct evidence.")
            continue
        if mode == "any_one":
            # Unconnected optional context is not evidence of applicability.
            ids = [cid for cid in ids if cid in reachable]
            valid_quotes = [q for q in valid_quotes if q["chunk_id"] in ids]
            connections = [link for link in connections
                           if link["from_id"] in ids and link["to_id"] in ids]
        accepted.append({**group, "chunk_ids": ids, "direct_chunk_ids": primary,
                         "quotes": valid_quotes, "connections": connections,
                         "support_mode": mode})
        accepted_group = accepted[-1]
        valid_scope, scope_errors = validate_scope_checks(group.get("scope_checks", []),
            [by_id[cid] for cid in ids], set(ids))
        errors.extend(scope_errors)
        if mode == "combined" and valid_scope != set(ids):
            accepted.pop()
        elif mode == "any_one":
            scoped_primary = [cid for cid in primary if cid in valid_scope]
            if not scoped_primary:
                accepted.pop()
                continue
            scoped_ids = [cid for cid in ids if cid in valid_scope]
            accepted_group.update({"chunk_ids": scoped_ids, "direct_chunk_ids": scoped_primary,
                "quotes": [q for q in valid_quotes if q["chunk_id"] in scoped_ids],
                "connections": [l for l in connections if l["from_id"] in scoped_ids and l["to_id"] in scoped_ids]})
    return accepted, errors


def citation_supports_group(group: dict, cited_ids: set[str], support_ids: set[str] | None = None) -> bool:
    """One independent supporting article is enough; required combinations stay intact."""
    ids = set(group.get("chunk_ids", []))
    direct = set(group.get("direct_chunk_ids", []))
    support_ids = cited_ids if support_ids is None else support_ids
    mode = group.get("support_mode")
    if mode not in {"any_one", "combined"}:
        mode = "any_one" if ids == direct and not group.get("connections") else "combined"
    if mode == "any_one":
        return bool(support_ids & direct)
    return bool(ids) and ids <= cited_ids and bool(support_ids & direct)


def select_evidence(evaluation: dict, candidates: list[dict]) -> list[dict]:
    groups = evaluation.get("evidence_groups", [])
    direct = {i for g in groups for i in g.get("direct_chunk_ids", [])}
    retained = {i for g in groups for i in g.get("chunk_ids", [])}
    return [{**c, "evidence_role": "direct" if chunk_id(c) in direct else "supplementary"}
            for c in candidates if chunk_id(c) in retained]


def select_judge_candidates(evaluation: dict, candidates: list[dict]) -> list[dict]:
    """Relevance is a routing decision, distinct from final evidence sufficiency."""
    if evaluation.get("handoff_policy") != JUDGE_HANDOFF_POLICY:
        return select_evidence(evaluation, candidates)  # Explicit legacy compatibility.
    requested = set(evaluation.get("judge_candidate_ids", []))
    excluded = set(evaluation.get("excluded_chunk_ids", []))
    assessments = {item.get("chunk_id"): item for item in evaluation.get("chunks", [])}
    direct = {cid for g in evaluation.get("evidence_groups", []) for cid in g.get("direct_chunk_ids", [])}
    return [{**c, "evidence_role": "direct" if chunk_id(c) in direct else "candidate",
             "relevance_status": assessments.get(chunk_id(c), {}).get("context_status", "candidate")}
            for c in candidates if chunk_id(c) in requested and chunk_id(c) not in excluded]


def review_result(reason: str, missing: list[str] | None = None) -> dict:
    return {"answer": "证据不足，待人工复核", "final_answer": "证据不足，待人工复核",
            "assigned_code": None, "final_code": None, "assigned_label": None,
            "coding_status": "needs_review", "review_required": True, "review_status": "needs_review",
            "review_reasons": [reason], "code_validated": False, "code_explanation": reason,
            "overall_score": None, "confidence": None, "evidence": [], "citations": [],
            "missing_evidence": missing or []}
