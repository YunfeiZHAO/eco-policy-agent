"""Score finished evaluation runs against a gold standard. Never calls a model.

Usage:
    python scripts/eval/score.py --run runs/pdf4 --gold gold/pdf4.json \
        --run runs/pdf5 --gold gold/pdf5.json [--groups groups.json] [--output DIR]

Each ``--run`` is a directory written by ``scripts/eval/run.py``; it is paired
with the ``--gold`` that follows it. A gold file maps question IDs to codes,
e.g. ``{"1.1.1": 1, "1.2.1": 0, "1.7.1": "NA"}``. ``--groups`` optionally maps
question IDs to a subgroup label (e.g. task type) for per-group metrics.

Only the published ``assigned_code`` is scored. A run question that executed
but published no code counts as unanswered and incorrect; questions that
never ran are reported but excluded from the denominator.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from metrics import (  # noqa: E402
    aggregate_usage,
    archived_call_ids,
    case_folder,
    case_usage,
    fleiss_kappa,
    normalized,
    scored,
    summarize,
)


def read(path):
    return json.loads(Path(path).read_text())


def score_run(run_dir, gold):
    run_dir = Path(run_dir).resolve()
    tasks = read(run_dir / "questions.json")
    manifest = read(run_dir / "manifest.json")
    selected = set(manifest.get("question_order") or [t["id"] for t in tasks])
    rows, usage, judge_ratings = [], [], []
    for order, task in enumerate(tasks, 1):
        qid = task["id"]
        if qid not in selected:
            continue
        if qid not in gold:
            raise SystemExit(f"{run_dir}: no gold code for question {qid}")
        folder = case_folder(run_dir, order, qid)
        workflow_path = folder / "workflow.json"
        executed = workflow_path.exists()
        workflow = read(workflow_path) if executed else {}
        effective = case_usage(folder, archived_call_ids(run_dir, folder.name))
        if executed:
            usage.append(effective)
        judges = workflow.get("stages", {}).get("judges", {}).get("output") or []
        judge_codes = [scored(j.get("assigned_code")) for j in judges if isinstance(j, dict)]
        if executed and judge_codes:
            judge_ratings.append(judge_codes)
        code = normalized(workflow.get("assigned_code")) if executed else None
        rows.append({"run": run_dir.name, "order": order, "question_id": qid,
            "gold": normalized(gold[qid]), "executed": executed, "code": code,
            "correct": (code == normalized(gold[qid])) if executed else None,
            "coding_status": workflow.get("coding_status", "not_run"),
            "null_reason": workflow.get("null_reason"),
            "review_required": workflow.get("review_required") if executed else None,
            "judge_codes": ";".join(judge_codes),
            "prompt_tokens": effective["prompt_tokens"], "completion_tokens": effective["completion_tokens"],
            "total_tokens": effective["total_tokens"], "model_calls": effective["model_step_calls"],
            "error": workflow.get("error")})
    return {"run": str(run_dir), "model": manifest.get("settings", {}).get("global_model"),
        "evidence_version": manifest.get("version"), "status": manifest.get("status"),
        "rows": rows, "usage": aggregate_usage(usage), "judge_ratings": judge_ratings}


def metrics_for(rows):
    executed = [r for r in rows if r["executed"]]
    return summarize([r["gold"] for r in executed], [r["code"] for r in executed])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run", type=Path, action="append", required=True)
    parser.add_argument("--gold", type=Path, action="append", required=True)
    parser.add_argument("--groups", type=Path, help="JSON mapping question_id -> subgroup label")
    parser.add_argument("--output", type=Path, help="Directory for scores.json / scores.csv (default: first run)")
    args = parser.parse_args(argv)
    if len(args.run) != len(args.gold):
        parser.error("Each --run needs exactly one --gold")
    groups = read(args.groups) if args.groups else {}
    runs = [score_run(run, read(gold)) for run, gold in zip(args.run, args.gold, strict=True)]
    rows = [row for run in runs for row in run["rows"]]
    ratings = [r for run in runs for r in run["judge_ratings"]]
    widths = {len(r) for r in ratings}
    report = {
        "scoring": "Published assigned_code only. NA/N/A/NE equal 0. An executed question with no code "
            "is unanswered and incorrect; unexecuted questions are excluded. Weighted kappa uses "
            "w_ij = 1 - (i-j)^2/4 over 0/1/2; other categories agree only with themselves.",
        "planned_questions": len(rows), "executed_questions": sum(r["executed"] for r in rows),
        "overall": metrics_for(rows),
        "per_run": {Path(run["run"]).name: {"model": run["model"], "evidence_version": run["evidence_version"],
            "status": run["status"], **metrics_for(run["rows"]), "usage": run["usage"]} for run in runs},
        "per_group": {label: metrics_for([r for r in rows if groups.get(r["question_id"]) == label])
            for label in sorted(set(groups.values()))},
        "judge_agreement": {"items": len(ratings),
            "fleiss_kappa": fleiss_kappa(ratings) if len(widths) == 1 else None,
            "note": None if len(widths) <= 1 else "Judge counts differ between items; Fleiss' kappa not computed."},
        "usage": aggregate_usage([run["usage"] for run in runs]),
    }
    out = (args.output or args.run[0]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    (out / "scores.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    with (out / "scores.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    overall = report["overall"]
    print(f"accuracy {overall['correct']}/{overall['total']} = {overall['accuracy']}")
    print(f"cohen_kappa {overall['cohen_kappa']}  weighted_kappa {overall['weighted_kappa_quadratic']}")
    print(f"fleiss_kappa(judges) {report['judge_agreement']['fleiss_kappa']}")
    print(f"tokens {report['usage'].get('total_tokens', 0)}  model_calls {report['usage'].get('model_step_calls', 0)}")
    print("WROTE", out / "scores.json")
    return report


if __name__ == "__main__":
    main()
