"""Evaluation metrics: usage accounting never turns missing runs or usage into savings,
and the agreement statistics match the paper's definitions."""
import gzip
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("eval_metrics", ROOT / "scripts/eval/metrics.py")
reporting = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reporting)


def test_unexecuted_question_has_no_model_calls_and_null_is_not_zero(tmp_path):
    usage = reporting.case_usage(tmp_path)
    assert usage["model_step_calls"] == 0 and usage["total_tokens"] == 0
    assert reporting.normalized(None) is None
    assert reporting.normalized("NA") == reporting.normalized("NE") == "0"


def test_counts_all_roles_and_successful_retries_using_reported_usage(tmp_path):
    events = [
        {"event": "model_start", "role": "Relevance Evaluator"},
        {"event": "model_error", "role": "Relevance Evaluator"},
        {"event": "model_start", "role": "Relevance Evaluator"},
        {"event": "model_end", "usage": {"prompt_tokens": 100, "completion_tokens": 10, "total_tokens": 110}},
        {"event": "model_start", "role": "Source Basis Verifier"},
        {"event": "model_end", "usage": {"prompt_tokens": 200, "completion_tokens": 20, "total_tokens": 220}},
    ]
    (tmp_path / "model_calls.jsonl").write_text("\n".join(json.dumps(e) for e in events))
    usage = reporting.case_usage(tmp_path)
    assert usage["total_tokens"] == 330 and usage["model_step_calls"] == 3
    assert usage["model_step_errors"] == 1 and usage["roles"]["Source Basis Verifier"] == 1
    assert usage["completed_calls_missing_usage"] == 0


def test_compressed_historical_usage_and_missing_usage_are_distinguished(tmp_path):
    events = [{"event": "model_end", "usage": None},
              {"event": "model_end", "usage": {"prompt_tokens": 30, "completion_tokens": 4, "total_tokens": 34}}]
    with gzip.open(tmp_path / "model_calls.jsonl.gz", "wt") as handle:
        handle.write("\n".join(json.dumps(e) for e in events))
    usage = reporting.case_usage(tmp_path)
    assert usage["total_tokens"] == 34 and usage["completed_calls_missing_usage"] == 1
    assert usage["model_step_completed"] == 2


def test_role_and_token_aggregation_covers_every_question(tmp_path):
    (tmp_path / "model_calls.jsonl").write_text(json.dumps({"event": "model_start", "role": "Result Aggregator"}) + "\n" +
        json.dumps({"event": "model_end", "usage": {"prompt_tokens": 9, "completion_tokens": 1, "total_tokens": 10}}))
    total = reporting.aggregate_usage([reporting.case_usage(tmp_path), reporting.case_usage(tmp_path)])
    assert total["total_tokens"] == 20 and total["roles"]["Result Aggregator"] == 2


def test_interrupted_attempt_is_separated_without_hiding_its_known_cost(tmp_path):
    name = "01_1_1_1"
    folder = tmp_path / name
    archive = tmp_path / "previous_partial_attempts" / name
    folder.mkdir()
    archive.mkdir(parents=True)
    old = [{"event": "model_start", "call_id": 1, "role": "Judge Agent"},
        {"event": "model_end", "call_id": 1, "usage": {"prompt_tokens": 90, "completion_tokens": 10, "total_tokens": 100}},
        {"event": "model_start", "call_id": 2, "role": "Result Evidence Reader"}]
    fresh = [{"event": "model_start", "call_id": 3, "role": "Result Aggregator"},
        {"event": "model_end", "call_id": 3, "usage": {"prompt_tokens": 170, "completion_tokens": 30, "total_tokens": 200}}]
    (archive / "model_calls.jsonl").write_text("\n".join(json.dumps(e) for e in old))
    (folder / "model_calls.jsonl").write_text("\n".join(json.dumps(e) for e in old + fresh))
    inclusive = reporting.case_usage(folder)
    effective = reporting.case_usage(folder, reporting.archived_call_ids(tmp_path, name))
    interrupted = reporting.case_usage(archive)
    assert inclusive["total_tokens"] == effective["total_tokens"] + interrupted["total_tokens"] == 300
    assert effective["total_tokens"] == 200 and effective["unterminated_model_calls"] == 0
    assert interrupted["unterminated_model_calls"] == inclusive["unterminated_model_calls"] == 1


