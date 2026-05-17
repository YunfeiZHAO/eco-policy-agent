"""Pydantic request / response models shared across routes."""

from __future__ import annotations

from pydantic import BaseModel, Field


# ── Embedding models ────────────────────────────────────────────────────────

EMBEDDING_MODELS = {
    "all-MiniLM-L6-v2": "MiniLM-L6 (Fast, 80MB, 384 dims)",
    "all-mpnet-base-v2": "MPNet-Base (Quality, 420MB, 768 dims)",
    "paraphrase-multilingual-MiniLM-L12-v2": "Multilingual MiniLM (120MB, 384 dims)",
    "text-embedding-3-small": "OpenAI text-embedding-3-small (remote)",
}

CHUNKING_STRATEGIES = {
    "hierarchical": "Hierarchical - Respects document structure",
    "fixed_size": "Fixed Size - Fixed-size chunks with overlap",
    "semantic": "Semantic - Sentence-based with semantic awareness",
    "hybrid": "Hybrid - Combine hierarchical and semantic",
}

LLM_MODELS = {
    "minimax": {
        "MINIMAX_M2_7": "MiniMax 2.7 (Fast, 200K context)",
        "MINIMAX_M2_7_HIGHSPEED": "MiniMax 2.7 HighSpeed (Low latency)",
        "MINIMAX_M2_1": "MiniMax 2.1 (Balanced)",
        "MINIMAX_M2_1_LIGHTNING": "MiniMax 2.1 Lightning (Very fast)",
        "MINIMAX_M2": "MiniMax M2 (General purpose)",
    },
    "zhipu": {
        "GLM_4_AIR": "GLM-4 Air (Balanced)",
        "GLM_4": "GLM-4 (General Purpose)",
        "GLM_3_TURBO": "GLM-3 Turbo (Fast)",
        "GLM_4_PLUS": "GLM-4 Plus (Complex Analysis)",
    },
    "openai": {
        "GPT_4O": "GPT-4o (Latest)",
        "GPT_4_TURBO": "GPT-4 Turbo",
        "GPT_3_5_TURBO": "GPT-3.5 Turbo (Fast)",
        "GPT_4": "GPT-4",
    },
    "google": {
        "GEMINI_2_0_FLASH": "Gemini 2.0 Flash (Fast)",
        "GEMINI_1_5_PRO": "Gemini 1.5 Pro (Quality)",
    },
}


# ── Workflow ──────────────────────────────────────────────────────────────────

class AgentModelConfig(BaseModel):
    """Model configuration for a single agent/stage."""
    model: str | None = None  # Model key (e.g., "MINIMAX_M2_7"), null = use global default
    provider: str | None = None  # Provider override (e.g., "minimax"), null = auto-detect


class WorkflowRequest(BaseModel):
    """Request to run the multi-agent workflow."""
    query: str
    top_k: int = 5
    method: str = "hybrid"
    hybrid_alpha: float = 0.5
    score_threshold: float = 0.0
    bypass_cache: bool = False
    use_reranking: bool | None = None
    use_query_expansion: bool | None = None
    # Per-stage model configuration (optional)
    global_model: str | None = None  # Global default model for all stages
    stage_models: dict[str, AgentModelConfig] | None = None  # Per-stage overrides
    # Judge agent configuration
    num_judges: int = 3  # Number of judge agents (1-5)
    judge_models: list[str] | None = None  # Specific model for each judge


# ── Database ────────────────────────────────────────────────────────────────

class CreateDatabaseRequest(BaseModel):
    name: str
    embedding_model: str = "all-MiniLM-L6-v2"
    chunking_strategy: str = "hierarchical"
    chunk_size: int = 512
    chunk_overlap: int = 50
    use_enhanced: bool = True
    description: str = ""


# ── Retrieval ───────────────────────────────────────────────────────────────

class QueryRequest(BaseModel):
    query: str
    top_k: int = 5
    method: str = "hybrid"
    hybrid_alpha: float = Field(default=0.5, ge=0.0, le=1.0, description="Vector weight for hybrid search (0=BM25 only, 1=Vector only)")
    score_threshold: float = Field(default=0.0, ge=0.0, le=1.0, description="Minimum similarity score to include in results")
    bypass_cache: bool = Field(default=False, description="Skip cache and execute fresh query")
    use_reranking: bool | None = Field(default=None, description="Override reranking (enhanced pipeline only)")
    use_query_expansion: bool | None = Field(default=None, description="Override query expansion (enhanced pipeline only)")


# ── Agent ───────────────────────────────────────────────────────────────────

class AgentQueryRequest(BaseModel):
    question: str
    top_k: int = 3
    method: str = "hybrid"
    hybrid_alpha: float = Field(default=0.5, ge=0.0, le=1.0, description="Vector weight for hybrid search")
    max_context_length: int = 2000
    model_name: str | None = Field(default=None, description="Override LLM model (e.g. GLM_4_AIR, GPT_4O)")


class AgentChatRequest(BaseModel):
    message: str
    use_context: bool = True


# ── Config ──────────────────────────────────────────────────────────────────

class HybridAlphaRequest(BaseModel):
    alpha: float = Field(ge=0.0, le=1.0)


class AnnotationRequest(BaseModel):
    is_good: bool | None = None


# ── System ──────────────────────────────────────────────────────────────────

class LLMModelRequest(BaseModel):
    model_name: str = Field(description="LLM model name (e.g. GLM_4_AIR, GPT_4O)")
