"""Prepare, resume and score the latest PDF 1 Qwen benchmark, with no gold leakage."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from score_1022_pdf1_benchmark import FULL_BASELINE, score, write


def child(out, flags, question_ids=None):
    command = [sys.executable, str(ROOT / "scripts/run_pdf_qwen_ordered_audit.py"), "--pdf", "1",
        "--source-pdf", str(ROOT.parent.parent / "测试/1.pdf"), "--reuse-index-from", str(FULL_BASELINE),
        "--output", str(out), *flags]
    if question_ids:
        command.extend(["--question-ids", ",".join(question_ids)])
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}
    with (out / "run.log").open("a") as log:
        process = subprocess.Popen(command, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        for line in process.stdout:
            print(line, end="", flush=True)
            log.write(line)
            log.flush()
        return process.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "runs/pdf1_qwen_1022_v6_benchmark")
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--question-ids", help="Comma-separated subset in canonical task order")
    parser.add_argument("--seed-from", type=Path, help="Reuse same-code completed cases and preserve partial-attempt usage")
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    tasks = json.loads((ROOT / "scripts/pdf4_ordered_tasks.json").read_text())
    requested = args.question_ids.split(",") if args.question_ids else [t["id"] for t in tasks]
    assert requested and len(requested) == len(set(requested)) and set(requested) <= {t["id"] for t in tasks}
    selected = [t["id"] for t in tasks if t["id"] in requested]
    print("BENCHMARK_DIRECTORY", out, flush=True)
    manifest_path = out / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
        assert manifest["question_order"] == selected, "Use a separate output directory for another selection"
        if manifest.get("status") == "completed" and len(manifest.get("completed_questions", [])) == len(selected):
            score(out)
            print("ALREADY_COMPLETED_NO_NEW_CALLS", flush=True)
            return 0
    flags = ["--prepare-only"]
    if manifest_path.exists():
        flags.append("--resume")
    result = child(out, flags, selected)
    if result:
        print("PREPARATION_FAILED", result, flush=True)
        return result
    if args.seed_from:
        source = args.seed_from.resolve()
        prior = json.loads((source / "manifest.json").read_text())
        current = json.loads(manifest_path.read_text())
        assert prior["source_code_sha256"] == current["source_code_sha256"], "Seed cases must use identical inference code"
        assert prior["settings"] == current["settings"] and prior["pdf_sha256"] == current["pdf_sha256"]
        seeds = current.get("seeded_cases", [])
        for index, task in enumerate(tasks, 1):
            if task["id"] not in selected:
                continue
            name = f"{index:02d}_{task['id'].replace('.', '_')}"
            src, dst = source / name, out / name
            if src.is_dir() and not dst.exists():
                shutil.copytree(src, dst)
                complete = (dst / "workflow.json").exists()
                if complete and task["id"] not in current["completed_questions"]:
                    current["completed_questions"].append(task["id"])
                if not complete:
                    archive = out / "previous_partial_attempts" / name
                    archive.parent.mkdir(exist_ok=True)
                    shutil.copytree(src, archive)
                seeds.append({"question_id": task["id"], "source": str(src), "completed": complete,
                              "partial_usage_preserved": not complete})
        current["seeded_cases"] = seeds
        write(manifest_path, current)
    # Keep benchmark answers in the scoring process, never in the inference
    # child's task/prompts. Both runs use the same immutable 169-chunk index.
    comparison = score(out)
    shutil.copy2(ROOT / "VERSION_1022_MANIFEST.json", out / "version_manifest_at_run.json")
    if not (out / "source_snapshot/src").exists():
        shutil.copytree(ROOT / "src", out / "source_snapshot/src", ignore=shutil.ignore_patterns("__pycache__"))
    if args.prepare_only:
        print("PREPARED_QUESTIONS_NO_MODEL_CALLS", len(selected), flush=True)
        return 0
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    from schema_to_workforce.utils.provider_registry import get_provider_registry
    provider = get_provider_registry().get_model_provider("qwen3.6-27b")
    host = urlparse(provider.get_base_url()).hostname
    check = {"at": datetime.now(timezone.utc).isoformat(), "model": "qwen3.6-27b", "host": host,
             "configured": bool(provider.get_api_key())}
    try:
        if not check["configured"]:
            raise RuntimeError("Qwen credentials are not configured")
        socket.getaddrinfo(host, 443)
        check["dns"] = "ok"
    except (OSError, RuntimeError) as exc:
        check.update(dns="failed", error_type=type(exc).__name__, errno=getattr(exc, "errno", None))
        write(out / "network_check.json", check)
        manifest = json.loads(manifest_path.read_text())
        manifest.update(status="blocked_network", network_check=check)
        write(manifest_path, manifest)
        comparison = score(out)
        print("BLOCKED_NETWORK_NO_NEW_MODEL_CALLS", json.dumps(check), flush=True)
        print("Historical tokens for the same selected questions:", comparison["previous_full15"]["usage"]["total_tokens"], flush=True)
        return 2
    write(out / "network_check.json", check)
    manifest = json.loads(manifest_path.read_text())
    manifest["network_check"] = check
    write(manifest_path, manifest)
    result = child(out, ["--resume"], selected)
    comparison = score(out)
    print("COMPARISON", json.dumps({k: comparison[k] for k in ("status", "completed_questions", "new_correct",
        "new_accuracy", "new_total_tokens_for_selected_questions", "total_token_reduction_percent")}, ensure_ascii=False), flush=True)
    return result


if __name__ == "__main__":
    raise SystemExit(main())
