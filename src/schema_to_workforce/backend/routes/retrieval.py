"""RAG retrieval and enhanced-pipeline routes."""

from __future__ import annotations

import logging
import time

from fastapi import APIRouter, HTTPException

from schema_to_workforce.backend.deps import get_or_create_pipeline
from schema_to_workforce.backend.schemas import HybridAlphaRequest, QueryRequest
from schema_to_workforce.rag.enhanced_pipeline import EnhancedRAGPipeline

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/databases/{db_id}", tags=["retrieval"])


def _get_result_score(r: dict) -> float:
    """Get the best available score from a result dict."""
    return r.get("combined_score", r.get("rerank_score", r.get("score", 0)))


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
    }
    if isinstance(pipeline, EnhancedRAGPipeline):
        query_kwargs["bypass_cache"] = req.bypass_cache
        query_kwargs["hybrid_alpha"] = req.hybrid_alpha
        if req.use_reranking is not None:
            query_kwargs["use_rerank"] = req.use_reranking
        if req.use_query_expansion is not None:
            query_kwargs["use_expansion"] = req.use_query_expansion

    try:
        results = pipeline.query(req.query, **query_kwargs)
    except Exception as exc:
        logger.exception("query_documents failed for db=%s query=%r", db_id, req.query)
        raise HTTPException(status_code=500, detail=f"Query failed: {exc}") from exc
    elapsed = time.perf_counter() - t0

    # Score threshold filter
    if req.score_threshold > 0:
        results = [r for r in results if _get_result_score(r) >= req.score_threshold]

    return {
        "query": req.query,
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
    try:
        ctx = pipeline.get_context(req.query, top_k=req.top_k)
    except Exception as exc:
        logger.exception("get_context failed for db=%s query=%r", db_id, req.query)
        raise HTTPException(status_code=500, detail=f"Context retrieval failed: {exc}") from exc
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
    try:
        pipeline.set_hybrid_alpha(req.alpha)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("set_hybrid_alpha failed for db=%s alpha=%s", db_id, req.alpha)
        raise HTTPException(status_code=500, detail=f"Failed to set alpha: {exc}") from exc
    return {"alpha": req.alpha}


# ── Enhanced pipeline features ────────────────────────────────────────────────


@router.get("/features")
def get_pipeline_features(db_id: str):
    """Get current feature flags for enhanced pipeline."""
    try:
        pipeline = get_or_create_pipeline(db_id)
    except (ImportError, ModuleNotFoundError) as e:
        # Handle missing dependencies (e.g., langchain_huggingface)
        return {"enhanced": False, "error": str(e)}
    if not isinstance(pipeline, EnhancedRAGPipeline):
        return {"enhanced": False}
    return {
        "enhanced": True,
        "use_query_expansion": pipeline.use_query_expansion,
        "use_multi_query": pipeline.use_multi_query,
        "use_reranking": pipeline.use_reranking,
        "hybrid_alpha": pipeline.hybrid_alpha,
    }


@router.put("/features")
def set_pipeline_features(db_id: str, body: dict):
    """Update feature flags for enhanced pipeline."""
    pipeline = get_or_create_pipeline(db_id)
    if not isinstance(pipeline, EnhancedRAGPipeline):
        raise HTTPException(status_code=400, detail="Database does not use enhanced pipeline")
    try:
        if "use_query_expansion" in body:
            pipeline.use_query_expansion = bool(body["use_query_expansion"])
        if "use_multi_query" in body:
            pipeline.use_multi_query = bool(body["use_multi_query"])
        if "use_reranking" in body:
            pipeline.use_reranking = bool(body["use_reranking"])
    except Exception as exc:
        logger.exception("set_pipeline_features failed for db=%s", db_id)
        raise HTTPException(status_code=500, detail=f"Failed to update features: {exc}") from exc
    return get_pipeline_features(db_id)


@router.post("/explain")
def explain_query(db_id: str, req: QueryRequest):
    """Query with explanation (enhanced pipeline only)."""
    pipeline = get_or_create_pipeline(db_id)
    if not isinstance(pipeline, EnhancedRAGPipeline):
        raise HTTPException(status_code=400, detail="Database does not use enhanced pipeline")
    try:
        return pipeline.query_with_explanation(req.query, top_k=req.top_k, method=req.method)
    except Exception as exc:
        logger.exception("explain_query failed for db=%s query=%r", db_id, req.query)
        raise HTTPException(status_code=500, detail=f"Explain query failed: {exc}") from exc


@router.post("/compare")
def compare_strategies(db_id: str, req: QueryRequest):
    """Compare retrieval strategies (enhanced pipeline only)."""
    pipeline = get_or_create_pipeline(db_id)
    if not isinstance(pipeline, EnhancedRAGPipeline):
        raise HTTPException(status_code=400, detail="Database does not use enhanced pipeline")
    try:
        return pipeline.compare_strategies(req.query, top_k=req.top_k)
    except Exception as exc:
        logger.exception("compare_strategies failed for db=%s query=%r", db_id, req.query)
        raise HTTPException(status_code=500, detail=f"Strategy comparison failed: {exc}") from exc


@router.post("/cache/clear")
def clear_cache(db_id: str):
    """Clear the result cache (enhanced pipeline only)."""
    pipeline = get_or_create_pipeline(db_id)
    if isinstance(pipeline, EnhancedRAGPipeline):
        pipeline.clear_cache()
    return {"detail": "cache cleared"}