def test_accuracy_and_kappas_match_hand_computed_values():
    gold = ["0", "1", "2", "1", "0", "2"]
    pred = ["0", "1", "1", "1", "0", "2"]
    assert reporting.accuracy(gold, pred) == 5 / 6
    # p_o = 5/6; marginals gold (2,2,2), pred (2,3,1) -> p_e = (4+6+2)/36 = 1/3
    assert abs(reporting.cohen_kappa(gold, pred) - (5 / 6 - 1 / 3) / (2 / 3)) < 1e-12
    weighted = reporting.cohen_kappa(gold, pred, quadratic=True)
    assert reporting.cohen_kappa(gold, pred) < weighted < 1  # a 1-step miss is partial agreement
    assert reporting.cohen_kappa(gold, gold, quadratic=True) == 1


def test_unanswered_is_its_own_incorrect_category():
    summary = reporting.summarize(["1", "0", "NA"], ["1", None, "NE"])
    assert summary["correct"] == 2 and summary["unanswered"] == 1
    assert summary["accuracy"] == 2 / 3 and summary["accuracy_answered_only"] == 1
    assert summary["prediction_counts"]["UNANSWERED"] == 1


def test_fleiss_kappa_for_three_judges():
    assert reporting.fleiss_kappa([["1", "1", "1"], ["0", "0", "0"], ["2", "2", "2"]]) == 1
    # Paper footnote: P_bar = 1/(6N) * sum n_ic(n_ic - 1) for three raters.
    ratings = [["1", "1", "0"], ["0", "0", "0"]]
    p_bar = ((2 * 1) / 6 + (3 * 2) / 6) / 2
    p_e = (4 / 6) ** 2 + (2 / 6) ** 2
    assert abs(reporting.fleiss_kappa(ratings) - (p_bar - p_e) / (1 - p_e)) < 1e-12


def test_score_cli_on_a_synthetic_run(tmp_path):
    score_spec = importlib.util.spec_from_file_location("eval_score", ROOT / "scripts/eval/score.py")
    score = importlib.util.module_from_spec(score_spec)
    score_spec.loader.exec_module(score)
    run = tmp_path / "run"
    run.mkdir()
    tasks = [{"id": "1.1.1"}, {"id": "1.2.1"}, {"id": "2.1.1"}]
    (run / "questions.json").write_text(json.dumps(tasks))
    (run / "manifest.json").write_text(json.dumps({"question_order": ["1.1.1", "1.2.1", "2.1.1"],
        "settings": {"global_model": "m"}, "status": "completed"}))
    for order, (qid, code) in enumerate((("1.1.1", 1), ("1.2.1", None)), 1):
        folder = run / f"{order:02d}_{qid.replace('.', '_')}"
        folder.mkdir()
        (folder / "workflow.json").write_text(json.dumps({"assigned_code": code, "stages": {"judges": {"output": [
            {"assigned_code": 1}, {"assigned_code": 1}, {"assigned_code": code}]}}}))
        (folder / "model_calls.jsonl").write_text(json.dumps({"event": "model_start", "role": "Judge"}) + "\n"
            + json.dumps({"event": "model_end", "usage": {"prompt_tokens": 5, "completion_tokens": 5, "total_tokens": 10}}))
    gold = tmp_path / "gold.json"
    gold.write_text(json.dumps({"1.1.1": 1, "1.2.1": "NA", "2.1.1": 2}))
    report = score.main(["--run", str(run), "--gold", str(gold), "--output", str(tmp_path / "out")])
    # 2.1.1 never ran: reported but not scored. 1.2.1 ran with no code: unanswered and wrong.
    assert report["planned_questions"] == 3 and report["executed_questions"] == 2
    assert report["overall"]["correct"] == 1 and report["overall"]["unanswered"] == 1
    assert report["usage"]["total_tokens"] == 20 and report["usage"]["model_step_calls"] == 2
    assert report["judge_agreement"]["items"] == 2
    assert (tmp_path / "out" / "scores.csv").exists()
