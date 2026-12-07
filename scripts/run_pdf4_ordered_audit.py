"""Run the user's 15 tasks sequentially through the real 1013 pipeline.

Observers save model inputs/outputs and every relevance round without changing
prompts, retrieval decisions, validation, or the model's coding decisions.
"""
from __future__ import annotations
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import html
import json
import logging
import os
from pathlib import Path
import re
import shutil
import sqlite3
import sys
import threading
import time
import traceback
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.chdir(ROOT)
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("ANONYMIZED_TELEMETRY", "false")
from dotenv import load_dotenv
load_dotenv(ROOT / ".env")

from schema_to_workforce.agents import agents as agent_module
from schema_to_workforce.agents.multi_agent_workflow import MultiAgentPipeline
from schema_to_workforce.backend import deps
from schema_to_workforce.rag.database_manager import DatabaseManager
from schema_to_workforce.rag.evidence_context import EVIDENCE_VERSION

parser = argparse.ArgumentParser()
parser.add_argument("--output", type=Path)
parser.add_argument("--resume", action="store_true")
args = parser.parse_args()
OUT = (args.output or ROOT / "runs" / ("pdf4_15questions_" + datetime.now().strftime("%Y%m%d_%H%M%S"))).resolve()
OUT.mkdir(parents=True, exist_ok=True)
print("AUDIT_DIRECTORY", OUT, flush=True)

TASKS_PATH = ROOT / "scripts/pdf4_ordered_tasks.json"
tasks = json.loads(TASKS_PATH.read_text())
expected_order = ["1.1.1", "1.2.1", "1.7.1", "2.1.1", "2.2.1", "1.3.5", "1.4.1.1", "1.4.1.2", "1.9.1", "2.2.3", "1.9.2", "2.2.1.1", "2.1.6", "4.1", "5.7"]
assert [t["id"] for t in tasks] == expected_order

def now():
    return datetime.now(timezone.utc).isoformat()

def write_json(path, data):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str) + "\n")
    temporary.replace(path)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def source_hashes():
    paths = sorted((ROOT / "src").rglob("*.py"))
    paths += [ROOT / "frontend/src/views/Workflow.vue", TASKS_PATH, Path(__file__).resolve()]
    return {str(p.relative_to(ROOT)): sha(p) for p in paths}

vue = (ROOT / "frontend/src/views/Workflow.vue").read_text()
prompt_block = vue.split("const DEFAULT_AGENT_PROMPT_DEFS =", 1)[1].split("const RELEVANCE_SCORE_LABELS", 1)[0]
prompts = {}
for slot in ("judge_1", "judge_2", "judge_3", "result", "relevance"):
    match = re.search(r"\b" + slot + r":\s*\{.*?\bprompt:\s*`(.*?)`", prompt_block, re.S)
    if not match:
        raise ValueError("Cannot read the actual frontend default prompt: " + slot)
    prompts[slot] = match[1]
write_json(OUT / "frontend_prompts.json", prompts)
write_json(OUT / "runtime_rules.json", {"relevance_rules": agent_module.RELEVANCE_EVIDENCE_RULES,
    "relationship_and_scope_rules": agent_module.EVIDENCE_RELATION_RULES,
    "coding_strength_rules": agent_module.CODING_STRENGTH_RULES})
write_json(OUT / "questions.json", tasks)

settings = {"top_k": 5, "method": "hybrid", "hybrid_alpha": 0.5, "score_threshold": 0.0,
    "bypass_cache": True, "use_reranking": True, "use_query_expansion": True,
    "global_model": "deepseek-chat", "num_judges": 3,
    "judge_prompts": [prompts[f"judge_{i}"] for i in range(1, 4)],
    "result_prompt": prompts["result"], "relevance_prompt": prompts["relevance"]}

db_id = "8b7b1839"
original_manager = DatabaseManager(str(ROOT / "data/databases"))
cfg = original_manager.get_database(db_id)
assert cfg and cfg.chunk_size == 700 and cfg.chunk_overlap == 120
snapshot_root = OUT / "index_snapshot"
snapshot_db = snapshot_root / db_id
if not (args.resume and snapshot_db.exists()):
    shutil.copytree(ROOT / "data/databases" / db_id / "chroma_db", snapshot_db / "chroma_db")
    original_sqlite = ROOT / "data/databases" / db_id / "chroma_db/chroma.sqlite3"
    with sqlite3.connect(f"file:{original_sqlite}?mode=ro", uri=True) as original:
        with sqlite3.connect(snapshot_db / "chroma_db/chroma.sqlite3") as copy:
            original.backup(copy)
    for suffix in ("-wal", "-shm"):
        extra = snapshot_db / ("chroma_db/chroma.sqlite3" + suffix)
        if extra.exists():
            extra.unlink()  # Discard copied journal files after the consistent SQLite backup.
    write_json(snapshot_root / "registry.json", {db_id: cfg.to_dict()})
    write_json(snapshot_db / "config.json", cfg.to_dict())
