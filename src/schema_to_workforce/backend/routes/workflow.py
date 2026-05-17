"""Workflow pipeline routes for the visual multi-agent page."""

from __future__ import annotations

import logging
import time

from fastapi import APIRouter
from pydantic import BaseModel, Field

from schema_to_workforce.backend.deps import get_or_create_multi_agent_pipeline

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/databases/{db_id}/workflow", tags=["workflow"])


class WorkflowRunRequest(BaseModel):
    query: str = Field(min_length=1)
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
    num_judges: int = Field(default=3, ge=1, le=5)
    judge_models: list[str] | None = None  # per-judge model overrides


@router.post("/run")
def run_workflow(db_id: str, req: WorkflowRunRequest):
    """Run the full multi-agent workflow pipeline."""
    pipeline = get_or_create_multi_agent_pipeline(db_id)
    try:
        return pipeline.run_pipeline(
            query=req.query,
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
    except Exception:
        logger.exception("workflow.run_workflow(%s, query=%r) failed", db_id, req.query)
        raise
