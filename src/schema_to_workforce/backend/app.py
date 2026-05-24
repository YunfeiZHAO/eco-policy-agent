"""
FastAPI application entry point.

Run with::

    uv run uvicorn schema_to_workforce.backend.app:app --reload
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

# Prevent HuggingFace tokenizer parallelism warnings and threading issues on Windows
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
# Disable ChromaDB telemetry (avoids network socket errors on restricted networks)
os.environ.setdefault("ANONYMIZED_TELEMETRY", "false")
os.environ.setdefault("CHROMA_ANONYMIZED_TELEMETRY", "false")

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from schema_to_workforce.backend import deps
from schema_to_workforce.backend.routes import (
    agent,
    databases,
    history,
    retrieval,
    single_agent,
    workflow,
    workforce,
)
from schema_to_workforce.backend.schemas import CHUNKING_STRATEGIES, EMBEDDING_MODELS
from schema_to_workforce.rag.database_manager import DatabaseManager

load_dotenv()


@asynccontextmanager
async def lifespan(app: FastAPI):
    deps.db_manager = DatabaseManager(base_path="data/databases")
    yield
    deps.pipelines.clear()
    deps.agents.clear()


app = FastAPI(
    title="Schema-to-Workforce RAG API",
    description="REST API for querying policy documents via RAG pipelines and CamelAI agents.",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS — allow the Vue dev server and production builds
# Set CORS_ORIGINS env var for production (comma-separated), e.g. "https://app.example.com,https://admin.example.com"
_cors_origins = os.getenv("CORS_ORIGINS", "*").split(",")
# When origins is "*", credentials must be False (browser security policy)
_allow_credentials = "*" not in _cors_origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=_allow_credentials,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(databases.router)
app.include_router(retrieval.router)
app.include_router(agent.router)
app.include_router(history.router)
app.include_router(workflow.router)
app.include_router(single_agent.router)
app.include_router(workforce.router)


# ── API key management ────────────────────────────────────────────────────────

_ENV_FILE = Path(__file__).resolve().parent.parent.parent.parent / ".env"

_KEY_ENV_MAP = {
    "openai_api_key": "OPENAI_API_KEY",
    "anthropic_api_key": "ANTHROPIC_API_KEY",
    "google_api_key": "GOOGLE_API_KEY",
    "zhipu_api_key": "ZHIPU_API_KEY",
    "minimax_api_key": "MINIMAX_API_KEY",
}


def _write_env_file() -> None:
    """Write current API keys to .env so they survive server restarts."""
    lines: list[str] = []
    # Preserve existing non-key lines
    if _ENV_FILE.exists():
        for line in _ENV_FILE.read_text().splitlines():
            key = line.split("=", 1)[0].strip()
            if key not in _KEY_ENV_MAP.values():
                lines.append(line)
    # Append current key values
    for env_var in _KEY_ENV_MAP.values():
        val = os.getenv(env_var, "")
        if val:
            lines.append(f"{env_var}={val}")
    _ENV_FILE.write_text("\n".join(lines) + "\n")


class ApiKeysPayload(BaseModel):
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None
    google_api_key: str | None = None
    zhipu_api_key: str | None = None
    minimax_api_key: str | None = None


@app.get("/api/keys", tags=["system"])
def get_api_keys():
    """Return which API keys are currently configured (masked)."""

    def _mask(key: str | None) -> str | None:
        if not key:
            return None
        return key[:4] + "..." + key[-4:] if len(key) > 8 else "****"

    return {
        "openai_api_key": _mask(os.getenv("OPENAI_API_KEY")),
        "anthropic_api_key": _mask(os.getenv("ANTHROPIC_API_KEY")),
        "google_api_key": _mask(os.getenv("GOOGLE_API_KEY")),
        "zhipu_api_key": _mask(os.getenv("ZHIPU_API_KEY")),
        "minimax_api_key": _mask(os.getenv("MINIMAX_API_KEY")),
    }


@app.put("/api/keys", tags=["system"])
def set_api_keys(payload: ApiKeysPayload):
    """Set API keys at runtime and persist to .env file."""
    # Clear cached agents since keys changed
    deps.agents.clear()

    for field, env_var in _KEY_ENV_MAP.items():
        val = getattr(payload, field)
        if val is not None:
            os.environ[env_var] = val

    _write_env_file()
    return {"detail": "API keys updated"}


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok"}


@app.get("/api/models", tags=["system"])
def get_available_models():
    """Return available LLM models for configured providers."""
    from schema_to_workforce.utils.model_utils import get_default_model_key
    from schema_to_workforce.utils.provider_registry import get_provider_registry

    registry = get_provider_registry()
    default_key = get_default_model_key()
    provider_name = None
    if default_key:
        p = registry.get_model_provider(default_key)
        provider_name = p.name if p else None
    return {
        "provider": provider_name,
        "default_model": default_key,
        "models": registry.get_configured_model_options(),
    }


# ── Provider management ──────────────────────────────────────────────────────


@app.get("/api/providers", tags=["providers"])
def list_providers():
    """List all configured providers with their status."""
    from schema_to_workforce.utils.provider_registry import get_provider_registry

    registry = get_provider_registry()
    return [
        {
            "name": p.name,
            "display_name": p.display_name,
            "platform": p.platform,
            "configured": p.is_configured(),
            "enabled": p.enabled,
            "models": p.models,
        }
        for p in registry.list_providers()
    ]


@app.get("/api/providers/{name}", tags=["providers"])
def get_provider(name: str):
    """Get details of a specific provider."""
    from schema_to_workforce.utils.provider_registry import get_provider_registry

    registry = get_provider_registry()
    provider = registry.get_provider(name)
    if not provider:
        raise HTTPException(status_code=404, detail=f"Provider '{name}' not found")
    return {
        "name": provider.name,
        "display_name": provider.display_name,
        "platform": provider.platform,
        "api_key_env": provider.api_key_env,
        "base_url_env": provider.base_url_env,
        "default_base_url": provider.default_base_url,
        "configured": provider.is_configured(),
        "enabled": provider.enabled,
        "models": provider.models,
    }


@app.put("/api/providers/{name}", tags=["providers"])
def update_provider(name: str, updates: dict):
    """Update provider configuration (e.g., enable/disable)."""
    from schema_to_workforce.utils.provider_registry import get_provider_registry

    registry = get_provider_registry()
    allowed_fields = {"enabled", "display_name"}
    filtered = {k: v for k, v in updates.items() if k in allowed_fields}
    provider = registry.update_provider(name, **filtered)
    if not provider:
        raise HTTPException(status_code=404, detail=f"Provider '{name}' not found")
    return {
        "name": provider.name,
        "display_name": provider.display_name,
        "enabled": provider.enabled,
    }


@app.get("/api/config", tags=["system"])
def get_config_options():
    """Return all configurable options for database creation."""
    from schema_to_workforce.utils.provider_registry import get_provider_registry

    return {
        "embedding_models": EMBEDDING_MODELS,
        "chunking_strategies": CHUNKING_STRATEGIES,
        "llm_models": get_provider_registry().get_configured_model_options(),
    }


# ── Serve Vue frontend (production build) ─────────────────────────────────────

_FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent.parent.parent / "frontend" / "dist"
if _FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(_FRONTEND_DIR), html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "schema_to_workforce.backend.app:app",
        host=os.getenv("BACKEND_HOST", "0.0.0.0"),
        port=int(os.getenv("BACKEND_PORT", "8000")),
        reload=True,
    )
