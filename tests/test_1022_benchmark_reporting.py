"""Provider usage accounting must not turn missing runs or usage into savings."""
import gzip
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("benchmark_reporting", ROOT / "scripts/score_1022_pdf1_benchmark.py")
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
