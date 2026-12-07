"""Score completed batches against user-provided standards, outside model inputs."""
import argparse
import collections
import csv
import hashlib
import html
import json
from pathlib import Path

GOLD = {
    "4": [1, 0, 1, 1, "NA", 0, "NA", "NA", "NA", "NA", "NA", "NA", 2, 1, 1],
    "5": [1, 2, 1, 2, "NA", 2, 0, 0, "NA", 0, "NA", 1, 1, 1, 1],
}


def code(value):
    if value is None or str(value).strip() == "":
        return "UNANSWERED"
    return str(value).strip().upper()


def loss(actual, predicted):
    if actual == predicted:
        return 0
    if actual in ("0", "1", "2") and predicted in ("0", "1", "2"):
        return (int(actual) - int(predicted)) ** 2
    return 4


def score(rows, field):
    actual = [r["gold"] for r in rows]
    predicted = [r[field] for r in rows]
    n = len(rows)
    correct = sum(a == p for a, p in zip(actual, predicted))
    answered = sum(p != "UNANSWERED" for p in predicted)
    ac, pc = collections.Counter(actual), collections.Counter(predicted)
    labels = set(actual) | set(predicted)
    chance = sum(ac[k] * pc[k] for k in labels) / n**2
    observed_loss = sum(loss(a, p) for a, p in zip(actual, predicted)) / n
    expected_loss = sum(ac[a] * pc[p] * loss(a, p) for a in labels for p in labels) / n**2
    return {
        "total": n,
        "answered": answered,
        "unanswered": n - answered,
        "correct": correct,
        "incorrect_among_answered": answered - correct,
        "coverage": answered / n,
        "accuracy_all_items": correct / n,
        "accuracy_answered_only": correct / answered if answered else None,
        "unweighted_kappa_all_items": (correct / n - chance) / (1 - chance) if chance != 1 else None,
        "custom_weighted_kappa_all_items": 1 - observed_loss / expected_loss if expected_loss else None,
        "mean_weighted_loss_0_to_4": observed_loss,
        "gold_counts": dict(ac),
        "prediction_counts": dict(pc),
    }


parser = argparse.ArgumentParser()
parser.add_argument("run", type=Path)
args = parser.parse_args()
out = args.run.resolve()
root = Path(__file__).resolve().parents[1]
combined, comparisons = [], []
audit = {"source_root": str(root), "requested_model": "qwen3.6-27b", "pdfs": {}, "result_delivery_version": "1014-2-result-delivery-v2"}
for number in ("4", "5"):
    folder = out / ("pdf" + number)
    manifest = json.loads((folder / "manifest.json").read_text())
    rows = json.loads((folder / "summary.json").read_text())
    assert manifest["status"] == "completed" and len(rows) == 15
    assert manifest["source_unchanged_after_run"]
    assert manifest["settings"]["global_model"] == "qwen3.6-27b"
    for path, digest in manifest["source_code_sha256"].items():
        assert hashlib.sha256((root / path).read_bytes()).hexdigest() == digest
    assert hashlib.sha256((folder / (number + ".pdf")).read_bytes()).hexdigest() == manifest["pdf_sha256"]
    counts, errors = collections.Counter(), []
    for path in sorted(folder.glob("*/model_calls.jsonl")):
        for line in path.read_text().splitlines():
            event = json.loads(line)
            counts[event["event"]] += 1
            if event["event"] == "model_start":
                assert event["model"] == "qwen3.6-27b"
            elif event["event"] == "model_error":
                errors.append({"question_id": event["question_id"], "error": event["error"]})
    assert counts["model_start"] == counts["model_end"] + counts["model_error"]
    audit["pdfs"][number] = {
        "question_count": len(rows), "source_unchanged": True,
        "model_events": dict(counts), "model_errors": errors,
        "started_at": manifest["started_at"], "completed_at": manifest["completed_at"],
    }
    for row in rows:
        actual = code(GOLD[number][row["order"] - 1])
        withheld = row.get("code_withheld") or row.get("basis_status") in {"unsupported", "unverifiable"}
        final = "UNANSWERED" if withheld else code(row["final_code"])
        proposed = "UNANSWERED" if withheld else code(row["model_proposed_code"])
        if proposed == "UNANSWERED":
            proposed = final
        combined.append({"pdf": number, **row})
        comparisons.append({
            "pdf": number, "order": row["order"], "question_id": row["question_id"],
            "question": row["question"], "gold": actual,
            "final_code": final, "final_correct": actual == final,
            "model_proposed_code": proposed, "proposed_correct": actual == proposed,
            "coding_status": row["status"], "explanation": row["code_explanation"],
        })

