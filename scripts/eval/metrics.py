"""Pure scoring functions for DCA evaluation runs (no model calls, no I/O beyond logs).

Metrics follow the paper (section 5): accuracy, Cohen's kappa, quadratic
weighted Cohen's kappa over the ordered codes 0/1/2, Fleiss' kappa across the
three Judges, and provider-reported token and call usage.
"""
from __future__ import annotations

import gzip
import json
from collections import Counter
from pathlib import Path

UNANSWERED = "UNANSWERED"
ORDERED_CODES = ("0", "1", "2")


def normalized(value):
    """Normalize a code for scoring. NA/N/A/NE mean "no provision" (0); blank stays None."""
    if value is None or not str(value).strip():
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    result = str(value).strip().upper()
    return "0" if result in {"0", "NA", "N/A", "NE"} else result


def scored(value):
    """Like ``normalized`` but an unanswered item becomes an explicit category."""
    value = normalized(value)
    return UNANSWERED if value is None else value


def accuracy(gold, predicted):
    pairs = list(zip(gold, predicted, strict=True))
    return sum(g == p for g, p in pairs) / len(pairs) if pairs else None


def _weight(a, b, quadratic):
    if a == b:
        return 1.0
    if quadratic and a in ORDERED_CODES and b in ORDERED_CODES:
        return 1 - (int(a) - int(b)) ** 2 / 4
    return 0.0


def cohen_kappa(gold, predicted, quadratic=False):
    """Cohen's kappa; with ``quadratic`` the agreement weights are w_ij = 1 - (i-j)^2/4.

    Categories outside 0/1/2 (for example UNANSWERED) only agree with themselves.
    Returns None when chance agreement is 1 (kappa undefined).
    """
    pairs = list(zip(gold, predicted, strict=True))
    n = len(pairs)
    if not n:
        return None
    gc, pc = Counter(gold), Counter(predicted)
    labels = set(gc) | set(pc)
    observed = sum(_weight(g, p, quadratic) for g, p in pairs) / n
    expected = sum(gc[a] * pc[b] * _weight(a, b, quadratic) for a in labels for b in labels) / n**2
    return None if expected == 1 else (observed - expected) / (1 - expected)


def fleiss_kappa(ratings):
    """Fleiss' kappa for items each rated by the same number of raters.

    ``ratings`` is a list of per-item lists of category labels. Items with a
    different rater count from the first item are rejected.
    """
    items = [list(r) for r in ratings if r]
    if not items:
        return None
    raters = len(items[0])
    if raters < 2 or any(len(r) != raters for r in items):
        raise ValueError("Fleiss' kappa needs the same number (>=2) of ratings per item")
    n = len(items)
    totals = Counter()
    agreement = 0.0
    for item in items:
        counts = Counter(item)
        totals.update(counts)
        agreement += sum(c * (c - 1) for c in counts.values()) / (raters * (raters - 1))
    p_bar = agreement / n
    p_e = sum((t / (n * raters)) ** 2 for t in totals.values())
    return None if p_e == 1 else (p_bar - p_e) / (1 - p_e)


def summarize(gold, predicted):
    gold, predicted = [scored(g) for g in gold], [scored(p) for p in predicted]
    answered = sum(p != UNANSWERED for p in predicted)
    correct = sum(g == p for g, p in zip(gold, predicted, strict=True))
    return {"total": len(gold), "answered": answered, "unanswered": len(gold) - answered,
        "correct": correct, "accuracy": accuracy(gold, predicted),
        "accuracy_answered_only": correct / answered if answered else None,
        "cohen_kappa": cohen_kappa(gold, predicted),
        "weighted_kappa_quadratic": cohen_kappa(gold, predicted, quadratic=True),
        "gold_counts": dict(Counter(gold)), "prediction_counts": dict(Counter(predicted))}


# ---------------------------------------------------------------- usage

USAGE_KEYS = ("prompt_tokens", "completion_tokens", "total_tokens")


def case_usage(folder, exclude_call_ids=()):
    """Token and call usage from one question folder's model_calls.jsonl(.gz).

    Missing usage is counted separately and never treated as zero tokens.
    """
    folder = Path(folder)
    totals, roles, events = Counter(), Counter(), Counter()
    missing = 0
    path = folder / "model_calls.jsonl"
    if not path.exists():
        path = path.with_suffix(".jsonl.gz")
    if path.exists():
        opener = gzip.open if path.suffix == ".gz" else open
        with opener(path, "rt") as handle:
            for line in handle:
                if not line.strip():
                    continue
                row = json.loads(line)
                if row.get("call_id") in exclude_call_ids:
                    continue
                event = row.get("event")
                events[event] += 1
                if event == "model_start":
                    roles[row.get("role", "unknown")] += 1
                if event == "model_end":
                    usage = row.get("usage")
                    if not isinstance(usage, dict) or not all(k in usage for k in USAGE_KEYS):
                        missing += 1
                        continue
                    for key in USAGE_KEYS:
                        totals[key] += usage[key] or 0
    return {**{k: totals[k] for k in USAGE_KEYS},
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


def archived_call_ids(run_dir, case_name):
    """Call IDs of an interrupted attempt archived under previous_partial_attempts/."""
    path = Path(run_dir) / "previous_partial_attempts" / case_name / "model_calls.jsonl"
    if not path.exists():
        return set()
    with path.open() as handle:
        return {row["call_id"] for line in handle if line.strip()
            and (row := json.loads(line)).get("event") == "model_start"}


def case_folder(run_dir, order, question_id):
    return Path(run_dir) / f"{order:02d}_{question_id.replace('.', '_')}"
