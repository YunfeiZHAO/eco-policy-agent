"""RAG retrieval and enhanced-pipeline routes."""

from __future__ import annotations

import time
from pathlib import Path

from fastapi import APIRouter, HTTPException

from schema_to_workforce.backend.deps import get_or_create_pipeline
from schema_to_workforce.backend.schemas import HybridAlphaRequest, QueryRequest
from schema_to_workforce.rag.enhanced_pipeline import EnhancedRAGPipeline

router = APIRouter(prefix="/api/databases/{db_id}", tags=["retrieval"])

_TREATY_CONTEXT_PATTERNS = {
    "definitions": [
        "definition",
        "defined terms",
        "general definitions",
        "interpretation",
    ],
    "scope": [
        "scope",
        "coverage",
        "application",
        "applicability",
    ],
    "exceptions": [
        "exception",
        "exceptions",
        "reservation",
        "limitations",
        "non-conforming",
    ],
}


def _get_result_score(r: dict) -> float:
    """Get the best available score from a result dict."""
    return r.get("combined_score", r.get("rerank_score", r.get("score", 0)))


def _classify_treaty_context(section_title: str) -> str | None:
    lowered = section_title.lower()
    for label, patterns in _TREATY_CONTEXT_PATTERNS.items():
        if any(pattern in lowered for pattern in patterns):
            return label
    return None


def _collect_treaty_context_by_source(pipeline) -> dict[str, dict[str, list[dict]]]:
    all_chunks = pipeline.vector_store.get_all_documents()
    context_by_source: dict[str, dict[str, list[dict]]] = {}

    for chunk in all_chunks:
        metadata = chunk.get("metadata", {})
        source = metadata.get("source")
        section_title = str(metadata.get("section_title", ""))
        if not source or not section_title:
            continue

        label = _classify_treaty_context(section_title)
        if not label:
            continue

        source_bucket = context_by_source.setdefault(
            source,
            {"definitions": [], "scope": [], "exceptions": []},
        )
        if len(source_bucket[label]) >= 2:
            continue

        source_bucket[label].append(
            {
                "id": chunk.get("id"),
                "section_title": section_title,
                "content": chunk.get("content", "")[:700],
                "source": source,
                "source_name": Path(source).name,
            }
        )
    return context_by_source


def _enrich_relevant_results_with_context(
    results: list[dict],
    context_by_source: dict[str, dict[str, list[dict]]],
) -> list[dict]:
    for result in results:
        metadata = result.setdefault("metadata", {})
        source = metadata.get("source")
        if metadata.get("judge_passed") is not True:
            metadata["context_labels"] = []
            metadata["linked_treaty_context"] = {}
            continue

        categories = context_by_source.get(
            source,
            {"definitions": [], "scope": [], "exceptions": []},
        )
        labels = [label for label, items in categories.items() if items]
        metadata["context_labels"] = labels
        metadata["linked_treaty_context"] = categories
    return results


# ── Core retrieval ────────────────────────────────────────────────────────────


@router.post("/query")
def query_documents(db_id: str, req: QueryRequest):
    """Query a database using the RAG pipeline."""
    pipeline = get_or_create_pipeline(db_id)
    pipeline.set_hybrid_alpha(req.hybrid_alpha)
    t0 = time.perf_counter()

    # Build kwargs for enhanced pipeline query
    query_kwargs: dict = {
        "top_k": req.top_k,
        "method": req.method,
        "bypass_cache": req.bypass_cache,
        "hybrid_alpha": req.hybrid_alpha,
    }
    if isinstance(pipeline, EnhancedRAGPipeline):
        query_kwargs["semantic_explanation"] = req.semantic_explanation
        if req.use_reranking is not None:
            query_kwargs["use_rerank"] = req.use_reranking
        if req.use_query_expansion is not None:
            query_kwargs["use_expansion"] = req.use_query_expansion
        if req.use_judge_agent is not None:
            query_kwargs["use_judge_agent"] = req.use_judge_agent
        if req.max_judge_rounds is not None:
            query_kwargs["max_judge_rounds"] = req.max_judge_rounds
        if req.min_relevant_chunks is not None:
            query_kwargs["min_relevant_chunks"] = req.min_relevant_chunks

    results = pipeline.query(req.query, **query_kwargs)
    elapsed = time.perf_counter() - t0

    # Score threshold filter
    if req.score_threshold > 0:
        results = [r for r in results if _get_result_score(r) >= req.score_threshold]

    context_by_source = _collect_treaty_context_by_source(pipeline)
    results = _enrich_relevant_results_with_context(results, context_by_source)

    return {
        "query": req.query,
        "raw_question": req.raw_question,
        "semantic_explanation": req.semantic_explanation,
        "coding_scheme": req.coding_scheme,
        "method": req.method,
        "hybrid_alpha": req.hybrid_alpha,
        "score_threshold": req.score_threshold,
        "num_results": len(results),
        "elapsed_seconds": round(elapsed, 4),
        "results": results,
    }


