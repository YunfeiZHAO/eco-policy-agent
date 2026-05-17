"""Shared application state and dependency helpers."""

from __future__ import annotations

import os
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


def _detect_platform_and_key():
    """Detect the best available LLM platform, model, and API key."""
    from schema_to_workforce.utils.model_utils import detect_platform_and_key as _detect
    return _detect()


def get_or_create_agent(db_id: str, model_name: str | None = None) -> Any:
    """Return a cached PolicyDocumentAgent, creating one on first access.

    Args:
        db_id: Database ID
        model_name: Optional LLM model name override (e.g. "GLM_4_AIR", "GPT_4O").
                    If changed from the cached agent, a new agent is created.
    """
    # If agent exists and no model override, return cached
    cache_key = f"{db_id}:{model_name or 'default'}"
    if cache_key in agents:
        return agents[cache_key]

    from camel.types import ModelPlatformType, ModelType

    from schema_to_workforce.agents.policy_agent import PolicyDocumentAgent

    pipeline = get_or_create_pipeline(db_id)
    platform, default_model, api_key, base_url = _detect_platform_and_key()

    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="No API key configured. Set MINIMAX_API_KEY, OPENAI_API_KEY, ZHIPU_API_KEY, or GOOGLE_API_KEY.",
        )

    # Resolve model from name override
    model = default_model
    if model_name:
        try:
            model = getattr(ModelType, model_name)
        except AttributeError:
            raise HTTPException(
                status_code=400,
                detail=f"Unknown model: {model_name}. Check /api/models for available models.",
            )

    agent = PolicyDocumentAgent(
        rag_pipeline=pipeline,
        model_type=model,
        model_platform=platform,
        api_key=api_key,
        base_url=base_url,
    )
    agents[cache_key] = agent
    return agent


def get_or_create_multi_agent_pipeline(db_id: str) -> Any:
    """Return a cached MultiAgentPipeline, creating one on first access."""
    if db_id in multi_agent_pipelines:
        return multi_agent_pipelines[db_id]

    from schema_to_workforce.agents.multi_agent import MultiAgentPipeline

    pipeline = get_or_create_pipeline(db_id)
    platform, _, api_key, _ = _detect_platform_and_key()

    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="No API key configured. Set MINIMAX_API_KEY, OPENAI_API_KEY, ZHIPU_API_KEY, or GOOGLE_API_KEY.",
        )

    multi_agent = MultiAgentPipeline(rag_pipeline=pipeline, api_key=api_key)
    multi_agent_pipelines[db_id] = multi_agent
    return multi_agent


def get_or_create_workforce_pipeline(db_id: str) -> Any:
    """Return a cached WorkforcePipeline, creating one on first access."""
    if db_id in workforce_pipelines:
        return workforce_pipelines[db_id]

    from schema_to_workforce.agents.workforce_pipeline import WorkforcePipeline

    pipeline = get_or_create_pipeline(db_id)
    platform, _, api_key, _ = _detect_platform_and_key()

    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="No API key configured. Set MINIMAX_API_KEY, OPENAI_API_KEY, ZHIPU_API_KEY, or GOOGLE_API_KEY.",
        )

    workforce = WorkforcePipeline(rag_pipeline=pipeline, api_key=api_key)
    workforce_pipelines[db_id] = workforce
    return workforce
