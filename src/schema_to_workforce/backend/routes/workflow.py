"""Workflow pipeline routes for the visual multi-agent page."""

from __future__ import annotations

import logging
import threading
import time
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from schema_to_workforce.backend.deps import (
    complete_workflow_run,
    create_workflow_run,
    fail_workflow_run,
    get_db_manager,
    get_or_create_multi_agent_pipeline,
    get_workflow_run,
)
from schema_to_workforce.rag.database_manager import QueryRecord

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/databases/{db_id}/workflow", tags=["workflow"])


def _save_workflow_to_history(db_id: str, run_id: str, query: str, result: dict) -> None:
    """Persist a completed workflow result as a QueryRecord for feedback/history."""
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
        logger.exception("Failed to save workflow result to history for run %s", run_id)


class ConfirmDecomposeRequest(BaseModel):
    question: str
    explanation: str
    coding_scheme: list[dict]  # list of {code: str, label: str}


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
    judge_prompts: list[str] | None = None  # per-judge prompt overrides
    result_prompt: str | None = None  # result-agent prompt override
    relevance_prompt: str | None = None  # relevance-agent scoring definition override


class RerunWorkflowRequest(WorkflowRunRequest):
    """Request to rerun a workflow from a specific step, reusing earlier steps' outputs."""
    source_run_id: str = Field(description="query_id of the saved run to load cached stages from")
    from_step: int = Field(
        default=1, ge=1, le=5,
        description="Step to resume from (1=Retriever, 2=Relevance, 4=Judges, 5=Result). Steps before this are loaded from the source run.",
    )


@router.post("/start")
def start_workflow(db_id: str, req: WorkflowRunRequest):
    """Start a workflow in background and return run_id immediately.

    The pipeline runs in a background thread, allowing the frontend
    to poll for step-by-step status updates.
    """
    try:
        pipeline = get_or_create_multi_agent_pipeline(db_id)
    except (ImportError, ModuleNotFoundError) as e:
        raise HTTPException(
            status_code=503,
            detail=f"Workflow unavailable: missing dependency ({e}). Try rebuilding the Docker image."
        ) from e
    run = create_workflow_run(db_id, req.query)

    def _run_in_background():
        """Run the pipeline in a background thread."""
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
                num_judges=req.num_judges,
                judge_models=req.judge_models,
                judge_prompts=req.judge_prompts,
                result_prompt=req.result_prompt,
                relevance_prompt=req.relevance_prompt,
                run_id=run.run_id,
                db_id=db_id,
            )
            complete_workflow_run(run.run_id, result)
            if result.get("success"):
                _save_workflow_to_history(db_id, run.run_id, req.query, result)
        except Exception as e:
            logger.exception("workflow background run failed: %s", e)
            fail_workflow_run(run.run_id, str(e))

    thread = threading.Thread(target=_run_in_background, daemon=True)
    thread.start()

    return {"run_id": run.run_id, "status": "started"}


@router.post("/run")
def run_workflow(db_id: str, req: WorkflowRunRequest):
    """Run the full multi-agent workflow pipeline."""
    try:
        pipeline = get_or_create_multi_agent_pipeline(db_id)
    except (ImportError, ModuleNotFoundError) as e:
        raise HTTPException(
            status_code=503,
            detail=f"Workflow unavailable: missing dependency ({e}). Try rebuilding the Docker image."
        ) from e

    # Create a workflow run for step tracking
    run = create_workflow_run(db_id, req.query)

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
            # Model configuration
            global_model=req.global_model,
            stage_models=req.stage_models,
            num_judges=req.num_judges,
            judge_models=req.judge_models,
            judge_prompts=req.judge_prompts,
            result_prompt=req.result_prompt,
            relevance_prompt=req.relevance_prompt,
            # Run tracking
            run_id=run.run_id,
            db_id=db_id,
        )
        result["run_id"] = run.run_id
        if result.get("success"):
            _save_workflow_to_history(db_id, run.run_id, req.query, result)
        return result
    except Exception:
        logger.exception("workflow.run_workflow(%s, query=%r) failed", db_id, req.query)
        raise


