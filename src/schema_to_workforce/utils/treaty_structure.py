"""Read treaty headings across pages without treating paragraphs as headings."""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
import hashlib
import re
import unicodedata

import pypdf

NUMBER_PATTERN = r"(?:\d+(?:[.\-]\d+)*(?:[A-Z]|\s*(?:bis|ter|quater))?|[IVXLCDM]+|[A-Z])"
HEADING = re.compile(
    r"^(TITLE|PART|CHAPTER|MODULE|SECTION|ANNEX|SCHEDULE|ARTICLE)\s+"
    + r"(" + NUMBER_PATTERN + r")(?=\s|[:.)]|$)\s*[:.)\-]?\s*(.*)$", re.I)
LEVELS = {"TITLE": 0, "PART": 0, "ANNEX": 0, "SCHEDULE": 0,
          "CHAPTER": 1, "MODULE": 1, "SECTION": 2, "ARTICLE": 3}
LOCATION_METADATA_VERSION = "1127-location-v4-contextual-structure"
BARE_CHAPTER = re.compile(r"^[1-9]\d{0,2}\s+[A-Z][A-Z0-9 &/’'(),:–—-]*[A-Z)]$")


@dataclass
class TreatySection:
    source: str
    ordinal: int
    kind: str
    number: str
    heading: str
    title: str
    body: str
    page_num: int
    page_end: int
    section_path: list[str]
    ancestors: list["TreatySection"] = field(default_factory=list, repr=False)
    container_page_end: int = 0
    # Character offsets in the cleaned, joined line stream (not PDF byte offsets).
    source_start: int = -1
    source_end: int = -1
    location_basis: list[str] = field(default_factory=list)
    location_reviews: list[dict] = field(default_factory=list)
    related_scopes: list[dict] = field(default_factory=list)

    @property
    def section_id(self) -> str:
        # An ordinal from an older parser must never alias a different new node.
        digest = hashlib.sha256((self.source + "\0" + LOCATION_METADATA_VERSION).encode()).hexdigest()[:12]
        return f"outline:{digest}:{self.ordinal}"

    @property
    def text(self) -> str:
        return f"{self.heading} {self.title}\n\n{self.body}".strip()

    @property
    def structure_reviews(self) -> list[dict]:
        return [review for node in [*self.ancestors, self] for review in node.location_reviews]

    @property
    def metadata(self) -> dict:
        path = self.section_path
        hierarchy = [{"node_id": s.section_id, "kind": s.kind, "number": s.number,
                      "title": s.title, "heading": f"{s.heading} {s.title}".strip(),
                      "page_num": s.page_num, "page_end": s.page_end,
                      "heading_page_num": s.page_num, "heading_page_end": s.page_end,
                      "container_page_end": s.container_page_end or s.page_end}
                     for s in [*self.ancestors, self] if s.kind in LEVELS or s.kind == "PREAMBLE"]
        return {
            "source": self.source, "page_num": self.page_num, "page_end": self.page_end,
            "section_title": f"{self.heading} {self.title}".strip(),
            "section_level": len(self.ancestors), "section_path": path,
            "article_heading": self.heading if self.kind == "ARTICLE" else "",
            "article_title": self.title if self.kind == "ARTICLE" else "",
            "title_heading": next((x for x in path if x.startswith(("TITLE ", "PART "))), ""),
            "chapter_heading": next((x for x in path if x.startswith(("CHAPTER ", "MODULE "))), ""),
            "section_heading": next((x for x in reversed(path) if x.startswith("SECTION ")), ""),
            "annex_heading": next((x for x in reversed(path) if x.startswith(("ANNEX ", "SCHEDULE "))), ""),
            "hierarchy": hierarchy, "parent_node_id": self.ancestors[-1].section_id if self.ancestors else None,
            "location_status": "uncertain" if self.structure_reviews else "verified" if hierarchy else "unresolved",
            "location_basis": self.location_basis,
            "location_reviews": self.structure_reviews,
            "related_scopes": self.related_scopes,
            "source_range": {"start": self.source_start, "end": self.source_end,
                             "unit": "cleaned_text_character"},
            "location_metadata_version": LOCATION_METADATA_VERSION,
            "section_id": self.section_id, "chunk_type": "section",
        }


