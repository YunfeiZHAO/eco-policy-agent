"""
RAG hyperparameter sweep with MLflow tracking.

Usage
-----
# Full grid sweep (local MLflow):
  uv run python experiments/run_experiments.py --pdf-dir data/raw

# Targeted single run:
  uv run python experiments/run_experiments.py --pdf-dir data/raw \\
    --embedding-model all-mpnet-base-v2 --chunk-size 512 --hybrid-alpha 0.5

# SageMaker local mode (requires Docker + `uv add sagemaker`):
  uv run python experiments/run_experiments.py --pdf-dir data/raw --mode sagemaker-local

# Point at a remote MLflow server:
  uv run python experiments/run_experiments.py --pdf-dir data/raw \\
    --mlflow-uri http://localhost:5000

MLflow UI:
  uv run mlflow ui --port 5000
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import sys
from pathlib import Path
from typing import Any

import mlflow

# allow `from evaluator import …` when run as a script
sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from evaluator import evaluate_pipeline

from schema_to_workforce.rag.chunker import ChunkingStrategy
from schema_to_workforce.rag.pipeline import RAGPipeline

EXPERIMENT_NAME = "rag-pipeline-sweep"

# ── Default hyperparameter grid ─────────────────────────────────────────────
# Indexing params: changing these requires a new DB (expensive).
# Query params:   can be varied on the same indexed DB (cheap).
PARAM_GRID: dict[str, list] = {
    # --- indexing ---
    "embedding_model": [
        "all-MiniLM-L6-v2",
        "all-mpnet-base-v2",
        "multi-qa-MiniLM-L6-cos-v1",
    ],
    "chunking_strategy": ["hierarchical", "fixed_size", "semantic"],
    "chunk_size": [256, 512, 1024],
    # --- query-time ---
    "hybrid_alpha": [0.3, 0.5, 0.7],
    "top_k": [5, 10],
    "search_method": ["hybrid", "vector", "bm25"],
}

# Params that require re-indexing when changed
INDEXING_PARAMS = ("embedding_model", "chunking_strategy", "chunk_size")


# ── Helpers ──────────────────────────────────────────────────────────────────

def _db_key(embedding_model: str, chunking_strategy: str, chunk_size: int) -> str:
    token = f"{embedding_model}|{chunking_strategy}|{chunk_size}"
    h = hashlib.sha1(token.encode()).hexdigest()[:8]
    safe_model = embedding_model.replace("/", "_")
    return f"exp_{safe_model}_{chunking_strategy}_{chunk_size}_{h}"


def _to_strategy(name: str) -> ChunkingStrategy:
    return ChunkingStrategy[name.upper().replace("-", "_")]


def _build_or_load_pipeline(
    embedding_model: str,
    chunking_strategy: str,
    chunk_size: int,
    hybrid_alpha: float,
    pdf_paths: list[str],
    db_base_dir: str,
    pipeline_cache: dict,
) -> RAGPipeline:
    cache_key = (embedding_model, chunking_strategy, chunk_size)

    if cache_key in pipeline_cache:
        pipeline: RAGPipeline = pipeline_cache[cache_key]
        pipeline.set_hybrid_alpha(hybrid_alpha)
        return pipeline

    db_path = Path(db_base_dir) / _db_key(embedding_model, chunking_strategy, chunk_size)

    pipeline = RAGPipeline(
        embedding_model=embedding_model,
        chunking_strategy=_to_strategy(chunking_strategy),
        chunk_size=chunk_size,
        hybrid_alpha=hybrid_alpha,
        vector_db_path=str(db_path),
        collection_name="policy_docs",
    )

    if db_path.exists() and any(db_path.iterdir()):
        print(f"    [db] Loading existing DB → {db_path.name}")
    else:
        db_path.mkdir(parents=True, exist_ok=True)
        print(f"    [db] Indexing {len(pdf_paths)} PDF(s) → {db_path.name}")
        pipeline.index_documents(pdf_paths)

    pipeline_cache[cache_key] = pipeline
    return pipeline


# ── Core sweep ────────────────────────────────────────────────────────────────

def sweep(
    pdf_paths: list[str],
    param_grid: dict[str, list],
    gt_path: str = "experiments/gt.jsonl",
    db_base_dir: str = "data/experiments",
    mlflow_tracking_uri: str | None = None,
) -> None:
    if mlflow_tracking_uri:
        mlflow.set_tracking_uri(mlflow_tracking_uri)

    mlflow.set_experiment(EXPERIMENT_NAME)

    keys = list(param_grid.keys())
    combos = list(itertools.product(*[param_grid[k] for k in keys]))
    total = len(combos)
    print(f"Starting sweep: {total} combinations\n")

    pipeline_cache: dict = {}

    for i, values in enumerate(combos, start=1):
        params = dict(zip(keys, values))
        print(f"[{i}/{total}] {params}")

        with mlflow.start_run():
            mlflow.log_params(params)
            mlflow.log_param("pdf_count", len(pdf_paths))

            try:
                pipeline = _build_or_load_pipeline(
                    embedding_model=params["embedding_model"],
                    chunking_strategy=params["chunking_strategy"],
                    chunk_size=params["chunk_size"],
                    hybrid_alpha=params["hybrid_alpha"],
                    pdf_paths=pdf_paths,
                    db_base_dir=db_base_dir,
                    pipeline_cache=pipeline_cache,
                )

                metrics = evaluate_pipeline(
                    pipeline=pipeline,
                    gt_path=gt_path,
                    top_k=params["top_k"],
                    search_method=params["search_method"],
                )

                mlflow.log_metric("hit_rate", metrics["hit_rate"])
                mlflow.log_metric("mrr", metrics["mrr"])
                mlflow.log_metric("mean_latency_ms", metrics["mean_latency_ms"])
                mlflow.log_metric("p95_latency_ms", metrics["p95_latency_ms"])
                mlflow.log_metric("num_treaties", metrics["num_treaties"])

                for treaty, tm in metrics.get("per_treaty", {}).items():
                    safe = treaty[:40].replace(" ", "_").replace("/", "-")
                    mlflow.log_metric(f"hr_{safe}", tm["hit_rate"])

                print(
                    f"    → hit_rate={metrics['hit_rate']:.3f}  "
                    f"mrr={metrics['mrr']:.3f}  "
                    f"latency={metrics['mean_latency_ms']:.1f}ms\n"
                )

            except Exception as exc:
                mlflow.set_tag("error", str(exc)[:500])
                mlflow.log_metric("hit_rate", -1.0)
                print(f"    ERROR: {exc}\n")


# ── SageMaker local-mode launcher ─────────────────────────────────────────────

def _launch_sagemaker_local(pdf_paths: list[str], grid: dict, args: argparse.Namespace) -> None:
    try:
        from sagemaker.estimator import Estimator
    except ImportError:
        print("sagemaker SDK not installed. Run: uv add sagemaker")
        sys.exit(1)

    keys = list(grid.keys())
    combos = list(itertools.product(*[grid[k] for k in keys]))
    print(f"Launching {len(combos)} SageMaker local training job(s)\n")

    for i, values in enumerate(combos, start=1):
        params = dict(zip(keys, values))
        hp = {k: str(v) for k, v in params.items()}
        hp["pdf_dir"] = args.pdf_dir
        hp["gt_path"] = args.gt_path
        hp["db_dir"] = args.db_dir
        if args.mlflow_uri:
            hp["mlflow_tracking_uri"] = args.mlflow_uri

        print(f"[{i}/{len(combos)}] Launching SageMaker local job: {params}")

        estimator = Estimator(
            entry_point="sagemaker_entry.py",
            source_dir=str(Path(__file__).parent),
            instance_type="local",
            instance_count=1,
            hyperparameters=hp,
            # A dummy role is fine for local mode
            role="arn:aws:iam::000000000000:role/local-sagemaker-role",
        )
        estimator.fit()


# ── CLI ───────────────────────────────────────────────────────────────────────

def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="RAG pipeline hyperparameter sweep (MLflow + optional SageMaker local)",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    p.add_argument("--pdf-dir", required=True, help="Directory containing PDF files to index")
    p.add_argument("--gt-path", default="experiments/gt.jsonl", help="Ground-truth JSONL path")
    p.add_argument("--db-dir", default="data/experiments", help="Base directory for experiment DBs")
    p.add_argument("--mlflow-uri", default=None, help="MLflow tracking URI (default: ./mlruns)")
    p.add_argument(
        "--mode", choices=["local", "sagemaker-local"], default="local",
        help="'local' runs directly; 'sagemaker-local' uses Docker via SageMaker SDK",
    )

    # Single-run overrides (each replaces one grid axis with a single value)
    p.add_argument("--embedding-model", default=None)
    p.add_argument("--chunking-strategy", default=None)
    p.add_argument("--chunk-size", type=int, default=None)
    p.add_argument("--hybrid-alpha", type=float, default=None)
    p.add_argument("--top-k", type=int, default=None)
    p.add_argument("--search-method", default=None)
    return p


def main() -> None:
    args = _build_parser().parse_args()

    pdf_dir = Path(args.pdf_dir)
    pdf_paths = sorted(str(p) for p in pdf_dir.glob("*.pdf"))
    if not pdf_paths:
        print(f"No PDFs found in {pdf_dir}. Provide a --pdf-dir with at least one .pdf file.")
        sys.exit(1)
    print(f"Found {len(pdf_paths)} PDF(s): {[Path(p).name for p in pdf_paths]}\n")

    # Narrow the grid when individual overrides are given
    grid = dict(PARAM_GRID)
    overrides: dict[str, Any] = {
        "embedding_model": args.embedding_model,
        "chunking_strategy": args.chunking_strategy,
        "chunk_size": args.chunk_size,
        "hybrid_alpha": args.hybrid_alpha,
        "top_k": args.top_k,
        "search_method": args.search_method,
    }
    for key, val in overrides.items():
        if val is not None:
            grid[key] = [val]

    if args.mode == "sagemaker-local":
        _launch_sagemaker_local(pdf_paths, grid, args)
    else:
        sweep(
            pdf_paths=pdf_paths,
            param_grid=grid,
            gt_path=args.gt_path,
            db_base_dir=args.db_dir,
            mlflow_tracking_uri=args.mlflow_uri,
        )


if __name__ == "__main__":
    main()
