"""Score published outputs and provider-reported usage; never call a model."""
from collections import Counter
import csv
import gzip
import hashlib
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FULL_BASELINE = ROOT.parent / "runs/pdf1_qwen_1019_source_basis_20261018_224437"
RECENT_SEVEN = ROOT.parent / "runs/pdf1_qwen_1019_v11_failed7_20261019_155814"


def read(path):
    return json.loads(path.read_text())


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalized(value):
    if value is None or not str(value).strip():
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    result = str(value).strip().upper()
    return "0" if result in {"0", "NA", "N/A", "NE"} else result


def case_folder(root, index, qid):
    return root / f"{index:02d}_{qid.replace('.', '_')}"


def case_usage(folder, exclude_call_ids=()):
    totals, roles, events = Counter(), Counter(), Counter()
    missing = 0
    path = folder / "model_calls.jsonl"
    if not path.exists():
        path = path.with_suffix(".jsonl.gz")
    if path.exists():
        opener = gzip.open if path.suffix == ".gz" else open
        with opener(path, "rt") as handle:
            for line in handle:
                row = json.loads(line)
                if row.get("call_id") in exclude_call_ids:
                    continue
                event = row.get("event")
                events[event] += 1
                if event == "model_start":
                    roles[row.get("role", "unknown")] += 1
                if event == "model_end":
                    usage = row.get("usage")
                    if not isinstance(usage, dict) or not all(k in usage for k in ("prompt_tokens", "completion_tokens", "total_tokens")):
                        missing += 1
                        continue
                    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
                        totals[key] += usage[key] or 0
    return {**{k: totals[k] for k in ("prompt_tokens", "completion_tokens", "total_tokens")},
        "model_step_calls": events["model_start"], "model_step_completed": events["model_end"],
        "model_step_errors": events["model_error"], "completed_calls_missing_usage": missing,
        "unterminated_model_calls": max(0, events["model_start"] - events["model_end"] - events["model_error"]),
        "roles": dict(roles)}


def aggregate_usage(items):
    result, roles = Counter(), Counter()
    for item in items:
        roles.update(item["roles"])
        result.update({k: v for k, v in item.items() if k != "roles"})
    return {**dict(result), "roles": dict(roles)}


def archived_call_ids(out, name):
    path = out / "previous_partial_attempts" / name / "model_calls.jsonl"
    if not path.exists():
        return set()
    with path.open() as handle:
        return {row["call_id"] for line in handle if (row := json.loads(line)).get("event") == "model_start"}


def capture_standard(out):
    # The previous audit matched this workbook row to the PDF's exact title.
    # Verify its immutable hashes and numeric cells again before comparing.
    import openpyxl
    standard = read(FULL_BASELINE / "standard_answers.json")
    workbook = Path(standard["source_workbook"])
    assert digest(workbook) == standard["source_workbook_sha256"]
    assert digest(out / "1.pdf") == standard["pdf_sha256"]
    book = openpyxl.load_workbook(workbook, read_only=True, data_only=True)
    sheet = book[standard["sheet"]]
    for answer in standard["answers"]:
        assert sheet.cell(standard["row"], answer["standard_column"]).value == answer["standard"]
    book.close()
    write(out / "standard_answers.json", standard)
    return standard