def _is_page_furniture(line: str) -> bool:
    return bool(re.match(r"^(?:EU/[^ ]+/en\s+\d+|Page\s+\d+(?:\s+of\s+\d+)?|\d+)$", line, re.I))


def normalize_structure_text(text: str) -> str:
    """Normalize locators, never the stored provision body."""
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"[‐‑‒–—−]", "-", text)
    text = re.sub(r"(?<=\d)\s*([.\-])\s*(?=\d)", r"\1", text)
    text = re.sub(r"\b(?:Art\.|Artículo|Artigo|Artikel|Articolo)(?=\s|$)", "ARTICLE", text, flags=re.I)
    text = re.sub(r"\b(ARTICLE|CHAPTER|ANNEX|SECTION)\s+(\d(?:\s+\d)+)(?=[.\-]\d)",
                  lambda m: m.group(1) + " " + re.sub(r"\s+", "", m.group(2)), text, flags=re.I)
    # Only a split structural label followed by a locator; never edit stored text.
    text = re.sub(r"\bAn\s+nex(?=\s+(?:[IVXLCDM]+|\d+|[A-Z])\b)", "Annex", text, flags=re.I)
    return text.strip()


def heading_match(line: str):
    """Reject inline legal references that happen to begin a wrapped line."""
    match = HEADING.match(normalize_structure_text(line))
    if not match:
        return None
    tail = match.group(3).strip()
    if tail and (tail.startswith("(") or tail[:1].islower() or tail.endswith((".", ";", ","))
        or len(tail.split()) > 20 or re.search(
            r"\b(?:shall|must|does|pursuant|referred|apply|applies|applicable|above|below)\b", tail, re.I)):
        return None
    return match


def _join_heading_lines(lines):
    """Join a standalone heading label/number without joining operative prose."""
    result, index = [], 0
    labels = r"(?:TITLE|PART|CHAPTER|MODULE|SECTION|ANNEX|SCHEDULE|ARTICLE)"
    while index < len(lines):
        line = lines[index]
        normalized = normalize_structure_text(line)
        if index + 1 < len(lines):
            following = normalize_structure_text(lines[index + 1])
            if re.fullmatch(labels, normalized, re.I) and heading_match(normalized + " " + following):
                line = normalized + " " + following
                index += 1
            elif re.fullmatch(labels + r"\s+\d+(?:[.\-]\d+)*-", normalized, re.I) and re.fullmatch(r"\d+", following):
                line = normalized + following
                index += 1
        result.append(line)
        index += 1
    return result


def _chapter_without_prefix(lines: list[str], index: int):
    """Recognise numbered capitalised chapter titles followed by legal headings.

    Requiring a nearby Article/Section avoids treating ordinary numbered
    paragraphs, table-of-contents entries or numbered article titles as chapters.
    Return the normal heading match so both spellings share the same hierarchy.
    """
    line = lines[index]
    if not BARE_CHAPTER.fullmatch(line):
        return None
    match = heading_match("CHAPTER " + line)
    if not match:
        return None
    for following in lines[index + 1:index + 5]:
        explicit = heading_match(following)
        if explicit:
            return match if explicit.group(1).upper() in {"ARTICLE", "SECTION"} else None
        # A heading can wrap, but intervening operative prose is not a title.
        if not following.isupper() or following.endswith((".", ";")):
            return None
    return None


