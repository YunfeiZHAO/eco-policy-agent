"""Replay old relevance decisions through the new handoff; optionally call Judges/Result on two cases."""
import argparse
from copy import deepcopy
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
load_dotenv(ROOT / ".env")
from schema_to_workforce.agents import agents as agent_module
from schema_to_workforce.agents import multi_agent_workflow as module
from schema_to_workforce.agents.agents import RelevanceAgent, ResultAgent
from schema_to_workforce.rag.evidence_context import EVIDENCE_VERSION, review_result

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--live", action="store_true")
args = parser.parse_args()
OLD = ROOT / "runs/pdf4_pdf5_qwen_20261016_212050"
OUT = ROOT / "validation_related_handoff" / ("live_two_cases" if args.live else "offline_26_cases")
OUT.mkdir(parents=True, exist_ok=True)
original_relevance, original_judge, original_result = module.RelevanceAgent, module.JudgeAgent, module.ResultAgent
OriginalChat = agent_module.ChatAgent
local = threading.local()
lock = threading.Lock()


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str) + "\n")


class AuditChat(OriginalChat):
    def step(self, prompt, *a, **kw):
        directory = local.directory
        def event(data):
            with lock, (directory / "model_calls.jsonl").open("a") as stream:
                stream.write(json.dumps(data, ensure_ascii=False, default=str) + "\n")
        start = time.monotonic()
        event({"event": "model_start", "role": self.system_message.role_name,
               "system": self.system_message.content, "input": str(prompt)})
        try:
            reply = super().step(prompt, *a, **kw)
            event({"event": "model_end", "role": self.system_message.role_name,
                   "seconds": time.monotonic()-start, "raw_response": reply.msg.content, "info": reply.info})
            return reply
        except Exception as exc:
            event({"event": "model_error", "role": self.system_message.role_name, "type": type(exc).__name__})
            raise


# Judge calls execute in worker threads. Bind the case directory at construction.
class LiveJudge(original_judge):
    def evaluate(self, query, context, *a):
        local.directory = current_directory
        judge_inputs.append(deepcopy(context))
        return super().evaluate(query, context, *a)


class FakeJudge:
    def __init__(self, *a, **kw):
        pass
    def evaluate(self, query, context, *a):
        judge_inputs.append(deepcopy(context))
        return {"assigned_code": None, "reasoning": "Offline handoff probe; not a new model judgment."}


class FakeResult:
    def __init__(self, *a, **kw):
        pass
    def aggregate(self, query, judges, context, task):
        result_inputs.append(deepcopy(context))
        return review_result("Offline routing verification only; no new answer generated.")


class LiveResult(original_result):
    def aggregate(self, query, judges, context, task):
        result_inputs.append(deepcopy(context))
        local.directory = current_directory
        return super().aggregate(query, judges, context, task)


if args.live:
    agent_module.ChatAgent = AuditChat
    module.JudgeAgent, module.ResultAgent = LiveJudge, LiveResult
else:
    module.JudgeAgent, module.ResultAgent = FakeJudge, FakeResult
