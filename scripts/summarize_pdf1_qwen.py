"""Score PDF 1 after inference, using the local standard-answer workbook.

Gold and TAPED columns remain distinct. Neither is sent to the inference runner.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import gzip
import hashlib
import html
import json
from pathlib import Path
import shutil

import openpyxl
from pypdf import PdfReader

from compare_failed26 import code, handoff_audit, proposed, score, stage_output

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def normalized(value):
    value = code(value)
    return "0" if value == "NA" else value


def capture_standard(out):
    """Freeze a verified local benchmark separately from the inference inputs."""
    source = ROOT.parent / "测试/agreement_agent_taped_standard_answers.xlsx"
    pdf = ROOT.parent / "测试/1.pdf"
    title = "AUSTRALIA-SINGAPORE DIGITAL ECONOMY AGREEMENT"
    text = " ".join((PdfReader(pdf).pages[0].extract_text() or "").split())
    assert text == title, text
    workbook = openpyxl.load_workbook(source, read_only=True, data_only=True)
    sheet = workbook["answers_wide"]
    records = list(sheet.iter_rows(values_only=True))
    headers = list(records[0])
    matches = [(index, row) for index, row in enumerate(records[1:], 2)
               if " ".join(str(row[0]).split()) == title]
    assert len(matches) == 1, "The standard row must uniquely match the PDF title"
    row_index, row = matches[0]
    tasks = read(ROOT / "scripts/pdf4_ordered_tasks.json")
    answers = []
    for task in tasks:
        qid = task["id"]
        column = headers.index(qid + " standard answer")
        taped_column = next(i for i, name in enumerate(headers) if str(name).startswith(qid + " taped answer"))
        answers.append({"question_id": qid, "standard": row[column], "standard_column": column + 1,
                        "taped": row[taped_column], "taped_column": taped_column + 1})
    workbook.close()
    value = {"agreement_title": title, "pdf_sha256": sha(pdf),
             "source_workbook": str(source), "source_workbook_sha256": sha(source),
             "sheet": "answers_wide", "row": row_index,
             "scoring_column": "standard answer, not agent answer or taped answer",
             "gold_not_supplied_to_model": True, "answers": answers}
    target = out / "standard_answers.json"
    if target.exists():
        assert read(target) == value, "The benchmark changed since capture"
    else:
        write_json(target, value)
    return value


def label(value):
    return "待审" if value == "UNANSWERED" else value


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--capture-standard", action="store_true")
    args = parser.parse_args()
    out = args.run.resolve()
    benchmark = capture_standard(out)
    if args.capture_standard:
        print(json.dumps(benchmark, ensure_ascii=False, indent=2))
        return
    manifest = read(out / "manifest.json")
    tasks = read(out / "questions.json")
    assert manifest["status"] == "completed" and manifest["source_unchanged_after_run"]
    assert manifest["version"] in {"1014-2-evidence-v4-negative-audit",
                                   "1014-2-evidence-v5-numbered-chapters-code-first",
                                   "1014-2-evidence-v6-compact-input"}
    assert manifest["settings"]["global_model"] == "qwen3.6-27b"
    assert manifest["pdf_sha256"] == benchmark["pdf_sha256"] == sha(out / "1.pdf")
    assert manifest["completed_questions"] == manifest["question_order"] == [t["id"] for t in tasks]
    assert len(tasks) == 15
    prior = read(ROOT / "runs/pdf4_qwen_v4_failed11_20261017/manifest.json")
    same_as_pdf4_v4 = True
    for path, expected in manifest["source_code_sha256"].items():
        source = ROOT / path
        assert sha(source) == expected, path
        target = out / "source_snapshot" / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        assert sha(target) == expected
        if path.startswith(("src/", "frontend/")):
            same_as_pdf4_v4 &= prior["source_code_sha256"].get(path) == expected
            if manifest["version"] == "1014-2-evidence-v4-negative-audit":
                assert prior["source_code_sha256"].get(path) == expected, "Production behavior changed since PDF 4: " + path
    indexing = read(out / "indexing_stats.json")
    assert not indexing["errors"] and indexing["embedded"] == manifest["indexed_chunk_count"]
    assert all(item["complete"] for item in indexing["coverage_checks"])
    rows, diagnostics = [], []
    all_events, all_roles = Counter(), Counter()
    standard = {row["question_id"]: row for row in benchmark["answers"]}
    for index, task in enumerate(tasks, 1):
        qid = task["id"]
        folder = out / f"{index:02d}_{qid.replace('.', '_')}"
        workflow = read(folder / "workflow.json")
        result = stage_output(workflow, "result")
        actual, final = normalized(standard[qid]["standard"]), normalized(workflow.get("assigned_code"))
        suggestion = normalized(proposed(workflow))
        events, roles, inputs, errors = Counter(), Counter(), {}, []
        raw_judge_codes = {}
        starts, terminals = set(), set()
        longest = 0
        calls_path = folder / "model_calls.jsonl"
        calls = calls_path.read_text() if calls_path.exists() else gzip.decompress(
            calls_path.with_suffix(".jsonl.gz").read_bytes()).decode()
        for line in calls.splitlines():
            event = json.loads(line)
            events[event["event"]] += 1
            if event["event"] == "model_start":
                assert event["model"] == "qwen3.6-27b"
                assert event["call_id"] not in starts
                starts.add(event["call_id"])
                role, text = event["role"], str(event.get("step_input", ""))
                roles[role] += 1
                longest = max(longest, len(text))
                if role.startswith("Judge Agent") or role == "Result Aggregator":
                    inputs.setdefault(role, text)
            elif event["event"] in ("model_end", "model_error"):
                assert event["call_id"] not in terminals
                terminals.add(event["call_id"])
                if event["event"] == "model_error":
                    errors.append({"role": event["role"], "error": event["error"]})
                elif event["role"].startswith("Judge Agent"):
                    raw = str(event.get("raw_response", ""))
                    try:
                        parsed_judge = json.loads(raw[raw.find("{"):raw.rfind("}") + 1])
                        raw_judge_codes[event["role"]] = code(parsed_judge.get("assigned_code"))
                    except (ValueError, TypeError):
                        pass
        assert starts == terminals and starts, qid
        all_events.update(events)
        all_roles.update(roles)
        judges = stage_output(workflow, "judges")
        pipeline_error = workflow.get("error")
        review_required = workflow.get("review_required", workflow.get("coding_status") == "needs_review" or final == "UNANSWERED")
        review_kind = workflow.get("review_kind") or ("input_budget"
            if "input budget exceeded" in str(pipeline_error) else "run_error" if pipeline_error else None)
        outcome = ("run_error" if pipeline_error else "needs_review" if final == "UNANSWERED"
                   else "coded_with_review" if review_required else "coded")
        row = {"order": index, "question_id": qid, "question": task["question"],
               "gold_original": code(standard[qid]["standard"]), "gold": actual,
               "qwen_final": final, "qwen_correct": final == actual,
               "qwen_proposed": suggestion, "qwen_proposed_correct": suggestion == actual,
               "taped_reference_only": code(standard[qid]["taped"]),
               "coding_status": workflow.get("coding_status"), "review_kind": review_kind,
               "review_kind_source": "pipeline_error" if pipeline_error and not workflow.get("review_kind") else "workflow",
               "review_required": review_required, "review_reasons": workflow.get("review_reasons", []),
               "code_validated": workflow.get("code_validated", result.get("citation_validation") == "passed"),
               "outcome": outcome, "pipeline_error": pipeline_error or "",
               "judge_codes": "; ".join(code(j.get("assigned_code")) for j in judges if isinstance(j, dict)),
               "raw_judge_codes_unvalidated": "; ".join(raw_judge_codes.get(role, "UNANSWERED") for role in (
                   "Judge Agent (accuracy)", "Judge Agent (compliance)", "Judge Agent (completeness)")),
               "explanation": workflow.get("code_explanation", ""),
               "review_gaps": json.dumps(workflow.get("review_gaps", []), ensure_ascii=False),
               "workflow": str(folder / "workflow.json")}
        rows.append(row)
        attempts = []
        for attempt in result.get("result_delivery_attempts", []):
            raw = str(attempt.get("raw_model_output", ""))
            try:
                parsed = json.loads(raw[raw.find("{"):raw.rfind("}") + 1])
            except (ValueError, TypeError):
                parsed = {}
            attempts.append({"attempt": attempt.get("attempt"), "model_final": parsed.get("final_code", parsed.get("assigned_code")),
                             "proposal": attempt.get("model_proposed_code"), "passed": attempt.get("passed"),
                             "errors": attempt.get("validation_errors", []), "call_error": attempt.get("call_error")})
        diagnostics.append({"question_id": qid, "events": dict(events), "roles": dict(roles),
                            "max_input_characters": longest, "model_errors": errors,
                            "handoff": handoff_audit(stage_output(workflow, "relevance"), inputs),
                            "relevance_rounds": len(list(folder.glob("relevance_round_*_output.json"))),
                            "result_attempts": attempts,
                            "pipeline_error": pipeline_error, "raw_judge_codes_unvalidated": raw_judge_codes,
                            **{field: workflow.get(field) for field in ("review_kind", "review_required", "review_reasons", "code_validated", "review_gaps", "negative_assessment",
                               "citation_validation_errors", "decision_validation_errors", "missing_evidence")}})
    metrics = {"scoring": "Local standard answer column. NA=0. Every published code is scored, including codes flagged for review; a review flag does not erase a code. Unanswered remains a separate nonmatching outcome. Legacy proposals are evaluated separately.",
               "formal": score(rows, "qwen_final"), "with_proposals": score(rows, "qwen_proposed"),
               "review_kinds": dict(Counter(row["review_kind"] for row in rows if row["review_required"])),
               "run_errors": [{"question_id": row["question_id"], "error": row["pipeline_error"]} for row in rows if row["outcome"] == "run_error"]}
    metrics["review_status"] = {"coded_with_review": sum(row["outcome"] == "coded_with_review" for row in rows),
        "coded_without_review": sum(row["outcome"] == "coded" for row in rows),
        "no_code": sum(row["qwen_final"] == "UNANSWERED" for row in rows),
        "code_validated": sum(bool(row["code_validated"]) for row in rows)}
    metrics["by_standard_value"] = {}
    for gold_value in ("0", "1", "2"):
        group = [row for row in rows if row["gold"] == gold_value]
        metrics["by_standard_value"][gold_value] = {
            "total": len(group), "formal_correct": sum(row["qwen_correct"] for row in group),
            "with_proposals_correct": sum(row["qwen_proposed_correct"] for row in group),
            "unanswered": sum(row["qwen_final"] == "UNANSWERED" for row in group)}
    metrics["positive_vs_zero"] = {}
    for name, values in (("positive", {"1", "2"}), ("zero", {"0"})):
        group = [row for row in rows if row["gold"] in values]
        metrics["positive_vs_zero"][name] = {
            "total": len(group), "formal_correct": sum(row["qwen_correct"] for row in group),
            "with_proposals_correct": sum(row["qwen_proposed_correct"] for row in group),
            "unanswered": sum(row["qwen_final"] == "UNANSWERED" for row in group)}
    write_json(out / "comparison_15.json", rows)
    write_csv(out / "comparison_15.csv", rows)
    write_json(out / "accuracy_metrics.json", metrics)
    write_json(out / "pipeline_diagnostics.json", diagnostics)
    chinese = [{"题号": row["order"], "维度": row["question_id"], "标准答案": row["gold_original"],
                "Qwen编码": "运行失败" if row["outcome"] == "run_error" else label(row["qwen_final"]),
                "是否待审": "是" if row["review_required"] else "否",
                "待审原因": "；".join(row["review_reasons"]),
                "Qwen建议编码（含正式编码）": "无汇总建议" if row["qwen_proposed"] == "UNANSWERED" else row["qwen_proposed"],
                "三位Judge编码（未经最终汇总校验）": row["judge_codes"],
                "三位Judge原始编码（未经程序校验）": row["raw_judge_codes_unvalidated"],
                "运行错误": row["pipeline_error"],
                "是否正确（正式编码）": "是" if row["qwen_correct"] else "否",
                "待审类型": row["review_kind"] or "", "解释": row["explanation"]} for row in rows]
    write_csv(out / "answers_15_zh.csv", chinese)
    verification = {"all_15_attempted_fresh_from_retrieval": True, "gold_not_supplied_to_model": True,
                    "source_frozen_and_unchanged": True, "production_same_as_pdf4_v4_run": same_as_pdf4_v4,
                    "evidence_version": manifest["version"],
                    "same_15_questions_as_pdf4": tasks == read(ROOT / "scripts/pdf4_ordered_tasks.json"),
                    "standard_workbook_sha256": benchmark["source_workbook_sha256"],
                    "standard_and_taped_columns_kept_separate": True,
                    "pdf_sha256": manifest["pdf_sha256"], "events": dict(all_events), "model_roles": dict(all_roles),
                    "handoff_passed": sum(d["handoff"]["passed"] for d in diagnostics),
                    "result_model_called_cases": sum(bool(d["roles"].get("Result Aggregator")) for d in diagnostics),
                    "local_input_budget_blocks": [d["question_id"] for d in diagnostics if d["review_kind"] == "input_budget" or "input budget exceeded" in str(d["pipeline_error"])],
                    "indexing_text_coverage_complete": True, "scoring_script_sha256": sha(Path(__file__))}
    resume_path = out / "interruption_and_resume.json"
    if resume_path.exists():
        verification["interruption_and_resume"] = read(resume_path)
        verification["call_counts_scope"] = "Completed canonical case attempts; the interrupted disk-full attempt is preserved separately and is not used for scoring."
    archives = out / "lossless_log_archives.json"
    if archives.exists():
        verification["lossless_log_archives"] = read(archives)
    write_json(out / "verification.json", verification)
    scripts = out / "analysis_scripts"
    scripts.mkdir(exist_ok=True)
    for source in (Path(__file__), ROOT / "scripts/compare_failed26.py"):
        shutil.copy2(source, scripts / source.name)
    e = lambda value: html.escape(str(value))
    table_rows = []
    for row in rows:
        answer = "运行失败" if row["outcome"] == "run_error" else label(row["qwen_final"])
        if row["qwen_final"] != "UNANSWERED" and row["review_required"]:
            answer += "（待审）"
        if row["qwen_final"] == "UNANSWERED" and row["qwen_proposed"] != "UNANSWERED":
            answer += "（建议" + row["qwen_proposed"] + "）"
        table_rows.append("<tr>" + "".join("<td>" + e(value) + "</td>" for value in (
            row["order"], row["question_id"], row["gold_original"], answer, "正确" if row["qwen_correct"] else "未答对")) + "</tr>")
    report = '<!doctype html><meta charset="utf-8"><title>1.pdf Qwen 15维度测试</title><style>body{font-family:sans-serif;margin:32px}td,th{border:1px solid #ccc;padding:8px}table{border-collapse:collapse}</style>'
    report += "<h1>澳大利亚—新加坡数字经济协定：Qwen 15维度测试</h1><p>本地标准答案表 standard answer 列；NA与0等价。有编码就按编码评分，待审单独标注；没有编码才按未回答计分。</p>"
    report += "<table><tr><th>题号</th><th>维度</th><th>标准</th><th>Qwen</th><th>正式结果</th></tr>" + "".join(table_rows) + "</table>"
    report += "<h2>统计</h2><pre>" + e(json.dumps(metrics, ensure_ascii=False, indent=2)) + "</pre>"
    (out / "comparison_report.html").write_text(report)
    print(json.dumps({"metrics": metrics, "verification": verification,
                      "answers": [{k: row[k] for k in ("order", "question_id", "gold", "qwen_final", "qwen_proposed", "review_kind")} for row in rows]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
