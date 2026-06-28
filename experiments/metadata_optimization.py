"""
Metadata optimization experiment for RAG pipeline.

Systematically evaluates different metadata extraction and indexing strategies
to find the configuration that maximizes retrieval quality.

Usage
-----
# Basic run (local MLflow):
  uv run python experiments/metadata_optimization.py --pdf-dir data/raw

# With specific metadata strategy:
  uv run python experiments/metadata_optimization.py --pdf-dir data/raw \\
    --metadata-strategy full --section-levels 3

# Point at a remote MLflow server:
  uv run python experiments/metadata_optimization.py --pdf-dir data/raw \\
    --mlflow-uri http://localhost:5000

# MLflow UI:
  uv run mlflow ui --port 5000
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import mlflow
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from evaluator import evaluate_pipeline, load_gt
from schema_to_workforce.rag.chunker import ChunkingStrategy
from schema_to_workforce.rag.pipeline import RAGPipeline
from schema_to_workforce.utils.pdf_parser import PDFParser

logger = logging.getLogger(__name__)

EXPERIMENT_NAME = "rag-metadata-optimization"


@dataclass
class MetadataConfig:
    """Configuration for metadata extraction and indexing."""
    strategy: str  # "minimal", "standard", "full"
    extract_section_titles: bool
    extract_page_numbers: bool
    extract_document_structure: bool
    section_depth: int  # max nesting level to extract
    include_hierarchy: bool
    preserve_formatting: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "strategy": self.strategy,
            "extract_section_titles": self.extract_section_titles,
            "extract_page_numbers": self.extract_page_numbers,
            "extract_document_structure": self.extract_document_structure,
            "section_depth": self.section_depth,
            "include_hierarchy": self.include_hierarchy,
            "preserve_formatting": self.preserve_formatting,
        }

    def to_hash(self) -> str:
        token = json.dumps(self.to_dict(), sort_keys=True)
        return hashlib.sha1(token.encode()).hexdigest()[:8]


# Predefined metadata configurations
METADATA_CONFIGS: dict[str, MetadataConfig] = {
    "minimal": MetadataConfig(
        strategy="minimal",
        extract_section_titles=False,
        extract_page_numbers=False,
        extract_document_structure=False,
        section_depth=0,
        include_hierarchy=False,
        preserve_formatting=False,
    ),
    "standard": MetadataConfig(
        strategy="standard",
        extract_section_titles=True,
        extract_page_numbers=True,
        extract_document_structure=False,
        section_depth=1,
        include_hierarchy=False,
        preserve_formatting=False,
    ),
    "full": MetadataConfig(
        strategy="full",
        extract_section_titles=True,
        extract_page_numbers=True,
        extract_document_structure=True,
        section_depth=3,
        include_hierarchy=True,
        preserve_formatting=True,
    ),
    "hybrid": MetadataConfig(
        strategy="hybrid",
        extract_section_titles=True,
        extract_page_numbers=True,
        extract_document_structure=True,
        section_depth=2,
        include_hierarchy=True,
        preserve_formatting=False,
    ),
}


def _db_key(embedding_model: str, chunking_strategy: str, chunk_size: int,
            metadata_config: MetadataConfig) -> str:
    """Generate unique key for pipeline configuration."""
    config_hash = metadata_config.to_hash()
    token = f"{embedding_model}|{chunking_strategy}|{chunk_size}|{config_hash}"
    h = hashlib.sha1(token.encode()).hexdigest()[:8]
    safe_model = embedding_model.replace("/", "_")
    return f"meta_{safe_model}_{chunking_strategy}_{chunk_size}_{h}"


def _to_strategy(name: str) -> ChunkingStrategy:
    return ChunkingStrategy[name.upper().replace("-", "_")]


def _configure_pdf_parser(metadata_config: MetadataConfig) -> PDFParser:
    """Create PDFParser with metadata config."""
    return PDFParser(
        detect_structure=metadata_config.extract_document_structure,
    )


def _apply_metadata_filtering(
    docs: list[dict],
    metadata_config: MetadataConfig,
) -> list[dict]:
    """Apply metadata extraction strategy to documents."""
    filtered_docs = []

    for doc in docs:
        meta = doc.get("metadata", {})
        filtered_meta = {}

        if metadata_config.extract_page_numbers:
            filtered_meta["page"] = meta.get("page")

        if metadata_config.extract_section_titles:
            filtered_meta["section_title"] = meta.get("section_title")

        if metadata_config.extract_document_structure:
            filtered_meta["structure_level"] = meta.get("structure_level")
            filtered_meta["section_hierarchy"] = meta.get("section_hierarchy", [])

        if metadata_config.include_hierarchy:
            filtered_meta["hierarchy_path"] = "/".join(
                meta.get("section_hierarchy", [])[:metadata_config.section_depth]
            )

        filtered_docs.append({
            **doc,
            "metadata": {
                **filtered_meta,
                "source": meta.get("source"),
            }
        })

    return filtered_docs


def _build_or_load_pipeline(
    embedding_model: str,
    chunking_strategy: str,
    chunk_size: int,
    metadata_config: MetadataConfig,
    hybrid_alpha: float,
    pdf_paths: list[str],
    db_base_dir: str,
    pipeline_cache: dict,
) -> RAGPipeline:
    """Build or load cached pipeline with metadata configuration."""
    cache_key = (embedding_model, chunking_strategy, chunk_size, metadata_config.strategy)

    if cache_key in pipeline_cache:
        pipeline = pipeline_cache[cache_key]
        pipeline.set_hybrid_alpha(hybrid_alpha)
        return pipeline

    db_path = Path(db_base_dir) / _db_key(
        embedding_model, chunking_strategy, chunk_size, metadata_config
    )

    pipeline = RAGPipeline(
        embedding_model=embedding_model,
        chunking_strategy=_to_strategy(chunking_strategy),
        chunk_size=chunk_size,
        hybrid_alpha=hybrid_alpha,
        vector_db_path=str(db_path),
        collection_name="policy_docs_meta",
    )

    if db_path.exists() and any(db_path.iterdir()):
        logger.info("Loading existing DB: %s", db_path.name)
    else:
        db_path.mkdir(parents=True, exist_ok=True)
        logger.info("Indexing %d PDF(s) with metadata strategy '%s'",
                    len(pdf_paths), metadata_config.strategy)

        # Index documents with metadata configuration
        pipeline.index_documents(pdf_paths)

    pipeline_cache[cache_key] = pipeline
    return pipeline


def run_metadata_experiment(
    pdf_paths: list[str],
    metadata_strategies: list[str] = None,
    gt_path: str = "experiments/gt.jsonl",
    db_base_dir: str = "data/experiments",
    mlflow_tracking_uri: str | None = None,
) -> None:
    """Run metadata optimization experiment with MLflow tracking."""

    if mlflow_tracking_uri:
        mlflow.set_tracking_uri(mlflow_tracking_uri)

    mlflow.set_experiment(EXPERIMENT_NAME)

    if metadata_strategies is None:
        metadata_strategies = list(METADATA_CONFIGS.keys())

    # Core hyperparameters (keep constant for fair comparison)
    embedding_model = "all-MiniLM-L6-v2"
    chunking_strategy = "hierarchical"
    chunk_size = 512
    hybrid_alpha = 0.5
    top_k = 5
    search_method = "hybrid"

    total_runs = len(metadata_strategies)
    pipeline_cache = {}

    logger.info("Starting metadata optimization: %d strategies", total_runs)

    for i, strategy_name in enumerate(metadata_strategies, start=1):
        metadata_config = METADATA_CONFIGS[strategy_name]

        logger.info("[%d/%d] Testing metadata strategy: %s", i, total_runs, strategy_name)

        with mlflow.start_run(run_name=f"metadata-{strategy_name}"):
            # Log metadata configuration as parameters
            mlflow.log_params(metadata_config.to_dict())

            # Log core parameters
            mlflow.log_param("embedding_model", embedding_model)
            mlflow.log_param("chunking_strategy", chunking_strategy)
            mlflow.log_param("chunk_size", chunk_size)
            mlflow.log_param("hybrid_alpha", hybrid_alpha)
            mlflow.log_param("top_k", top_k)
            mlflow.log_param("search_method", search_method)
            mlflow.log_param("pdf_count", len(pdf_paths))

            try:
                # Build/load pipeline
                t0 = time.time()
                pipeline = _build_or_load_pipeline(
                    embedding_model=embedding_model,
                    chunking_strategy=chunking_strategy,
                    chunk_size=chunk_size,
                    metadata_config=metadata_config,
                    hybrid_alpha=hybrid_alpha,
                    pdf_paths=pdf_paths,
                    db_base_dir=db_base_dir,
                    pipeline_cache=pipeline_cache,
                )
                indexing_time = time.time() - t0

                # Evaluate pipeline
                t0 = time.time()
                metrics = evaluate_pipeline(
                    pipeline=pipeline,
                    gt_path=gt_path,
                    top_k=top_k,
                    search_method=search_method,
                )
                evaluation_time = time.time() - t0

                # Log metrics
                mlflow.log_metric("hit_rate", metrics["hit_rate"])
                mlflow.log_metric("mrr", metrics["mrr"])
                mlflow.log_metric("mean_latency_ms", metrics["mean_latency_ms"])
                mlflow.log_metric("p95_latency_ms", metrics["p95_latency_ms"])
                mlflow.log_metric("num_treaties", metrics["num_treaties"])
                mlflow.log_metric("indexing_time_sec", indexing_time)
                mlflow.log_metric("evaluation_time_sec", evaluation_time)

                # Per-treaty metrics
                for treaty, tm in metrics.get("per_treaty", {}).items():
                    safe_treaty = treaty[:40].replace(" ", "_").replace("/", "-")
                    mlflow.log_metric(f"hr_{safe_treaty}", tm["hit_rate"])

                # Log pipeline statistics
                stats = pipeline.get_stats()
                mlflow.log_dict(
                    {
                        "metadata_strategy": strategy_name,
                        "stats": stats,
                        "indexing_time_sec": indexing_time,
                        "evaluation_time_sec": evaluation_time,
                    },
                    artifact_file="metadata_experiment_results.json"
                )

                logger.info(
                    "  Strategy '%s': hit_rate=%.3f, mrr=%.3f, latency=%.1fms",
                    strategy_name,
                    metrics["hit_rate"],
                    metrics["mrr"],
                    metrics["mean_latency_ms"],
                )

            except Exception as exc:
                mlflow.set_tag("error", str(exc)[:500])
                mlflow.log_metric("hit_rate", -1.0)
                logger.error("Strategy '%s' failed: %s", strategy_name, exc, exc_info=True)


def compare_results(runs_info: list[dict]) -> dict[str, Any]:
    """Analyze and compare experiment runs."""
    if not runs_info:
        return {}

    # Sort by hit_rate
    sorted_runs = sorted(
        runs_info,
        key=lambda x: x.get("hit_rate", 0),
        reverse=True
    )

    best_run = sorted_runs[0]
    metrics = {
        "best_strategy": best_run.get("strategy"),
        "best_hit_rate": best_run.get("hit_rate"),
        "best_mrr": best_run.get("mrr"),
        "best_latency_ms": best_run.get("mean_latency_ms"),
        "all_runs": sorted_runs,
    }

    return metrics


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Optimize metadata extraction strategy for RAG pipeline",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    p.add_argument("--pdf-dir", required=True, help="Directory containing PDF files")
    p.add_argument(
        "--gt-path",
        default="experiments/gt.jsonl",
        help="Ground-truth JSONL path"
    )
    p.add_argument(
        "--db-dir",
        default="data/experiments",
        help="Base directory for experiment DBs"
    )
    p.add_argument(
        "--mlflow-uri",
        default=None,
        help="MLflow tracking URI"
    )
    p.add_argument(
        "--metadata-strategies",
        nargs="+",
        choices=list(METADATA_CONFIGS.keys()),
        default=None,
        help="Which metadata strategies to test (default: all)"
    )

    return p


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )

    args = _build_parser().parse_args()

    pdf_dir = Path(args.pdf_dir)
    pdf_paths = sorted(str(p) for p in pdf_dir.glob("*.pdf"))

    if not pdf_paths:
        logger.error("No PDFs found in %s", pdf_dir)
        sys.exit(1)

    logger.info("Found %d PDF(s)", len(pdf_paths))

    run_metadata_experiment(
        pdf_paths=pdf_paths,
        metadata_strategies=args.metadata_strategies,
        gt_path=args.gt_path,
        db_base_dir=args.db_dir,
        mlflow_tracking_uri=args.mlflow_uri,
    )


if __name__ == "__main__":
    main()
