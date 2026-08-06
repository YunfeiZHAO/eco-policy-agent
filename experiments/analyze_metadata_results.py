"""
Analysis and visualization of metadata optimization experiment results.

Loads MLflow runs and generates insights about the best metadata strategies.

Usage
-----
# Analyze local MLflow runs:
  uv run python experiments/analyze_metadata_results.py

# Analyze remote MLflow server:
  uv run python experiments/analyze_metadata_results.py --mlflow-uri http://localhost:5000

# Export results to CSV:
  uv run python experiments/analyze_metadata_results.py --output results.csv

# Generate comparison report:
  uv run python experiments/analyze_metadata_results.py --report
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import mlflow
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))

EXPERIMENT_NAME = "rag-metadata-optimization"


def load_experiment_runs(experiment_name: str = EXPERIMENT_NAME) -> list[dict]:
    """Load all runs from an MLflow experiment."""
    try:
        experiment = mlflow.get_experiment_by_name(experiment_name)
        if not experiment:
            print(f"Experiment '{experiment_name}' not found.")
            return []

        client = mlflow.MlflowClient()
        runs = client.search_runs(experiment.experiment_id)

        results = []
        for run in runs:
            metrics = run.data.metrics or {}
            params = run.data.params or {}

            results.append({
                "run_id": run.info.run_id,
                "run_name": run.info.run_name,
                "status": run.info.status,
                "metadata_strategy": params.get("strategy", "unknown"),
                "hit_rate": metrics.get("hit_rate", -1.0),
                "mrr": metrics.get("mrr", -1.0),
                "mean_latency_ms": metrics.get("mean_latency_ms", -1.0),
                "p95_latency_ms": metrics.get("p95_latency_ms", -1.0),
                "num_treaties": metrics.get("num_treaties", 0),
                "indexing_time_sec": metrics.get("indexing_time_sec", 0),
                "evaluation_time_sec": metrics.get("evaluation_time_sec", 0),
                "params": params,
                "metrics": metrics,
            })

        return results

    except Exception as e:
        print(f"Error loading experiment: {e}")
        return []


def analyze_results(runs: list[dict]) -> dict[str, Any]:
    """Analyze experiment results and compute statistics."""

    if not runs:
        return {}

    # Filter successful runs
    successful_runs = [r for r in runs if r["hit_rate"] >= 0]

    if not successful_runs:
        return {"error": "No successful runs found"}

    # Sort by hit_rate
    ranked_by_hit_rate = sorted(successful_runs, key=lambda x: x["hit_rate"], reverse=True)
    ranked_by_mrr = sorted(successful_runs, key=lambda x: x["mrr"], reverse=True)
    ranked_by_latency = sorted(successful_runs, key=lambda x: x["mean_latency_ms"])

    # Compute statistics
    hit_rates = [r["hit_rate"] for r in successful_runs]
    mrrs = [r["mrr"] for r in successful_runs]
    latencies = [r["mean_latency_ms"] for r in successful_runs]

    analysis = {
        "total_runs": len(runs),
        "successful_runs": len(successful_runs),
        "failed_runs": len(runs) - len(successful_runs),
        "hit_rate": {
            "mean": float(np.mean(hit_rates)),
            "std": float(np.std(hit_rates)),
            "min": float(np.min(hit_rates)),
            "max": float(np.max(hit_rates)),
        },
        "mrr": {
            "mean": float(np.mean(mrrs)),
            "std": float(np.std(mrrs)),
            "min": float(np.min(mrrs)),
            "max": float(np.max(mrrs)),
        },
        "latency_ms": {
            "mean": float(np.mean(latencies)),
            "std": float(np.std(latencies)),
            "min": float(np.min(latencies)),
            "max": float(np.max(latencies)),
        },
        "best_by_hit_rate": {
            "strategy": ranked_by_hit_rate[0]["metadata_strategy"],
            "hit_rate": ranked_by_hit_rate[0]["hit_rate"],
            "run_id": ranked_by_hit_rate[0]["run_id"],
        },
        "best_by_mrr": {
            "strategy": ranked_by_mrr[0]["metadata_strategy"],
            "mrr": ranked_by_mrr[0]["mrr"],
            "run_id": ranked_by_mrr[0]["run_id"],
        },
        "best_by_latency": {
            "strategy": ranked_by_latency[0]["metadata_strategy"],
            "latency_ms": ranked_by_latency[0]["mean_latency_ms"],
            "run_id": ranked_by_latency[0]["run_id"],
        },
        "ranked_by_hit_rate": [
            {
                "strategy": r["metadata_strategy"],
                "hit_rate": r["hit_rate"],
                "mrr": r["mrr"],
                "latency_ms": r["mean_latency_ms"],
                "run_id": r["run_id"],
            }
            for r in ranked_by_hit_rate
        ],
    }

    return analysis


def print_report(analysis: dict[str, Any]) -> None:
    """Print a formatted analysis report."""

    if not analysis or "error" in analysis:
        print("No analysis data available.")
        return

    print("\n" + "=" * 70)
    print("METADATA OPTIMIZATION EXPERIMENT RESULTS")
    print("=" * 70)

    print(f"\nTotal Runs: {analysis['total_runs']}")
    print(f"Successful: {analysis['successful_runs']}")
    print(f"Failed: {analysis['failed_runs']}")

    print("\n" + "-" * 70)
    print("HIT RATE STATISTICS")
    print("-" * 70)
    hr = analysis["hit_rate"]
    print(f"  Mean:     {hr['mean']:.4f}")
    print(f"  Std Dev:  {hr['std']:.4f}")
    print(f"  Range:    [{hr['min']:.4f}, {hr['max']:.4f}]")

    print("\n" + "-" * 70)
    print("MRR (MEAN RECIPROCAL RANK) STATISTICS")
    print("-" * 70)
    mrr = analysis["mrr"]
    print(f"  Mean:     {mrr['mean']:.4f}")
    print(f"  Std Dev:  {mrr['std']:.4f}")
    print(f"  Range:    [{mrr['min']:.4f}, {mrr['max']:.4f}]")

    print("\n" + "-" * 70)
    print("LATENCY STATISTICS (ms)")
    print("-" * 70)
    lat = analysis["latency_ms"]
    print(f"  Mean:     {lat['mean']:.2f} ms")
    print(f"  Std Dev:  {lat['std']:.2f} ms")
    print(f"  Range:    [{lat['min']:.2f}, {lat['max']:.2f}] ms")

    print("\n" + "-" * 70)
    print("BEST PERFORMERS")
    print("-" * 70)
    print(f"\n✓ Best Hit Rate:")
    best_hr = analysis["best_by_hit_rate"]
    print(f"    Strategy:  {best_hr['strategy']}")
    print(f"    Hit Rate:  {best_hr['hit_rate']:.4f}")
    print(f"    Run ID:    {best_hr['run_id']}")

    print(f"\n✓ Best MRR:")
    best_mrr = analysis["best_by_mrr"]
    print(f"    Strategy:  {best_mrr['strategy']}")
    print(f"    MRR:       {best_mrr['mrr']:.4f}")
    print(f"    Run ID:    {best_mrr['run_id']}")

    print(f"\n✓ Best Latency:")
    best_lat = analysis["best_by_latency"]
    print(f"    Strategy:  {best_lat['strategy']}")
    print(f"    Latency:   {best_lat['latency_ms']:.2f} ms")
    print(f"    Run ID:    {best_lat['run_id']}")

    print("\n" + "-" * 70)
    print("STRATEGY RANKING (by Hit Rate)")
    print("-" * 70)
    for i, run in enumerate(analysis["ranked_by_hit_rate"], 1):
        print(
            f"{i}. {run['strategy']:12} | "
            f"HR: {run['hit_rate']:.4f} | "
            f"MRR: {run['mrr']:.4f} | "
            f"Latency: {run['latency_ms']:.2f}ms"
        )

    print("\n" + "=" * 70 + "\n")


def export_to_csv(runs: list[dict], output_path: str) -> None:
    """Export results to CSV file."""

    if not runs:
        print("No runs to export.")
        return

    import csv

    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "run_id", "run_name", "strategy",
                "hit_rate", "mrr", "mean_latency_ms", "p95_latency_ms",
                "num_treaties", "indexing_time_sec", "evaluation_time_sec", "status"
            ]
        )
        writer.writeheader()

        for run in runs:
            writer.writerow({
                "run_id": run["run_id"],
                "run_name": run["run_name"],
                "strategy": run["metadata_strategy"],
                "hit_rate": run["hit_rate"],
                "mrr": run["mrr"],
                "mean_latency_ms": run["mean_latency_ms"],
                "p95_latency_ms": run["p95_latency_ms"],
                "num_treaties": run["num_treaties"],
                "indexing_time_sec": run["indexing_time_sec"],
                "evaluation_time_sec": run["evaluation_time_sec"],
                "status": run["status"],
            })

    print(f"Results exported to: {output_path}")


def export_to_json(analysis: dict[str, Any], output_path: str) -> None:
    """Export analysis to JSON file."""

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(analysis, f, indent=2)

    print(f"Analysis exported to: {output_path}")


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Analyze metadata optimization experiment results",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    p.add_argument(
        "--mlflow-uri",
        default=None,
        help="MLflow tracking URI"
    )
    p.add_argument(
        "--output",
        default=None,
        help="Export results to CSV file"
    )
    p.add_argument(
        "--json",
        default=None,
        help="Export analysis to JSON file"
    )
    p.add_argument(
        "--report",
        action="store_true",
        help="Print formatted report"
    )

    return p


def main() -> None:
    args = _build_parser().parse_args()

    if args.mlflow_uri:
        mlflow.set_tracking_uri(args.mlflow_uri)

    print("Loading experiment runs...")
    runs = load_experiment_runs()

    if not runs:
        print("No runs found.")
        sys.exit(1)

    print(f"Found {len(runs)} runs.")

    # Always compute analysis
    analysis = analyze_results(runs)

    # Print report if requested
    if args.report:
        print_report(analysis)

    # Export to CSV if requested
    if args.output:
        export_to_csv(runs, args.output)

    # Export to JSON if requested
    if args.json:
        export_to_json(analysis, args.json)

    # If no specific output requested, print report by default
    if not args.output and not args.json:
        print_report(analysis)


if __name__ == "__main__":
    main()
