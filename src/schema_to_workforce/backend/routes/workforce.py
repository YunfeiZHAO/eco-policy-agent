"""Workforce pipeline routes for testing Workforce architecture."""

from __future__ import annotations

import logging
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from schema_to_workforce.backend.deps import get_or_create_workforce_pipeline

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/databases/{db_id}/workforce", tags=["workforce"])


class WorkforceRunRequest(BaseModel):
    objective: str | None = Field(default=None, min_length=1)
    # Backwards compatibility for older Workforce UI payloads.
    query: str | None = Field(default=None, min_length=1)
    top_k: int = Field(default=5, ge=1, le=20)
    method: str = "hybrid"
    hybrid_alpha: float = Field(default=0.5, ge=0.0, le=1.0)
    score_threshold: float = Field(default=0.0, ge=0.0, le=1.0)
    bypass_cache: bool = False
    use_reranking: bool | None = None
    use_query_expansion: bool | None = None
    # Model configuration
    global_model: str | None = None
    stage_models: dict[str, str] | None = None  # {stage_id: model_name}
    num_judges: int = Field(default=3, ge=1, le=5)  # worker count in big-task mode
    judge_models: list[str] | None = None  # kept for compatibility with older payloads


@router.post("/run")
def run_workforce(db_id: str, req: WorkforceRunRequest):
    """Run the Workforce-based big-task mode."""
    try:
        pipeline = get_or_create_workforce_pipeline(db_id)
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        logger.exception("run_workforce: pipeline creation failed for db=%s", db_id)
        raise HTTPException(status_code=503, detail=f"Workforce pipeline unavailable: {exc}") from exc
    objective = req.objective or req.query
    if not objective:
        raise HTTPException(status_code=422, detail="Either objective or query is required")
    try:
        return pipeline.run_pipeline(
            query=objective,
            top_k=req.top_k,
            method=req.method,
            hybrid_alpha=req.hybrid_alpha,
            score_threshold=req.score_threshold,
            bypass_cache=req.bypass_cache,
            use_reranking=req.use_reranking,
            use_query_expansion=req.use_query_expansion,
            # Model configuration
            global_model=req.global_model,
            stage_models=req.stage_models,
            num_judges=req.num_judges,
            judge_models=req.judge_models,
        )
    except Exception as exc:
        logger.exception("run_workforce failed for db=%s objective=%r", db_id, objective)
        raise HTTPException(status_code=500, detail=f"Workforce run failed: {exc}") from exc