deps.db_manager = DatabaseManager(str(snapshot_root))
rag = deps.get_or_create_pipeline(db_id)
all_chunks = rag.vector_store.get_all_documents()
assert len(all_chunks) == 1095, "Unexpected index: " + str(len(all_chunks))
sources = {c.get("metadata", {}).get("source") for c in all_chunks}
assert len(sources) == 1, "This run must use only 4.pdf"
source = Path(next(iter(sources)))
assert sha(source) == sha(ROOT.parent / "测试/4.pdf")
shutil.copy2(source, OUT / "4.pdf")
write_json(OUT / "indexed_chunks.json", all_chunks)
frozen_hashes = source_hashes()
manifest_path = OUT / "manifest.json"
if args.resume and manifest_path.exists():
    prior = json.loads(manifest_path.read_text())
    assert prior["source_code_sha256"] == frozen_hashes, "Source changed since the previous batch"
    manifest = prior
else:
    manifest = {"started_at": now(), "status": "running", "version": EVIDENCE_VERSION,
        "source_root": str(ROOT), "source_code_sha256": frozen_hashes,
        "pdf_sha256": sha(source), "database": cfg.to_dict(), "indexed_chunk_count": len(all_chunks),
        "settings": settings, "question_order": expected_order,
        "decompose": "User-supplied structured tasks; no LLM reinterpretation of the codebook.",
        "audit": "Real model calls. Observers do not alter production decisions. Null codes remain review, not zero.",
        "completed_questions": []}
write_json(manifest_path, manifest)

lock = threading.Lock()
state = {"directory": None, "question_id": None, "round": 0, "sequence": 0, "calls": 0, "errors": 0}

def event(data):
    with lock:
        data = {"at": now(), "question_id": state["question_id"], **data}
        with (state["directory"] / "model_calls.jsonl").open("a") as handle:
            handle.write(json.dumps(data, ensure_ascii=False, default=str) + "\n")

OriginalChat = agent_module.ChatAgent
class AuditedChat(OriginalChat):
    def __init__(self, *a, **kw):
        system = kw.get("system_message")
        self.audit_system = getattr(system, "content", "")
        self.audit_role = getattr(system, "role_name", "Unknown")
        super().__init__(*a, **kw)

    def step(self, input_message, *a, **kw):
        with lock:
            state["sequence"] += 1
            state["calls"] += 1
            call_id = state["sequence"]
        before = []
        try:
            context = self.memory.get_context()[0]
            before = [{"role": m.get("role"), "content": m.get("content")} for m in context if isinstance(m, dict)]
        except Exception:
            pass
        started = time.perf_counter()
        event({"event": "model_start", "call_id": call_id, "role": self.audit_role,
            "model": "deepseek-chat", "system_message": self.audit_system,
            "conversation_before": before, "step_input": getattr(input_message, "content", input_message)})
        try:
            response = super().step(input_message, *a, **kw)
            info = getattr(response, "info", {}) or {}
            event({"event": "model_end", "call_id": call_id, "role": self.audit_role,
                "elapsed_seconds": round(time.perf_counter() - started, 3),
                "raw_response": getattr(response.msg, "content", ""),
                "usage": info.get("usage"), "termination_reasons": info.get("termination_reasons")})
            print("MODEL", state["question_id"], self.audit_role, "done", round(time.perf_counter()-started, 1), flush=True)
            return response
        except Exception as exc:
            with lock:
                state["errors"] += 1
            event({"event": "model_error", "call_id": call_id, "role": self.audit_role,
                "elapsed_seconds": round(time.perf_counter()-started, 3), "error": str(exc)})
            raise

