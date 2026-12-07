"""Merge completed 3+12 Qwen audits; score and price without model calls."""
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
import csv
import html
import json
from pathlib import Path

from score_1022_pdf1_benchmark import (
    ROOT, FULL_BASELINE, RECENT_SEVEN, aggregate_usage, archived_call_ids,
    case_folder, case_usage, digest, normalized, read, score, write,
)

SOURCES = [ROOT / "runs/pdf1_qwen_1022_v6_first3", ROOT / "runs/pdf1_qwen_1022_v6_remaining12"]
OUT = ROOT / "runs/pdf1_qwen_1022_v6_all15_report"
PRICING = {
    "checked_date": "2026-10-23", "model": "qwen3.6-27b", "region": "Singapore / International",
    "input_cny_per_million": "4.49652", "output_cny_per_million": "26.97912",
    "input_usd_per_million": "0.6", "output_usd_per_million": "3.6",
    "cny_source": "https://help.aliyun.com/zh/model-studio/qwen3-6-27b",
    "usd_source": "https://www.alibabacloud.com/help/en/model-studio/model-pricing",
    "note": "List-price estimates in each account currency, not currency conversion or an actual bill. Free quota, discounts and taxes are not applied. Interrupted requests without usage are unknown.",
}


def price(usage, currency):
    return (Decimal(usage["prompt_tokens"]) * Decimal(PRICING[f"input_{currency}_per_million"])
        + Decimal(usage["completion_tokens"]) * Decimal(PRICING[f"output_{currency}_per_million"])) / Decimal(1000000)


def estimate(usage):
    return {currency: str(price(usage, currency)) for currency in ("cny", "usd")}