@router.post("/context")
def get_context(db_id: str, req: QueryRequest):
    """Get formatted context string for a query."""
    pipeline = get_or_create_pipeline(db_id)
    pipeline.set_hybrid_alpha(req.hybrid_alpha)
    ctx = pipeline.get_context(req.query, top_k=req.top_k)
    return {"query": req.query, "context": ctx}


@router.get("/alpha")
def get_hybrid_alpha(db_id: str):
    """Get the current hybrid search alpha value."""
    pipeline = get_or_create_pipeline(db_id)
    return {"alpha": pipeline.hybrid_alpha}


@router.put("/alpha")
def set_hybrid_alpha(db_id: str, req: HybridAlphaRequest):
    """Set the hybrid search alpha (vector vs. keyword weight)."""
    pipeline = get_or_create_pipeline(db_id)
    pipeline.set_hybrid_alpha(req.alpha)
    return {"alpha": req.alpha}


# ── Enhanced pipeline features ────────────────────────────────────────────────


@router.get("/features")
def get_pipeline_features(db_id: str):
    """Get current feature flags for enhanced pipeline."""
    pipeline = get_or_create_pipeline(db_id)
    if not isinstance(pipeline, EnhancedRAGPipeline):
        return {"enhanced": False}
    return {
        "enhanced": True,
        "use_query_expansion": pipeline.use_query_expansion,
        "use_multi_query": pipeline.use_multi_query,
        "use_reranking": pipeline.use_reranking,
        "use_judge_agent": pipeline.use_judge_agent,
        "max_judge_rounds": pipeline.max_judge_rounds,
        "min_relevant_chunks": pipeline.min_relevant_chunks,
        "hybrid_alpha": pipeline.hybrid_alpha,
    }


@router.put("/features")
def set_pipeline_features(db_id: str, body: dict):
    """Update feature flags for enhanced pipeline."""
    pipeline = get_or_create_pipeline(db_id)
    if not isinstance(pipeline, EnhancedRAGPipeline):
        raise HTTPException(status_code=400, detail="Database does not use enhanced pipeline")
    if "use_query_expansion" in body:
        pipeline.use_query_expansion = bool(body["use_query_expansion"])
    if "use_multi_query" in body:
        pipeline.use_multi_query = bool(body["use_multi_query"])
    if "use_reranking" in body:
        pipeline.use_reranking = bool(body["use_reranking"])
    if "use_judge_agent" in body:
        pipeline.use_judge_agent = bool(body["use_judge_agent"])
    if "max_judge_rounds" in body:
        pipeline.max_judge_rounds = max(1, int(body["max_judge_rounds"]))
    if "min_relevant_chunks" in body:
        pipeline.min_relevant_chunks = max(1, int(body["min_relevant_chunks"]))
        pipeline._judge_agent.min_relevant_chunks = pipeline.min_relevant_chunks
    return get_pipeline_features(db_id)


@router.post("/explain")
def explain_query(db_id: str, req: QueryRequest):
    """Query with explanation (enhanced pipeline only)."""
    pipeline = get_or_create_pipeline(db_id)
    if not isinstance(pipeline, EnhancedRAGPipeline):
        raise HTTPException(status_code=400, detail="Database does not use enhanced pipeline")
    return pipeline.query_with_explanation(req.query, top_k=req.top_k, method=req.method)


@router.post("/compare")
def compare_strategies(db_id: str, req: QueryRequest):
    """Compare retrieval strategies (enhanced pipeline only)."""
    pipeline = get_or_create_pipeline(db_id)
    if not isinstance(pipeline, EnhancedRAGPipeline):
        raise HTTPException(status_code=400, detail="Database does not use enhanced pipeline")
    return pipeline.compare_strategies(req.query, top_k=req.top_k)


@router.post("/cache/clear")
def clear_cache(db_id: str):
    """Clear the result cache (enhanced pipeline only)."""
    pipeline = get_or_create_pipeline(db_id)
    if isinstance(pipeline, EnhancedRAGPipeline):
        pipeline.clear_cache()
    return {"detail": "cache cleared"}