agent_module.ChatAgent = AuditedChat
original_evaluate = agent_module.RelevanceAgent.evaluate
def audited_evaluate(self, question, chunks, explanation=""):
    state["round"] += 1
    round_number = state["round"]
    prefix = f"relevance_round_{round_number:02d}"
    write_json(state["directory"] / (prefix + "_input.json"), {"question": question, "explanation": explanation, "chunks": chunks})
    print("RELEVANCE_ROUND", state["question_id"], round_number, "candidates", len(chunks), flush=True)
    result = original_evaluate(self, question, chunks, explanation)
    write_json(state["directory"] / (prefix + "_output.json"), result)
    return result
agent_module.RelevanceAgent.evaluate = audited_evaluate

def e(value):
    return html.escape(str(value if value is not None else ""))

def refresh_report():
    rows = []
    cards = []
    for index, task in enumerate(tasks, 1):
        folder = OUT / f"{index:02d}_{task['id'].replace('.', '_')}"
        file = folder / "workflow.json"
        if not file.exists():
            continue
        result = json.loads(file.read_text())
        rel = result.get("stages", {}).get("relevance", {}).get("output", {})
        judge_stage = result.get("stages", {}).get("judges", {})
        judges = judge_stage.get("output", [])
        candidates = rel.get("best_chunks", result.get("stages", {}).get("retriever", {}).get("output", {}).get("results", []))
        lookup = {c.get("id"): c for c in candidates}
        def label(cid):
            meta = lookup.get(cid, {}).get("metadata", {})
            return str(meta.get("section_title") or meta.get("article_heading") or cid)
        cited = "; ".join(label(c.get("chunk_id")) for c in result.get("citations", []) if isinstance(c, dict))
        final_code = result.get("assigned_code")
        row = {"order": index, "question_id": task["id"], "question": task["question"],
            "final_code": final_code, "status": result.get("coding_status", "error"),
            "model_proposed_code": None if result.get("code_withheld") else result.get("model_proposed_code"),
            "code_withheld": result.get("code_withheld", False), "final_answer": result.get("final_answer", ""),
            "code_explanation": result.get("code_explanation", ""), "supporting_articles": cited,
            "relevance_retained": rel.get("passed_chunks_count"), "relevance_candidates": rel.get("total_chunks_count"),
            "relevance_rounds": rel.get("retrieval_summary", {}).get("relevance_evaluations", len(rel.get("retrieval_attempts", []))),
            "formal_search_rounds": len(rel.get("retrieval_attempts", [])),
            "context_batches": len(rel.get("context_attempts", [])), "judges_status": judge_stage.get("status"),
            "judge_codes": "; ".join(str(j.get("assigned_code")) for j in judges if isinstance(j, dict)),
            "elapsed_seconds": result.get("elapsed_seconds"), "audit_file": str(file.relative_to(OUT))}
        rows.append(row)
        sections = [f"<p><b>最终编码：</b>{e(final_code) if final_code is not None else '待复核（编码空值）'} · {e(row['status'])}</p>",
            f"<p>{e(row['final_answer'])}</p><p>{e(row['code_explanation'])}</p>",
            f"<details><summary>用户题目和解释</summary><pre>{e(json.dumps(task,ensure_ascii=False,indent=2))}</pre></details>"]
        for name in ("retriever", "relevance", "resolver", "judges", "result"):
            stage = result.get("stages", {}).get(name, {})
            sections.append(f"<details><summary>{e(name)} · {e(stage.get('status'))}</summary><pre>{e(json.dumps(stage.get('output'),ensure_ascii=False,indent=2))}</pre></details>")
        source_links = [f"<a href='{e(p.relative_to(OUT).as_posix())}'>{e(p.name)}</a>" for p in sorted(folder.glob("*.json*"))]
        cards.append(f"<article id='q{index}'><h2>{index}. {e(task['id'])} {e(task['question'])}</h2>{''.join(sections)}<p>{' · '.join(source_links)}</p></article>")
    write_json(OUT / "summary.json", rows)
    if rows:
        with (OUT / "summary.csv").open("w", newline="", encoding="utf-8-sig") as file:
            writer = csv.DictWriter(file, fieldnames=list(rows[0]))
            writer.writeheader(); writer.writerows(rows)
    header = "| 顺序 | 题号 | 最终编码 | 状态 | 支持条款 | 审计记录 |\n|---|---|---|---|---|---|\n"
    md = "# 4.pdf · 15题顺序运行\n\n真实1013流程；空值表示待复核，不能当作0。用户给出的题目与codebook直接作为输入。\n\n" + header
    table = []
    for row in rows:
        code = row["final_code"] if row["final_code"] is not None else "待复核"
        md += f"| {row['order']} | {row['question_id']} | {code} | {row['status']} | {row['supporting_articles']} | [{row['question_id']}]({row['audit_file']}) |\n"
        table.append(f"<tr><td>{row['order']}</td><td><a href='#q{row['order']}'>{e(row['question_id'])}</a></td><td>{e(code)}</td><td>{e(row['status'])}</td><td>{e(row['supporting_articles'])}</td></tr>")
    (OUT / "results.md").write_text(md)
    page = "<!doctype html><html lang='zh'><meta charset='utf-8'><title>4.pdf 15题运行审计</title><style>body{font:15px system-ui;max-width:1100px;margin:36px auto;padding:0 20px;line-height:1.6;color:#17212b}table{border-collapse:collapse;width:100%}td,th{padding:9px;border:1px solid #ccc;text-align:left}article{border-top:2px solid #ccc;margin-top:30px}details{margin:12px 0;border:1px solid #ddd;padding:10px}summary{cursor:pointer;font-weight:600}pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:650px;overflow:auto;background:#f6f8fa;padding:12px}a{color:#1761b5}</style><h1>4.pdf · 15题运行审计</h1><p>真实1013流程，按用户顺序执行。空值表示待复核，不能当作0。每题可展开检索、筛选、范围补取、三个judge与最终结果；模型完整输入输出在各题model_calls.jsonl。</p><p><a href='4.pdf'>原始PDF</a> · <a href='manifest.json'>版本和参数</a> · <a href='questions.json'>全部原始题目</a> · <a href='frontend_prompts.json'>前端默认提示词</a> · <a href='runtime_rules.json'>运行时规则</a> · <a href='summary.csv'>CSV汇总</a></p><table><thead><tr><th>顺序</th><th>题号</th><th>编码</th><th>状态</th><th>支持条款</th></tr></thead><tbody>" + "".join(table) + "</tbody></table>" + "".join(cards) + "</html>"
    (OUT / "audit.html").write_text(page)
    return rows

