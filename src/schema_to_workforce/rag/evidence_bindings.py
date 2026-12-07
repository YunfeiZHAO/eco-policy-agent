"""Attach source facts to model-selected evidence, without creating judgments.

E1/E2 select supplied passages; R1/R2 select references within that passage.
Only IDs, locations, and original text are supplied by this module. Scope
status, reasons, evidence choices and legal relationships remain model output.
Explicit legacy quotes/IDs are preserved so invalid claims still fail checks.
"""
from copy import deepcopy
from collections import Counter
import json
import re

from schema_to_workforce.rag.evidence_scope import array, location_packet

BINDING_VERSION = "1014-2-bindings-v2-decision-audit"


class EvidenceBindings:
    def __init__(self, chunks):
        self.chunks = chunks
        self.by_id = {str(c.get("id") or c.get("metadata", {}).get("chunk_id") or ""): c
                      for c in chunks}
        prefix = "S" if any(re.fullmatch(r"E\d+", cid) for cid in self.by_id) else "E"
        self.selectors = {f"{prefix}{i}": cid for i, cid in enumerate(self.by_id, 1)}
        self.reference_selectors = {
            cid: {f"R{i}": ref for i, ref in enumerate(
                [r for r in location_packet(chunk)["resolved_references"] if isinstance(r, dict)], 1)}
            for cid, chunk in self.by_id.items()}

    def resolve(self, value):
        if not isinstance(value, str):
            return None
        # An actual ID has precedence, including legacy IDs named E1.
        return value if value in self.by_id else self.selectors.get(value, value)

    def catalogue(self):
        return [{"selector": selector, "chunk_id": cid,
                 "heading": self.by_id[cid].get("metadata", {}).get("section_title", ""),
                 "references": [{"selector": label,
                    "expression": ref.get("expression"), "required": ref.get("required"),
                    "status": ref.get("status"), "target_heading": ref.get("target_heading")}
                    for label, ref in self.reference_selectors[cid].items()]}
                for selector, cid in self.selectors.items()]

    def reference(self, cid, value):
        if not isinstance(cid, str) or not isinstance(value, str):
            return None
        refs = self.reference_selectors.get(cid, {})
        # Preserve the source reference's own ID namespace before aliases.
        return next((r for r in refs.values() if r.get("reference_id") == value),
                    refs.get(value))

    def original_quote(self, cid):
        return {"chunk_id": cid, "quote": self.by_id[cid].get("content", ""),
                "use_source_text": True, "quote_origin": "original_chunk",
                "binding_version": BINDING_VERSION}

    def scope(self, check, default_id=None):
        if not isinstance(check, dict):
            return check
        result = deepcopy(check)
        cid = self.resolve(result.get("chunk_id", default_id))
        result["chunk_id"] = cid
        if not isinstance(cid, str) or cid not in self.by_id:
            return result
        packet = location_packet(self.by_id[cid])
        nodes = packet["hierarchy"] + [node for part in packet["source_locations"] if isinstance(part, dict)
                                        for node in array(part.get("hierarchy", []))]
        result.setdefault("location_node_ids", list(dict.fromkeys(
            n["node_id"] for n in nodes if isinstance(n, dict) and n.get("node_id"))))
        # Never overwrite a supplied contradictory legacy location or quotation.
        if "basis_quote" not in result and "basis_use_source_text" not in result:
            result["basis_use_source_text"] = True
        if result.get("basis_use_source_text") is True:
            result["basis_quote"] = self.by_id[cid].get("content", "")
            result["basis_origin"] = "original_chunk"
        references = result.get("references", [])
        if isinstance(references, dict):
            references = [{"reference_id": key, "reasoning": reason}
                          for key, reason in references.items()]
        if isinstance(references, list):
            attached = []
            for assessment in references:
                if not isinstance(assessment, dict):
                    attached.append(assessment)
                    continue
                assessment = deepcopy(assessment)
                if not isinstance(assessment.get("reference_id"), str):
                    assessment["reference_id"] = None
                ref = self.reference(cid, assessment.get("reference_id"))
                if ref:
                    assessment["reference_id"] = ref["reference_id"]
                    assessment.setdefault("target_node_id", ref.get("target_node_id"))
                    assessment["binding_version"] = BINDING_VERSION
                # Missing reasoning is not supplied; the scope validator rejects it.
                attached.append(assessment)
            result["references"] = attached
        result["binding_version"] = BINDING_VERSION
        return result

    def citation(self, item):
        if not isinstance(item, dict):
            return item
        result = deepcopy(item)
        original_id = result.get("chunk_id")
        cid = self.resolve(original_id)
        result["chunk_id"] = cid
        if isinstance(cid, str) and cid in self.by_id:
            if "quote" not in result:
                result.update(self.original_quote(cid))
            if isinstance(original_id, str) and original_id in self.selectors and result.get("role") not in ("support", "context"):
                # The program cannot choose whether a selected passage is support.
                result["binding_error"] = "模型需说明此引用是 support 还是 context。"
        return result

    def group(self, group):
        if not isinstance(group, dict):
            return group
        result = deepcopy(group)
        for field in ("chunk_ids", "direct_chunk_ids"):
            if isinstance(result.get(field), list):
                result[field] = [self.resolve(cid) for cid in result[field]]
        ids = result.get("chunk_ids", [])
        selected_ids = ids if isinstance(ids, list) else []
        quotes = result.get("quotes", [])
        if isinstance(quotes, list):
            quotes = [{**q, "chunk_id": self.resolve(q.get("chunk_id"))}
                      if isinstance(q, dict) else q for q in quotes]
            mentioned = {q.get("chunk_id") for q in quotes if isinstance(q, dict)
                         and isinstance(q.get("chunk_id"), str)}
            # Copy text for every selected known passage, including supplements.
            # Invalid explicitly supplied quotes remain invalid; do not hide them.
            quotes += [self.original_quote(cid) for cid in selected_ids if isinstance(cid, str)
                       and cid in self.by_id and cid not in mentioned]
            result["quotes"] = quotes
        if isinstance(result.get("scope_checks"), list):
            result["scope_checks"] = [self.scope(c) for c in result["scope_checks"]]
        links = result.get("connections", [])
        if isinstance(links, list):
            attached = []
            for link in links:
                if not isinstance(link, dict):
                    attached.append(link)
                    continue
                link = deepcopy(link)
                for field in ("from_id", "to_id", "quote_chunk_id"):
                    if field in link:
                        link[field] = self.resolve(link[field])
                cid = link.get("quote_chunk_id")
                if (isinstance(cid, str) and cid in self.by_id and "quote" not in link
                    and isinstance(link.get("relationship"), str) and link["relationship"].strip()):
                    link["quote"] = self.by_id[cid].get("content", "")
                    link["quote_origin"] = "original_chunk"
                    link["binding_version"] = BINDING_VERSION
                attached.append(link)
            result["connections"] = attached
        result["binding_version"] = BINDING_VERSION
        return result

    def output(self, payload):
        if not isinstance(payload, dict):
            return payload
        result = deepcopy(payload)
        if "scope_check" in result:
            default_id = next(iter(self.by_id)) if len(self.by_id) == 1 else None
            result["scope_check"] = self.scope(result["scope_check"], default_id)
        if isinstance(result.get("scope_checks"), list):
            result["scope_checks"] = [self.scope(c) for c in result["scope_checks"]]
        if isinstance(result.get("evidence_groups"), list):
            result["evidence_groups"] = [self.group(g) for g in result["evidence_groups"]]
        if isinstance(result.get("citations"), list):
            result["citations"] = [self.citation(c) for c in result["citations"]]
        if isinstance(result.get("negative_assessment"), dict):
            audit = result["negative_assessment"]
            if isinstance(audit.get("checked_chunk_ids"), list):
                audit["checked_chunk_ids"] = [self.resolve(cid) for cid in audit["checked_chunk_ids"]]
        if isinstance(result.get("review_gaps"), list):
            for gap in result["review_gaps"]:
                if isinstance(gap, dict) and isinstance(gap.get("affected_chunk_ids"), list):
                    gap["affected_chunk_ids"] = [self.resolve(cid) for cid in gap["affected_chunk_ids"]]
        disagreement = result.get("disagreement_review")
        if isinstance(disagreement, dict) and isinstance(disagreement.get("positions"), list):
            for position in disagreement["positions"]:
                if isinstance(position, dict) and isinstance(position.get("evidence_chunk_ids"), list):
                    position["evidence_chunk_ids"] = [self.resolve(cid) for cid in position["evidence_chunk_ids"]]
        for request_field in ("scope_requests", "context_requests"):
            if not isinstance(result.get(request_field), list):
                continue
            requests = []
            for request in result[request_field]:
                if not isinstance(request, dict):
                    requests.append(request)
                    continue
                request = deepcopy(request)
                cid = self.resolve(request.get("chunk_id"))
                request["chunk_id"] = cid
                ref = self.reference(cid, request.get("reference_id"))
                if ref:
                    request["reference_id"] = ref["reference_id"]
                    request.setdefault("target_node_id", ref.get("target_node_id"))
                requests.append(request)
            result[request_field] = requests
        result["evidence_bindings"] = {"version": BINDING_VERSION,
                                       "catalogue": self.catalogue()}
        return result


