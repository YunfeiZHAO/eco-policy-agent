"""Compare old/new request builders on frozen real cases; no provider calls."""
import argparse
from collections import defaultdict
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_text())


def worker(module_root, runs_root):
    sys.path.insert(0, str(module_root / "src"))
    from schema_to_workforce.agents import agents as module
    from schema_to_workforce.rag.prompt_payloads import restricted_coverage
    definitions = (module_root / "frontend/src/views/Workflow.vue").read_text().split(
        "const DEFAULT_AGENT_PROMPT_DEFS =", 1)[1].split("const RELEVANCE_SCORE_LABELS", 1)[0]
    prompts = {slot: re.search(r"\b" + slot + r":\s*\{.*?\bprompt:\s*`(.*?)`",
        definitions, re.S)[1] for slot in ("relevance", "result")}
    captured, raw_reply = [], ""
    class FakeChat:
        def __init__(self, system_message, model, **kwargs):
            self.system_message = system_message
        def step(self, prompt):
            captured.append({"role": self.system_message.role_name,
                "text": self.system_message.content + "\n" + str(prompt)})
            return SimpleNamespace(msg=SimpleNamespace(content=raw_reply))
    output = []
    rows = read(runs_root / "pdf1_qwen_1022_v6_all15_report/comparison_rows.json")
    with patch.object(module, "ChatAgent", FakeChat), patch.object(module, "create_model", return_value=object()), \
            patch.object(module, "_assess_coding_basis", return_value={"status": "unverifiable", "reason": "Offline request comparison only."}):
        for row in rows:
            saved = Path(row["workflow"])
            folder = runs_root / saved.parent.parent.name / saved.parent.name
            workflow = read(folder / "workflow.json")
            task = module.DecomposeResult.model_validate(read(folder / "task.json"))
            archive = folder.parent / "previous_partial_attempts" / folder.name / "model_calls.jsonl"
            skipped = {json.loads(line)["call_id"] for line in archive.read_text().splitlines() if line.strip()} if archive.exists() else set()
            events = [json.loads(line) for line in (folder / "model_calls.jsonl").read_text().splitlines() if line.strip()]
            ends = {e["call_id"]: e for e in events if e["event"] == "model_end"}
            for event in events:
                if event["event"] != "model_start" or event["role"] != "Relevance Evaluator" or event["call_id"] in skipped:
                    continue
                packet = event["step_input"].split("Retrieved Passage:\n", 1)[1].split("\nON-DEMAND CONTEXT TRIAGE:", 1)[0]
                raw_reply = ends[event["call_id"]]["raw_response"]
                scorer = module.RelevanceAgent.__new__(module.RelevanceAgent)
                scorer.model, scorer._scoring_prompt = object(), prompts["relevance"]
                scorer._evaluate_chunk(0, "frozen-source", packet, task.question, task.explanation)
                assert packet in captured[-1]["text"]
                output.append({"key": [row["question_id"], "relevance", event["call_id"]],
                    "input_bytes": len(captured[-1]["text"].encode("utf-8")),
                    "original_packet_sha256": hashlib.sha256(packet.encode()).hexdigest()})
            originals = workflow["stages"]["relevance"]["output"]["best_chunks"]
            result_output = workflow["stages"]["result"]["output"]
            ids = set(result_output["result_input_audit"]["original_chunk_ids"])
            chunks = [c for c in originals if str(c.get("id") or c.get("metadata", {}).get("chunk_id")) in ids]
            assert len(chunks) == len(ids)
            context = {"chunks": deepcopy(chunks),
                "verification_coverage": restricted_coverage(workflow.get("verification_coverage"), chunks)}
            before = deepcopy(context)
            raw_reply = result_output["initial_raw_model_output"]
            aggregator = module.ResultAgent("frozen", prompt_override=prompts["result"])
            aggregator.aggregate(task.question, deepcopy(workflow["stages"]["judges"]["output"]), context, task)
            assert context == before
            output.append({"key": [row["question_id"], "result"],
                "input_bytes": len(captured[-1]["text"].encode("utf-8")),
                "original_packet_sha256": hashlib.sha256(json.dumps(chunks, sort_keys=True).encode()).hexdigest()})
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", type=Path)
    parser.add_argument("--runs-root", type=Path, default=ROOT.parent / "1022 version/runs")
    args = parser.parse_args()
    if args.worker:
        print(json.dumps(worker(args.worker, args.runs_root)))
        return
    variants = [ROOT / "validation_1024/baseline_1022", ROOT]
    results = []
    for variant in variants:
        result = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--worker", str(variant),
            "--runs-root", str(args.runs_root)], env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
                "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}, text=True, capture_output=True, check=True)
        results.append(json.loads(result.stdout))
    old, new = results
    assert len(old) == len(new)
    totals = defaultdict(lambda: {"requests": 0, "before_bytes": 0, "after_bytes": 0})
    for before, after in zip(old, new):
        assert before["key"] == after["key"]
        assert before["original_packet_sha256"] == after["original_packet_sha256"]
        group = totals[before["key"][1]]
        group["requests"] += 1
        group["before_bytes"] += before["input_bytes"]
        group["after_bytes"] += after["input_bytes"]
    for item in totals.values():
        item["input_byte_reduction_percent"] = round(100 * (1 - item["after_bytes"] / item["before_bytes"]), 2)
    report = {"mode": "frozen_replies_same_source_packets_offline_request_builders", "live_model_calls": 0,
        "question_count": 15, "original_packets_unchanged": True, "stages": dict(totals),
        "measured_token_savings": None, "measured_runtime_savings": None, "coding_accuracy": None,
        "limitations": "UTF-8 input bytes only. No new model judgments, paid inference, actual Token/time savings or accuracy claim. Original evidence packets are held fixed; changed routing/gap behavior is not simulated. Relevance packets retain saved source formatting conservatively."}
    (ROOT / "validation_1024/requirements_replay.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