def _heading_context(lines: list[str], index: int, match) -> str:
    """Return heading, prose, or uncertain; a regex match alone is not a boundary."""
    previous = lines[index - 1].strip() if index else ""
    line = lines[index].strip()
    following = lines[index + 1].strip() if index + 1 < len(lines) else ""
    # Wrapped references, including the last line of a footnote, belong to prose.
    if previous and re.search(r"\b(?:in|under|of|to|see|and|or|pursuant to|referred to as)\s*$", previous, re.I):
        return "prose"
    if re.search(r"\b(?:of|under)\s+(?:the\s+)?(?:WTO|GATT|GATS|TRIPS)\b", match.group(3), re.I):
        return "prose"
    if (not match.group(3).strip() and line.endswith((".", ";", ","))
            and previous and not previous.endswith((".", ";", ":"))
            and not heading_match(previous)
            and (not following or re.match(r"^(?:\d+[.)]|\([a-z0-9]+\))\s", following, re.I))):
        return "uncertain"
    return "heading"


def _number_value(number: str) -> int | None:
    if number.isdigit():
        return int(number)
    if not re.fullmatch(r"[IVXLCDM]+", number):
        return None
    values, total, last = dict(I=1, V=5, X=10, L=50, C=100, D=500, M=1000), 0, 0
    for letter in reversed(number):
        value = values[letter]
        total += -value if value < last else value
        last = max(last, value)
    return total


def _parents(stack: list[TreatySection], kind: str, number: str,
             next_kind: str | None, records: list[TreatySection]) -> list[TreatySection]:
    """Use local containers; PART can be above chapters or inside an annex/chapter."""
    # A main chapter sequence can resume after its annex block. A replacement
    # chapter inside an annex remains nested; adjacency alone is not ownership.
    if kind in {"CHAPTER", "MODULE"} and any(s.kind in {"ANNEX", "SCHEDULE"} for s in stack):
        previous = next((s for s in reversed(records) if s.kind == kind
                         and not any(a.kind in {"ANNEX", "SCHEDULE"} for a in s.ancestors)), None)
        annex = next(s for s in reversed(stack) if s.kind in {"ANNEX", "SCHEDULE"})
        value, before = _number_value(number.upper()), _number_value(previous.number) if previous else None
        if (value is not None and before is not None and value == before + 1
                and not re.search(r"\b(?:replace\w*|amend\w*)\b", annex.title, re.I)):
            return list(previous.ancestors)
    # Siblings close the preceding node of the same kind and its descendants.
    same = next((i for i in range(len(stack) - 1, -1, -1) if stack[i].kind == kind), None)
    if kind == "PART":
        def style(value):
            return "arabic" if value.isdigit() else "roman" if re.fullmatch(r"[IVXLCDM]+", value) else "letter"
        if same is not None and style(stack[same].number) == style(number.upper()):
            return stack[:same]
        container = next((i for i in range(len(stack) - 1, -1, -1)
                          if stack[i].kind in {"ANNEX", "SCHEDULE", "TITLE"}
                          or (stack[i].kind in {"CHAPTER", "MODULE"} and next_kind not in {"CHAPTER", "MODULE"})), None)
        if container is not None and (same is None or container > same):
            return stack[:container + 1]
    if same is not None:
        return stack[:same]
    if kind in {"ANNEX", "SCHEDULE"}:
        return []  # Chapter associations require a separate, quoted source link.
    if kind == "TITLE":
        return [s for s in stack if s.kind in {"ANNEX", "SCHEDULE"}]
    if kind == "PART":
        return []
    if kind in {"CHAPTER", "MODULE"}:
        return [s for s in stack if s.kind in {"TITLE", "PART", "ANNEX", "SCHEDULE"}]
    if kind == "SECTION":
        return [s for s in stack if s.kind != "ARTICLE"]
    return [s for s in stack if s.kind != "ARTICLE"]