class ModelEvidenceText(str):
    """Carry verified source objects to a scorer without changing its API."""
    def __new__(cls, value, chunks):
        instance = super().__new__(cls, value)
        instance.chunks = chunks
        return instance


def format_model_evidence(chunks, *, scope_reports=True):
    from schema_to_workforce.rag.evidence_context import format_evidence
    packets = [location_packet(c) for c in chunks]
    counts = Counter()
    def key(value):
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    def scan(value):
        if isinstance(value, (dict, list)):
            encoded = key(value)
            if len(encoded) > 160:
                counts[encoded] += 1
            for child in (value.values() if isinstance(value, dict) else value):
                scan(child)
    for packet in packets:
        scan(packet)
    aliases, shared = {}, {}
    def compact(value, definition=False):
        if not isinstance(value, (dict, list)):
            return value
        encoded = key(value)
        if not definition and counts[encoded] > 1:
            label = aliases.setdefault(encoded, "C" + str(len(aliases) + 1))
            if label not in shared:
                shared[label] = compact(value, True)
            return {"$context": label}
        return ({k: compact(v) for k, v in value.items()} if isinstance(value, dict)
                else [compact(v) for v in value])
    compact_packets = [compact(p) for p in packets]
    shared_text = ("SHARED SOURCE FACTS: resolve {\"$context\":\"C1\"} using this table. "
        "These are exact deduplicated metadata, not summaries or applicability judgments.\n"
        + json.dumps(shared, ensure_ascii=False, separators=(",", ":")) + "\n") if shared else ""
    return ModelEvidenceText("PROGRAM EVIDENCE SELECTORS (use these short selectors in your output):\n"
            + json.dumps(EvidenceBindings(chunks).catalogue(), ensure_ascii=False)
            + "\nThe program attaches original text, source IDs and locations ONLY "
              "for passages/references you select. "
            + ("You must provide scope judgments and reference reasoning; the program never creates those judgments.\n\n"
               if scope_reports else "Explain relevance and necessary missing originals once; no separate scope report is required.\n\n")
            + shared_text + format_evidence(chunks, location_packets=compact_packets), chunks)