def score(out):
    manifest = read(out / "manifest.json")
    standard = capture_standard(out)
    tasks = read(out / "questions.json")
    assert tasks == read(FULL_BASELINE / "questions.json")
    selected = set(manifest["question_order"])
    gold = {a["question_id"]: normalized(a["standard"]) for a in standard["answers"]}
    baseline_manifest = read(FULL_BASELINE / "manifest.json")
    recent_manifest = read(RECENT_SEVEN / "manifest.json")
    old_rows, rows = [], []
    new_usage, completed_run_usage, partial_usage = [], [], []
    old_usage, recent_usage, matched_new_usage = [], [], []
    for index, task in enumerate(tasks, 1):
        qid = task["id"]
        if qid not in selected:
            continue
        previous = read(case_folder(FULL_BASELINE, index, qid) / "workflow.json")
        previous_code = normalized(previous.get("assigned_code"))
        old = case_usage(case_folder(FULL_BASELINE, index, qid))
        old_usage.append(old)
        old_rows.append(previous_code == gold[qid])
        folder = case_folder(out, index, qid)
        ran = (folder / "workflow.json").exists()
        current = read(folder / "workflow.json") if ran else {}
        code = normalized(current.get("assigned_code")) if ran else None
        usage = case_usage(folder)
        new_usage.append(usage)
        excluded = archived_call_ids(out, folder.name)
        effective = case_usage(folder, excluded)
        completed_run_usage.append(effective)
        prior_partial = case_usage(out / "previous_partial_attempts" / folder.name)
        partial_usage.append(prior_partial)
        recent = None
        if qid in recent_manifest["question_order"]:
            recent = read(case_folder(RECENT_SEVEN, index, qid) / "workflow.json")
            recent_usage.append(case_usage(case_folder(RECENT_SEVEN, index, qid)))
            if ran:
                matched_new_usage.append(effective)
        rows.append({"order": index, "question_id": qid, "question": task["question"], "standard": gold[qid],
            "previous_full15_code": previous_code, "previous_full15_correct": previous_code == gold[qid],
            "latest7_code": normalized(recent.get("assigned_code")) if recent is not None else None,
            "latest7_included": recent is not None, "new_executed": ran, "new_code": code,
            "new_correct": code == gold[qid] if ran else None,
            "new_status": current.get("coding_status", "not_run"),
            "new_review_required": current.get("review_required") if ran else None,
            "new_basis_status": current.get("basis_validation", {}).get("status"),
            "new_error": current.get("error"), "new_total_tokens": effective["total_tokens"] if ran else None,
            "new_prompt_tokens": effective["prompt_tokens"] if ran else None,
            "new_completion_tokens": effective["completion_tokens"] if ran else None,
            "new_cumulative_known_tokens": usage["total_tokens"],
            "previous_partial_attempt_tokens": prior_partial["total_tokens"],
            "previous_full15_total_tokens": old["total_tokens"],
            "previous_prompt_tokens": old["prompt_tokens"], "previous_completion_tokens": old["completion_tokens"],
            "new_model_step_calls": effective["model_step_calls"] if ran else None,
            "new_roles": effective["roles"] if ran else None,
            "workflow": str(folder / "workflow.json") if ran else None})
    count = sum(r["new_executed"] for r in rows)
    planned = len(rows)
    complete = count == planned
    previous_total, new_total = aggregate_usage(old_usage), aggregate_usage(new_usage)
    effective_total = aggregate_usage(completed_run_usage)
    interrupted_total = aggregate_usage(partial_usage)
    correct = sum(r["new_correct"] is True for r in rows)
    new_recent = [r for r in rows if r["latest7_included"]]
    recent_complete = all(r["new_executed"] for r in new_recent)
    comparison = {"status": "completed" if complete else "incomplete_no_new_accuracy_claim",
        "model": "qwen3.6-27b", "evidence_version": manifest["version"],
        "execution_status": manifest.get("status"), "network_check": read(out / "network_check.json")
            if (out / "network_check.json").exists() else manifest.get("network_check"),
        "gold_not_supplied_to_model": True,
        "scoring": "Published code only; 0/NA/NE equivalent. An executed null code is unanswered and incorrect; unexecuted questions are not scored. Never recover withheld drafts. Legacy empty-as-zero metric is separate.",
        "planned_questions": planned, "completed_questions": count,
        "new_correct": correct if complete else None, "new_accuracy": correct / planned if complete else None,
        "new_unanswered": sum(r["new_executed"] and r["new_code"] is None for r in rows),
        "new_usage_observed": new_total,
        "completed_run_usage": effective_total,
        "previous_interrupted_attempt_usage": interrupted_total,
        "usage_scope": "Comparable totals exclude archived interrupted attempts by call ID. Cumulative observed usage includes them; unknown interrupted requests are not zero.",
        "new_total_tokens_for_selected_questions": effective_total.get("total_tokens", 0) if complete else None,
        "new_total_tokens_for_all15": effective_total.get("total_tokens", 0) if complete and planned == 15 else None,
        "previous_full15": {"run": str(FULL_BASELINE), "version": baseline_manifest["version"],
            "source_run_questions": 15, "compared_questions": planned,
            "correct": sum(old_rows), "accuracy": sum(old_rows) / planned, "usage": previous_total},
        "total_token_reduction_percent": round(100 * (1 - effective_total["total_tokens"] / previous_total["total_tokens"]), 2)
            if complete and not effective_total["completed_calls_missing_usage"] and not effective_total["model_step_errors"]
                and not effective_total["unterminated_model_calls"] else None,
        "recent7_matched_only": {"run": str(RECENT_SEVEN), "version": recent_manifest["version"],
            "question_ids": recent_manifest["question_order"], "previous_correct": sum(normalized(r["latest7_code"]) == r["standard"] for r in new_recent),
            "new_correct": sum(r["new_correct"] is True for r in new_recent) if recent_complete else None,
            "previous_usage": aggregate_usage(recent_usage), "new_usage": aggregate_usage(matched_new_usage) if recent_complete else None},
        "legacy_empty_as_zero_metric": {"previous_correct": sum((r["previous_full15_code"] or "0") == r["standard"] for r in rows),
            "new_correct": sum((r["new_code"] or "0") == r["standard"] for r in rows) if complete else None},
        "notes": ["Only the selected question IDs are scored and metered in both runs. The primary baseline's source contains 15 questions; its totals here cover only the selected subset. The newer seven-question rerun is compared only on overlapping IDs.",
            "Usage is provider-reported prompt/completion tokens from actual model_end events, including all roles and successful retries. Failed requests with no usage cannot be billed exactly from these logs.",
            "Interrupted in-flight calls without a terminal usage event are counted separately. Their tokens are unknown, not zero; cumulative spending is a lower bound and no exact overall-spending savings percentage is claimed.",
            "The savings percentage, when present, compares the completed run only; it is not a claim of overall savings after adding the separately reported interrupted attempt.",
            "Structured tasks bypass Decompose in both audits. No baseline outputs or gold answers enter the inference subprocess."]}
    write(out / "comparison.json", comparison)
    write(out / "comparison_rows.json", rows)
    with (out / "comparison.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    escape = lambda value: html.escape(str(value if value is not None else "—"))
    body = "".join("<tr>" + "".join(f"<td>{escape(value)}</td>" for value in (
        r["question_id"], r["standard"], r["previous_full15_code"], r["latest7_code"] if r["latest7_included"] else "未复跑",
        r["new_code"] if r["new_executed"] else "未运行", r["new_correct"], r["previous_full15_total_tokens"], r["new_total_tokens"])) + "</tr>" for r in rows)
    metrics = [("正确题数", f"{sum(old_rows)}/{planned}", f"{correct}/{planned}" if complete else "未完成"),
        ("输入Token", previous_total["prompt_tokens"], effective_total["prompt_tokens"]),
        ("输出Token", previous_total["completion_tokens"], effective_total["completion_tokens"]),
        ("总Token", previous_total["total_tokens"], effective_total["total_tokens"]),
        ("模型调用", previous_total["model_step_calls"], effective_total["model_step_calls"])]
    summary_table = "<table><tr><th>指标</th><th>旧版同题</th><th>本次完整执行</th></tr>" + "".join(
        "<tr>" + "".join(f"<td>{escape(v)}</td>" for v in row) + "</tr>" for row in metrics) + "</table>"
    (out / "comparison.html").write_text("<!doctype html><meta charset='utf-8'><title>1.pdf 1022 comparison</title>"
        "<style>body{font:15px system-ui;max-width:1100px;margin:32px auto}td,th{border:1px solid #ccc;padding:8px}table{border-collapse:collapse}pre{white-space:pre-wrap}</style>"
        f"<h1>1.pdf：选定{planned}题，最新1022与历史同题对比</h1><p>未运行不计作编码0，也不提供新准确率或节省比例。旧版Token也只统计同样题目。</p>"
        + summary_table + f"<p>此前中断尝试已知消耗：{interrupted_total['total_tokens']} Token；"
        f"未返回用量请求：{interrupted_total['unterminated_model_calls']} 个。包含该尝试的累计已知用量：{new_total['total_tokens']} Token。</p>"
        "<p>下表Token仅统计本次完整执行；中断尝试的已知用量与未知请求数另列在汇总中，未隐去。</p>"
        "<table><tr><th>题号</th><th>标准答案</th><th>旧版同题</th><th>最新7题中重合题</th><th>本次</th><th>正确</th><th>旧版Token</th><th>本次完整执行Token</th></tr>"
        + body + "</table><pre>" + escape(json.dumps(comparison, ensure_ascii=False, indent=2)) + "</pre>")
    return comparison
