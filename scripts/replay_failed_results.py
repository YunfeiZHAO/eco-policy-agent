"""Replay only Result on the ten historical citation failures; gold is scoring-only."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
from datetime import datetime, timezone
import hashlib
import html
import json
from pathlib import Path
import sys
import threading
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from dotenv import load_dotenv
load_dotenv(ROOT / ".env", override=True)
from schema_to_workforce.agents import agents as module
from schema_to_workforce.agents.agents import DecomposeResult, ResultAgent
from schema_to_workforce.rag.evidence_context import select_evidence
from schema_to_workforce.utils.context_budget import conservative_size, QWEN_EVIDENCE_BUDGET
from schema_to_workforce.utils.provider_registry import get_provider_registry

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--output", type=Path, required=True)
parser.add_argument("--run", action="store_true", help="Make real Qwen API calls, otherwise prepare only.")
parser.add_argument("--workers", type=int, default=2, choices=(1, 2))
args = parser.parse_args()
OUT = args.output.resolve()
OUT.mkdir(parents=True, exist_ok=True)
OLD = ROOT / "runs/pdf4_pdf5_qwen_20261016_151811"


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str) + "\n")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


cases = []
for workflow in sorted(OLD.glob("pdf*/*/workflow.json")):
    data = json.loads(workflow.read_text())
    old_result = data.get("stages", {}).get("result", {}).get("output", {})
    if old_result.get("review_kind") != "citation_validation":
        continue
    pdf, folder = workflow.parent.relative_to(OLD).parts
    relevance = data["stages"]["relevance"]["output"]
    raw = relevance.get("best_chunks", data["stages"]["retriever"]["output"]["results"])
    chunks = select_evidence(relevance, raw)
    assert chunks and {c["id"] for c in chunks} == {cid for g in relevance["evidence_groups"] for cid in g["chunk_ids"]}
    context = {"chunks": chunks, "relevance": relevance,
               "resolver": data["stages"]["resolver"]["output"], "decompose": data["decompose"]}
    payload = {"task": data["decompose"], "judges": data["stages"]["judges"]["output"], "context": context}
    case_dir = OUT / pdf / folder
    case_dir.mkdir(parents=True, exist_ok=True)
    input_path = case_dir / "input.json"
    if input_path.exists():
        assert json.loads(input_path.read_text()) == payload, "Frozen Result inputs changed"
    else:
        write(input_path, payload)
    # Capture exact production prompt offline, not an alternative approximation.
    prompts = []
    capture = ResultAgent.__new__(ResultAgent)
    capture.prompt_template = ResultAgent.DEFAULT_PROMPT
    capture.agent = SimpleNamespace(step=lambda prompt: (prompts.append(prompt) or SimpleNamespace(
        msg=SimpleNamespace(content=json.dumps({"final_code": None, "citations": [],
                                               "scope_checks": old_result.get("scope_checks", [])})))))
    capture.aggregate(payload["task"]["question"], payload["judges"], context,
                      DecomposeResult.model_validate(payload["task"]))
    (case_dir / "initial_prompt.txt").write_text(prompts[0])
    units = conservative_size([{"role": "system", "content": "You are a result aggregation agent for policy coding analysis.\n" + ResultAgent.OUTPUT_CONTRACT},
                               {"role": "user", "content": prompts[0]}])
    assert units <= QWEN_EVIDENCE_BUDGET, (pdf, folder, units)
    cases.append({"pdf": pdf, "folder": folder, "question_id": json.loads((workflow.parent / "task.json").read_text())["id"],
        "old_proposed_code": old_result.get("model_proposed_code"),
        "old_failure": old_result.get("citation_validation_errors"),
        "input_sha256": sha(input_path), "workflow_sha256": sha(workflow),
        "source_chunk_count": len(chunks), "initial_input_units": units})
assert len(cases) == 10
sources = [ROOT / "src/schema_to_workforce/agents/agents.py",
           ROOT / "src/schema_to_workforce/rag/result_validation.py",
           ROOT / "src/schema_to_workforce/rag/evidence_bindings.py",
           ROOT / "src/schema_to_workforce/utils/context_budget.py",
           ROOT / "src/schema_to_workforce/utils/model_utils.py"]
hashes = {str(p.relative_to(ROOT)): sha(p) for p in sources}
manifest_path = OUT / "manifest.json"
manifest = {"model": "qwen3.6-27b", "delivery_version": ResultAgent.DELIVERY_VERSION,
            "source_code_sha256": hashes, "cases": cases,
            "design": "Result-only replay using frozen original evidence, relevance groups and Judge outputs. No new retrieval or Judge calls. Gold is loaded only after model calls for scoring.",
            "max_delivery_repairs": ResultAgent.MAX_REPAIRS, "workers": args.workers}
if manifest_path.exists():
    prior = json.loads(manifest_path.read_text())
    assert prior["source_code_sha256"] == hashes, "Production code changed after preparation"
write(manifest_path, manifest)
print(json.dumps({"prepared": len(cases), "run": args.run, "output": str(OUT),
                  "max_input_units": max(c["initial_input_units"] for c in cases)}, ensure_ascii=False), flush=True)
if not args.run:
    sys.exit(0)

get_provider_registry()
original_create_model = module.create_model


def bounded_model(key):
    model = original_create_model(key)
    # Bound transport failures in this experiment; delivery repairs are handled
    # by production code, and an API outage is not an evidence failure.
    if hasattr(model, "_client"):
        model._client = model._client.with_options(timeout=90, max_retries=0)
    return model


module.create_model = bounded_model
local = threading.local()
lock = threading.Lock()
OriginalChat = module.ChatAgent


class AuditedChat(OriginalChat):
    def __init__(self, *a, **kw):
        self.case_dir = local.directory
        super().__init__(*a, **kw)

    def step(self, prompt, *a, **kw):
        path = self.case_dir / "model_calls.jsonl"
        def event(data):
            with lock, path.open("a") as handle:
                handle.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), **data}, ensure_ascii=False, default=str) + "\n")
        event({"event": "model_start", "system": self.system_message.content, "input": str(prompt)})
        start = time.monotonic()
        try:
            reply = super().step(prompt, *a, **kw)
            event({"event": "model_end", "seconds": round(time.monotonic()-start, 3),
                   "raw_response": reply.msg.content, "info": reply.info})
            return reply
        except Exception as exc:
            event({"event": "model_error", "error_type": type(exc).__name__})
            raise


module.ChatAgent = AuditedChat


def run(case):
    directory = OUT / case["pdf"] / case["folder"]
    destination = directory / "result.json"
    if destination.exists():
        return
    local.directory = directory
    payload = json.loads((directory / "input.json").read_text())
    start = time.monotonic()
    result = ResultAgent("qwen3.6-27b").aggregate(payload["task"]["question"], payload["judges"],
        payload["context"], DecomposeResult.model_validate(payload["task"]))
    if result.get("review_kind") == "model_call_error":
        write(directory / "transport_failure.json", result)
        raise ConnectionError(f"Qwen transport failed for {case['pdf']}/{case['question_id']}; no completed result saved.")
    write(destination, result)
    print(json.dumps({"pdf": case["pdf"], "question": case["question_id"], "code": result.get("assigned_code"),
        "status": result.get("coding_status"), "citation": result.get("citation_validation"),
        "repairs": result.get("result_repair_count"), "seconds": round(time.monotonic()-start, 1)}, ensure_ascii=False), flush=True)


with ThreadPoolExecutor(max_workers=args.workers) as pool:
    for future in as_completed([pool.submit(run, c) for c in cases]):
        future.result()

# Deliberately loaded after all model calls; this file is never part of inputs.
gold_path = ROOT / "validation_result_repair/scoring_reference.json"
gold = json.loads(gold_path.read_text())
rows, totals = [], {}
for case in cases:
    directory = OUT / case["pdf"] / case["folder"]
    result = json.loads((directory / "result.json").read_text())
    expected = str(gold[case["pdf"]][int(case["folder"].split("_", 1)[0])-1])
    events = [json.loads(line) for line in (directory / "model_calls.jsonl").read_text().splitlines()]
    attempts = result["result_delivery_attempts"]
    rows.append({"pdf": case["pdf"], "question_id": case["question_id"], "gold": expected,
        "old_proposed_code": case["old_proposed_code"], "old_proposal_correct": str(case["old_proposed_code"]) == expected,
        "initial_proposed_code": attempts[0].get("model_proposed_code"), "initial_delivery_passed": attempts[0]["passed"],
        "new_final_code": result.get("assigned_code"), "new_proposed_code": result.get("model_proposed_code"),
        "coding_status": result.get("coding_status"), "citation_validation": result.get("citation_validation"),
        "repair_count": result["result_repair_count"], "correct": result.get("assigned_code") is not None and str(result["assigned_code"]) == expected,
        "citation_count": len(result.get("citations", [])), "review_kind": result.get("review_kind"),
        "model_step_calls": sum(e["event"] == "model_start" for e in events),
        "completed_model_calls": sum(e["event"] == "model_end" for e in events),
        "transport_errors": sum(e["event"] == "model_error" for e in events),
        "same_as_old_proposal": str(result.get("assigned_code")) == str(case["old_proposed_code"]),
        "errors": "；".join(result.get("citation_validation_errors", []))})
for pdf in ["pdf4", "pdf5", "all"]:
    group = [r for r in rows if pdf == "all" or r["pdf"] == pdf]
    coded = sum(r["new_final_code"] is not None for r in group)
    correct = sum(r["correct"] for r in group)
    totals[pdf] = {"n": len(group), "initial_delivery_passed": sum(r["initial_delivery_passed"] for r in group),
        "citation_passed": sum(r["citation_validation"] == "passed" for r in group),
        "coded": coded, "correct": correct, "accuracy_all_cases": correct/len(group),
        "accuracy_coded_only": correct/coded if coded else None,
        "old_correct_proposals": sum(r["old_proposal_correct"] for r in group),
        "old_citation_passed": 0,
        "unchanged_codes": sum(r["same_as_old_proposal"] for r in group),
        "model_step_calls": sum(r["model_step_calls"] for r in group),
        "completed_model_calls": sum(r["completed_model_calls"] for r in group),
        "transport_errors": sum(r["transport_errors"] for r in group)}
write(OUT / "summary.json", {"design": manifest["design"],
    "audit_note": "model_step_calls includes failed transport attempts; completed_model_calls counts recorded responses. Local sandbox connection failures are preserved in audit logs, not counted as coding results.",
    "metrics": totals, "cases": rows})
with (OUT / "summary.csv").open("w", newline="") as handle:
    writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
page = ['<!doctype html><meta charset="utf-8"><title>Result 引用修复验证</title><style>body{font:16px system-ui;margin:35px;line-height:1.6}td,th{border:1px solid #ccc;padding:8px}table{border-collapse:collapse}pre{white-space:pre-wrap}</style><h1>10 个历史失败案例：Result 阶段实测</h1><p>冻结原证据及 Judge 输出，仅重跑 Result。标准答案只用于事后评分；不是两份 PDF 全部 30 项的新准确率。</p><pre>' + html.escape(json.dumps(totals, ensure_ascii=False, indent=2)) + '</pre><table><tr>']
columns = ["pdf", "question_id", "gold", "old_proposed_code", "initial_proposed_code", "new_final_code", "citation_validation", "repair_count", "correct"]
page.extend('<th>'+html.escape(c)+'</th>' for c in columns)
page.append('</tr>')
for row in rows:
    page.append('<tr>'+''.join('<td>'+html.escape(str(row[c]))+'</td>' for c in columns)+'</tr>')
page.append('</table><p><a href="summary.csv">CSV</a> · <a href="summary.json">详细结果</a> · <a href="manifest.json">实验设置与输入哈希</a></p>')
(OUT / "review.html").write_text(''.join(page))
print(json.dumps({"metrics": totals, "report": str(OUT / "review.html")}, ensure_ascii=False, indent=2), flush=True)
