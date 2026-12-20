"""Run the DCA workflow on one PDF for every task in a codebook file, with a full audit trail.

Usage:
    python scripts/eval/run.py --pdf path/to/agreement.pdf [--model qwen3.6-27b]
        [--tasks scripts/eval/tasks/eco_15.json] [--db-id ID] [--output runs/NAME]
        [--resume] [--question-ids 1.1.1,2.2.1] [--failed-from runs/OLD] [--prepare-only]

The runner never changes pipeline decisions. It only observes them:
  * every model call (system message, input, raw output, provider usage) goes
    to ``<case>/model_calls.jsonl``;
  * every Relevance screening input/output goes to ``<case>/relevance_round_NN_*.json``;
  * the full workflow result goes to ``<case>/workflow.json``.
Gold answers are never read here; score afterwards with ``scripts/eval/score.py``.

Index: without ``--db-id`` an isolated index of the PDF is built inside the run
directory (700/120 hierarchical chunks, as in the paper). With ``--db-id`` a
consistent snapshot of ``data/databases/<id>`` is copied and used read-only.
Structured tasks bypass Decompose: question, explanation and coding scheme are
passed in as the cached Decompose stage.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import sqlite3
import sys
import threading
import time
import traceback
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TASKS = Path(__file__).resolve().parent / "tasks" / "eco_15.json"


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pdf", type=Path, required=True, help="The agreement PDF to code")
    parser.add_argument("--tasks", type=Path, default=DEFAULT_TASKS, help="JSON list of {id, question, explanation, coding_scheme}")
    parser.add_argument("--model", default="qwen3.6-27b", help="Model for every stage (provider registry name)")
    parser.add_argument("--db-id", help="Snapshot this existing database instead of building a new index")
    parser.add_argument("--chunk-size", type=int, default=700)
    parser.add_argument("--chunk-overlap", type=int, default=120)
    parser.add_argument("--output", type=Path, help="Run directory (default runs/<pdf>_<model>_<timestamp>)")
    parser.add_argument("--resume", action="store_true", help="Continue an interrupted run in --output")
    parser.add_argument("--question-ids", help="Comma-separated task IDs to run (default: all)")
    parser.add_argument("--failed-from", type=Path, help="Rerun only questions with no published code in this earlier run")
    parser.add_argument("--prepare-only", action="store_true", help="Freeze inputs and the index without model calls")
    args = parser.parse_args(argv)
    if args.question_ids and args.failed_from:
        parser.error("--question-ids and --failed-from are mutually exclusive")
    if args.resume and not args.output:
        parser.error("--resume needs --output")
    return args


def now():
    return datetime.now(UTC).isoformat()


def write_json(path, data):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str) + "\n")
    temporary.replace(path)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def case_name(order, qid):
    return f"{order:02d}_{qid.replace('.', '_')}"


def select_tasks(args, tasks):
    ids = [t["id"] for t in tasks]
    if len(ids) != len(set(ids)):
        raise SystemExit("Task IDs must be unique")
    if args.question_ids:
        requested = [v.strip() for v in args.question_ids.split(",") if v.strip()]
        unknown = set(requested) - set(ids)
        if not requested or unknown:
            raise SystemExit(f"Unknown question IDs: {sorted(unknown)}")
        return set(requested), {"method": "explicit_question_ids", "selected": requested}
    if args.failed_from:
        previous = args.failed_from.resolve()
        selected = {t["id"] for order, t in enumerate(tasks, 1)
            if json.loads((previous / case_name(order, t["id"]) / "workflow.json").read_text()).get("assigned_code") is None}
        if not selected:
            raise SystemExit("No unanswered questions in " + str(previous))
        return selected, {"method": "failed_from", "previous_run": str(previous), "selected": sorted(selected)}
    return set(ids), {"method": "all"}


def frontend_prompts():
    """Read the default Judge/Result/Relevance prompts the UI sends, so the CLI matches the app."""
    vue = (ROOT / "frontend/src/views/Workflow.vue").read_text()
    block = vue.split("const DEFAULT_AGENT_PROMPT_DEFS =", 1)[1].split("\nconst ", 1)[0]
    prompts = {}
    for slot in ("judge_1", "judge_2", "judge_3", "result", "relevance"):
        match = re.search(r"\b" + slot + r":\s*\{.*?\bprompt:\s*`(.*?)`", block, re.S)
        if not match:
            raise SystemExit("Cannot read the frontend default prompt: " + slot)
        prompts[slot] = match[1]
    return prompts


def snapshot_database(source_root, db_id, snapshot_root):
    """Copy a database with a consistent SQLite backup (no WAL/SHM journals)."""
    src, dst = source_root / db_id, snapshot_root / db_id
    shutil.copytree(src / "chroma_db", dst / "chroma_db")
    with sqlite3.connect(f"file:{src / 'chroma_db/chroma.sqlite3'}?mode=ro", uri=True) as original:
        with sqlite3.connect(dst / "chroma_db/chroma.sqlite3") as copy:
            original.backup(copy)
    for suffix in ("-wal", "-shm"):
        (dst / "chroma_db" / ("chroma.sqlite3" + suffix)).unlink(missing_ok=True)


def main(argv=None):
    args = parse_args(argv)
    sys.path.insert(0, str(ROOT / "src"))
    os.chdir(ROOT)
    for key, value in (("HF_HUB_OFFLINE", "1"), ("TRANSFORMERS_OFFLINE", "1"),
                       ("TOKENIZERS_PARALLELISM", "false"), ("ANONYMIZED_TELEMETRY", "false")):
        os.environ.setdefault(key, value)
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")

    from schema_to_workforce.agents import agents as agent_module
    from schema_to_workforce.agents.multi_agent_workflow import MultiAgentPipeline
    from schema_to_workforce.backend import deps
    from schema_to_workforce.rag import compact_requirements
    from schema_to_workforce.rag.database_manager import DatabaseManager
    from schema_to_workforce.rag.evidence_context import EVIDENCE_VERSION
    from schema_to_workforce.utils.provider_registry import get_provider_registry

    pdf_path = args.pdf.resolve()
    if not pdf_path.is_file():
        raise SystemExit("PDF not found: " + str(pdf_path))
    tasks_path = args.tasks.resolve()
    tasks = json.loads(tasks_path.read_text())
    selected_ids, selection = select_tasks(args, tasks)
    selected_order = [t["id"] for t in tasks if t["id"] in selected_ids]
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = (args.output or ROOT / "runs" / f"{pdf_path.stem}_{args.model}_{stamp}").resolve()
    out.mkdir(parents=True, exist_ok=True)
    print("RUN_DIRECTORY", out, flush=True)

    def source_hashes():
        paths = sorted((ROOT / "src").rglob("*.py"))
        paths += [ROOT / "frontend/src/views/Workflow.vue", tasks_path, Path(__file__).resolve()]
        return {str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p): sha(p) for p in paths}

    prompts = frontend_prompts()
    write_json(out / "frontend_prompts.json", prompts)
    write_json(out / "runtime_rules.json", {
        **{name: value for name, value in vars(compact_requirements).items() if name.isupper() and isinstance(value, str)},
        "EVIDENCE_RELATION_RULES": agent_module.EVIDENCE_RELATION_RULES,
        "CODING_STRENGTH_RULES": agent_module.CODING_STRENGTH_RULES})
    write_json(out / "questions.json", tasks)
    write_json(out / "selection.json", selection)

    settings = {"top_k": 5, "method": "hybrid", "hybrid_alpha": 0.5, "score_threshold": 0.0,
        "bypass_cache": True, "use_reranking": True, "use_query_expansion": True,
        "global_model": args.model, "num_judges": 3,
        "judge_prompts": [prompts[f"judge_{i}"] for i in range(1, 4)],
        "result_prompt": prompts["result"], "relevance_prompt": prompts["relevance"]}

    # ---- index
    snapshot_root = out / "index_snapshot"
    if args.db_id:
        source_manager = DatabaseManager(str(ROOT / "data/databases"))
        cfg = source_manager.get_database(args.db_id)
        if cfg is None:
            raise SystemExit("Unknown database: " + args.db_id)
        if not (snapshot_root / args.db_id).exists():
            snapshot_database(ROOT / "data/databases", args.db_id, snapshot_root)
            write_json(snapshot_root / "registry.json", {args.db_id: cfg.to_dict()})
            write_json(snapshot_root / args.db_id / "config.json", cfg.to_dict())
        db_id = args.db_id
        deps.db_manager = DatabaseManager(str(snapshot_root))
    else:
        manager = DatabaseManager(str(snapshot_root))
        existing = manager.list_databases()
        if existing:
            if not args.resume:
                raise SystemExit("Run directory already has an index; use a new --output or --resume")
            cfg = existing[0]
        else:
            cfg = manager.create_database(name=f"{pdf_path.stem}_eval", chunk_size=args.chunk_size,
                chunk_overlap=args.chunk_overlap, chunking_strategy="hierarchical", use_enhanced=True,
                description=f"Isolated index of {pdf_path.name} for an evaluation run")
            cfg = manager.update_database(cfg.db_id, default_model=args.model)
        db_id = cfg.db_id
        deps.db_manager = manager
        rag = deps.get_or_create_pipeline(db_id)
        if rag.vector_store.count() == 0:
            indexing = rag.index_documents([pdf_path])
            write_json(out / "indexing_stats.json", indexing)
            if indexing["errors"] or not indexing["embedded"]:
                raise SystemExit("Indexing failed: " + json.dumps(indexing["errors"], ensure_ascii=False))
    rag = deps.get_or_create_pipeline(db_id)
    all_chunks = rag.vector_store.get_all_documents()
    if not all_chunks:
        raise SystemExit("The index is empty")
    sources = {c.get("metadata", {}).get("source") for c in all_chunks}
    if len(sources) != 1:
        raise SystemExit(f"An evaluation index must hold exactly one PDF; found {len(sources)}")
    indexed_source = Path(next(iter(sources)))
    if indexed_source.exists() and sha(indexed_source) != sha(pdf_path):
        raise SystemExit("The index was built from a different PDF than --pdf")
    shutil.copy2(pdf_path, out / pdf_path.name)
    write_json(out / "indexed_chunks.json", all_chunks)

    # ---- manifest
    frozen = source_hashes()
    manifest_path = out / "manifest.json"
    if args.resume and manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
        if manifest["source_code_sha256"] != frozen:
            raise SystemExit("Source changed since the interrupted run; start a new run")
        if manifest["question_order"] != selected_order:
            raise SystemExit("Question selection changed since the interrupted run")
    else:
        manifest = {"started_at": now(), "status": "running", "version": EVIDENCE_VERSION,
            "source_code_sha256": frozen, "pdf": pdf_path.name, "pdf_sha256": sha(pdf_path),
            "database": cfg.to_dict(), "indexed_chunk_count": len(all_chunks),
            "settings": settings, "question_order": selected_order, "selection": selection,
            "decompose": "User-supplied structured tasks; Decompose is bypassed.",
            "audit": "Real model calls. Observers do not alter decisions. A null code means review, not 0.",
            "completed_questions": []}
    if args.prepare_only:
        manifest["status"] = "prepared_no_model_calls"
        write_json(manifest_path, manifest)
        print("PREPARED_NO_MODEL_CALLS", len(all_chunks), "chunks", len(selected_order), "questions", flush=True)
        return 0
    manifest["status"] = "running"
    write_json(manifest_path, manifest)

    # ---- observers (record only; never change inputs or outputs)
    lock = threading.Lock()
    state = {"directory": None, "question_id": None, "round": 0, "sequence": 0, "calls": 0, "errors": 0}

    def event(data):
        with lock:
            data = {"at": now(), "question_id": state["question_id"], **data}
            with (state["directory"] / "model_calls.jsonl").open("a") as handle:
                handle.write(json.dumps(data, ensure_ascii=False, default=str) + "\n")

    original_chat = agent_module.ChatAgent

    class AuditedChat(original_chat):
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
            started = time.perf_counter()
            event({"event": "model_start", "call_id": call_id, "role": self.audit_role, "model": args.model,
                "system_message": self.audit_system, "step_input": getattr(input_message, "content", input_message)})
            try:
                response = super().step(input_message, *a, **kw)
            except Exception as exc:
                with lock:
                    state["errors"] += 1
                event({"event": "model_error", "call_id": call_id, "role": self.audit_role,
                    "elapsed_seconds": round(time.perf_counter() - started, 3), "error": str(exc)})
                raise
            info = getattr(response, "info", {}) or {}
            event({"event": "model_end", "call_id": call_id, "role": self.audit_role,
                "elapsed_seconds": round(time.perf_counter() - started, 3),
                "raw_response": getattr(response.msg, "content", ""),
                "usage": info.get("usage"), "termination_reasons": info.get("termination_reasons")})
            return response

    get_provider_registry()  # Initialise before the parallel Judges start.
    agent_module.ChatAgent = AuditedChat
    original_evaluate = agent_module.RelevanceAgent.evaluate

    def audited_evaluate(self, question, chunks, explanation="", **kwargs):
        state["round"] += 1
        prefix = f"relevance_round_{state['round']:02d}"
        write_json(state["directory"] / (prefix + "_input.json"), {"question": question, "explanation": explanation, "chunks": chunks})
        result = original_evaluate(self, question, chunks, explanation, **kwargs)
        write_json(state["directory"] / (prefix + "_output.json"), result)
        return result

    agent_module.RelevanceAgent.evaluate = audited_evaluate

    # ---- run
    pipeline = MultiAgentPipeline(rag)
    for order, task in enumerate(tasks, 1):
        if task["id"] not in selected_ids:
            continue
        if source_hashes() != frozen:
            raise SystemExit("Source code changed during the run; results would mix versions")
        folder = out / case_name(order, task["id"])
        folder.mkdir(exist_ok=True)
        if args.resume and (folder / "workflow.json").exists():
            audit = json.loads((folder / "workflow.json").read_text()).get("batch_audit", {})
            if not audit.get("model_step_calls") or audit["model_step_calls"] != audit.get("model_step_errors"):
                print("RESUME_SKIP", task["id"], flush=True)
                continue
            # Every call failed (transport outage): keep the record and run again.
            (folder / "workflow.json").replace(folder / f"workflow_transport_failure_{time.time_ns()}.json")
        last_id = 0
        if (folder / "model_calls.jsonl").exists():
            with (folder / "model_calls.jsonl").open() as previous:
                last_id = max((json.loads(line).get("call_id", 0) for line in previous if line.strip()), default=0)
        state.update({"directory": folder, "question_id": task["id"], "round": 0, "sequence": last_id, "calls": 0, "errors": 0})
        write_json(folder / "task.json", task)
        started = now()
        print("QUESTION_START", order, task["id"], flush=True)
        query = (task["id"] + " " + task["question"] + "\nExplanation: " + task["explanation"] + "\n"
            + "\n".join(o["code"] + ": " + o["label"] for o in task["coding_scheme"]))
        decompose = {"status": "user_supplied", "elapsed_seconds": 0, "output": {
            "question": task["question"], "explanation": task["explanation"], "coding_scheme": task["coding_scheme"]}}
        try:
            output = pipeline.run_pipeline(query=query, **settings, from_step=1,
                cached_stages={"decompose": decompose}, db_id=db_id)
        except Exception as exc:
            output = {"success": False, "assigned_code": None, "coding_status": "error",
                "error": str(exc), "traceback": traceback.format_exc(), "stages": {}}
        output["batch_audit"] = {"question_id": task["id"], "order": order, "started_at": started,
            "finished_at": now(), "model_step_calls": state["calls"], "model_step_errors": state["errors"]}
        write_json(folder / "workflow.json", output)
        if task["id"] not in manifest["completed_questions"]:
            manifest["completed_questions"].append(task["id"])
        write_json(manifest_path, manifest)
        write_summary(out, tasks, selected_ids)
        print("QUESTION_DONE", task["id"], "code", output.get("assigned_code"), "status", output.get("coding_status"),
            "calls", state["calls"], "errors", state["errors"], flush=True)
        if state["calls"] and state["calls"] == state["errors"]:
            manifest["status"] = "blocked_model_transport"
            write_json(manifest_path, manifest)
            print("STOPPED_ALL_MODEL_CALLS_FAILED", task["id"], flush=True)
            return 3

    manifest.update({"status": "completed", "completed_at": now(), "source_unchanged_after_run": source_hashes() == frozen})
    write_json(manifest_path, manifest)
    rows = write_summary(out, tasks, selected_ids)
    print("RUN_COMPLETED", out, "questions", len(rows), flush=True)
    return 0


def write_summary(out, tasks, selected_ids):
    """summary.json / summary.csv / results.md from the saved workflow.json files."""
    rows = []
    for order, task in enumerate(tasks, 1):
        file = out / case_name(order, task["id"]) / "workflow.json"
        if task["id"] not in selected_ids or not file.exists():
            continue
        result = json.loads(file.read_text())
        stages = result.get("stages", {})
        relevance = stages.get("relevance", {}).get("output", {})
        judges = stages.get("judges", {}).get("output") or []
        rows.append({"order": order, "question_id": task["id"], "question": task["question"],
            "final_code": result.get("assigned_code"), "status": result.get("coding_status", "error"),
            "null_reason": result.get("null_reason"), "review_required": result.get("review_required", False),
            "review_reasons": "; ".join(result.get("review_reasons", [])),
            "judge_codes": "; ".join(str(j.get("assigned_code")) for j in judges if isinstance(j, dict)),
            "relevance_retained": relevance.get("passed_chunks_count"),
            "relevance_candidates": relevance.get("total_chunks_count"),
            "final_answer": result.get("final_answer", ""), "code_explanation": result.get("code_explanation", ""),
            "elapsed_seconds": result.get("elapsed_seconds"), "workflow": str(file.relative_to(out))})
    write_json(out / "summary.json", rows)
    if rows:
        with (out / "summary.csv").open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    lines = ["| # | Question | Code | Status | Judges | Record |", "|---|---|---|---|---|---|"]
    for row in rows:
        code = row["final_code"] if row["final_code"] is not None else "review"
        lines.append(f"| {row['order']} | {row['question_id']} | {code} | {row['status']} | {row['judge_codes']} | [{row['question_id']}]({row['workflow']}) |")
    (out / "results.md").write_text("# Evaluation run\n\nA blank code means review required, never 0.\n\n" + "\n".join(lines) + "\n")
    return rows


if __name__ == "__main__":
    sys.exit(main())
