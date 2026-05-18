# ============================================================
# Dockerfile for eco-policy-agent backend only
# Frontend is deployed separately (e.g. Vercel, Nginx, CDN)
# ============================================================

# ── Stage 1: Install Python dependencies ────────────────────
FROM python:3.13-slim AS python-deps

# Install build dependencies for psutil and other compiled packages
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    python3-dev \
    libc6-dev \
    && rm -rf /var/lib/apt/lists/*

# Install uv for fast dependency resolution
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_SYSTEM_PYTHON=1

WORKDIR /app

# Copy dependency manifests first (cache layer)
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# Remove build dependencies to keep image small
RUN apt-get purge -y --auto-remove gcc python3-dev libc6-dev

# ── Stage 2: Final runtime image ────────────────────────────
FROM python:3.13-slim

# Copy uv from the deps stage
COPY --from=python-deps /usr/local/bin/uv /usr/local/bin/uv
# Copy installed Python packages
COPY --from=python-deps /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH="/app/src:$PYTHONPATH"

WORKDIR /app

# Copy application source
COPY src/ ./src/
COPY .env.example .env.example

# Create persistent data directory
RUN mkdir -p data/databases

# Default environment (overridable at runtime)
ENV BACKEND_HOST=0.0.0.0 \
    BACKEND_PORT=8000

EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

CMD ["uv", "run", "uvicorn", "schema_to_workforce.backend.app:app", "--host", "0.0.0.0", "--port", "8000"]