records = []
sources = sorted((ROOT / "src").rglob("*.py"))
hashes = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
try:
    for path in sorted(OLD.glob("pdf*/*/workflow.json")):
        old = json.loads(path.read_text())
        if old.get("assigned_code") is not None:
            continue
        pdf, case = path.parent.parent.name, path.parent.name
        if args.live and case != "03_1_7_1":
            continue
        current_directory = OUT / pdf / case
        current_directory.mkdir(parents=True, exist_ok=True)
        destination = current_directory / "workflow.json"
        if args.live and destination.exists():
            records.append(json.loads((current_directory / "check.json").read_text()))
            continue
        saved = old["stages"]["relevance"]["output"]
        chunks = deepcopy(saved["best_chunks"])
        scorer = RelevanceAgent.__new__(RelevanceAgent)
        scorer._evaluate_chunk = lambda index, *a: deepcopy(saved["chunks"][index])
        scorer._evaluate_bundle = lambda *a, **kw: {
            "evidence_groups": [], "scope_requests": deepcopy(saved.get("scope_requests", [])),
            "missing_evidence": deepcopy(saved.get("missing_evidence", [])),
            "probe": "Frozen past individual judgments; no new Relevance model call."}
        relevance = scorer.evaluate(old["decompose"]["question"], chunks, old["decompose"]["explanation"])
        relevance["best_chunks"] = chunks
        relevance["context_retrieval_outcomes"] = deepcopy(old["stages"]["resolver"]["output"]["scope_requests"])
        expected = [c for c, j in zip(chunks, saved["chunks"])
                    if not (j.get("context_status") == "irrelevant" and str(j.get("reasoning", "")).strip())]
        class ReplayRelevance:
            def __init__(self, *a, **kw):
                pass
            def evaluate_with_retrieval(self, **kw):
                return deepcopy(relevance)
        class Rag:
            indexed_docs = []
            def set_hybrid_alpha(self, value):
                pass
            def query(self, *a, **kw):
                return deepcopy(old["stages"]["retriever"]["output"]["results"])
        module.RelevanceAgent = ReplayRelevance
        judge_inputs, result_inputs = [], []
        output = module.MultiAgentPipeline(Rag()).run_pipeline(old["decompose"]["question"],
            global_model="qwen3.6-27b", from_step=1,
            cached_stages={"decompose": {"output": old["decompose"]}})
        assert len(judge_inputs) == (3 if expected else 0), (pdf, case, output.get("error"))
        assert len(result_inputs) == (1 if expected else 0), (pdf, case)
        original_pairs = [(c["id"], c["content"]) for c in expected]
        for context in [*judge_inputs, *result_inputs]:
            assert [(c["id"], c["content"]) for c in context["chunks"]] == original_pairs
            assert context["context_retrieval"]["pending_requests"] or not expected
            assert context["context_retrieval"]["outcomes"] == [
                {k:v for k,v in item.items() if k in {"chunk_id", "request_type", "reference_id", "target_node_id", "term", "status", "retrieved_ids", "error_type", "requests"}}
                for item in relevance["context_retrieval_outcomes"]]
        record = {"pdf": pdf, "case": case, "relevant_candidates": len(expected),
            "judge_calls": len(judge_inputs), "result_calls": len(result_inputs),
            "exact_original_ids_and_text_preserved": True,
            "lookup_failures_forwarded": True, "final_code": output.get("assigned_code"),
            "coding_status": output.get("coding_status"),
            "citation_validation": output.get("stages", {}).get("result", {}).get("output", {}).get("citation_validation")}
        write(destination, output)
        write(current_directory / "check.json", record)
        write(current_directory / "judge_input.json", judge_inputs[0] if judge_inputs else {})
        records.append(record)
        print(json.dumps(record, ensure_ascii=False), flush=True)
finally:
    module.RelevanceAgent, module.JudgeAgent, module.ResultAgent = original_relevance, original_judge, original_result
    agent_module.ChatAgent = OriginalChat
assert all(hashlib.sha256((ROOT / p).read_bytes()).hexdigest() == digest for p,digest in hashes.items())
if not args.live:
    assert len(records) == 26 and sum(r["judge_calls"] > 0 for r in records) == 24
else:
    assert len(records) == 2
report = {"version": EVIDENCE_VERSION, "live_judges_and_result": args.live,
    "live_relevance_calls": 0, "source_hashes": hashes,
    "design": "Frozen old individual Relevance judgments. Offline mode probes routing only; live mode calls three Judges and Result on two consumer-protection cases. No standard answers supplied; this is not a fresh 30-item accuracy run.",
    "cases": records}
write(OUT / "report.json", report)
esc=lambda x:html.escape(str(x))
page=['<!doctype html><meta charset="utf-8"><title>相关候选交给 Judge 的验证</title><style>body{font:16px system-ui;margin:35px;line-height:1.6}table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:8px}</style><h1>相关候选转交验证</h1><p>'+esc(report["design"])+'</p><table><tr><th>文件</th><th>题号</th><th>相关候选</th><th>Judge 调用</th><th>Result 调用</th><th>原文保留</th><th>编码</th><th>引用</th></tr>']
for row in records:
    page.append('<tr>'+''.join('<td>'+esc(row[k])+'</td>' for k in ["pdf","case","relevant_candidates","judge_calls","result_calls","exact_original_ids_and_text_preserved","final_code","citation_validation"])+'</tr>')
page.append('</table><p><a href="report.json">逐题记录及版本哈希</a></p>')
(OUT / "review.html").write_text(''.join(page))
print('VERIFIED',len(records),'cases; production sources unchanged; report', OUT / 'review.html', flush=True)
