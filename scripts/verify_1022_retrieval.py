"""Replay saved source text and initial triage; never call a model or search API.

This isolates context handoff. Formal search is deliberately budgeted to one
initial round; the report must retain the pending search plan, not claim recall.
"""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys

from schema_to_workforce.agents.agents import RelevanceAgent
from schema_to_workforce.rag.evidence_context import EvidenceContext

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CASE = ROOT.parent / "runs/pdf1_qwen_v7_disagreement_20261018_182740/09_1_9_1"


def main():
    case = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_CASE
    initial = json.loads((case / "relevance_round_01_input.json").read_text())
    frozen = json.loads((case / "relevance_round_01_output.json").read_text())
    ctx = EvidenceContext(sorted({c["metadata"]["source"] for c in initial["chunks"]}))
    reads = []
    agent = RelevanceAgent.__new__(RelevanceAgent)
    agent.max_retries, agent.retrieve_fn = 1, None

    def screen(question, chunks, explanation):
        assert not set(reads) & {c["id"] for c in chunks}, "Originals were screened again"
        reads.extend(c["id"] for c in chunks)
        ids = {c["id"] for c in chunks}
        rows = [deepcopy(v) for v in frozen["chunks"] if v["chunk_id"] in ids]
        return {"chunks": rows, "scope_requests": [r for v in rows
            if v.get("context_status") == "needs_context" for r in v.get("context_requests", [])]}

    agent.screen_candidates = screen
    result = agent.evaluate_with_retrieval(initial["question"], initial["explanation"],
        deepcopy(initial["chunks"]), {"top_k": 5}, context_expander=ctx.expand,
        scope_retriever=ctx.retrieve_scope)
    assert all(n == 1 for n in Counter(reads).values())
    assert all(not a["reassessed"] for a in result["context_attempts"])
    assert not result["bundle_evaluations"]
    assert not result["search_coverage"]["agreement_exhaustive"]
    report = {"mode": "offline_saved_initial_triage_and_real_source_context_handoff",
        "inference_calls": 0, "new_coding_decisions": 0,
        "formal_search_tested": False,
        "limitation": "Initial judgments are frozen historical replies. Formal searches are "
            "deliberately disabled; this checks handoff and original reuse, not accuracy or recall.",
        "source_case": str(case), "summary": result["retrieval_summary"],
        "screening_counts": dict(Counter(reads)),
        "retained_original_count": len(result["best_chunks"]),
        "pending_search_count": len(result["search_coverage"]["unexecuted_queries"]),
        "events": result["evidence_attempts"],
        "context_outcomes": result["context_retrieval_outcomes"],
        "pending_requests": result["scope_requests"]}
    report["article_replacements"] = result.get("article_replacements", {})
    report["article_handoff_notes"] = result.get("article_handoff_notes", [])
    report["context_policy"] = result.get("context_policy")
    report["unfollowed_references"] = result.get("unfollowed_references", [])
    out = ROOT / "validation_1022/saved_context_replay.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: report[k] for k in ("mode", "inference_calls", "summary",
        "retained_original_count", "pending_search_count")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
