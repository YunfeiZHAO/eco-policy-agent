"""Run the 15 tasks on PDF 1, 2, 4 or 5 with the current pipeline and DeepSeek.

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
parser.add_argument("--prepare-only", action="store_true", help="Validate and freeze inputs without model calls")
parser.add_argument("--source-pdf", type=Path)
parser.add_argument("--reuse-index-from", type=Path, help="Copy an existing run's isolated index without rebuilding")
parser.add_argument("--pdf", choices=("1", "2", "4", "5"), required=True)
parser.add_argument("--failed-from", type=Path, help="Rerun only null final codes in this saved combined batch")
parser.add_argument("--question-ids", help="Comma-separated question IDs to rerun, in canonical order; mutually exclusive with --failed-from")
args = parser.parse_args()
pdf_candidates = [p / "测试" / (args.pdf + ".pdf") for p in (ROOT.parent, ROOT.parent.parent)]
PDF_PATH = (args.source_pdf or next(p for p in pdf_candidates if p.is_file())).resolve()
OUT = (args.output or ROOT / "runs" / ("pdf" + args.pdf + "_deepseek_15questions_" + datetime.now().strftime("%Y%m%d_%H%M%S"))).resolve()
OUT.mkdir(parents=True, exist_ok=True)
print("AUDIT_DIRECTORY", OUT, flush=True)

TASKS_PATH = ROOT / "runs/pdf1_pdf2_deepseek_1129_20261130/questions_user.json"
tasks = json.loads(TASKS_PATH.read_text())
expected_order = ["1.1.1", "1.2.1", "1.7.1", "2.1.1", "2.2.1", "1.3.5", "1.4.1.1", "1.4.1.2", "1.9.1", "2.2.3", "1.9.2", "2.2.1.1", "2.1.6", "4.1", "5.7"]
assert [t["id"] for t in tasks] == expected_order
selected_ids = set(expected_order)
selection = None
if args.question_ids:
    if args.failed_from:
        parser.error("--question-ids and --failed-from are mutually exclusive")
    requested_ids = [value.strip() for value in args.question_ids.split(",") if value.strip()]
    if not requested_ids or len(requested_ids) != len(set(requested_ids)) or set(requested_ids) - set(expected_order):
        parser.error("--question-ids must contain distinct known task IDs")
    selected_ids = set(requested_ids)
    selection = {"method": "explicit_question_ids", "selected": [
        {"order": index, "question_id": task["id"]}
        for index, task in enumerate(tasks, 1) if task["id"] in selected_ids]}
if args.failed_from:
    previous_folder = args.failed_from.resolve() / ("pdf" + args.pdf)
    selected_ids = set()
    selection = {"previous_batch": str(args.failed_from.resolve()), "previous_workflows_sha256": {}, "selected": []}
    for index, task in enumerate(tasks, 1):
        previous = previous_folder / f"{index:02d}_{task['id'].replace('.', '_')}" / "workflow.json"
        content = previous.read_bytes()
        selection["previous_workflows_sha256"][str(previous)] = hashlib.sha256(content).hexdigest()
        if json.loads(content).get("assigned_code") is None:
            selected_ids.add(task["id"])
            selection["selected"].append({"order": index, "question_id": task["id"]})
    assert selected_ids, "No failed cases in the selected previous batch"
selected_order = [qid for qid in expected_order if qid in selected_ids]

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
write_json(OUT / "runtime_rules.json", {"requirements_version": agent_module.REQUIREMENTS_VERSION,
    "relevance_rules": agent_module.RELEVANCE_RULES,
    "relevance_contract": agent_module.RELEVANCE_CONTRACT,
    "result_scope_rules": agent_module.RESULT_SCOPE_RULES,
    "result_output_contract": agent_module.RESULT_CONTRACT,
    "judge_relationship_and_scope_rules": agent_module.EVIDENCE_RELATION_RULES,
    "coding_strength_rules": agent_module.CODING_STRENGTH_RULES})
write_json(OUT / "questions.json", tasks)
write_json(OUT / "selection.json", selection or {"selected": [{"order": i, "question_id": task["id"]} for i, task in enumerate(tasks, 1)]})

settings = {"top_k": 5, "method": "hybrid", "hybrid_alpha": 0.5, "score_threshold": 0.0,
    "bypass_cache": True, "use_reranking": True, "use_query_expansion": True,
    "global_model": "deepseek-chat", "num_judges": 3,
    "judge_prompts": [prompts[f"judge_{i}"] for i in range(1, 4)],
    "result_prompt": prompts["result"], "relevance_prompt": prompts["relevance"]}

snapshot_root = OUT / "index_snapshot"
if args.reuse_index_from and not snapshot_root.exists():
    prior_root = args.reuse_index_from.resolve()
    prior_manifest = json.loads((prior_root / "manifest.json").read_text())
    assert prior_manifest["pdf_sha256"] == sha(PDF_PATH), "The reused index belongs to another PDF"
    prior_db = prior_manifest["database"]["db_id"]
    src_db = prior_root / "index_snapshot" / prior_db
    dst_db = snapshot_root / prior_db
    shutil.copytree(src_db / "chroma_db", dst_db / "chroma_db")
    with sqlite3.connect(f"file:{src_db / 'chroma_db/chroma.sqlite3'}?mode=ro", uri=True) as original:
        with sqlite3.connect(dst_db / "chroma_db/chroma.sqlite3") as copy:
            original.backup(copy)
    for suffix in ("-wal", "-shm"):
        (dst_db / ("chroma.sqlite3" + suffix)).unlink(missing_ok=True)
        (dst_db / "chroma_db" / ("chroma.sqlite3" + suffix)).unlink(missing_ok=True)
    write_json(snapshot_root / "registry.json", {prior_db: prior_manifest["database"]})
    write_json(dst_db / "config.json", prior_manifest["database"])
    shutil.copy2(prior_root / "indexing_stats.json", OUT / "indexing_stats.json")
if args.pdf in ("1", "2"):
    # Build an isolated index for PDFs without an existing audited database
    # with the production parser/chunker, using the same 700/120 settings.
    manager = DatabaseManager(str(snapshot_root))
    existing = manager.list_databases()
    if args.resume or args.reuse_index_from:
        assert len(existing) == 1, "Expected a single isolated PDF index"
        cfg = manager.update_database(existing[0].db_id, default_model="deepseek-chat")
    else:
        assert not existing, "Use a new output directory or --resume"
        cfg = manager.create_database(name=f"pdf{args.pdf}_deepseek_15questions", chunk_size=700,
            chunk_overlap=120, chunking_strategy="hierarchical", use_enhanced=True,
            description=f"Isolated full PDF {args.pdf} index for the current DeepSeek audit")
        cfg = manager.update_database(cfg.db_id, default_model="deepseek-chat")
    db_id = cfg.db_id
    deps.db_manager = manager
    rag = deps.get_or_create_pipeline(db_id)
    if rag.vector_store.count() == 0:
        indexing = rag.index_documents([PDF_PATH])
        write_json(OUT / "indexing_stats.json", indexing)
        assert not indexing["errors"] and indexing["embedded"] > 0, indexing
else:
    db_id = {"4": "8b7b1839", "5": "663720a6"}[args.pdf]
    original_manager = DatabaseManager(str(ROOT / "data/databases"))
    cfg = original_manager.get_database(db_id)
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
assert cfg and cfg.chunk_size == 700 and cfg.chunk_overlap == 120
deps.db_manager = DatabaseManager(str(snapshot_root))
rag = deps.get_or_create_pipeline(db_id)
all_chunks = rag.vector_store.get_all_documents()
assert all_chunks, "The PDF index is empty"
if args.pdf in ("1", "2"):
    indexing = json.loads((OUT / "indexing_stats.json").read_text())
    assert len(all_chunks) == indexing["embedded"] and not indexing["errors"]
    assert indexing["coverage_checks"] and all(check["complete"] for check in indexing["coverage_checks"])
else:
    assert len(all_chunks) == {"4": 1095, "5": 446}[args.pdf], "Unexpected index: " + str(len(all_chunks))
sources = {c.get("metadata", {}).get("source") for c in all_chunks}
assert len(sources) == 1, "This run must use only one PDF"
source = Path(next(iter(sources)))
assert sha(source) == sha(PDF_PATH)
shutil.copy2(source, OUT / (args.pdf + ".pdf"))
write_json(OUT / "indexed_chunks.json", all_chunks)
frozen_hashes = source_hashes()
manifest_path = OUT / "manifest.json"
if args.resume and manifest_path.exists():
    prior = json.loads(manifest_path.read_text())
    assert prior["source_code_sha256"] == frozen_hashes, "Source changed since the previous batch"
    assert prior["question_order"] == selected_order, "Selection changed since the previous batch"
    manifest = prior
else:
    manifest = {"started_at": now(), "status": "running", "version": EVIDENCE_VERSION,
        "source_root": str(ROOT), "source_code_sha256": frozen_hashes,
        "pdf_sha256": sha(source), "database": cfg.to_dict(), "indexed_chunk_count": len(all_chunks),
        "settings": settings, "question_order": selected_order, "selection": selection,
        "decompose": "User-supplied structured tasks; no LLM reinterpretation of the codebook.",
        "audit": "Real model calls. Observers do not alter production decisions. Null codes remain review, not zero.",
        "completed_questions": []}
write_json(manifest_path, manifest)
if args.prepare_only:
    manifest["status"] = "prepared_no_model_calls"
    manifest["reused_index_from"] = str(args.reuse_index_from.resolve()) if args.reuse_index_from else None
    write_json(manifest_path, manifest)
    print("PREPARED_NO_MODEL_CALLS", len(all_chunks), "chunks", len(selected_order), "questions", flush=True)
    sys.exit(0)
manifest["status"] = "running"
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

from schema_to_workforce.utils.provider_registry import get_provider_registry
get_provider_registry()  # Initialize before production parallel scorers.
agent_module.ChatAgent = AuditedChat
original_evaluate = agent_module.RelevanceAgent.evaluate
def audited_evaluate(self, question, chunks, explanation="", **kwargs):
    state["round"] += 1
    round_number = state["round"]
    prefix = f"relevance_round_{round_number:02d}"
    write_json(state["directory"] / (prefix + "_input.json"), {"question": question, "explanation": explanation, "chunks": chunks})
    print("RELEVANCE_ROUND", state["question_id"], round_number, "candidates", len(chunks), flush=True)
    result = original_evaluate(self, question, chunks, explanation, **kwargs)
    write_json(state["directory"] / (prefix + "_output.json"), result)
    return result
agent_module.RelevanceAgent.evaluate = audited_evaluate

def e(value):
    return html.escape(str(value if value is not None else ""))

def refresh_report():
    rows = []
    cards = []
    for index, task in enumerate(tasks, 1):
        if task["id"] not in selected_ids:
            continue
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
            "review_required": result.get("review_required", False),
            "review_status": result.get("review_status", "not_required"),
            "review_reasons": result.get("review_reasons", []), "code_validated": result.get("code_validated", False),
            "model_proposed_code": None if result.get("code_withheld") else result.get("model_proposed_code"),
            "code_withheld": result.get("code_withheld", False),
            "basis_status": result.get("basis_validation", {}).get("status"), "final_answer": result.get("final_answer", ""),
            "code_explanation": result.get("code_explanation", ""), "supporting_articles": cited,
            "relevance_retained": rel.get("passed_chunks_count"), "relevance_candidates": rel.get("total_chunks_count"),
            "relevance_rounds": rel.get("retrieval_summary", {}).get("relevance_evaluations", len(rel.get("retrieval_attempts", []))),
            "formal_search_rounds": len(rel.get("retrieval_attempts", [])),
            "context_batches": len(rel.get("context_attempts", [])), "judges_status": judge_stage.get("status"),
            "judge_codes": "; ".join(str(j.get("assigned_code")) for j in judges if isinstance(j, dict)),
            "elapsed_seconds": result.get("elapsed_seconds"), "audit_file": str(file.relative_to(OUT))}
        rows.append(row)
        sections = [f"<p><b>最终编码：</b>{e(final_code) if final_code is not None else '暂无可用编码'} · {'待审' if row['review_required'] else e(row['status'])}</p>",
            f"<p>待审原因：{e('；'.join(row['review_reasons']))}</p>" if row['review_required'] else "",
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
    md = "# {PDF_NAME} · 15题顺序运行\n\n" + EVIDENCE_VERSION + "，DeepSeek deepseek-chat；空值表示待复核，不能当作0。用户给出的题目与codebook直接作为输入。\n\n" + header
    table = []
    for row in rows:
        code = row["final_code"] if row["final_code"] is not None else "待复核"
        status = '待审' if row['review_required'] else row['status']
        md += f"| {row['order']} | {row['question_id']} | {code} | {status} | {row['supporting_articles']} | [{row['question_id']}]({row['audit_file']}) |\n"
        table.append(f"<tr><td>{row['order']}</td><td><a href='#q{row['order']}'>{e(row['question_id'])}</a></td><td>{e(code)}</td><td>{e(status)}</td><td>{e(row['supporting_articles'])}</td></tr>")
    (OUT / "results.md").write_text(md.replace("{PDF_NAME}", args.pdf + ".pdf").replace("15题", str(len(selected_ids)) + "题"))
    page = "<!doctype html><html lang='zh'><meta charset='utf-8'><title>4.pdf 15题运行审计</title><style>body{font:15px system-ui;max-width:1100px;margin:36px auto;padding:0 20px;line-height:1.6;color:#17212b}table{border-collapse:collapse;width:100%}td,th{padding:9px;border:1px solid #ccc;text-align:left}article{border-top:2px solid #ccc;margin-top:30px}details{margin:12px 0;border:1px solid #ddd;padding:10px}summary{cursor:pointer;font-weight:600}pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:650px;overflow:auto;background:#f6f8fa;padding:12px}a{color:#1761b5}</style><h1>{PDF_NAME} · 15题运行审计</h1><p>1014（2）完整流程，DeepSeek deepseek-chat，按用户顺序执行。空值表示待复核，不能当作0。每题可展开检索、筛选、范围补取、三个judge与最终结果；模型完整输入输出在各题model_calls.jsonl。</p><p><a href='{PDF_NAME}'>原始PDF</a> · <a href='manifest.json'>版本和参数</a> · <a href='questions.json'>全部原始题目</a> · <a href='frontend_prompts.json'>前端默认提示词</a> · <a href='runtime_rules.json'>运行时规则</a> · <a href='summary.csv'>CSV汇总</a></p><table><thead><tr><th>顺序</th><th>题号</th><th>编码</th><th>状态</th><th>支持条款</th></tr></thead><tbody>" + "".join(table) + "</tbody></table>" + "".join(cards) + "</html>"
    (OUT / "audit.html").write_text(page.replace("1014（2）完整流程", EVIDENCE_VERSION).replace("{PDF_NAME}", args.pdf + ".pdf").replace("4.pdf 15题", args.pdf + ".pdf " + str(len(selected_ids)) + "题").replace("15题", str(len(selected_ids)) + "题"))
    return rows

batch = MultiAgentPipeline(rag)
for index, task in enumerate(tasks, 1):
    if task["id"] not in selected_ids:
        continue
    assert source_hashes() == frozen_hashes, "Source code changed during the batch; cannot mix versions"
    assert sha(source) == manifest["pdf_sha256"], "Source PDF changed during the batch"
    folder = OUT / f"{index:02d}_{task['id'].replace('.', '_')}"
    folder.mkdir(exist_ok=True)
    if args.resume and (folder / "workflow.json").exists():
        prior_output = json.loads((folder / "workflow.json").read_text())
        audit = prior_output.get("batch_audit", {})
        if not audit.get("model_step_calls") or audit.get("model_step_calls") != audit.get("model_step_errors"):
            print("RESUME_SKIP", task["id"], flush=True)
            continue
        (folder / "workflow.json").replace(folder / ("workflow_transport_failure_" + str(time.time_ns()) + ".json"))
    last_id = 0
    if (folder / "model_calls.jsonl").exists():
        with (folder / "model_calls.jsonl").open() as previous_events:
            last_id = max((json.loads(line).get("call_id", 0) for line in previous_events), default=0)
    state.update({"directory": folder, "question_id": task["id"], "round": 0, "sequence": last_id, "calls": 0, "errors": 0})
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
    if task["id"] not in manifest["completed_questions"]:
        manifest["completed_questions"].append(task["id"])
    write_json(manifest_path, manifest)
    refresh_report()
    print("QUESTION_DONE", task["id"], "code", output.get("assigned_code"), "status", output.get("coding_status"), "calls", state["calls"], "errors", state["errors"], flush=True)
    if state["calls"] and state["calls"] == state["errors"]:
        manifest["status"] = "blocked_model_transport"
        write_json(manifest_path, manifest)
        print("STOPPED_ALL_MODEL_CALLS_FAILED", task["id"], flush=True)
        sys.exit(3)

manifest.update({"status": "completed", "completed_at": now(), "source_unchanged_after_run": source_hashes() == frozen_hashes})
write_json(manifest_path, manifest)
rows = refresh_report()
print("BATCH_COMPLETED", OUT, "questions", len(rows), flush=True)
