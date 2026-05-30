# syntax=docker/dockerfile:1
FROM python:3.12-slim
WORKDIR /app

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Install runtime deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy lockfile and install dependencies (skip building the project itself)
COPY pyproject.toml uv.lock README.md LICENSE ./

# Copy source and install the project
COPY src/ ./
COPY .env.example /app/.env
RUN uv sync --frozen

# Create data directory and non-root user
RUN mkdir -p /app/data/databases && \
    useradd --create-home --shell /bin/bash appuser && \
    chown -R appuser /app

USER appuser

ENV PYTHONUNBUFFERED=1
ENV PATH="/app/.venv/bin:$PATH"
# Explicit .env path so the backend finds it correctly inside the container
# (COPY src/ ./ puts app.py at /app/schema_to_workforce/backend/app.py,
#  which is one level shallower than the local dev layout)
ENV ENV_FILE_PATH=/app/.env

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

CMD uvicorn schema_to_workforce.backend.app:app --host 0.0.0.0 --port 8000