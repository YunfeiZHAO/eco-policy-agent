"""Single-agent pipeline routes — step-tracked single-agent workflow."""

from __future__ import annotations

import logging
import threading
import time

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from schema_to_workforce.backend.deps import (
    complete_workflow_run,
    create_single_agent_run,
    fail_workflow_run,
    get_db_manager,
    get_or_create_single_agent_pipeline,
    get_workflow_run,
)
from schema_to_workforce.rag.database_manager import QueryRecord

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/databases/{db_id}/single-agent", tags=["single-agent"])


class SingleAgentRunRequest(BaseModel):
    query: str = Field(min_length=1)
    top_k: int = Field(default=5, ge=1, le=20)
    method: str = "hybrid"
    hybrid_alpha: float = Field(default=0.5, ge=0.0, le=1.0)
    score_threshold: float = Field(default=0.0, ge=0.0, le=1.0)
    bypass_cache: bool = False
    use_reranking: bool | None = None
    use_query_expansion: bool | None = None
    global_model: str | None = None
    stage_models: dict[str, str] | None = None


def _save_to_history(db_id: str, run_id: str, query: str, result: dict) -> None:
    try:
        mgr = get_db_manager()
        retriever_out = result.get("stages", {}).get("retriever", {}).get("output", {})
        record = QueryRecord(
            query_id=run_id,
            query=query,
            timestamp=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            num_results=retriever_out.get("num_results", 0),
            query_time=result.get("elapsed_seconds", 0.0),
            score_threshold=0.0,
            results=result.get("evidence", []),
            annotations={},
            llm_response=result.get("final_answer"),
            source="workflow",
            workflow_output=result,
        )
        mgr.save_query_record(db_id, record)
    except Exception:
        logger.exception("Failed to save single-agent result to history for run %s", run_id)


@router.post("/start")
def start_single_agent(db_id: str, req: SingleAgentRunRequest):
    """Start a single-agent pipeline run in background, return run_id immediately."""
    pipeline = get_or_create_single_agent_pipeline(db_id)
    run = create_single_agent_run(db_id, req.query)

    def _run_in_background():
        try:
            result = pipeline.run_pipeline(
                query=req.query,
                top_k=req.top_k,
                method=req.method,
                hybrid_alpha=req.hybrid_alpha,
                score_threshold=req.score_threshold,
                bypass_cache=req.bypass_cache,
                use_reranking=req.use_reranking,
                use_query_expansion=req.use_query_expansion,
                global_model=req.global_model,
                stage_models=req.stage_models,
                run_id=run.run_id,
                db_id=db_id,
            )
            if result.get("success"):
                _save_to_history(db_id, run.run_id, req.query, result)
        except Exception as exc:
            logger.exception("single-agent background run failed for %s", run.run_id)
            fail_workflow_run(run.run_id, str(exc))

    threading.Thread(target=_run_in_background, daemon=True).start()
    return {"run_id": run.run_id, "status": "started"}


@router.get("/run/{run_id}/status")
def get_run_status(db_id: str, run_id: str):
    """Poll step-by-step status of a single-agent run."""
    run = get_workflow_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")
    if run.db_id != db_id:
        raise HTTPException(status_code=403, detail="Run does not belong to this database")

    return {
        "run_id": run.run_id,
        "db_id": run.db_id,
        "query": run.query,
        "status": run.status,
        "started_at": run.started_at,
        "completed_at": run.completed_at,
        "steps": {
            step_num: {
                "step_number": step.step_number,
                "step_name": step.step_name,
                "status": step.status,
                "elapsed_seconds": step.elapsed_seconds,
                "output": step.output,
                "error": step.error,
            }
            for step_num, step in run.steps.items()
        },
        "final_result": run.final_result,
    }


class ConfirmRetrievalRequest(BaseModel):
    choice: str  # "stop" | "continue"


@router.post("/run/{run_id}/retrieval-confirm")
def confirm_retrieval(db_id: str, run_id: str, req: ConfirmRetrievalRequest):
    """Signal the pipeline to stop at chunks or continue to the agent."""
    run = get_workflow_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")
    if run.db_id != db_id:
        raise HTTPException(status_code=403, detail="Run does not belong to this database")

    step1 = run.steps.get(0)
    if not step1 or step1.status != "waiting_confirmation":
        raise HTTPException(status_code=409, detail="Run is not waiting for retrieval confirmation")

    run.retrieval_choice = req.choice
    run.retrieval_confirm_event.set()
    return {"status": "confirmed", "choice": req.choice, "run_id": run_id}


