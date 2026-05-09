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


def get_or_create_agent(db_id: str) -> Any:
    """Return a cached PolicyDocumentAgent, creating one on first access."""
    if db_id in agents:
        return agents[db_id]

    from camel.types import ModelPlatformType, ModelType

    from schema_to_workforce.agents.policy_agent import PolicyDocumentAgent

    pipeline = get_or_create_pipeline(db_id)
    api_key = (
        os.getenv("ZHIPU_API_KEY")
        or os.getenv("OPENAI_API_KEY")
        or os.getenv("GOOGLE_API_KEY")
    )
    if not api_key:
        raise HTTPException(
            status_code=500,
            detail="No API key configured. Set ZHIPU_API_KEY, OPENAI_API_KEY, or GOOGLE_API_KEY.",
        )

    if os.getenv("ZHIPU_API_KEY"):
        platform, model = ModelPlatformType.ZHIPU, ModelType.GLM_4_AIR
    elif os.getenv("OPENAI_API_KEY"):
        platform, model = ModelPlatformType.OPENAI, ModelType.GPT_4O
    else:
        platform, model = ModelPlatformType.GEMINI, ModelType.GEMINI_2_0_FLASH

    agent = PolicyDocumentAgent(
        rag_pipeline=pipeline,
        model_type=model,
        model_platform=platform,
        api_key=api_key,
    )
    agents[db_id] = agent
    return agent
