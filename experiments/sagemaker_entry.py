"""
SageMaker training entry point — runs a single RAG experiment.

In SageMaker local/hosted mode:
  - Hyperparameters come from /opt/ml/input/config/hyperparameters.json
  - Metrics are written to  /opt/ml/output/metrics.json

Run directly for testing:
  uv run python experiments/sagemaker_entry.py \\
    --embedding-model all-MiniLM-L6-v2 --chunk-size 512 \\
    --pdf-dir data/raw --gt-path experiments/gt.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# SageMaker container paths
_SM_HP_PATH = Path("/opt/ml/input/config/hyperparameters.json")
_SM_OUTPUT = Path("/opt/ml/output")

# Allow imports from project src and this directory
sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))


def _load_hyperparameters() -> dict:
    if _SM_HP_PATH.exists():
        with open(_SM_HP_PATH) as f:
            raw = json.load(f)
        # SageMaker encodes all values as strings
        return {
            "embedding_model":      raw.get("embedding_model", "all-MiniLM-L6-v2"),
            "chunking_strategy":    raw.get("chunking_strategy", "hierarchical"),
            "chunk_size":           int(raw.get("chunk_size", 512)),
            "hybrid_alpha":         float(raw.get("hybrid_alpha", 0.5)),
            "top_k":                int(raw.get("top_k", 5)),
            "search_method":        raw.get("search_method", "hybrid"),
            "pdf_dir":              raw.get("pdf_dir", "data/raw"),
            "gt_path":              raw.get("gt_path", "experiments/gt.jsonl"),
            "db_dir":               raw.get("db_dir", "data/experiments"),
            "mlflow_tracking_uri":  raw.get("mlflow_tracking_uri"),
        }

    # Fallback: parse CLI args (used when testing directly)
    parser = argparse.ArgumentParser()
    parser.add_argument("--embedding-model",    default="all-MiniLM-L6-v2")
    parser.add_argument("--chunking-strategy",  default="hierarchical")
    parser.add_argument("--chunk-size",         type=int, default=512)
    parser.add_argument("--hybrid-alpha",       type=float, default=0.5)
    parser.add_argument("--top-k",              type=int, default=5)
    parser.add_argument("--search-method",      default="hybrid")
    parser.add_argument("--pdf-dir",            default="data/raw")
    parser.add_argument("--gt-path",            default="experiments/gt.jsonl")
    parser.add_argument("--db-dir",             default="data/experiments")
    parser.add_argument("--mlflow-uri",         default=None)
    a = parser.parse_args()
    return {
        "embedding_model":     a.embedding_model,
        "chunking_strategy":   a.chunking_strategy,
        "chunk_size":          a.chunk_size,
        "hybrid_alpha":        a.hybrid_alpha,
        "top_k":               a.top_k,
        "search_method":       a.search_method,
        "pdf_dir":             a.pdf_dir,
        "gt_path":             a.gt_path,
        "db_dir":              a.db_dir,
        "mlflow_tracking_uri": a.mlflow_uri,
    }


def main() -> None:
    import hashlib

    import mlflow

    from schema_to_workforce.rag.chunker import ChunkingStrategy
    from schema_to_workforce.rag.pipeline import RAGPipeline
    from evaluator import evaluate_pipeline

    hp = _load_hyperparameters()
    print(f"Hyperparameters: {hp}\n")

    pdf_paths = sorted(str(p) for p in Path(hp["pdf_dir"]).glob("*.pdf"))
    if not pdf_paths:
        print(f"No PDFs found in {hp['pdf_dir']}")
        sys.exit(1)

    if hp["mlflow_tracking_uri"]:
        mlflow.set_tracking_uri(hp["mlflow_tracking_uri"])

    mlflow.set_experiment("rag-pipeline-sweep")

    # Stable DB path keyed on indexing params
    token = f"{hp['embedding_model']}|{hp['chunking_strategy']}|{hp['chunk_size']}"
    h = hashlib.sha1(token.encode()).hexdigest()[:8]
    safe_model = hp["embedding_model"].replace("/", "_")
    db_name = f"exp_{safe_model}_{hp['chunking_strategy']}_{hp['chunk_size']}_{h}"
    db_path = Path(hp["db_dir"]) / db_name

    strategy = ChunkingStrategy[hp["chunking_strategy"].upper().replace("-", "_")]
    pipeline = RAGPipeline(
        embedding_model=hp["embedding_model"],
        chunking_strategy=strategy,
        chunk_size=hp["chunk_size"],
        hybrid_alpha=hp["hybrid_alpha"],
        vector_db_path=str(db_path),
        collection_name="policy_docs",
    )

    if db_path.exists() and any(db_path.iterdir()):
        print(f"Loading existing DB from {db_path}")
    else:
        db_path.mkdir(parents=True, exist_ok=True)
        print(f"Indexing {len(pdf_paths)} PDF(s) into {db_path}")
        pipeline.index_documents(pdf_paths)

    with mlflow.start_run():
        log_params = {
            k: hp[k]
            for k in ("embedding_model", "chunking_strategy", "chunk_size",
                      "hybrid_alpha", "top_k", "search_method")
        }
        mlflow.log_params(log_params)
        mlflow.log_param("pdf_count", len(pdf_paths))

        metrics = evaluate_pipeline(
            pipeline=pipeline,
            gt_path=hp["gt_path"],
            top_k=hp["top_k"],
            search_method=hp["search_method"],
        )

        mlflow.log_metric("hit_rate",        metrics["hit_rate"])
        mlflow.log_metric("mrr",             metrics["mrr"])
        mlflow.log_metric("mean_latency_ms", metrics["mean_latency_ms"])
        mlflow.log_metric("p95_latency_ms",  metrics["p95_latency_ms"])

        print(f"\nResults: hit_rate={metrics['hit_rate']:.3f}  mrr={metrics['mrr']:.3f}")
        print(f"         latency mean={metrics['mean_latency_ms']:.1f}ms  "
              f"p95={metrics['p95_latency_ms']:.1f}ms")

    # Write metrics to SageMaker output location
    _SM_OUTPUT.mkdir(parents=True, exist_ok=True)
    output_metrics = {k: v for k, v in metrics.items() if k != "per_treaty"}
    with open(_SM_OUTPUT / "metrics.json", "w") as f:
        json.dump(output_metrics, f, indent=2)

    print("\nDone. Metrics written to", _SM_OUTPUT / "metrics.json")


if __name__ == "__main__":
    main()
