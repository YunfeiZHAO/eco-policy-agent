"""Capture final-coding input from a saved run, without constructing an API model."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

from schema_to_workforce.agents.agents import DecomposeResult, ResultAgent
from schema_to_workforce.rag.result_inputs import RESULT_INPUT_VERSION


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("--case", default="08_1_4_1_2")
    parser.add_argument("--output", type=Path, default=Path("validation_1019/result_input_isolation"))
    args = parser.parse_args()
    saved = args.run / args.case
    original_bytes = (saved / "workflow.json").read_bytes()
    workflow = json.loads(original_bytes)
    task = DecomposeResult(**workflow["decompose"])
    relevance = workflow["stages"]["relevance"]["output"]
    chunks = relevance["best_chunks"]
    judges = workflow["stages"]["judges"]["output"]
    context = {"chunks": chunks, "relevance": relevance,
        "resolver": workflow["stages"]["resolver"]["output"],
        "verification_coverage": workflow.get("verification_coverage", {}),
        "context_retrieval": {"missing_evidence": ["UPSTREAM_RETRIEVAL_NOTE_MUST_NOT_APPEAR"]}}
    with gzip.open(saved / "model_calls.jsonl.gz", "rt") as stream:
        previous = next(row for line in stream if (row := json.loads(line)).get("event") == "model_start"
                        and row.get("role") == "Result Aggregator")["step_input"]
    captured = []

    class CaptureOnly(BaseException):
        """Stop before any inference, including repair/basis calls."""

    def capture(prompt):
        captured.append(prompt)
        raise CaptureOnly()

    agent = ResultAgent.__new__(ResultAgent)
    agent.model = SimpleNamespace(evidence_input_budget=196608)
    agent.prompt_template = json.loads((args.run / "frontend_prompts.json").read_text())["result"]
    agent.agent = SimpleNamespace(step=capture)
    try:
        agent.aggregate(task.question, judges, context, task)
    except CaptureOnly:
        pass
    assert len(captured) == 1
    prompt = captured[0]
    groups = [g["reasoning"] for g in relevance["evidence_groups"] if g.get("reasoning")]
    judge_reasons = [j["reasoning"] for j in judges if j.get("reasoning")]
    original_task = json.loads(prompt.split(
        "COMPLETE ORIGINAL TASK (authoritative; do not shorten or reinterpret):\n")[1].splitlines()[0])
    checks = {
        "complete_original_task_unchanged": original_task == task.model_dump(),
        "all_judge_reasoning_retained": all(reason in prompt for reason in judge_reasons),
        "all_examined_originals_retained": all(c["content"] in prompt for c in chunks),
        "old_input_contained_relevance_reasoning": any(reason in previous for reason in groups),
        "new_input_excludes_relevance_reasoning": not any(reason in prompt for reason in groups),
        "new_input_excludes_retrieval_notes": "UPSTREAM_RETRIEVAL_NOTE_MUST_NOT_APPEAR" not in prompt,
        "no_upstream_evidence_group_section": "Validated evidence (one independent supporting article" not in prompt,
        "historical_workflow_unchanged": hashlib.sha256(original_bytes).hexdigest()
            == hashlib.sha256((saved / "workflow.json").read_bytes()).hexdigest(),
    }
    assert all(checks.values()), checks
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "1_4_1_2_result_request.txt").write_text(prompt)
    report = {"result_input_version": RESULT_INPUT_VERSION, "case": str(saved),
        "mode": "offline_request_capture_no_inference", "api_calls": 0,
        "new_code_produced": False, "checks": checks,
        "original_ids": [c["id"] for c in chunks],
        "new_request_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
        "historical_workflow_sha256": hashlib.sha256(original_bytes).hexdigest()}
    (args.output / "replay.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