def _link_annex_scopes(records: list[TreatySection]) -> None:
    """Record an explicit scope-article link, never infer ownership from proximity."""
    for annex in (s for s in records if s.kind in {"ANNEX", "SCHEDULE"}):
        candidates = {}
        for section in records:
            chapter = next((a for a in reversed(section.ancestors) if a.kind in {"CHAPTER", "MODULE"}), None)
            if (not chapter or section.kind != "ARTICLE"
                    or not re.search(r"\b(?:scope|coverage|application)\b", section.title, re.I)):
                continue
            body = normalize_structure_text(section.body)
            if not re.search(r"\bthis\s+(?:Chapter|Module)\b", body, re.I):
                continue
            mention = re.search(r"\b" + annex.kind + r"\s+" + re.escape(annex.number) + r"(?=\W|$)", body, re.I)
            if not mention:
                continue
            lead = body[max(0, mention.start() - 180):mention.start()]
            if (not re.search(r"\b(?:subject to|set out in|listed in|in accordance with|specified in|provided in|contained in)\b", lead, re.I)
                    or re.search(r"\b(?:does not apply|excludes?|unrelated)\b", lead, re.I)):
                continue
            # Repeated Annex numbers cannot be associated on a number alone.
            if sum(s.kind == annex.kind and s.number == annex.number for s in records) != 1:
                continue
            quote = next((line for line in section.body.splitlines()
                          if re.search(r"\b" + annex.kind + r"\s+" + re.escape(annex.number) + r"(?=\W|$)",
                                       normalize_structure_text(line), re.I)), section.body)
            candidates[chapter.section_id] = {"node_id": chapter.section_id, "kind": chapter.kind,
                "heading": f"{chapter.heading} {chapter.title}".strip(), "status": "verified",
                "basis": {"section_id": section.section_id, "heading": section.heading, "quote": quote}}
        links = list(candidates.values())
        if len(links) > 1:
            links = [{**link, "status": "ambiguous"} for link in links]
        for section in records:
            if section is annex or any(a is annex for a in section.ancestors):
                section.related_scopes = links


