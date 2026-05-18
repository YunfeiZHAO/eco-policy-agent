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


def _get_llm_models() -> dict[str, dict[str, str]]:
    """Dynamically discover available LLM models from CamelAI."""
    from camel.types import ModelType

    # Platform detection methods and their display names
    platforms = {
        "openai": ("is_openai", "OpenAI"),
        "minimax": ("is_minimax", "MiniMax"),
        "zhipu": ("is_zhipuai", "Zhipu"),
        "google": ("is_gemini", "Google"),
    }

    # Model name formatting: convert ENUM_NAME to "Readable Name"
    def format_name(name: str, platform: str) -> str:
        # Keep GPT prefix for OpenAI, remove others
        if platform == "openai":
            name = name.replace("GPT_", "GPT-")
        elif platform == "zhipu":
            name = name.replace("GLM_", "GLM-")
        elif platform == "google":
            name = name.replace("GEMINI_", "Gemini-")
        elif platform == "minimax":
            # Remove MINIMAX_ prefix entirely (platform name already says MiniMax)
            name = name.replace("MINIMAX_", "")

        # Convert version separators: M2_7 → M2.7, 4_1 → 4.1
        import re
        name = re.sub(r'_(\d+)(_|$)', r'.\1', name)

        # Handle 4O → 4o (model version suffixes)
        name = re.sub(r'(\d)O$', r'\1o', name)
        name = re.sub(r'(\d)O_', r'\1o_', name)

        # Convert remaining underscores to hyphens for readability
        name = name.replace("_", "-")

        # Ensure proper capitalization
        parts = name.split("-")
        result = []
        for part in parts:
            if part.upper() == part and len(part) > 1:
                # Keep short uppercase parts as-is (GPT, GLM, M2, etc.)
                if len(part) <= 4:
                    result.append(part)
                else:
                    result.append(part.capitalize())
            else:
                result.append(part)
        return "-".join(result)

    models: dict[str, dict[str, str]] = {}

    for platform_key, (check_attr, display_name) in platforms.items():
        platform_models: dict[str, str] = {}

        for name in dir(ModelType):
            if not name.startswith("_") and name.isupper():
                try:
                    mt = getattr(ModelType, name)
                    # Check if this model belongs to this platform
                    if hasattr(mt, check_attr) and getattr(mt, check_attr):
                        # Skip DEFAULT and stub models
                        if name in ("DEFAULT", "STUB"):
                            continue
                        # Create display label
                        formatted = format_name(name, platform_key)
                        label = f"{display_name} {formatted}"
                        platform_models[name] = label
                except Exception:
                    pass

        if platform_models:
            # Sort by name
            models[platform_key] = dict(sorted(platform_models.items()))

    # Add preset custom models (OpenAI-compatible endpoints)
    # These are not in CamelAI's ModelType enum but can be used via raw string
    models["custom"] = {
        "mimo-v2.5": "MiMo v2.5 (Xiaomi)",
        "mimo-v2.5-flash": "MiMo v2.5 Flash (Xiaomi)",
    }

    return models


# Dynamically load models from CamelAI
LLM_MODELS = _get_llm_models()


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
