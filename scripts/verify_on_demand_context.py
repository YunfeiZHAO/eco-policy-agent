"""Replay saved long-input failures offline; never call a model or alter sources."""
from pathlib import Path
from types import SimpleNamespace
import difflib
import html
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from schema_to_workforce.agents import agents as module
from schema_to_workforce.rag.evidence_context import EvidenceContext, EVIDENCE_VERSION
from schema_to_workforce.utils.context_budget import QWEN_EVIDENCE_BUDGET, conservative_size

OUT = ROOT / "validation_context_on_demand"
OUT.mkdir(exist_ok=True)
OLD = ROOT / "runs/pdf4_pdf5_qwen_20261016_151811/pdf4"


class Capture:
    calls = []

    def __init__(self, system_message, model, **kwargs):
        self.system_message = system_message
        self.memory = SimpleNamespace(get_context=lambda: ([{
            "role": "system", "content": system_message.content}], 0))

    def step(self, prompt):
        self.calls.append(prompt)
        return SimpleNamespace(msg=SimpleNamespace(content='{"evidence_groups":[]}'))


module.ChatAgent = Capture
evaluator = module.RelevanceAgent.__new__(module.RelevanceAgent)
evaluator.model = SimpleNamespace(evidence_input_budget=QWEN_EVIDENCE_BUDGET)
rows = []
for folder in sorted(OLD.iterdir()):
    if not (folder / "workflow.json").exists():
        continue
    events = [json.loads(line) for line in (folder / "model_calls.jsonl").read_text().splitlines()]
    errors = [e for e in events if e["event"] == "model_error" and "245760" in e["error"]]
    if not errors:
        continue
    old_start = next(e for e in events if e["event"] == "model_start" and e["call_id"] == errors[0]["call_id"])
    old_initial = next(e for e in events if e["event"] == "model_start" and e["role"] == "Evidence Set Evaluator")
    workflow = json.loads((folder / "workflow.json").read_text())
    raw = workflow["stages"]["retriever"]["output"]["results"]
    task = workflow["decompose"]
    prepared = EvidenceContext().expand(raw, task["question"], task["explanation"])
    assert [(c["id"], c["content"]) for c in prepared] == [(c["id"], c["content"]) for c in raw]
    assert all(not c["metadata"].get("scope_context") for c in prepared)
    before = len(Capture.calls)
    result = evaluator._evaluate_bundle(task["question"], task["explanation"], prepared, [])
    assert len(Capture.calls) == before + 1 and not result.get("evaluation_error")
    prompt = Capture.calls[-1]
    (OUT / (folder.name + "_prepared_prompt.txt")).write_text(prompt)
    rows.append({"question": folder.name, "initial_chunks": len(raw), "prepared_chunks": len(prepared),
        "old_initial_prompt_chars": len(old_initial["step_input"]),
        "old_failed_accumulated_prompt_chars": len(old_start["step_input"]),
        "new_initial_prompt_chars": len(prompt),
        "new_initial_prompt_units": conservative_size([{"role": "user", "content": prompt}]),
        "original_ids_and_text_unchanged": True})

case = OLD / "14_4_1"
old_pool = json.loads((case / "relevance_round_02_input.json").read_text())["chunks"]
task = json.loads((case / "task.json").read_text())
prepared = EvidenceContext().expand(old_pool, task["question"], task["explanation"])
before = len(Capture.calls)
blocked = evaluator._evaluate_bundle(task["question"], task["explanation"], prepared, [])
assert blocked.get("input_budget_exceeded") and len(Capture.calls) == before
report = {"evidence_version": EVIDENCE_VERSION, "live_model_calls": 0,
    "replay_kind": "Offline input construction and budget checks; fake empty replies, not new coding results.",
    "comparison_note": "Compare old_initial_prompt_chars with new_initial_prompt_chars for initial requests using the same raw retrieval. Failed accumulated-round sizes are recorded separately. Later model requests are not simulated here.",
    "input_budget_units": QWEN_EVIDENCE_BUDGET, "replayed_prior_input_failures": len(rows), "cases": rows,
    "stale_76_candidate_pool": {"candidate_count_preserved": len(prepared),
        "stopped_before_model_call": True, "original_text_not_truncated": all(a["content"] == b["content"] for a, b in zip(old_pool, prepared)),
        "error": blocked["evaluation_error"]}}
assert len(rows) == 9
(OUT / "replay_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
patch = []
for path in sorted((OUT / "before").rglob("*.py")):
    relative = path.relative_to(OUT / "before")
    after = ROOT / "src/schema_to_workforce" / relative
    patch.extend(difflib.unified_diff(path.read_text().splitlines(True), after.read_text().splitlines(True),
        fromfile="before/" + str(relative), tofile="after/" + str(relative)))
(OUT / "source_changes.patch").write_text("".join(patch))
added = ROOT / "src/schema_to_workforce/utils/context_budget.py"
with (OUT / "source_changes.patch").open("a") as handle:
    handle.writelines(difflib.unified_diff([], added.read_text().splitlines(True),
        fromfile="/dev/null", tofile="after/utils/context_budget.py"))
page = ['<!doctype html><html lang="zh"><meta charset="utf-8"><title>按需上下文验证</title><style>body{font:16px system-ui;max-width:1100px;margin:35px auto;line-height:1.6}table{border-collapse:collapse}td,th{padding:9px;border:1px solid #ccc}pre{white-space:pre-wrap}</style><h1>按需上下文验证</h1><p>离线重放：没有真实 API 调用，也不产生新的准确率。可比较相同初始检索下的新旧初始请求；旧累计轮次失败尺寸单独列出，不能据此声称后续模型决策必然相同。</p><table><tr><th>问题</th><th>原始候选</th><th>准备后候选</th><th>旧初始请求字符</th><th>旧累计失败请求字符</th><th>新初始请求字符</th><th>新请求保守计量</th></tr>']
for row in rows:
    page.append('<tr>' + ''.join('<td>' + html.escape(str(row[k])) + '</td>' for k in (
        "question", "initial_chunks", "prepared_chunks", "old_initial_prompt_chars", "old_failed_accumulated_prompt_chars",
        "new_initial_prompt_chars", "new_initial_prompt_units")) + '</tr>')
page.append('</table><p>旧 76 条候选输入全部保留原文；若整批超过预算，在模型调用之前停止，不把长度故障当成原文证据不足。</p><p><a href="replay_report.json">详细记录</a> · <a href="source_changes.patch">代码差异</a></p></html>')
(OUT / "review.html").write_text(''.join(page))
print(json.dumps(report, ensure_ascii=False, indent=2))
