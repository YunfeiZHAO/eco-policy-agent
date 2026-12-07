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
from schema_to_workforce.utils.provider_registry import QWEN_DEFAULT_BASE_URL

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

_logger = logging.getLogger(__name__)

# Field name → environment variable name
_KEY_ENV_MAP = {
    "openai_api_key": "OPENAI_API_KEY",
    "anthropic_api_key": "ANTHROPIC_API_KEY",
    "google_api_key": "GOOGLE_API_KEY",
    "zhipu_api_key": "ZHIPU_API_KEY",
    "minimax_api_key": "MINIMAX_API_KEY",
    "deepseek_api_key": "DEEPSEEK_API_KEY",
    "qwen_api_key": "QWEN_API_KEY",
}
_CONFIG_ENV_MAP = {"qwen_base_url": "QWEN_BASE_URL"}

# SSM prefix: set SSM_PARAMETER_PREFIX=/eco-policy/prod (or any path) to enable SSM storage.
# When set, GET /api/keys loads from SSM on startup; PUT /api/keys writes to SSM.
# When unset, falls back to writing the local .env file (development only).
_SSM_PREFIX = os.getenv("SSM_PARAMETER_PREFIX", "").rstrip("/")

# .env file path — configurable via ENV_FILE_PATH for Docker compatibility.
# Default resolves correctly both locally (4 parents up from app.py = project root)
# and can be overridden to /app/.env via the ENV_FILE_PATH env var in Docker.
_ENV_FILE = Path(os.getenv("ENV_FILE_PATH", "") or (Path(__file__).resolve().parent.parent.parent.parent / ".env"))


def _ssm_client():
    """Return a boto3 SSM client, or None if boto3 / credentials are unavailable."""
    try:
        import boto3
        region = os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION", "eu-west-3")
        return boto3.client("ssm", region_name=region)
    except Exception:
        return None


def _load_keys_from_ssm() -> None:
    """Pull API keys from SSM Parameter Store into os.environ (called at startup)."""
    if not _SSM_PREFIX:
        return
    client = _ssm_client()
    if client is None:
        return
    try:
        resp = client.get_parameters_by_path(
            Path=_SSM_PREFIX, WithDecryption=True
        )
        for param in resp.get("Parameters", []):
            # /eco-policy/prod/OPENAI_API_KEY → OPENAI_API_KEY
            env_var = param["Name"].split("/")[-1]
            if env_var in _KEY_ENV_MAP.values() and param.get("Value"):
                os.environ[env_var] = param["Value"]
                _logger.info("Loaded %s from SSM", env_var)
    except Exception as exc:
        _logger.warning("Could not load keys from SSM (%s): %s", _SSM_PREFIX, exc)


def _save_key_to_ssm(env_var: str, value: str) -> bool:
    """Write a single key to SSM Parameter Store. Returns True on success."""
    if not _SSM_PREFIX:
        return False
    client = _ssm_client()
    if client is None:
        return False
    try:
        client.put_parameter(
            Name=f"{_SSM_PREFIX}/{env_var}",
            Value=value,
            Type="SecureString",
            Overwrite=True,
        )
        _logger.info("Saved %s to SSM", env_var)
        return True
    except Exception as exc:
        _logger.warning("Could not save %s to SSM: %s", env_var, exc)
        return False


def _write_env_file() -> None:
    """Persist current API keys to the local .env file (development fallback).

    Silently skips on permission errors so a missing/read-only file never
    causes a 500 in production.
    """
    try:
        lines: list[str] = []
        if _ENV_FILE.exists():
            for line in _ENV_FILE.read_text().splitlines():
                key = line.split("=", 1)[0].strip()
                if key not in (*_KEY_ENV_MAP.values(), *_CONFIG_ENV_MAP.values()):
                    lines.append(line)
        for env_var in _KEY_ENV_MAP.values():
            val = os.getenv(env_var, "")
            if val:
                lines.append(f"{env_var}={val}")
        for env_var in _CONFIG_ENV_MAP.values():
            val = os.getenv(env_var, "")
            if val:
                lines.append(f"{env_var}={val}")
        _ENV_FILE.write_text("\n".join(lines) + "\n")
    except OSError as exc:
        _logger.warning(
            "Could not persist API keys to %s (%s) — keys active for this session only.",
            _ENV_FILE, exc,
        )


# Load keys from SSM at import time (no-op when SSM_PARAMETER_PREFIX is not set)
_load_keys_from_ssm()


class ApiKeysPayload(BaseModel):
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None
    google_api_key: str | None = None
    zhipu_api_key: str | None = None
    minimax_api_key: str | None = None
    deepseek_api_key: str | None = None
    qwen_api_key: str | None = None
    qwen_base_url: str | None = None


@app.get("/api/keys", tags=["system"])
def get_api_keys():
    """Return which API keys are currently configured (masked)."""

    def _mask(key: str | None) -> str | None:
        if not key:
            return None
        return key[:4] + "..." + key[-4:] if len(key) > 8 else "****"

    return {**{field: _mask(os.getenv(env_var)) for field, env_var in _KEY_ENV_MAP.items()},
            "qwen_base_url": os.getenv("QWEN_BASE_URL") or QWEN_DEFAULT_BASE_URL}


@app.put("/api/keys", tags=["system"])
def set_api_keys(payload: ApiKeysPayload):
    """Set API keys at runtime and persist them (SSM in production, .env locally)."""
    deps.agents.clear()

    updated_fields: list[str] = []
    needs_env_write = False
    for field, env_var in _KEY_ENV_MAP.items():
        val = getattr(payload, field)
        if val is not None:
            os.environ[env_var] = val
            updated_fields.append(field)
            # SSM first (production); fall back to .env file (local dev)
            if not _save_key_to_ssm(env_var, val):
                needs_env_write = True

    if payload.qwen_base_url is not None:
        os.environ["QWEN_BASE_URL"] = payload.qwen_base_url.strip().rstrip("/") or QWEN_DEFAULT_BASE_URL
        updated_fields.append("qwen_base_url")
        needs_env_write = True

    if not updated_fields:
        raise HTTPException(status_code=400, detail="No API keys provided")

    if needs_env_write:
        _write_env_file()

    return {"detail": "API keys updated", "updated_fields": updated_fields}


@app.get("/health", tags=["system"])
def health():
    from schema_to_workforce.rag.evidence_context import EVIDENCE_VERSION
    return {"status": "ok", "demo_version": "1207",
            "evidence_version": EVIDENCE_VERSION,
            "source_root": str(Path(__file__).resolve().parents[3])}


@app.get("/api/models", tags=["system"])
def get_available_models():
    """Return all enabled LLM models for the workflow selector."""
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
        "models": registry.get_all_model_options(),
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