def parse_pages(pages: list[str], source: str) -> list[TreatySection]:
    """A heading remains active until another heading, including across pages."""
    records: list[TreatySection] = []
    stack: list[TreatySection] = []
    active: TreatySection | None = None
    lines: list[str] = []

    def flush() -> None:
        if active is not None:
            active.body = "\n".join(lines).strip()

    page_lines = [_join_heading_lines([x.strip() for x in page.splitlines() if x.strip()])
                  for page in pages]
    for i in range(len(page_lines) - 1):
        if page_lines[i] and page_lines[i + 1]:
            label = normalize_structure_text(page_lines[i][-1])
            if re.fullmatch(r"TITLE|PART|CHAPTER|MODULE|SECTION|ANNEX|SCHEDULE|ARTICLE", label, re.I):
                joined = label + " " + page_lines[i + 1][0]
                if heading_match(joined):
                    page_lines[i][-1] = joined
                    page_lines[i + 1].pop(0)
    page_lines = [[x for x in lines if not _is_page_furniture(x)] for lines in page_lines]
    document_lines = [line for page in page_lines for line in page]
    line_offsets, position = [], 0
    for line in document_lines:
        line_offsets.append(position)
        position += len(line) + 1
    document_index = 0
    for page_num, page in enumerate(pages, 1):
        content_lines = page_lines[page_num - 1]
        # Look across a page break when a chapter title ends the preceding page.
        lookahead = content_lines + (page_lines[page_num][:4] if page_num < len(pages) else [])
        matches = [heading_match(line) or _chapter_without_prefix(lookahead, i)
                   for i, line in enumerate(content_lines)]
        heading_count = sum(bool(match) for match in matches)
        # Contents can have no dotted leaders or page numbers. Do not make
        # duplicate chapter targets out of a heading-only contents page.
        if (re.search(r"\btable of contents\b", page, re.I)
            or (heading_count >= 5 and heading_count / max(1, len(content_lines)) > 0.35
                and not re.search(r"\b(?:shall|must|may|means)\b", page, re.I)
                and not re.search(r"(?m)^\s*\d+\.\s+\w", page))):
            document_index += len(content_lines)
            continue
        for local_index, (line, match) in enumerate(zip(content_lines, matches)):
            index = document_index + local_index
            decision = _heading_context(document_lines, index, match) if match else "prose"
            if match and decision == "uncertain" and active is not None:
                active.location_reviews.append({"code": "uncertain_heading", "page_num": page_num,
                    "text": line, "message": "疑似标题但证据不足，保留原文并禁止自动全文替换。"})
            if decision != "heading":
                match = None
            # Dotted leaders denote contents entries, not operative headings.
            if match and not re.search(r"\.{3,}\s*\d+\s*$", line):
                flush()
                if active is not None:
                    active.source_end = line_offsets[index]
                kind, number, title = match.groups()
                kind = kind.upper()
                next_kind = next((m.group(1).upper() for following in document_lines[index + 1:]
                                  if (m := heading_match(following))), None)
                stack = _parents(stack, kind, number, next_kind, records)
                heading = f"{kind} {number.upper()}"
                active = TreatySection(source, len(records), kind, number.upper(),
                    heading, title.strip(), "", page_num, page_num, [])
                active.ancestors = list(stack)
                active.source_start = line_offsets[index]
                active.location_basis = ["context_checked_heading", "source_text_position"]
                active.section_path = [f"{s.heading} {s.title}".strip() for s in stack] + [
                    f"{heading} {active.title}".strip()]
                records.append(active)
                stack.append(active)
                lines = []
                continue
            if active is None:
                active = TreatySection(source, len(records), "PREAMBLE", "", "Preamble",
                    "", "", page_num, page_num, ["Preamble"])
                records.append(active)
                active.source_start = line_offsets[index]
            active.page_end = page_num
            if active.kind in LEVELS and not active.title and not lines and (
                len(line.split()) <= 20 and not re.match(r"^(?:\d|\([a-zivx]+\))", line, re.I)
                and not line.endswith((".", ";", ":"))
            ):
                active.title = line
                active.section_path[-1] = f"{active.heading} {line}"
            else:
                lines.append(line)
        document_index += len(content_lines)
    flush()
    if active is not None:
        active.source_end = position
    # A title's heading/intro may occupy one page while its children span many.
    # Keep these ranges distinct so heading pages are not mistaken for scope.
    for section in records:
        section.container_page_end = max(section.container_page_end, section.page_end)
        for ancestor in section.ancestors:
            ancestor.container_page_end = max(ancestor.container_page_end, section.page_end)
    _link_annex_scopes(records)
    return records


@lru_cache(maxsize=8)
def _read_source_pages(source: str, mtime_ns: int, size: int) -> tuple[str, ...]:
    reader = pypdf.PdfReader(source)
    return tuple(p.extract_text() or "" for p in reader.pages)


@lru_cache(maxsize=8)
def _read_outline(source: str, mtime_ns: int, size: int) -> tuple[TreatySection, ...]:
    return tuple(parse_pages(list(_read_source_pages(source, mtime_ns, size)), source))


def read_source_health(source: str | Path) -> dict:
    """Report extraction gaps, never certify the legal completeness of a text."""
    path = Path(source).resolve()
    stat = path.stat()
    pages = _read_source_pages(str(path), stat.st_mtime_ns, stat.st_size)
    suspect = [i for i, text in enumerate(pages, 1)
               if len(re.sub(r"\s", "", text)) < 30 or text.count("\ufffd") > max(3, len(text) // 50)]
    return {"checked": True, "page_count": len(pages), "suspect_pages": suspect,
            "note": "Blank, nearly empty or corrupted extraction needs verification when it intersects the decision scope; some such pages can be intentionally blank."}


def read_outline(source: str | Path) -> tuple[TreatySection, ...]:
    path = Path(source).resolve()
    stat = path.stat()
    return _read_outline(str(path), stat.st_mtime_ns, stat.st_size)