metrics = {
    "method": {
        "denominator": "All 15 items per agreement, 30 pooled; 0 and NA are valid answers.",
        "unanswered": "Distinct from NA; excluded only from answered-only accuracy.",
        "custom_weighted_kappa": "Numeric squared difference; NA mismatch or unanswered loss 4. Not ordinary 3-category quadratic kappa.",
        "gold_not_supplied_to_model": True,
        "task_scheme_note": "Original task schemes contain 0/1/2 only, without NA. Gold NA is still a valid scored category. UNANSWERED is distinct and never converted to NA.",
    },
    "results": {},
}
for field in ("final_code", "model_proposed_code"):
    metrics["results"][field] = {
        group: score([r for r in comparisons if group == "combined" or r["pdf"] == group], field)
        for group in ("4", "5", "combined")
    }
for name, data in (("combined_summary", combined), ("standard_answer_comparison_all15", comparisons)):
    (out / (name + ".json")).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    with (out / (name + ".csv")).open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(data[0]))
        writer.writeheader()
        writer.writerows(data)
for name, data in (("accuracy_metrics_all15", metrics), ("completion_audit", audit)):
    (out / (name + ".json")).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(metrics, ensure_ascii=False, indent=2))

# Additional audit of the latest context and Result delivery paths.
quality = {"by_pdf": {}}
for number in ("4", "5"):
    folder = out / ("pdf" + number)
    tasks = json.loads((folder / "questions.json").read_text())
    stats = collections.Counter()
    pending_with_other_candidates = []
    longest = {"characters": 0}
    for calls in folder.glob("*/model_calls.jsonl"):
        for line in calls.read_text().splitlines():
            event = json.loads(line)
            if event["event"] == "model_start" and len(str(event.get("step_input", ""))) > longest["characters"]:
                longest = {"characters": len(str(event["step_input"])), "question_id": event["question_id"], "role": event["role"]}
    scheme_gaps = []
    for idx, task in enumerate(tasks):
        expected = code(GOLD[number][idx])
        if expected not in {str(o["code"]) for o in task["coding_scheme"]}:
            scheme_gaps.append({"question_id": task["id"], "gold": expected})
    for path in sorted(folder.glob("*/workflow.json")):
        workflow = json.loads(path.read_text())
        stats["processed"] += 1
        rel = workflow.get("stages", {}).get("relevance", {}).get("output", {})
        individually_sufficient = [c for c in rel.get("chunks", []) if c.get("context_status") == "sufficient" and isinstance(c.get("score"), (int, float)) and c["score"] >= 4]
        if not rel.get("evidence_groups") and rel.get("scope_requests") and individually_sufficient:
            pending_with_other_candidates.append({"question_id": path.parent.name, "individually_sufficient_candidates": len(individually_sufficient), "pending_requests": rel["scope_requests"], "note": "Diagnostic flag: pending context prevented a bundle evaluation despite other individually sufficient candidates; individual scores alone do not prove semantic support."})
        stats["status_" + workflow.get("coding_status", "error")] += 1
        stats["review_" + (workflow.get("review_kind") or "none")] += 1
        result = workflow.get("stages", {}).get("result", {}).get("output", {})
        stats["result_stage_executed"] += str(result.get("result_delivery_version", "")).startswith("1014-2-result-delivery-")
        stats["result_repairs"] += result.get("result_repair_count", 0)
        stats["citation_passed"] += result.get("citation_validation") == "passed"
        stats["delivery_failed"] += result.get("result_delivery_validation") == "failed"
    stats["api_length_errors"] = sum("length" in e["error"].lower() or "245760" in e["error"] for e in audit["pdfs"][number]["model_errors"])
    quality["by_pdf"][number] = {"counts": dict(stats), "gold_values_absent_from_task_scheme": scheme_gaps, "longest_logged_step_input": longest, "pending_context_with_other_sufficient_candidates": pending_with_other_candidates}
