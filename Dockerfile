# Multi-stage Dockerfile for eco-policy-agent
# Reduces final image size by separating build and runtime dependencies

# Stage 1: Builder
FROM python:3.12-slim as builder

# Set working directory
WORKDIR /build

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install uv
RUN pip install --no-cache-dir uv

# Copy dependency files
COPY pyproject.toml uv.lock ./

# Install dependencies to a temporary location
RUN uv sync --no-dev --frozen

# Stage 2: Runtime
FROM python:3.12-slim as runtime

# Set working directory
WORKDIR /app

# Install runtime dependencies only
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    psutil \
    && rm -rf /var/lib/apt/lists/*

# Copy uv and installed packages from builder
COPY --from=builder /usr/local/bin/uv /usr/local/bin/uv
COPY --from=builder /build/.venv /app/.venv

# Ensure Python uses the venv
ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONPATH="/app/src:$PATH"
ENV PYTHONUNBUFFERED=1

# Copy application code
COPY src/ ./src/
COPY data/ ./data/
COPY scripts/healthcheck.py ./scripts/

# Create directories for data
RUN mkdir -p data/raw data/processed data/chroma_db

# Create non-root user for security
RUN useradd -m -u 1000 appuser && \
    chown -R appuser:appuser /app

USER appuser

# Expose port for web UI
EXPOSE 8501

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python scripts/healthcheck.py || exit 1

# Default command shows help
CMD ["eco-policy-agent", "--help"]
