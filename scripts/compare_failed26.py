"""Compare a fresh failed-case rerun with immutable DeepSeek and gold outputs.

This scoring-only script never calls a model or supplies gold to a pipeline.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import hashlib
import html
import json
from pathlib import Path
import shutil


ROOT = Path(__file__).resolve().parents[1]
GOLD = {
    "4": [1, 0, 1, 1, "NA", 0, "NA", "NA", "NA", "NA", "NA", "NA", 2, 1, 1],
    "5": [1, 2, 1, 2, "NA", 2, 0, 0, "NA", 0, "NA", 1, 1, 1, 1],
}


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def code(value):
    return "UNANSWERED" if value is None or str(value).strip() == "" else str(value).strip().upper()


def loss(actual, predicted):
    if actual == predicted:
        return 0
    if actual in ("0", "1", "2") and predicted in ("0", "1", "2"):
        return (int(actual) - int(predicted)) ** 2
    return 4


def score(rows, field):
    n = len(rows)
    actual, predicted = [r["gold"] for r in rows], [r[field] for r in rows]
    ac, pc = Counter(actual), Counter(predicted)
    correct = sum(a == p for a, p in zip(actual, predicted))
    answered = sum(p != "UNANSWERED" for p in predicted)
    chance = sum(ac[a] * pc[a] for a in ac) / n**2
    observed_loss = sum(loss(a, p) for a, p in zip(actual, predicted)) / n
    expected_loss = sum(ac[a] * pc[p] * loss(a, p) for a in ac for p in pc) / n**2
    return {"total": n, "answered": answered, "unanswered": n - answered, "correct": correct,
            "coverage": answered / n, "accuracy_all_items": correct / n,
            "accuracy_answered_only": correct / answered if answered else None,
            "unweighted_kappa_all_items": (correct / n - chance) / (1 - chance) if chance != 1 else None,
            "custom_weighted_kappa_all_items": 1 - observed_loss / expected_loss if expected_loss else None,
            "mean_weighted_loss_0_to_4": observed_loss,
            "gold_counts": dict(ac), "prediction_counts": dict(pc)}


def proposed(workflow):
    if workflow.get("code_withheld") or (workflow.get("basis_validation") or {}).get("status") in {"unsupported", "unverifiable"}:
        return "UNANSWERED"
    value = workflow.get("model_proposed_code")
    return code(workflow.get("assigned_code") if value is None else value)


def stage_output(workflow, name):
    return workflow.get("stages", {}).get(name, {}).get("output", {}) or {}


def handoff_audit(relevance, inputs):
    ids = relevance.get("judge_candidate_ids", [])
    chunks = {c["id"]: c for c in relevance.get("best_chunks", [])}
    marker = "[SEPARATE ARTICLE / UNASSIGNED CONTINUATION; do not merge legal effects]"
    normalize = lambda value: " ".join(str(value).replace(marker, "").split())
    expected_roles = {"Judge Agent (accuracy)", "Judge Agent (compliance)", "Judge Agent (completeness)", "Result Aggregator"}
    checks = {role: {"missing_ids": [cid for cid in ids if cid not in text],
                     "missing_bodies": [cid for cid in ids if cid not in chunks or normalize(chunks[cid].get("content", "")) not in normalize(text)]}
              for role, text in inputs.items()}
    missing_roles = sorted(expected_roles - set(inputs)) if ids else []
    return {"candidate_count": len(ids), "per_role": checks, "missing_roles": missing_roles,
            "body_comparison": "Exact body after whitespace normalization and removal of inserted article boundary annotations.",
            "passed": not missing_roles and all(not c["missing_ids"] and not c["missing_bodies"] for c in checks.values())}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("--failed-from", type=Path, default=ROOT / "runs/pdf4_pdf5_qwen_20261016_212050")
    parser.add_argument("--deepseek", type=Path,
                        default=ROOT.parent / "1013 version/runs/pdf4_pdf5_deepseek_20261016_175251")
    args = parser.parse_args()
    out, seed, deepseek = args.run.resolve(), args.failed_from.resolve(), args.deepseek.resolve()
    tasks = read(ROOT / "scripts/pdf4_ordered_tasks.json")
    comparisons, combined, diagnostics = [], [], []
    audit = {"new_run": str(out), "selection_run": str(seed), "historical_deepseek": str(deepseek),
             "gold_not_supplied_to_model": True, "scoring_script_sha256": digest(Path(__file__)), "pdfs": {}}
    for number, count in (("4", 14), ("5", 12)):
        folder = out / ("pdf" + number)
        manifest = read(folder / "manifest.json")
        assert manifest["status"] == "completed"
        assert manifest["source_unchanged_after_run"]
        assert manifest["settings"]["global_model"] == "qwen3.6-27b"
        assert digest(folder / (number + ".pdf")) == manifest["pdf_sha256"]
        ds_folder = deepseek / ("pdf" + number)
        ds_manifest = read(ds_folder / "manifest.json")
        assert manifest["pdf_sha256"] == ds_manifest["pdf_sha256"], "Different PDF in historical comparison"
        assert read(folder / "questions.json") == read(ds_folder / "questions.json"), "Different task inputs"
        for path, expected_hash in manifest["source_code_sha256"].items():
            assert digest(ROOT / path) == expected_hash, path
        selected = read(folder / "selection.json")
        assert selected["previous_batch"] == str(seed)
        for path, expected_hash in selected["previous_workflows_sha256"].items():
            assert digest(Path(path)) == expected_hash, path
        rows = read(folder / "summary.json")
        assert len(rows) == count
        assert set(manifest["completed_questions"]) == set(manifest["question_order"])
        selected_ids = [task["question_id"] for task in selected["selected"]]
        assert [row["question_id"] for row in rows] == selected_ids == manifest["question_order"]
        events, status_counts, errors, slow_calls = Counter(), Counter(), [], []
        for row in rows:
            index, qid = row["order"], row["question_id"]
            relative = Path(f"pdf{number}") / f"{index:02d}_{qid.replace('.', '_')}" / "workflow.json"
            workflow_path = out / relative
            new, old, ds = read(workflow_path), read(seed / relative), read(deepseek / relative)
            ds_events, ds_roles = Counter(), Counter()
            ds_longest = 0
            with (deepseek / relative.parent / "model_calls.jsonl").open() as handle:
                for line in handle:
                    event = json.loads(line)
                    ds_events[event["event"]] += 1
                    if event["event"] == "model_start":
                        ds_roles[event["role"]] += 1
                        ds_longest = max(ds_longest, len(str(event.get("step_input", ""))))
            assert old.get("assigned_code") is None
            assert tasks[index - 1]["id"] == qid
            actual = code(GOLD[number][index - 1])
            final, suggestion = code(new.get("assigned_code")), proposed(new)
            ds_final, ds_suggestion = code(ds.get("assigned_code")), proposed(ds)
            rel, result = stage_output(new, "relevance"), stage_output(new, "result")
            judges = stage_output(new, "judges")
            calls = workflow_path.parent / "model_calls.jsonl"
            per_events, longest, call_errors, first_inputs = Counter(), {}, [], {}
            for line in calls.read_text().splitlines():
                event = json.loads(line)
                events[event["event"]] += 1
                per_events[event["event"]] += 1
                if event["event"] == "model_start":
                    assert event["model"] == "qwen3.6-27b"
                    if event["role"].startswith("Judge Agent") or event["role"] == "Result Aggregator":
                        first_inputs.setdefault(event["role"], str(event.get("step_input", "")))
                    length = len(str(event.get("step_input", "")))
                    if length > longest.get("characters", -1):
                        longest = {"characters": length, "role": event["role"]}
                if event["event"] == "model_error":
                    error = {"question_id": qid, "role": event["role"], "error": event["error"]}
                    errors.append(error)
                    call_errors.append(error)
                if event["event"] == "model_end" and event.get("elapsed_seconds", 0) >= 180:
                    slow_calls.append({"question_id": qid, "role": event["role"], "seconds": event["elapsed_seconds"]})
            assert per_events["model_start"] == per_events["model_end"] + per_events["model_error"]
            record = {"pdf": number, "order": index, "question_id": qid, "question": row["question"],
                      "gold": actual, "qwen_final": final, "qwen_correct": final == actual,
                      "qwen_proposed": suggestion, "qwen_proposed_correct": suggestion == actual,
                      "deepseek_final": ds_final, "deepseek_correct": ds_final == actual,
                      "deepseek_proposed": ds_suggestion, "deepseek_proposed_correct": ds_suggestion == actual,
                      "qwen_status": new.get("coding_status"), "qwen_review_kind": new.get("review_kind"),
                      "deepseek_status": ds.get("coding_status"),
                      "qwen_judge_codes": "; ".join(code(j.get("assigned_code")) for j in judges if isinstance(j, dict)),
                      "qwen_explanation": new.get("code_explanation", ""),
                      "deepseek_explanation": ds.get("code_explanation", ""),
                      "qwen_workflow": str(relative), "deepseek_workflow": str(deepseek / relative)}
            comparisons.append(record)
            combined.append({"pdf": number, **row})
            status_counts[str(new.get("coding_status"))] += 1
            stage_status = {name: stage.get("status") for name, stage in new.get("stages", {}).items()}
            diagnostics.append({"pdf": number, "question_id": qid, "stage_status": stage_status,
                                "handoff_input_audit": handoff_audit(rel, first_inputs),
                                "historical_deepseek_stage_status": {name: stage.get("status") for name, stage in ds.get("stages", {}).items()},
                                "historical_deepseek_model_events": dict(ds_events),
                                "historical_deepseek_model_roles": dict(ds_roles),
                                "historical_deepseek_longest_step_input_characters": ds_longest,
                                "historical_deepseek_missing_evidence": stage_output(ds, "result").get("missing_evidence"),
                                "model_events": dict(per_events), "model_errors": call_errors,
                                "longest_logged_step_input": longest,
                                "judge_candidate_ids": rel.get("judge_candidate_ids"),
                                "handoff_policy": rel.get("handoff_policy"),
                                "scope_requests": rel.get("scope_requests"),
                                "context_retrieval_outcomes": rel.get("context_retrieval_outcomes"),
                                "citation_validation": result.get("citation_validation"),
                                "result_delivery_validation": result.get("result_delivery_validation"),
                                "result_repair_count": result.get("result_repair_count"),
                                "citation_validation_errors": result.get("citation_validation_errors"),
                                "scope_validation_errors": result.get("scope_validation_errors"),
                                "evidence_group_validation_errors": result.get("evidence_group_validation_errors"),
                                "review_kind": new.get("review_kind"), "missing_evidence": result.get("missing_evidence"),
                                "workflow_sha256": digest(workflow_path),
                                "deepseek_workflow_sha256": digest(deepseek / relative),
                                "seed_workflow_sha256": digest(seed / relative)})
        audit["pdfs"][number] = {"manifest": manifest, "historical_deepseek_manifest": ds_manifest, "model_events": dict(events),
                                 "model_errors": errors, "status_counts": dict(status_counts),
                                 "successful_calls_taking_at_least_180_seconds": slow_calls,
                                 "rate_limit_retry_warnings": (out / ("pdf" + number + ".log")).read_text().count("Rate limit hit")}
    assert len(comparisons) == 26
    metrics = {"method": {
        "selection": "Only the 26 null final codes in saved Qwen run 20261016_212050; 14 from PDF4, 12 from PDF5.",
        "denominator": "All selected cases, including valid 0 and NA; null is UNANSWERED, never NA.",
        "comparison": "Fresh Qwen full pipeline versus historical DeepSeek pipeline; version and model both differ.",
        "proposed": "Model's explicit Result proposal; fall back to formal code only when no separate proposal. Judge votes are separate.",
        "weighted_kappa": "Numeric squared difference; NA mismatch or unanswered loss 4. Custom weighting, not ordinary three-category quadratic kappa.",
        "task_scheme_note": "Unchanged original tasks offer 0/1/2, no NA; gold NA remains a valid scored category.",
        "gold_not_supplied_to_model": True,
    }, "results": {}}
    for field in ("qwen_final", "qwen_proposed", "deepseek_final", "deepseek_proposed"):
        metrics["results"][field] = {group: score([r for r in comparisons if group == "combined" or r["pdf"] == group], field)
                                     for group in ("4", "5", "combined")}
    metrics["gold_category_breakdown"] = {
        category: {"total": sum(r["gold"] == category for r in comparisons),
                   **{field + "_correct": sum(r["gold"] == category and r[field] == category for r in comparisons)
                      for field in metrics["results"]}}
        for category in ("0", "1", "2", "NA")}
    metrics["confusion_matrices"] = {
        field: {category: dict(Counter(r[field] for r in comparisons if r["gold"] == category))
                for category in ("0", "1", "2", "NA")}
        for field in metrics["results"]}
    metrics["paired_outcomes"] = {
        label: [{"pdf": r["pdf"], "question_id": r["question_id"]} for r in comparisons
                if r["qwen_correct"] == qwen_correct and r["deepseek_correct"] == ds_correct]
        for label, qwen_correct, ds_correct in (("both_correct", True, True), ("qwen_only_correct", True, False),
                                               ("deepseek_only_correct", False, True), ("neither_correct", False, False))}
    metrics["pipeline_outcomes"] = {
        "qwen_judge_stages_done": sum(d["stage_status"].get("judges") == "done" for d in diagnostics),
        "qwen_result_stages_done": sum(d["stage_status"].get("result") == "done" for d in diagnostics),
        "deepseek_judge_stages_done": sum(d["historical_deepseek_stage_status"].get("judges") == "done" for d in diagnostics),
        "deepseek_result_stages_marked_done": sum(d["historical_deepseek_stage_status"].get("result") == "done" for d in diagnostics),
        "deepseek_cases_with_actual_judge_calls": sum(any(role.startswith("Judge Agent") for role in d["historical_deepseek_model_roles"]) for d in diagnostics),
        "deepseek_cases_with_actual_result_calls": sum(d["historical_deepseek_model_roles"].get("Result Aggregator", 0) > 0 for d in diagnostics),
        "qwen_candidate_cases": sum(d["handoff_input_audit"]["candidate_count"] > 0 for d in diagnostics),
        "qwen_handoff_failures": [d["pdf"] + ":" + d["question_id"] for d in diagnostics if not d["handoff_input_audit"]["passed"]],
        "qwen_delivery_failed": sum(d["result_delivery_validation"] == "failed" for d in diagnostics),
        "qwen_null_with_result_proposal": sum(r["qwen_final"] == "UNANSWERED" and r["qwen_proposed"] != "UNANSWERED" for r in comparisons),
        "qwen_null_without_result_proposal": sum(r["qwen_final"] == "UNANSWERED" and r["qwen_proposed"] == "UNANSWERED" for r in comparisons),
    }
    # An explicitly separate 30-item view keeps the four earlier completed cases.
    # These four are never represented as fresh calls under the new pipeline.
    by_case = {(r["pdf"], r["order"]): r for r in comparisons}
    all30 = []
    for number in ("4", "5"):
        for index, task in enumerate(tasks, 1):
            relative = Path(f"pdf{number}") / f"{index:02d}_{task['id'].replace('.', '_')}" / "workflow.json"
            fresh = by_case.get((number, index))
            if fresh:
                record = {key: fresh[key] for key in ("pdf", "order", "question_id", "gold", "qwen_final", "qwen_proposed", "deepseek_final", "deepseek_proposed")}
                record.update(qwen_origin="fresh_26_rerun", qwen_workflow=str(out / relative))
            else:
                prior, ds = read(seed / relative), read(deepseek / relative)
                assert prior.get("assigned_code") is not None
                record = {"pdf": number, "order": index, "question_id": task["id"], "gold": code(GOLD[number][index - 1]),
                          "qwen_final": code(prior.get("assigned_code")), "qwen_proposed": proposed(prior),
                          "deepseek_final": code(ds.get("assigned_code")), "deepseek_proposed": proposed(ds),
                          "qwen_origin": "carried_forward_not_rerun", "qwen_workflow": str(seed / relative)}
            all30.append(record)
    assert len(all30) == 30 and sum(r["qwen_origin"] == "carried_forward_not_rerun" for r in all30) == 4
    metrics["carried_forward_30"] = {"note": "26 fresh reruns plus four previously completed Qwen cases, not a fresh 30-case batch.", "results": {}}
    for field in ("qwen_final", "qwen_proposed", "deepseek_final", "deepseek_proposed"):
        metrics["carried_forward_30"]["results"][field] = {
            group: score([r for r in all30 if group == "combined" or r["pdf"] == group], field)
            for group in ("4", "5", "combined")}
    for name, data in (("combined_summary", combined), ("comparison_26", comparisons), ("comparison_30_with_carried", all30)):
        (out / (name + ".json")).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        with (out / (name + ".csv")).open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(data[0]))
            writer.writeheader()
            writer.writerows(data)
    for name, data in (("accuracy_metrics_26", metrics), ("completion_audit_26", audit), ("pipeline_quality_26", diagnostics)):
        (out / (name + ".json")).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    esc = lambda v: html.escape(str(v))
    page = ['<!doctype html><html lang="zh"><meta charset="utf-8"><title>26题重跑对比</title><style>body{font:15px system-ui;max-width:1400px;margin:30px auto;padding:15px;line-height:1.6}table{border-collapse:collapse;width:100%;margin:20px 0}td,th{border:1px solid #ccc;padding:8px}details{margin:12px 0}pre{white-space:pre-wrap}.bad{background:#fff0eb}.ok{background:#edfaee}</style><h1>26 道历史待审核题：最新 Qwen、历史 DeepSeek 与标准答案</h1><p>本次从检索开始完整重跑。标准答案未输入模型；0、NA 均为有效答案，未答另列。比较对象是此前保存的 DeepSeek 输出，两边代码版本不同，因此结果不等于控制变量的模型比较。</p><p>原任务编码表仍只有 0/1/2，没有 NA；NA 标准题依然全部计入严格准确率。</p><table><tr><th>范围</th><th>输出</th><th>正确 / 总数</th><th>准确率</th><th>给出编码</th><th>自定义加权 κ</th></tr>']
    for group in ("4", "5", "combined"):
        for field in metrics["results"]:
            m = metrics["results"][field][group]
            kappa = m["custom_weighted_kappa_all_items"]
            page.append(f'<tr><td>{esc(group)}</td><td>{esc(field)}</td><td>{m["correct"]}/{m["total"]}</td><td>{m["accuracy_all_items"]:.2%}</td><td>{m["answered"]}/{m["total"]}</td><td>{kappa:.4f}</td></tr>')
    page.append('</table><table><tr><th>PDF</th><th>原顺序</th><th>题号</th><th>标准</th><th>Qwen 正式</th><th>Qwen 建议</th><th>DeepSeek 正式</th><th>DeepSeek 建议</th><th>Qwen 状态</th></tr>')
    for r in comparisons:
        page.append(f'<tr><td>{r["pdf"]}</td><td>{r["order"]}</td><td><a href="{r["qwen_workflow"]}">{esc(r["question_id"])}</a></td><td>{r["gold"]}</td>')
        for field in ("qwen_final", "qwen_proposed", "deepseek_final", "deepseek_proposed"):
            value = "未答" if r[field] == "UNANSWERED" else r[field]
            page.append(f'<td class="{"ok" if r[field] == r["gold"] else "bad"}">{esc(value)}</td>')
        page.append(f'<td>{esc(r["qwen_status"])} / {esc(r["qwen_review_kind"])}</td></tr>')
    page.append('</table>')
    page.append('<h2>完整30题汇总（26题本次重跑，4题沿用上次已完成结果）</h2><p>下面的每个协定分母为15；四道沿用题没有在本次重新调用模型，CSV逐行标明结果来源。</p><table><tr><th>范围</th><th>正式结果</th><th>正确 / 总数</th><th>准确率</th><th>给出编码</th></tr>')
    for group in ("4", "5", "combined"):
        for field in ("qwen_final", "deepseek_final"):
            m = metrics["carried_forward_30"]["results"][field][group]
            page.append(f'<tr><td>{group}</td><td>{field}</td><td>{m["correct"]}/{m["total"]}</td><td>{m["accuracy_all_items"]:.2%}</td><td>{m["answered"]}/{m["total"]}</td></tr>')
    page.append('</table><p><a href="comparison_30_with_carried.csv">完整30题对比CSV（含来源标记）</a></p>')
    for r in comparisons:
        page.append(f'<details><summary>{r["pdf"]}.pdf {esc(r["question_id"])} 解释及 Judge 编码</summary><p>{esc(r["question"])}</p><p>Judge：{esc(r["qwen_judge_codes"])}</p><p>Qwen：{esc(r["qwen_explanation"])}</p><p>DeepSeek：{esc(r["deepseek_explanation"])}</p></details>')
    page.append('<p><a href="comparison_26.csv">26题逐项对比CSV</a> · <a href="accuracy_metrics_26.json">准确率与κ</a> · <a href="pipeline_quality_26.json">流程诊断</a> · <a href="pdf4/audit.html">4.pdf中间流程</a> · <a href="pdf5/audit.html">5.pdf中间流程</a></p></html>')
    (out / "comparison_review.html").write_text("".join(page))
    (out / "scoring_reference.json").write_text(json.dumps({"source": "User-provided standards in conversation; used only after inference.",
        "question_order": [t["id"] for t in tasks], "pdf4": GOLD["4"], "pdf5": GOLD["5"]}, ensure_ascii=False, indent=2) + "\n")
    analysis_folder = out / "analysis_scripts"
    analysis_folder.mkdir(exist_ok=True)
    shutil.copy2(__file__, analysis_folder / Path(__file__).name)
    (out / "README.txt").write_text(
        "本次完整重跑此前26道最终编码为空的题：4.pdf 14道、5.pdf 12道。\n"
        "Qwen使用1014-2-evidence-v3-judge-handoff，DeepSeek采用此前1013-evidence-v1历史结果；这不是同版本控制变量模型实验。\n"
        "标准答案未输入模型。0和NA都是有效答案，未答UNANSWERED单列；所有选中题均计入严格准确率分母。\n"
        "原始题目编码表仍只有0/1/2，没有NA选项；未根据标准答案修改任务。\n"
        "comparison_review.html：逐题、准确率、中间流程链接。\ncomparison_26.csv：本次26题、DeepSeek、标准答案、Result建议及Judge编码。\n"
        "comparison_30_with_carried.csv：另加前次4道已完成题，逐行标注沿用/重跑，不能视为全30题本次新跑。\n"
        "accuracy_metrics_26.json：严格准确率、覆盖率、已答准确率、普通及自定义加权kappa；含30题沿用汇总。\n"
        "pipeline_quality_26.json：实际下游输入与相关原文核对、待审核与交付校验原因。\n"
        "completion_audit_26.json：完整模型事件计数、两版manifest、输入文件一致性、慢请求与限流重试次数。\n"
        "source_snapshot：本次实际生产代码、原题、前端提示词及校验值。analysis_scripts：评分程序快照。\n"
        "每题model_calls.jsonl保留完整输入输出。另有一次独立短请求检查接口连通性，不计入26题评分。\n")
    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    print("REVIEW", out / "comparison_review.html")


if __name__ == "__main__":
    main()