batch = MultiAgentPipeline(rag)
for index, task in enumerate(tasks, 1):
    assert source_hashes() == frozen_hashes, "Source code changed during the batch; cannot mix versions"
    assert sha(source) == manifest["pdf_sha256"], "Source PDF changed during the batch"
    folder = OUT / f"{index:02d}_{task['id'].replace('.', '_')}"
    folder.mkdir(exist_ok=True)
    if args.resume and (folder / "workflow.json").exists():
        print("RESUME_SKIP", task["id"], flush=True)
        continue
    state.update({"directory": folder, "question_id": task["id"], "round": 0, "sequence": 0, "calls": 0, "errors": 0})
    write_json(folder / "task.json", task)
    started = now()
    print("QUESTION_START", index, task["id"], started, flush=True)
    query = task["id"] + " " + task["question"] + "\nExplanation: " + task["explanation"] + "\n" + "\n".join(o["code"] + ": " + o["label"] for o in task["coding_scheme"])
    try:
        output = batch.run_pipeline(query=query, **settings, from_step=1,
            cached_stages={"decompose": {"status": "user_supplied", "elapsed_seconds": 0, "output": {
                "question": task["question"], "explanation": task["explanation"], "coding_scheme": task["coding_scheme"]}}}, db_id=db_id)
    except Exception as exc:
        output = {"success": False, "assigned_code": None, "coding_status": "error",
                  "error": str(exc), "traceback": traceback.format_exc(), "stages": {}}
    output["batch_audit"] = {"question_id": task["id"], "order": index, "started_at": started,
        "finished_at": now(), "model_step_calls": state["calls"], "model_step_errors": state["errors"],
        "pipeline_logic_modified": False}
    write_json(folder / "workflow.json", output)
    manifest["completed_questions"].append(task["id"])
    write_json(manifest_path, manifest)
    refresh_report()
    print("QUESTION_DONE", task["id"], "code", output.get("assigned_code"), "status", output.get("coding_status"), "calls", state["calls"], "errors", state["errors"], flush=True)

manifest.update({"status": "completed", "completed_at": now(), "source_unchanged_after_run": source_hashes() == frozen_hashes})
write_json(manifest_path, manifest)
rows = refresh_report()
print("BATCH_COMPLETED", OUT, "questions", len(rows), flush=True)