def verify_calls(folder, skipped):
    starts, ends, largest = set(), set(), 0
    path = folder / "model_calls.jsonl"
    for line in path.read_text().splitlines():
        event = json.loads(line)
        cid = event["call_id"]
        if cid in skipped:
            continue
        if event["event"] == "model_start":
            assert cid not in starts and event["model"] == "qwen3.6-27b"
            starts.add(cid)
        elif event["event"] == "model_end":
            assert cid not in ends
            ends.add(cid)
            usage = event["usage"]
            assert usage["prompt_tokens"] + usage["completion_tokens"] == usage["total_tokens"]
            largest = max(largest, usage["prompt_tokens"])
        elif event["event"] == "model_error":
            raise AssertionError("Unexpected model error in a completed run")
    assert starts == ends
    assert largest <= 256000, "A different pricing tier may apply"
    return {"paired_calls": len(starts), "maximum_request_input_tokens": largest, "all_usage_present": True}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    tasks = read(ROOT / "scripts/pdf4_ordered_tasks.json")
    canonical = [t["id"] for t in tasks]
    manifests = [read(p / "manifest.json") for p in SOURCES]
    assert all(m["status"] == "completed" and m["source_unchanged_after_run"] for m in manifests)
    assert manifests[0]["source_code_sha256"] == manifests[1]["source_code_sha256"]
    assert manifests[0]["settings"] == manifests[1]["settings"]
    assert manifests[0]["pdf_sha256"] == manifests[1]["pdf_sha256"]
    for name, expected in manifests[0]["source_code_sha256"].items():
        assert digest(ROOT / name) == expected, name
    selected = [qid for m in manifests for qid in m["question_order"]]
    assert len(selected) == len(set(selected)) == 15 and set(selected) == set(canonical)
    reports = [score(p) for p in SOURCES]
    records, integrity = [], {}
    for source in SOURCES:
        for row in read(source / "comparison_rows.json"):
            workflow = read(Path(row["workflow"]))
            assert workflow["success"] and not workflow.get("error")
            folder = Path(row["workflow"]).parent
            integrity[row["question_id"]] = verify_calls(folder, archived_call_ids(source, folder.name))
            original = {"prompt_tokens": row["previous_prompt_tokens"],
                        "completion_tokens": row["previous_completion_tokens"]}
            current = {"prompt_tokens": row["new_prompt_tokens"], "completion_tokens": row["new_completion_tokens"]}
            records.append({**row, "old_estimated_cny": str(price(original, "cny")),
                "new_estimated_cny": str(price(current, "cny")), "new_estimated_usd": str(price(current, "usd")),
                "review_reasons": workflow.get("review_reasons", []),
                "result_delivery_validation": workflow.get("result_delivery_validation"),
                "workflow_sha256": digest(Path(row["workflow"])),
                "model_audit_sha256": digest(folder / "model_calls.jsonl")})
    records.sort(key=lambda r: r["order"])
    assert [r["question_id"] for r in records] == canonical
    new = aggregate_usage([r["completed_run_usage"] for r in reports])
    old = aggregate_usage([r["previous_full15"]["usage"] for r in reports])
    interrupted = aggregate_usage([r["previous_interrupted_attempt_usage"] for r in reports])
    cumulative = aggregate_usage([r["new_usage_observed"] for r in reports])
    assert new["total_tokens"] + interrupted["total_tokens"] == cumulative["total_tokens"]
    assert sum(r["new_total_tokens"] for r in records) == new["total_tokens"]
    assert sum(r["paired_calls"] for r in integrity.values()) == new["model_step_calls"]
    assert not new["unterminated_model_calls"] and not new["completed_calls_missing_usage"]
    recent_ids = read(RECENT_SEVEN / "manifest.json")["question_order"]
    recent_rows = [r for r in records if r["question_id"] in recent_ids]
    summary = {
        "status": "completed", "generated_at": datetime.now(timezone.utc).isoformat(),
        "model": "qwen3.6-27b", "evidence_version": manifests[0]["version"],
        "merged_source_runs": [str(p) for p in SOURCES],
        "standards": {"workbook_sha256": read(SOURCES[0] / "standard_answers.json")["source_workbook_sha256"],
                      "gold_not_supplied_to_model": True},
        "question_count": 15, "correct": sum(r["new_correct"] for r in records),
        "accuracy": sum(r["new_correct"] for r in records) / 15,
        "unanswered_ids": [r["question_id"] for r in records if r["new_code"] is None],
        "review_required_count": sum(bool(r["new_review_required"]) for r in records),
        "scoring": "Published codes only. 0/NA/NE equivalent; an unanswered code is incorrect, never treated as zero.",
        "completed_run_usage": new, "completed_run_estimated_cost": estimate(new),
        "baseline": {"run": str(FULL_BASELINE), "version": read(FULL_BASELINE / "manifest.json")["version"],
            "correct": sum(r["previous_full15_correct"] for r in records),
            "accuracy": sum(r["previous_full15_correct"] for r in records) / 15,
            "usage": old, "estimated_cost_at_same_prices": estimate(old)},
        "total_token_reduction": old["total_tokens"] - new["total_tokens"],
        "total_token_reduction_percent": round(100 * (1 - new["total_tokens"] / old["total_tokens"]), 2),
        "estimated_cost_reduction_cny": str(price(old, "cny") - price(new, "cny")),
        "estimated_cost_reduction_percent": str(100 * (1 - price(new, "cny") / price(old, "cny"))),
        "interrupted_attempt": {"usage": interrupted, "estimated_known_cost": estimate(interrupted)},
        "actual_cumulative_known": {"usage": cumulative, "estimated_known_cost": estimate(cumulative),
            "unknown_usage_requests": cumulative["unterminated_model_calls"]},
        "recent7_same_questions_only": {"source_run": str(RECENT_SEVEN), "count": len(recent_rows),
            "old_correct": sum(r["latest7_code"] == r["standard"] for r in recent_rows),
            "new_correct": sum(r["new_correct"] for r in recent_rows),
            "old_usage": aggregate_usage([r["recent7_matched_only"]["previous_usage"] for r in reports]),
            "new_usage": aggregate_usage([r["recent7_matched_only"]["new_usage"] for r in reports])},
        "pricing": PRICING, "call_integrity": integrity,
        "notes": ["The 3+12 runs use identical inference code, model settings, PDF and question/codebook text. No inference is performed by this report generator.",
            "The primary baseline is the last complete 15-question 1019-v9 run. The newer seven-question 1019-v11 rerun is shown only on its matching questions, not mixed into a 15-question baseline.",
            "14 matching codes include codes with review flags. Accuracy is code agreement, not a claim that every citation/scope check passed.",
            "Comparable totals exclude the separately disclosed cancelled attempt. Cumulative actual observed usage includes it; the interrupted request with no response usage remains unknown, not zero."]}
    write(OUT / "summary.json", summary)
    write(OUT / "comparison_rows.json", records)
    write(OUT / "pricing_snapshot.json", PRICING)
    write(OUT / "questions.json", tasks)
    write(OUT / "standard_answers.json", read(SOURCES[0] / "standard_answers.json"))
    with (OUT / "comparison.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v for k, v in row.items()} for row in records)
    escape = lambda v: html.escape(str(v if v is not None else "未答"))
    money = lambda v: f"{Decimal(v):.2f}"
    metrics = [("正确题数", f"{summary['baseline']['correct']}/15", f"{summary['correct']}/15"),
        ("准确率", f"{summary['baseline']['accuracy']:.2%}", f"{summary['accuracy']:.2%}"),
        ("输入Token", f"{old['prompt_tokens']:,}", f"{new['prompt_tokens']:,}"),
        ("输出Token", f"{old['completion_tokens']:,}", f"{new['completion_tokens']:,}"),
        ("总Token", f"{old['total_tokens']:,}", f"{new['total_tokens']:,}"),
        ("模型调用", old["model_step_calls"], new["model_step_calls"]),
        ("人民币原价估算", "¥" + money(price(old, "cny")), "¥" + money(price(new, "cny"))),
        ("美元原价估算", "$" + money(price(old, "usd")), "$" + money(price(new, "usd")))]
    metric_rows = "".join("<tr>" + "".join(f"<td>{escape(v)}</td>" for v in row) + "</tr>" for row in metrics)
    rows = []
    for r in records:
        values = (r["question_id"], r["standard"], r["previous_full15_code"], r["new_code"],
            "正确" if r["new_correct"] else "未答，计错", f"{r['new_total_tokens']:,}",
            "¥" + money(r["new_estimated_cny"]), "待复核" if r["new_review_required"] else "已通过")
        details = "<details><summary>题目与待审原因</summary><p>" + escape(r["question"]) + "</p><pre>" + escape("\n".join(r["review_reasons"])) + "</pre></details>"
        rows.append("<tr>" + "".join(f"<td>{escape(v)}</td>" for v in values) + "<td>" + details + "</td></tr>")
    page = "<!doctype html><meta charset='utf-8'><title>1.pdf 全15题：准确率、Token及费用</title><style>body{font:15px system-ui;max-width:1250px;margin:30px auto;padding:0 16px;line-height:1.6}table{border-collapse:collapse;width:100%;margin:20px 0}td,th{border:1px solid #ccc;padding:8px;text-align:left}pre{white-space:pre-wrap;overflow-wrap:anywhere}details{max-width:400px}</style>"
    page += f"<h1>1.pdf：完整15题汇总</h1><p>Qwen3.6-27B，最新1022；前三题与剩余12题无重叠，使用同一版本与设置。</p><p>主准确率{summary['correct']}/15；5.7标准为0，最终未编码，计为未答错误。{summary['review_required_count']}题仍带待复核标记。</p>"
    page += "<table><tr><th>指标</th><th>旧版完整15题（1019-v9）</th><th>最新1022完整15题</th></tr>" + metric_rows + "</table>"
    page += f"<p>完整执行Token减少{summary['total_token_reduction_percent']}%；人民币原价估算减少¥{money(summary['estimated_cost_reduction_cny'])}。免费额度、优惠和税费未计入；人民币与美元为不同价目，并非实时汇率换算。</p>"
    page += f"<p>此前中断尝试另有已知{interrupted['total_tokens']:,} Token，另1个请求未返回用量。累计已知{cumulative['total_tokens']:,} Token，估算至少¥{money(price(cumulative,'cny'))}，再加未知请求的费用。</p>"
    page += "<p><a href='comparison.csv'>下载逐题CSV</a> · <a href='summary.json'>完整汇总JSON</a> · <a href='https://help.aliyun.com/zh/model-studio/qwen3-6-27b'>人民币官方价格</a> · <a href='https://www.alibabacloud.com/help/en/model-studio/model-pricing'>美元官方价格</a></p>"
    page += "<table><tr><th>题号</th><th>标准</th><th>旧版</th><th>新版</th><th>对比</th><th>新版Token</th><th>原价估算</th><th>状态</th><th>详情</th></tr>" + "".join(rows) + "</table>"
    page += "<details><summary>审计、角色调用数和近期7题同题比较</summary><pre>" + escape(json.dumps(summary, ensure_ascii=False, indent=2)) + "</pre></details>"
    (OUT / "comparison.html").write_text(page)
    print(json.dumps({k: summary[k] for k in ("correct", "accuracy", "completed_run_usage", "completed_run_estimated_cost", "total_token_reduction_percent", "review_required_count", "actual_cumulative_known")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
