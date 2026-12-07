"""Enrich the COPIED indexes without embedding or changing historical results."""
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT.parent / "1012version demo"
sys.path.insert(0, str(ROOT / "src"))
import chromadb
from chromadb.config import Settings
from schema_to_workforce.utils.treaty_structure import read_outline
from schema_to_workforce.rag.evidence_scope import LOCATION_VERSION, array
from schema_to_workforce.rag.vector_store import _sanitize_metadata

assert ROOT.name == "1013 version", "Only the independent demo copy may be migrated"
report = {"notice": "Copied vector metadata only; no embedding, text, IDs, or history changes.", "databases": []}
outlines = {}
for db in sorted((ROOT / "data/databases").iterdir()):
    path = db / "chroma_db"
    if not path.is_dir():
        continue
    client = chromadb.PersistentClient(path=str(path), settings=Settings(anonymized_telemetry=False))
    for collection in client.list_collections():
        items = collection.get(include=["documents", "metadatas"])
        metas, counts = [], {"verified": 0, "mixed": 0, "unresolved": 0}
        for text, raw in zip(items["documents"], items["metadatas"]):
            meta = dict(raw or {})
            source = str(meta.get("source", ""))
            if source.startswith(str(OLD) + "/"):
                source = str(ROOT / Path(source).relative_to(OLD))
            meta["source"] = source
            if source not in outlines:
                try:
                    outlines[source] = read_outline(source)
                except (OSError, ValueError):
                    outlines[source] = ()
            outline = outlines[source]
            spans = array(meta.get("source_spans", []))
            locations = []
            remapped = []
            for span in spans:
                match = re.fullmatch(r"outline:[^:]+:(\d+)", str(span.get("section_id", "")))
                section = next((s for s in outline if match and s.ordinal == int(match[1])), None)
                if not section:
                    continue
                start, end = span.get("start", -1), span.get("end", -1)
                compact = lambda s: re.sub(r"\s+", "", s)
                body = section.body or section.text  # Parser spans address body, not injected heading.
                if not (0 <= start < end <= len(body) and compact(body[start:end]) in compact(text)):
                    continue
                span = {**span, "section_id": section.section_id}
                remapped.append(span)
                locations.append({**span, "source": source, "page_num": section.page_num,
                    "page_end": section.page_end, "hierarchy": section.metadata["hierarchy"],
                    "section_path": section.section_path, "location_status": "verified"})
            if not spans:
                # Some 1012 indexes predate character provenance but already
                # contain a source-derived section ID. Verify its original path
                # hash and ordinal, then preserve the known SECTION location;
                # do not invent fragment character offsets.
                old_source = str((raw or {}).get("source", ""))
                match = re.fullmatch(r"outline:([^:]+):(\d+)", str(meta.get("section_id", "")))
                section = next((s for s in outline if match and s.ordinal == int(match[2])), None)
                possible_sources = [old_source]
                if old_source.startswith(str(ROOT) + "/"):
                    possible_sources.append(str(OLD / Path(old_source).relative_to(ROOT)))
                if section and match[1] in {hashlib.sha256(s.encode()).hexdigest()[:12] for s in possible_sources}:
                    locations.append({"section_id": section.section_id, "source": source,
                        "page_num": section.page_num, "page_end": section.page_end,
                        "hierarchy": section.metadata["hierarchy"], "section_path": section.section_path,
                        "location_status": "verified", "match_method": "existing_source_node_id",
                        "fragment_offsets": None})
            meta["source_locations"] = locations
            meta["location_metadata_version"] = LOCATION_VERSION
            ids = {s["section_id"] for s in locations}
            # Old indexes without source spans are explicitly unresolved here;
            # workflow expansion will reread their complete articles from PDF.
            status = "mixed" if len(ids) > 1 else "verified" if ids and len(remapped) == len(spans) else "unresolved"
            meta["location_status"] = status
            if status == "verified":
                section = next(s for s in outline if s.section_id in ids)
                for field in ("hierarchy", "section_path", "title_heading", "chapter_heading", "section_heading",
                              "article_heading", "article_title", "parent_node_id", "section_id"):
                    meta[field] = section.metadata[field]
                if spans:
                    meta["source_spans"] = remapped
            else:
                meta["hierarchy"] = []
            counts[status] += 1
            metas.append(_sanitize_metadata(meta))
        for offset in range(0, len(metas), 200):
            collection.update(ids=items["ids"][offset:offset+200], metadatas=metas[offset:offset+200])
        report["databases"].append({"db_id": db.name, "collection": collection.name,
                                   "chunks": len(metas), **counts})
        print(db.name, len(metas), counts, flush=True)
    # The pipeline source manifest is independent of Chroma metadata.
    for file in db.glob("*.json"):
        if file.name in {"query_history.json", "config.json"}:
            continue
        data = json.loads(file.read_text())
        if isinstance(data, dict) and isinstance(data.get("indexed_docs"), list):
            data["indexed_docs"] = [str(ROOT / Path(p).relative_to(OLD)) if str(p).startswith(str(OLD)+"/") else p
                                    for p in data["indexed_docs"]]
            file.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n")
(ROOT / "validation/location_metadata_migration.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n")
