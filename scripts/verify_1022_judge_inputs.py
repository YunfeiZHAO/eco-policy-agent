"""Compare old/new Judge requests on frozen triage and real saved originals.

No model calls. UTF-8 byte reductions are not measured token/cost reductions.
The baseline request builder is loaded from the pre-change local snapshot.
"""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path

from schema_to_workforce.agents.agents import DecomposeResult, JudgeAgent, RelevanceAgent, _handoff_context
from schema_to_workforce.rag.evidence_bindings import format_model_evidence
from schema_to_workforce.rag.evidence_context import EvidenceContext
from schema_to_workforce.rag.judge_inputs import format_judge_evidence, judge_context

ROOT = Path(__file__).resolve().parents[1]


def main():
    case = Path(json.loads((ROOT / "validation_1022/saved_context_replay.json").read_text())["source_case"])
    initial = json.loads((case / "relevance_round_01_input.json").read_text())
    frozen = json.loads((case / "relevance_round_01_output.json").read_text())
    ctx = EvidenceContext(sorted({c["metadata"]["source"] for c in initial["chunks"]}))
    agent = RelevanceAgent.__new__(RelevanceAgent)
    agent.max_retries, agent.retrieve_fn = 1, None
    def screen(q, chunks, explanation):
        ids = {c["id"] for c in chunks}
        rows = [deepcopy(v) for v in frozen["chunks"] if v["chunk_id"] in ids]
        return {"chunks": rows, "scope_requests": [r for v in rows if v.get("context_status") == "needs_context"
            for r in v.get("context_requests", [])]}
    agent.screen_candidates = screen
    result = agent.evaluate_with_retrieval(initial["question"], initial["explanation"], deepcopy(initial["chunks"]),
        {"top_k": 5}, context_expander=ctx.expand, scope_retriever=ctx.retrieve_scope)
    chunks, resolver = result["best_chunks"], ctx.report()
    coverage = ctx.coverage_snapshot(chunks, initial["question"], initial["explanation"])
    task = DecomposeResult(question=initial["question"], explanation=initial["explanation"], coding_scheme=[])
    fields = {"policy": "handoff_policy", "context_policy": "context_policy", "context_hop_limit": "context_hop_limit",
        "rejected_requests": "rejected_context_requests", "pending_requests": "scope_requests",
        "search_coverage": "search_coverage", "unfollowed_references": "unfollowed_references",
        "missing_evidence": "missing_evidence", "relevance_validation_errors": "validation_errors",
        "individual_evaluation_errors": "individual_evaluation_errors", "delivery_gaps": "delivery_gaps",
        "article_handoff_notes": "article_handoff_notes", "article_replacements": "article_replacements",
        "unread_container_bodies": "unread_container_bodies"}
    handoff = {target: result.get(source) for target, source in fields.items()}
    handoff["outcomes"] = [{k: v for k, v in item.items() if k in {"chunk_id", "request_type", "reference_id",
        "target_node_id", "term", "status", "retrieved_ids", "error_type", "requests"}}
        for item in result.get("context_retrieval_outcomes", [])]
    before = {"chunks": chunks, "relevance": result, "resolver": resolver,
              "verification_coverage": coverage, "context_retrieval": handoff}
    after = judge_context(chunks, result, resolver, coverage)
    spec = importlib.util.spec_from_file_location("judge_input_baseline", ROOT /
        "validation_1022/before_judge_input/src/schema_to_workforce/agents/agents.py")
    baseline = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(baseline)
    size = lambda text: len(str(text).encode("utf-8"))
    rows = []
    for kind in ("accuracy", "compliance", "completeness"):
        old, new = baseline.JudgeAgent.__new__(baseline.JudgeAgent), JudgeAgent.__new__(JudgeAgent)
        old.prompt_template = baseline.JudgeAgent.JUDGE_PROMPTS[kind]
        new.prompt_template = JudgeAgent.JUDGE_PROMPTS[kind]
        old_prompt, old_coverage = old._request(task.question, before, resolver, task)
        new_prompt, new_coverage = new._request(task.question, after, {}, task)
        assert all(new_prompt.count(c["content"]) == 1 for c in chunks)
        assert "Scope & Context Resolution:" not in new_prompt
        assert '"query_plan"' not in new_prompt
        rows.append({"judge_type": kind, "before_user_prompt_bytes": size(old_prompt),
            "after_user_prompt_bytes": size(new_prompt), "byte_reduction_percent": round(
                100 * (1 - size(new_prompt) / size(old_prompt)), 2),
            "before_coverage_bytes": size(old_coverage), "after_coverage_bytes": size(new_coverage)})
    report = {"mode": "frozen_triage_real_sources_before_after_request_builders", "inference_calls": 0,
        "limitation": "Formal extra searches are disabled. Saved input has no coding scheme. Sizes are UTF-8 bytes, not model tokens; no coding-accuracy or live-cost claim.",
        "delivered_articles": len(chunks), "source_body_bytes": sum(size(c["content"]) for c in chunks),
        "before_formatted_evidence_bytes": size(format_model_evidence(chunks)),
        "after_formatted_evidence_bytes": size(format_judge_evidence(chunks)),
        "before_resolver_report_bytes": size(resolver), "after_resolver_report_bytes": 0,
        "before_handoff_block_bytes": size(_handoff_context(before)),
        "after_handoff_block_bytes": size(_handoff_context(after)), "judges": rows}
    (ROOT / "validation_1022/judge_input_replay.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
