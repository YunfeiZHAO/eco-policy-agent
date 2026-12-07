"""Run only PDF 1 / 1.1.1 and preserve source audits, provider usage and wall time."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import subprocess
import sys
import time

from score_1022_pdf1_benchmark import case_usage

ROOT = Path(__file__).resolve().parents[1]


def read(path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def now():
    return datetime.now(timezone.utc).isoformat()


def report(out):
    case = out / "01_1_1_1"
    workflow = read(case / "workflow.json", {})
    manifest = read(out / "manifest.json", {})
    events = [json.loads(line) for line in (case / "model_calls.jsonl").read_text().splitlines() if line.strip()] \
        if (case / "model_calls.jsonl").exists() else []
    usage = case_usage(case)
    roles = defaultdict(Counter)
    for event in events:
        item = roles[event.get("role", "unknown")]
        if event["event"] == "model_start":
            item["calls"] += 1
        elif event["event"] == "model_end":
            item["returned"] += 1
            for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
                item[key] += (event.get("usage") or {}).get(key, 0) or 0
            item["summed_call_seconds"] += event.get("elapsed_seconds", 0)
        elif event["event"] == "model_error":
            item["errors"] += 1
    attempts = read(out / "launch_attempts.json", [])
    summary = {"question_id": "1.1.1", "pdf": "1.pdf", "model": "qwen3.6-27b",
        "status": manifest.get("status", "preparation_failed"),
        "workflow_success": workflow.get("success"), "published_code": workflow.get("assigned_code"),
        "review_required": workflow.get("review_required"),
        "known_usage": usage, "roles": {key: dict(value) for key, value in roles.items()},
        "unknown_usage_calls": usage["model_step_calls"] - usage["model_step_completed"] + usage["completed_calls_missing_usage"],
        "workflow_elapsed_seconds": workflow.get("elapsed_seconds"),
        "latest_launch_elapsed_seconds": attempts[-1]["elapsed_seconds"] if attempts else None,
        "cumulative_launch_elapsed_seconds": sum(a["elapsed_seconds"] for a in attempts),
        "stage_elapsed_seconds": {name: value.get("elapsed_seconds") for name, value in workflow.get("stages", {}).items()},
        "network_check": read(out / "network_check.json"),
        "notes": ["Usage comes only from provider-returned model_end events; it is not an estimate.",
            "A blocked/prepared request with no model starts is not a completed coding test.",
            "Workflow time excludes startup/preparation. Launch time includes them. Stage/call durations can overlap and must not be added to infer wall time.",
            "Unknown usage on interrupted/failed calls remains unknown; missing code is never converted to zero."]}
    write(out / "tokens_and_time.json", summary)
    escape = lambda value: html.escape(json.dumps(value, ensure_ascii=False, indent=2))
    page = "<!doctype html><meta charset='utf-8'><title>1024 · 1.pdf · 1.1.1审计</title>"
    page += "<style>body{font:15px system-ui;max-width:1150px;margin:30px auto;padding:0 18px;line-height:1.6}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f5f6f7;padding:12px;max-height:650px;overflow:auto}details{margin:15px 0;border:1px solid #ddd;padding:10px}</style>"
    page += "<h1>1024version · 1.pdf · 1.1.1</h1><p>只运行这一题。没有工作流结果时表示未完成，不能作为编码结果或准确率。</p>"
    links = [("tokens_and_time.json", "Token与计时JSON"), ("manifest.json", "版本与参数"),
        ("launcher.log", "启动日志"), ("network_check.json", "连接检查"),
        ("comparison.html", "标准答案对比"), ("audit.html", "完整阶段报告")]
    page += "<p>" + " · ".join(f"<a href='{name}'>{label}</a>" for name, label in links if (out / name).exists()) + "</p>"
    page += "<h2>用量与时间</h2><pre>" + escape(summary) + "</pre>"
    page += "<details><summary>输入题目与编码选项</summary><pre>" + escape(read(case / "task.json",
        [q for q in read(out / "questions.json", []) if q.get("id") == "1.1.1"])) + "</pre></details>"
    for name in ("retriever", "relevance", "resolver", "judges", "result"):
        page += "<details><summary>" + html.escape(name) + "</summary><pre>" + escape(workflow.get("stages", {}).get(name, "尚未执行")) + "</pre></details>"
    starts = {event["call_id"]: event for event in events if event["event"] == "model_start"}
    ends = {event["call_id"]: event for event in events if event["event"] in {"model_end", "model_error"}}
    for cid, start in sorted(starts.items()):
        role = html.escape(start.get("role", ""))
        page += f"<details><summary>调用{cid} · {role}</summary><pre>"
        page += escape({"request": start, "response": ends.get(cid, "未收到结束记录，用量未知")}) + "</pre></details>"
    (out / "audit_111.html").write_text(page)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "runs/pdf1_qwen_1024_v1_111")
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, str(ROOT / "scripts/run_1024_pdf1_benchmark.py"),
        "--question-ids", "1.1.1", "--output", str(out)]
    started, timer = now(), time.perf_counter()
    with (out / "launcher.log").open("a") as log:
        child = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        for line in child.stdout:
            print(line, end="", flush=True)
            log.write(line)
            log.flush()
        return_code = child.wait()
    attempts = read(out / "launch_attempts.json", [])
    attempts.append({"started_at": started, "ended_at": now(), "return_code": return_code,
        "elapsed_seconds": round(time.perf_counter() - timer, 4)})
    write(out / "launch_attempts.json", attempts)
    summary = report(out)
    print("AUDIT_REPORT", out / "audit_111.html", flush=True)
    print("TOKENS_AND_TIME", json.dumps(summary, ensure_ascii=False), flush=True)
    return return_code


if __name__ == "__main__":
    raise SystemExit(main())
