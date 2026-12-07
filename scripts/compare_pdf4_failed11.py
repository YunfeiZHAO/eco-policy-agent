"""Post-run scoring only; gold labels are never passed to the inference runner."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import hashlib
import html
import json
from pathlib import Path
import shutil

from compare_failed26 import GOLD, code, handoff_audit, proposed, score, stage_output

ROOT = Path(__file__).resolve().parents[1]
PREVIOUS = ROOT / "runs/pdf4_pdf5_qwen_20261017_102513"
DEEPSEEK = ROOT.parent / "1013 version/runs/pdf4_pdf5_deepseek_20261016_175251/pdf4"


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalized(value):
    label = code(value)
    return "0" if label == "NA" else label


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def write_csv(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def label(value):
    return "待审/无正式编码" if value == "UNANSWERED" else value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    out = args.run.resolve()
    manifest = read(out / "manifest.json")
    tasks = read(out / "questions.json")
    previous_rows = {row["question_id"]: row for row in read(PREVIOUS / "comparison_30_with_carried.json") if row["pdf"] == "4"}
    selected = read(out / "selection.json")["selected"]
    for path, expected_hash in read(out / "selection_provenance.json")["historical_files_sha256"].items():
        assert sha(Path(path)) == expected_hash, "Historical reference changed: " + path
    expected = [task["id"] for index, task in enumerate(tasks) if normalized(previous_rows[task["id"]]["qwen_final"]) != normalized(GOLD["4"][index])]
    assert manifest["status"] == "completed", "Scoring requires a completed run"
    assert manifest["source_unchanged_after_run"]
    assert manifest["version"] == "1014-2-evidence-v4-negative-audit"
    assert manifest["question_order"] == [row["question_id"] for row in selected] == expected
    assert len(expected) == 11
    assert manifest["completed_questions"] == expected
    assert manifest["settings"]["global_model"] == "qwen3.6-27b"
    ds_manifest = read(DEEPSEEK / "manifest.json")
    assert manifest["pdf_sha256"] == sha(out / "4.pdf") == ds_manifest["pdf_sha256"]
    assert tasks == read(DEEPSEEK / "questions.json"), "Historical task text differs"
    source_snapshot = out / "source_snapshot"
    for relative, expected_hash in manifest["source_code_sha256"].items():
        source = ROOT / relative
        assert sha(source) == expected_hash, relative
        target = source_snapshot / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        assert sha(target) == expected_hash

    comparison, full, diagnostics = [], [], []
    references, all_events, all_roles = {}, Counter(), Counter()
    for index, task in enumerate(tasks, 1):
        qid = task["id"]
        old_row = previous_rows[qid]
        old_path = Path(old_row["qwen_workflow"])
        previous = read(old_path)
        relative = Path(f"{index:02d}_{qid.replace('.', '_')}") / "workflow.json"
        ds_path = DEEPSEEK / relative
        ds = read(ds_path)
        is_fresh = qid in expected
        current_path = out / relative if is_fresh else old_path
        current = read(current_path)
        references[str(old_path)] = sha(old_path)
        references[str(ds_path)] = sha(ds_path)
        actual = normalized(GOLD["4"][index - 1])
        final = normalized(current.get("assigned_code"))
        suggestion = normalized(proposed(current))
        old_final = normalized(previous.get("assigned_code"))
        ds_final = normalized(ds.get("assigned_code"))
        judges = stage_output(current, "judges")
        row = {
            "order": index, "question_id": qid, "question": task["question"],
            "gold_original": code(GOLD["4"][index - 1]), "gold": actual,
            "qwen_final_original": code(current.get("assigned_code")), "qwen_final": final,
            "qwen_correct": final == actual, "qwen_proposed": suggestion,
            "qwen_proposed_correct": suggestion == actual,
            "previous_qwen_final": old_final, "previous_qwen_proposed": normalized(proposed(previous)),
            "deepseek_final": ds_final, "deepseek_proposed": normalized(proposed(ds)),
            "deepseek_correct": ds_final == actual,
            "qwen_status": current.get("coding_status"), "qwen_review_kind": current.get("review_kind"),
            "qwen_judge_codes": "; ".join(code(j.get("assigned_code")) for j in judges if isinstance(j, dict)),
            "qwen_explanation": current.get("code_explanation", ""),
            "qwen_review_gaps": json.dumps(current.get("review_gaps", []), ensure_ascii=False),
            "qwen_negative_assessment": json.dumps(current.get("negative_assessment"), ensure_ascii=False),
            "origin": "fresh_full_pipeline" if is_fresh else "carried_forward_not_rerun",
            "qwen_workflow": str(current_path), "previous_qwen_workflow": str(old_path),
            "deepseek_workflow": str(ds_path),
        }
        full.append(row)
        if not is_fresh:
            continue
        comparison.append(row)
        events, roles, errors, inputs = Counter(), Counter(), [], {}
        starts, terminals = set(), set()
        longest = 0
        for line in (current_path.parent / "model_calls.jsonl").read_text().splitlines():
            event = json.loads(line)
            events[event["event"]] += 1
            if event["event"] == "model_start":
                assert event["call_id"] not in starts, (qid, "duplicate start")
                starts.add(event["call_id"])
                assert event["model"] == "qwen3.6-27b"
                role, text = event["role"], str(event.get("step_input", ""))
                roles[role] += 1
                longest = max(longest, len(text))
                if role.startswith("Judge Agent") or role == "Result Aggregator":
                    inputs.setdefault(role, text)
            if event["event"] == "model_error":
                errors.append({"role": event["role"], "error": event["error"]})
            if event["event"] in ("model_end", "model_error"):
                assert event["call_id"] not in terminals, (qid, "duplicate completion")
                terminals.add(event["call_id"])
        assert events["model_start"] == events["model_end"] + events["model_error"], qid
        assert starts == terminals, (qid, "unmatched model calls")
        assert events["model_start"], qid
        all_events.update(events)
        all_roles.update(roles)
        rel = stage_output(current, "relevance")
        diagnostics.append({"question_id": qid, "events": dict(events), "roles": dict(roles),
            "max_step_input_characters": longest, "model_errors": errors,
            "handoff": handoff_audit(rel, inputs),
            "stage_statuses": {name: stage.get("status") for name, stage in current.get("stages", {}).items()},
            "negative_assessment": current.get("negative_assessment"),
            "review_gaps": current.get("review_gaps"), "missing_evidence": current.get("missing_evidence"),
            "review_kind": current.get("review_kind"),
            "decision_validation_errors": current.get("decision_validation_errors"),
            "citation_validation_errors": current.get("citation_validation_errors"),
            "relevance_validation_errors": current.get("relevance_validation_errors")})

    metrics = {
        "scoring": "NA and 0 are equivalent. UNANSWERED remains a separate nonmatching outcome in all-item accuracy. Proposed codes are reported separately and never substituted silently.",
        "fresh_11": {field: score(comparison, field) for field in (
            "qwen_final", "qwen_proposed", "previous_qwen_final", "previous_qwen_proposed", "deepseek_final", "deepseek_proposed")},
        "full_15_with_4_carried": {field: score(full, field) for field in ("qwen_final", "qwen_proposed", "previous_qwen_final", "deepseek_final")},
    }
    write_json(out / "comparison_11.json", comparison)
    write_csv(out / "comparison_11.csv", comparison)
    write_json(out / "comparison_15_with_4_carried.json", full)
    write_csv(out / "comparison_15_with_4_carried.csv", full)
    for name, rows in (("answers_11_zh.csv", comparison), ("answers_15_with_4_carried_zh.csv", full)):
        write_csv(out / name, [{
            "题号": row["order"], "维度": row["question_id"], "标准答案": row["gold_original"],
            "Qwen正式编码": label(row["qwen_final"]),
            "Qwen建议编码（含正式编码）": "无建议" if row["qwen_proposed"] == "UNANSWERED" else row["qwen_proposed"],
            "历史DeepSeek正式编码": label(row["deepseek_final"]),
            "上次Qwen正式编码": label(row["previous_qwen_final"]),
            "本次是否重跑": "是" if row["origin"] == "fresh_full_pipeline" else "否，沿用上次",
        } for row in rows])
    write_json(out / "accuracy_metrics.json", metrics)
    write_json(out / "pipeline_diagnostics.json", diagnostics)
    provenance = {"selected_question_ids": expected, "selection_rule": "Previous Qwen formal code differs from gold under NA=0, including null final codes.",
        "gold_not_supplied_to_model": True, "historical_deepseek_not_rerun": True,
        "same_pdf_and_task_text_as_deepseek": True, "source_frozen_and_unchanged": True,
        "events": dict(all_events), "model_roles": dict(all_roles),
        "reference_file_sha256": references, "scoring_script_sha256": sha(Path(__file__)),
        "fresh_count": len(comparison), "carried_count": len(full) - len(comparison)}
    write_json(out / "comparison_verification.json", provenance)
    scripts = out / "analysis_scripts"
    scripts.mkdir(exist_ok=True)
    for source in (Path(__file__), ROOT / "scripts/compare_failed26.py"):
        shutil.copy2(source, scripts / source.name)

    e = lambda value: html.escape(str(value))
    table = []
    for row in comparison:
        qwen = label(row["qwen_final"])
        if row["qwen_final"] == "UNANSWERED" and row["qwen_proposed"] != "UNANSWERED":
            qwen += "（建议" + row["qwen_proposed"] + "）"
        table.append("<tr>" + "".join("<td>" + e(value) + "</td>" for value in (
            row["question_id"], row["gold_original"], qwen, label(row["deepseek_final"]), label(row["previous_qwen_final"]))) + "</tr>")
    report = '<!doctype html><meta charset="utf-8"><title>4.pdf：11道历史错题复测</title><style>body{font-family:sans-serif;margin:32px}td,th{border:1px solid #ccc;padding:8px}table{border-collapse:collapse}</style>'
    report += "<h1>4.pdf：11道历史错题复测</h1><p>NA与0等价；待审不算正确。历史DeepSeek未重跑。4道原已正确题未重跑，仅在15题总览中沿用。</p>"
    report += "<table><tr><th>维度</th><th>标准原值</th><th>最新Qwen</th><th>历史DeepSeek</th><th>上次Qwen正式结果</th></tr>" + "".join(table) + "</table>"
    report += "<h2>准确率与误差</h2><pre>" + e(json.dumps(metrics, ensure_ascii=False, indent=2)) + "</pre>"
    (out / "comparison_report.html").write_text(report)
    print(json.dumps({"run": str(out), "accuracy": metrics, "events": dict(all_events)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
