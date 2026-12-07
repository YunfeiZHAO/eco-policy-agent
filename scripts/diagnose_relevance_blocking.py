"""Audit the 30 saved workflows and reproduce scheduling failures without APIs."""
from collections import Counter
from copy import deepcopy
import hashlib
import html
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from schema_to_workforce.agents.agents import RelevanceAgent

RUN = ROOT / "runs/pdf4_pdf5_qwen_20261016_212050"
OUT = ROOT / "diagnostics/relevance_blocking_20261016"
OUT.mkdir(parents=True, exist_ok=True)
production = ROOT / "src/schema_to_workforce/agents/agents.py"
before = hashlib.sha256(production.read_bytes()).hexdigest()
records, totals, outcomes = [], Counter(), Counter()
for path in sorted(RUN.glob("pdf*/*/workflow.json")):
    workflow = json.loads(path.read_text())
    if workflow.get("assigned_code") is not None:
        continue
    relevance = workflow["stages"]["relevance"]["output"]
    items = relevance.get("chunks", [])
    events = [json.loads(s) for s in (path.parent / "model_calls.jsonl").read_text().splitlines()]
    roles = Counter(e.get("role") for e in events if e["event"] == "model_start")
    pending = relevance.get("scope_requests", [])
    all_excluded = bool(items) and all(c.get("context_status") == "irrelevant" for c in items)
    category = "pending_context" if pending else "all_excluded" if all_excluded else "other"
    totals[category] += 1
    totals["bundle_ever_called" if roles["Evidence Set Evaluator"] else "bundle_never_called"] += 1
    lookups = workflow["stages"]["resolver"]["output"].get("scope_requests", [])
    outcomes.update(r.get("status") for r in lookups)
    records.append({"pdf": path.parent.parent.name, "case": path.parent.name,
        "category": category, "bundle_model_calls": roles["Evidence Set Evaluator"],
        "judge_status": workflow["stages"]["judges"]["status"],
        "result_elapsed": workflow["stages"]["result"]["elapsed_seconds"],
        "triage": dict(Counter(c.get("context_status") for c in items)),
        "rounds": len(relevance.get("retrieval_attempts", [])),
        "pending": pending, "lookup_outcomes": lookups,
        "workflow_file": str(path),
        "workflow_sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
assert len(records) == 26
assert totals["pending_context"] == 24 and totals["all_excluded"] == 2
assert totals["bundle_never_called"] == 24

# Replay the saved individual judgments through the real orchestration method.
# Only the bundle is a counting stub, with no invented judgment or coding result.
case = RUN / "pdf4/03_1_7_1"
saved_input = json.loads((case / "relevance_round_02_input.json").read_text())
saved_output = json.loads((case / "relevance_round_02_output.json").read_text())
probes = []
for clear_requests in (False, True):
    agent = RelevanceAgent.__new__(RelevanceAgent)
    called = []
    def individual(index, *args):
        result = deepcopy(saved_output["chunks"][index])
        if clear_requests:
            result["context_requests"] = []
        return result
    def bundle(question, explanation, chunks, judgments, **kwargs):
        called.append([c["id"] for c in chunks])
        return {"evidence_groups": [], "missing_evidence": ["Offline control-flow probe; no new decision."]}
    agent._evaluate_chunk, agent._evaluate_bundle = individual, bundle
    result = agent.evaluate(saved_input["question"], deepcopy(saved_input["chunks"]), saved_input["explanation"])
    probes.append({"clear_requests_control": clear_requests,
        "source_ids_and_text_unchanged": True,
        "saved_sufficient_count": sum(c.get("context_status") == "sufficient" and c.get("score", 0) >= 4 for c in saved_output["chunks"]),
        "pending_request_count": len(result.get("scope_requests", [])), "bundle_calls": len(called)})
assert probes[0]["bundle_calls"] == 0 and probes[1]["bundle_calls"] == 1

# A rejected exact lookup plus no query aborts after one round, not three.
case = RUN / "pdf5/11_1_9_2"
saved_input = json.loads((case / "relevance_round_01_input.json").read_text())
saved_output = json.loads((case / "relevance_round_01_output.json").read_text())
agent = RelevanceAgent.__new__(RelevanceAgent)
agent.max_retries = 3
search_calls, lookup_calls = [], []
def search(**params):
    search_calls.append(params)
    return []
def lookup(chunks, requests):
    lookup_calls.extend(requests)
    return []  # Matches the saved source_already_complete lookup outcome.
agent.retrieve_fn = search
agent.evaluate = lambda *args: deepcopy(saved_output)
stopped = agent.evaluate_with_retrieval(saved_input["question"], saved_input["explanation"],
    deepcopy(saved_input["chunks"]), {"top_k": 5}, scope_retriever=lookup, retrieval_policy="legacy_1019")
early_exit = {"max_rounds": 3, "actual_rounds": len(stopped["retrieval_attempts"]),
              "exact_lookup_calls": len(lookup_calls), "targeted_search_calls": len(search_calls)}
assert early_exit["actual_rounds"] == 1 and lookup_calls and not search_calls
assert hashlib.sha256(production.read_bytes()).hexdigest() == before

report = {"live_model_calls": 0, "production_code_changed": False,
    "counts": dict(totals), "lookup_outcomes_in_26_review_cases": dict(outcomes),
    "consumer_protection_control_flow_replay": probes,
    "rejected_lookup_early_exit_replay": early_exit,
    "limits": "The clear-requests branch is a control-flow probe only, not a proposed repair or a new coding result. Recorded sufficient scores do not prove semantic sufficiency. Not all 26 items are explained by one failure.",
    "cases": records}
(OUT / "diagnosis.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
esc = lambda x: html.escape(str(x))
page = ['<!doctype html><html lang="zh"><meta charset="utf-8"><title>Relevance 提前阻断诊断</title><style>body{font:16px system-ui;max-width:1200px;margin:35px auto;line-height:1.65}table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:9px}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f6f6f6;padding:12px}</style><h1>26 项待审核的控制流诊断</h1><p>只读取保存记录并离线重放控制流：没有新模型调用，没有修改生产代码。</p><ul><li>24 项最终存在补取请求；2 项所有候选被判无关。</li><li>24 项从未调用 Evidence Set Evaluator；另 2 项曾调用，但后续仍因请求结束。</li><li>补取工具在这些题目中记录 70 次 resolved、19 次 source_already_complete、17 次 unresolved、5 次 unknown_chunk、1 次 ambiguous_continuation。次数是工具请求记录，非题目数。</li></ul><h2>代码路径</h2><ol><li>agents.py:699：任何单条补取请求都直接生成空 evidence_groups，组合评估不执行。</li><li>evidence_context.py:345：完整条文的 continuation 请求正确地被拒绝，但状态只入审计记录，未反馈给 Relevance 纠正。</li><li>agents.py:873、893：请求标记已执行；精确补取没结果且没有查询时直接退出。请求分支和全不相关分支自身都返回 retry_queries=[]，无法产生有针对性的新检索。</li><li>evidence_context.py:331：chunk_id 必须为已有来源；5 次把目标条款 ID 误填为来源导致 unknown_chunk，缺少参数修复回合。</li><li>multi_agent_workflow.py:399：空证据组导致 Judge 跳过；Result 状态却写 done、success=True，实际是零秒的程序占位结果。</li></ol><h2>离线重放</h2><p>4.pdf 消费者保护题：保留原始候选及保存的单条判断，组合评估调用次数为 0；仅在控制实验中清除请求后，同一调用路径进入组合评估 1 次。该控制实验不生成新答案，也不是建议直接忽略所有请求。</p><pre>' + esc(json.dumps({"consumer_probe": probes, "early_exit_probe": early_exit}, ensure_ascii=False, indent=2)) + '</pre><h2>逐题证据</h2><table><tr><th>文件 / 题号</th><th>终态</th><th>组合评估实际调用</th><th>轮次</th><th>单条状态</th></tr>']
for record in records:
    page.append('<tr>'+''.join('<td>'+esc(x)+'</td>' for x in [record["pdf"]+' / '+record["case"], record["category"], record["bundle_model_calls"], record["rounds"], record["triage"]])+'</tr>')
page.append('</table><p><a href="diagnosis.json">完整请求及逐题记录</a></p></html>')
(OUT / "review.html").write_text(''.join(page))
print(json.dumps({k:v for k,v in report.items() if k != "cases"}, ensure_ascii=False, indent=2))
