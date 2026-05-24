"""Shared application state and dependency helpers."""

from __future__ import annotations

import os
import threading
import uuid
from dataclasses import dataclass, field
from typing import Any

from fastapi import HTTPException

from schema_to_workforce.rag.chunker import ChunkingStrategy
from schema_to_workforce.rag.database_manager import DatabaseManager
from schema_to_workforce.rag.enhanced_pipeline import EnhancedRAGPipeline
from schema_to_workforce.rag.pipeline import RAGPipeline

# ---------------------------------------------------------------------------
# Module-level singletons — populated by the lifespan handler in app.py
# ---------------------------------------------------------------------------

db_manager: DatabaseManager | None = None
pipelines: dict[str, RAGPipeline | EnhancedRAGPipeline] = {}
agents: dict[str, Any] = {}
multi_agent_pipelines: dict[str, Any] = {}
workforce_pipelines: dict[str, Any] = {}

# ---------------------------------------------------------------------------
# Workflow run tracking for step-by-step status refresh
# ---------------------------------------------------------------------------

@dataclass
class StepStatus:
    """Status of a single workflow step."""
    step_number: int
    step_name: str
    status: str = "pending"  # pending, running, done, error
    elapsed_seconds: float = 0.0
    output: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


@dataclass
class WorkflowRun:
    """Tracks a running workflow for step-by-step status queries."""
    run_id: str
    db_id: str
    query: str
    status: str = "running"  # running, completed, error
    started_at: float = 0.0
    completed_at: float = 0.0
    steps: dict[int, StepStatus] = field(default_factory=dict)
    final_result: dict[str, Any] | None = None
    # Pause-and-confirm support for decompose step
    confirm_event: threading.Event = field(default_factory=threading.Event)
    decompose_override: dict | None = None
    # Pause-and-confirm support for retrieval decision (single-agent only)
    retrieval_confirm_event: threading.Event = field(default_factory=threading.Event)
    retrieval_choice: str | None = None  # "stop" | "continue"


# Global registry of active workflow runs: run_id -> WorkflowRun
workflow_runs: dict[str, WorkflowRun] = {}


def create_workflow_run(db_id: str, query: str) -> WorkflowRun:
    """Create and register a new workflow run."""
    import time
    run_id = uuid.uuid4().hex[:12]
    run = WorkflowRun(
        run_id=run_id,
        db_id=db_id,
        query=query,
        started_at=time.time(),
    )
    # Initialize step 0 (decompose) and steps 1-5
    run.steps[0] = StepStatus(step_number=0, step_name="decompose")
    step_names = ["retriever", "relevance", "resolver", "judges", "result"]
    for i, name in enumerate(step_names, 1):
        run.steps[i] = StepStatus(step_number=i, step_name=name)
    workflow_runs[run_id] = run
    return run


def get_workflow_run(run_id: str) -> WorkflowRun | None:
    """Get a workflow run by ID."""
    return workflow_runs.get(run_id)


def update_step_status(
    run_id: str,
    step_number: int,
    status: str,
    elapsed: float = 0.0,
    output: dict[str, Any] | None = None,
    error: str | None = None,
) -> None:
    """Update the status of a step in a workflow run."""
    run = workflow_runs.get(run_id)
    if run and step_number in run.steps:
        step = run.steps[step_number]
        step.status = status
        step.elapsed_seconds = elapsed
        if output is not None:
            step.output = output
        if error is not None:
            step.error = error


def complete_workflow_run(run_id: str, result: dict[str, Any]) -> None:
    """Mark a workflow run as completed."""
    import time
    run = workflow_runs.get(run_id)
    if run:
        run.status = "completed"
        run.completed_at = time.time()
        run.final_result = result


def fail_workflow_run(run_id: str, error: str) -> None:
    """Mark a workflow run as failed."""
    import time
    run = workflow_runs.get(run_id)
    if run:
        run.status = "error"
        run.completed_at = time.time()
        run.final_result = {"error": error}