(out / "pipeline_quality.json").write_text(json.dumps(quality, ensure_ascii=False, indent=2)+"\n")
esc = lambda value: html.escape(str(value))
page = ['<!doctype html><html lang="zh"><meta charset="utf-8"><title>最新结构：4.pdf / 5.pdf 对照标准答案</title><style>body{font:16px system-ui;max-width:1250px;margin:35px auto;line-height:1.65}table{border-collapse:collapse;width:100%}td,th{border:1px solid #ccc;padding:8px}pre{white-space:pre-wrap}.wrong{background:#fff2ed}</style><h1>最新结构完整运行：30 项对照标准答案</h1><p>Qwen3.6 27B，按需上下文与 Result 自动补交。每份 PDF 全部 15 项计入评分，0 和 NA 是有效标准答案；待审核与 NA 不同。标准答案未输入模型。</p><p>沿用原始任务编码表，它只有 0/1/2，没有 NA 选项。标准 NA 仍计入严格准确率，这一限制单独记录于 pipeline_quality.json。</p><table><tr><th>文件</th><th>正确 / 总题数</th><th>严格准确率</th><th>已给编码</th><th>未答</th><th>自定义加权 κ</th></tr>']
for group in ("4", "5", "combined"):
    m=metrics["results"]["final_code"][group]
    page.append('<tr><td>'+esc(group)+'</td><td>'+str(m["correct"])+'/'+str(m["total"])+'</td><td>'+format(m["accuracy_all_items"],'.2%')+'</td><td>'+str(m["answered"])+'</td><td>'+str(m["unanswered"])+'</td><td>'+format(m["custom_weighted_kappa_all_items"],'.4f')+'</td></tr>')
page.append('</table><p>自定义加权 κ 的误差：数字编码用平方差，NA 错配及未答记 4；它不是把 NA 当作有序数值的普通三分类二次加权 κ。</p><table><tr><th>顺序</th><th>题号</th><th>4.pdf 标准</th><th>4.pdf 结果</th><th>4.pdf 正确</th><th>5.pdf 标准</th><th>5.pdf 结果</th><th>5.pdf 正确</th></tr>')
for idx in range(15):
    a,b=comparisons[idx],comparisons[idx+15]
    page.append('<tr><td>'+str(idx+1)+'</td><td>'+esc(a["question_id"])+'</td>')
    for row in (a,b):
        page.append('<td>'+esc(row["gold"])+'</td><td'+(' class="wrong"' if not row["final_correct"] else '')+'>'+esc(row["final_code"])+'</td><td>'+('✓' if row["final_correct"] else '✗')+'</td>')
    page.append('</tr>')
page.append('</table><p><a href="standard_answer_comparison_all15.csv">逐题对照 CSV</a> · <a href="combined_summary.csv">30 项运行汇总 CSV</a> · <a href="accuracy_metrics_all15.json">准确率与 κ</a> · <a href="pipeline_quality.json">流程故障与编码表限制</a> · <a href="pdf4/audit.html">4.pdf 完整中间流程</a> · <a href="pdf5/audit.html">5.pdf 完整中间流程</a></p></html>')
(out / "standard_answer_review.html").write_text(''.join(page))
print(json.dumps({"pipeline_quality": quality, "review": str(out / "standard_answer_review.html")},ensure_ascii=False,indent=2))
