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


# ── Database ────────────────────────────────────────────────────────────────

class CreateDatabaseRequest(BaseModel):
    name: str
    embedding_model: str = "all-MiniLM-L6-v2"
    chunking_strategy: str = "hierarchical"
    chunk_size: int = 512
    chunk_overlap: int = 50
    use_enhanced: bool = True
    description: str = ""


class UpdateDatabaseRequest(BaseModel):
    name: str | None = None
    embedding_model: str | None = None
    chunking_strategy: str | None = None
    chunk_size: int | None = None
    chunk_overlap: int | None = None
    description: str | None = None


# ── Retrieval ───────────────────────────────────────────────────────────────

class QueryRequest(BaseModel):
    query: str
    raw_question: str | None = None
    semantic_explanation: str | None = None
    coding_scheme: str | None = None
    top_k: int = 5
    method: str = "hybrid"
    hybrid_alpha: float = Field(default=0.5, ge=0.0, le=1.0, description="Vector weight for hybrid search (0=BM25 only, 1=Vector only)")
    score_threshold: float = Field(default=0.0, ge=0.0, le=1.0, description="Minimum similarity score to include in results")
    bypass_cache: bool = Field(default=False, description="Skip cache and execute fresh query")
    use_reranking: bool | None = Field(default=None, description="Override reranking (enhanced pipeline only)")
    use_query_expansion: bool | None = Field(default=None, description="Override query expansion (enhanced pipeline only)")
    use_judge_agent: bool | None = Field(default=None, description="Enable judge-guided retrieval retry loop (enhanced pipeline only)")
    max_judge_rounds: int | None = Field(default=None, ge=1, le=5, description="Maximum judge retry rounds")
    min_relevant_chunks: int | None = Field(default=None, ge=1, le=10, description="Minimum relevant chunks required before judge stops retrying")


# ── Agent ───────────────────────────────────────────────────────────────────

class AgentQueryRequest(BaseModel):
    question: str
    raw_question: str | None = None
    semantic_explanation: str | None = None
    coding_scheme: str | None = None
    top_k: int = 3
    method: str = "hybrid"
    hybrid_alpha: float = Field(default=0.5, ge=0.0, le=1.0, description="Vector weight for hybrid search")
    max_context_length: int = 2000
    model_name: str | None = Field(default=None, description="Override LLM model (e.g. GLM_4_AIR, GPT_4O)")


class AgentChatRequest(BaseModel):
    message: str
    use_context: bool = True


class AgentQueryWithResultsRequest(BaseModel):
    question: str
    raw_question: str | None = None
    semantic_explanation: str | None = None
    coding_scheme: str | None = None
    results: list[dict]


class MultiAgentAnalysisRequest(BaseModel):
    question: str
    raw_question: str | None = None
    semantic_explanation: str | None = None
    coding_scheme: str | None = None
    results: list[dict]
    answer_model_name: str | None = Field(default=None, description="Override model for the primary answer agent")
    boundary_model_name: str | None = Field(default=None, description="Override model for the boundary agent")
    challenge_model_name: str | None = Field(default=None, description="Override model for the challenge agent")
    result_model_name: str | None = Field(default=None, description="Override model for the result agent")


# ── Config ──────────────────────────────────────────────────────────────────

class HybridAlphaRequest(BaseModel):
    alpha: float = Field(ge=0.0, le=1.0)


class AnnotationRequest(BaseModel):
    is_good: bool | None = None


# ── System ──────────────────────────────────────────────────────────────────

class LLMModelRequest(BaseModel):
    model_name: str = Field(description="LLM model name (e.g. GLM_4_AIR, GPT_4O)")
