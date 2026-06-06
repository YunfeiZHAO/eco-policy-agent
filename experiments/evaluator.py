"""
GT-based retrieval evaluator.

Loads experiments/gt.jsonl and, for each treaty's questions
where relevance_chunk is non-empty, queries the pipeline and
checks whether the gold chunk text appears in any retrieved result.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np

if TYPE_CHECKING:
    from schema_to_workforce.rag.pipeline import RAGPipeline


def load_gt(gt_path: str | Path = "experiments/gt.jsonl") -> list[dict]:
    data: list[dict] = []
    with open(gt_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                data.append(json.loads(line))
    return data


def _chunk_hit(relevance_chunk: str, retrieved_contents: list[str]) -> bool:
    needle = relevance_chunk.lower().strip()
    return any(needle in c.lower() for c in retrieved_contents)


def _first_hit_rank(relevance_chunk: str, retrieved_contents: list[str]) -> int | None:
    """Return 1-based rank of first chunk containing the gold text, or None."""
    needle = relevance_chunk.lower().strip()
    for rank, content in enumerate(retrieved_contents, start=1):
        if needle in content.lower():
            return rank
    return None


def evaluate_on_treaty(
    pipeline: RAGPipeline,
    treaty_data: dict,
    top_k: int = 5,
    search_method: str = "hybrid",
) -> dict[str, Any]:
    """Evaluate retrieval quality against GT for one treaty."""
    evaluable = [
        q for q in treaty_data["questions"]
        if q.get("relevance_chunk", "").strip()
    ]

    if not evaluable:
        return {
            "hit_rate": 0.0,
            "mrr": 0.0,
            "mean_latency_ms": 0.0,
            "p95_latency_ms": 0.0,
            "num_evaluated": 0,
            "num_hits": 0,
        }

    hits = 0
    reciprocal_ranks: list[float] = []
    latencies: list[float] = []

    for q in evaluable:
        t0 = time.perf_counter()
        results = pipeline.query(q["question"], top_k=top_k, method=search_method)
        latencies.append((time.perf_counter() - t0) * 1000)

        contents = [r.get("content", "") for r in results]
        chunk = q["relevance_chunk"]

        if _chunk_hit(chunk, contents):
            hits += 1

        rank = _first_hit_rank(chunk, contents)
        reciprocal_ranks.append(1.0 / rank if rank else 0.0)

    return {
        "hit_rate": hits / len(evaluable),
        "mrr": float(np.mean(reciprocal_ranks)),
        "mean_latency_ms": float(np.mean(latencies)),
        "p95_latency_ms": float(np.percentile(latencies, 95)),
        "num_evaluated": len(evaluable),
        "num_hits": hits,
    }


def evaluate_pipeline(
    pipeline: RAGPipeline,
    gt_path: str | Path = "experiments/gt.jsonl",
    top_k: int = 5,
    search_method: str = "hybrid",
    treaty_filter: list[str] | None = None,
) -> dict[str, Any]:
    """
    Evaluate pipeline across all (or filtered) treaties in GT.

    Returns aggregated metrics plus per-treaty breakdown.
    """
    gt = load_gt(gt_path)

    all_hit_rates: list[float] = []
    all_mrrs: list[float] = []
    all_latencies: list[float] = []
    per_treaty: dict[str, dict] = {}

    for treaty_data in gt:
        name = treaty_data["treaty"]
        if treaty_filter and name not in treaty_filter:
            continue

        result = evaluate_on_treaty(pipeline, treaty_data, top_k=top_k, search_method=search_method)
        per_treaty[name] = result

        if result["num_evaluated"] > 0:
            all_hit_rates.append(result["hit_rate"])
            all_mrrs.append(result["mrr"])
            all_latencies.extend([result["mean_latency_ms"]] * result["num_evaluated"])

    if not all_hit_rates:
        return {
            "hit_rate": 0.0, "mrr": 0.0,
            "mean_latency_ms": 0.0, "p95_latency_ms": 0.0,
            "num_treaties": 0, "per_treaty": per_treaty,
        }

    return {
        "hit_rate": float(np.mean(all_hit_rates)),
        "mrr": float(np.mean(all_mrrs)),
        "mean_latency_ms": float(np.mean(all_latencies)),
        "p95_latency_ms": float(np.percentile(all_latencies, 95)),
        "num_treaties": len(all_hit_rates),
        "per_treaty": per_treaty,
    }