@router.post("/rerun")
def rerun_workflow(db_id: str, req: RerunWorkflowRequest):
    """Start a workflow rerun from a specific step, loading earlier steps from a saved run.

    Returns run_id immediately; the pipeline executes in a background thread.
    Poll /run/{run_id}/status for progress.
    """
    try:
        pipeline = get_or_create_multi_agent_pipeline(db_id)
    except (ImportError, ModuleNotFoundError) as e:
        raise HTTPException(status_code=503, detail=f"Workflow unavailable: {e}") from e

    # Load cached stages from the saved run's workflow_output
    mgr = get_db_manager()
    history = mgr.get_query_history(db_id)
    source_record = next((r for r in history if r.query_id == req.source_run_id), None)
    if not source_record:
        raise HTTPException(status_code=404, detail=f"Source run '{req.source_run_id}' not found in history for this database")
    if not source_record.workflow_output:
        raise HTTPException(status_code=422, detail=f"Source run '{req.source_run_id}' has no saved stage data to reuse")

    cached_stages: dict = source_record.workflow_output.get("stages", {})
    # Include top-level decompose output (stored separately in older runs)
    if "decompose" not in cached_stages and "decompose" in source_record.workflow_output:
        cached_stages = {**cached_stages, "decompose": {"output": source_record.workflow_output["decompose"]}}

    # Validate that all stages before from_step are available
    stage_names = {0: "decompose", 1: "retriever", 2: "relevance", 4: "judges"}
    missing = [stage_names[s] for s in range(req.from_step) if s in stage_names and stage_names[s] not in cached_stages]
    if missing:
        raise HTTPException(
            status_code=422,
            detail=f"Cannot rerun from step {req.from_step}: missing cached data for stage(s): {', '.join(missing)}"
        )

    run = create_workflow_run(db_id, req.query)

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
                num_judges=req.num_judges,
                judge_models=req.judge_models,
                judge_prompts=req.judge_prompts,
                result_prompt=req.result_prompt,
                relevance_prompt=req.relevance_prompt,
                from_step=req.from_step,
                cached_stages=cached_stages,
                run_id=run.run_id,
                db_id=db_id,
            )
            complete_workflow_run(run.run_id, result)
            if result.get("success"):
                _save_workflow_to_history(db_id, run.run_id, req.query, result)
        except Exception as e:
            logger.exception("workflow rerun background run failed: %s", e)
            fail_workflow_run(run.run_id, str(e))

    threading.Thread(target=_run_in_background, daemon=True).start()
    return {"run_id": run.run_id, "status": "started", "from_step": req.from_step, "source_run_id": req.source_run_id}


@router.get("/run/{run_id}/status")
def get_run_status(db_id: str, run_id: str):
    """Get the status of a workflow run with all step information."""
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


@router.post("/run/{run_id}/confirm")
def confirm_decompose(db_id: str, run_id: str, req: ConfirmDecomposeRequest):
    """Confirm or override the Decompose Agent output to unblock the pipeline."""
    run = get_workflow_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")
    if run.db_id != db_id:
        raise HTTPException(status_code=403, detail="Run does not belong to this database")

    step0 = run.steps.get(0)
    if not step0 or step0.status != "waiting_confirmation":
        raise HTTPException(
            status_code=409,
            detail="Run is not waiting for decompose confirmation",
        )

    run.decompose_override = {
        "question": req.question,
        "explanation": req.explanation,
        "coding_scheme": req.coding_scheme,
    }
    run.confirm_event.set()
    return {"status": "confirmed", "run_id": run_id}


@router.get("/run/{run_id}/step/{step_n}/info")
def get_step_info(db_id: str, run_id: str, step_n: int):
    """Get the info for a specific step in a workflow run."""
    run = get_workflow_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")
    if run.db_id != db_id:
        raise HTTPException(status_code=403, detail="Run does not belong to this database")

    if step_n not in run.steps:
        raise HTTPException(status_code=404, detail=f"Step {step_n} not found (valid: 1-5)")

    step = run.steps[step_n]
    return {
        "run_id": run.run_id,
        "step_number": step.step_number,
        "step_name": step.step_name,
        "status": step.status,
        "elapsed_seconds": step.elapsed_seconds,
        "output": step.output,
        "error": step.error,
    }