def get_db_manager() -> DatabaseManager:
    """Return the active DatabaseManager (raises if not initialised)."""
    if db_manager is None:
        raise HTTPException(status_code=503, detail="Server is still starting up")
    return db_manager


def get_or_create_pipeline(db_id: str) -> RAGPipeline | EnhancedRAGPipeline:
    """Return a cached pipeline for *db_id*, creating one on first access."""
    if db_id in pipelines:
        return pipelines[db_id]

    mgr = get_db_manager()
    config = mgr.get_database(db_id)
    if config is None:
        raise HTTPException(status_code=404, detail=f"Database '{db_id}' not found")

    db_path = mgr.get_database_path(db_id)
    strategy = ChunkingStrategy(config.chunking_strategy)

    if config.use_enhanced:
        pipeline = EnhancedRAGPipeline(
            embedding_model=config.embedding_model,
            vector_db_path=str(db_path / "chroma_db"),
            collection_name=db_id,
            chunking_strategy=strategy,
            chunk_size=config.chunk_size,
            chunk_overlap=config.chunk_overlap,
        )
    else:
        pipeline = RAGPipeline(
            embedding_model=config.embedding_model,
            vector_db_path=str(db_path / "chroma_db"),
            collection_name=db_id,
            chunking_strategy=strategy,
            chunk_size=config.chunk_size,
            chunk_overlap=config.chunk_overlap,
        )

    pipelines[db_id] = pipeline
    return pipeline


def get_or_create_agent(db_id: str, model_name: str | None = None) -> Any:
    """Return a cached PolicyDocumentAgent, creating one on first access."""
    cache_key = f"{db_id}:{model_name or 'default'}"
    if cache_key in agents:
        return agents[cache_key]

    from schema_to_workforce.agents.single_agent_workflow import PolicyDocumentAgent

    pipeline = get_or_create_pipeline(db_id)
    agent = PolicyDocumentAgent(rag_pipeline=pipeline, model_key=model_name)
    agents[cache_key] = agent
    return agent


def create_single_agent_run(db_id: str, query: str) -> WorkflowRun:
    """Create and register a new single-agent run: step 0=retriever, step 1=agent."""
    import time
    run_id = uuid.uuid4().hex[:12]
    run = WorkflowRun(run_id=run_id, db_id=db_id, query=query, started_at=time.time())
    run.steps[0] = StepStatus(step_number=0, step_name="retriever")
    run.steps[1] = StepStatus(step_number=1, step_name="agent")
    workflow_runs[run_id] = run
    return run


def get_or_create_single_agent_pipeline(db_id: str) -> Any:
    """Return a cached SingleAgentPipeline, creating one on first access."""
    cache_key = f"single:{db_id}"
    if cache_key in multi_agent_pipelines:
        return multi_agent_pipelines[cache_key]

    from schema_to_workforce.agents.single_agent_workflow import SingleAgentPipeline

    pipeline = get_or_create_pipeline(db_id)
    single = SingleAgentPipeline(rag_pipeline=pipeline)
    multi_agent_pipelines[cache_key] = single
    return single


def get_or_create_multi_agent_pipeline(db_id: str) -> Any:
    """Return a cached MultiAgentPipeline, creating one on first access."""
    if db_id in multi_agent_pipelines:
        return multi_agent_pipelines[db_id]

    from schema_to_workforce.agents.multi_agent_workflow import MultiAgentPipeline

    pipeline = get_or_create_pipeline(db_id)
    multi_agent = MultiAgentPipeline(rag_pipeline=pipeline)
    multi_agent_pipelines[db_id] = multi_agent
    return multi_agent


def get_or_create_workforce_pipeline(db_id: str) -> Any:
    """Return a cached WorkforcePipeline, creating one on first access."""
    if db_id in workforce_pipelines:
        return workforce_pipelines[db_id]

    from schema_to_workforce.agents.workforce_pipeline import WorkforcePipeline

    pipeline = get_or_create_pipeline(db_id)
    workforce = WorkforcePipeline(rag_pipeline=pipeline)
    workforce_pipelines[db_id] = workforce
    return workforce
