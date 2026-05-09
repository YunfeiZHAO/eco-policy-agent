"""RAG retrieval and enhanced-pipeline routes."""

from __future__ import annotations

import time

from fastapi import APIRouter, HTTPException

from schema_to_workforce.backend.deps import get_or_create_pipeline
from schema_to_workforce.backend.schemas import HybridAlphaRequest, QueryRequest
from schema_to_workforce.rag.enhanced_pipeline import EnhancedRAGPipeline

router = APIRouter(prefix="/api/databases/{db_id}", tags=["retrieval"])


# ── Core retrieval ────────────────────────────────────────────────────────────


@router.post("/query")
def query_documents(db_id: str, req: QueryRequest):
    """Query a database using the RAG pipeline."""
    pipeline = get_or_create_pipeline(db_id)
    t0 = time.perf_counter()
    results = pipeline.query(req.query, top_k=req.top_k, method=req.method)
    elapsed = time.perf_counter() - t0
    return {
        "query": req.query,
        "method": req.method,
        "num_results": len(results),
        "elapsed_seconds": round(elapsed, 4),
        "results": results,
    }


@router.post("/context")
def get_context(db_id: str, req: QueryRequest):
    """Get formatted context string for a query."""
    pipeline = get_or_create_pipeline(db_id)
    ctx = pipeline.get_context(req.query, top_k=req.top_k)
    return {"query": req.query, "context": ctx}


@router.put("/alpha")
def set_hybrid_alpha(db_id: str, req: HybridAlphaRequest):
    """Set the hybrid search alpha (vector vs. keyword weight)."""
    pipeline = get_or_create_pipeline(db_id)
    pipeline.set_hybrid_alpha(req.alpha)
    return {"alpha": req.alpha}


# ── Enhanced pipeline features ────────────────────────────────────────────────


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
