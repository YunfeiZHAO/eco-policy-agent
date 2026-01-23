# Dockerfile for eco-policy-agent

FROM python:3.12-slim

# Set working directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install uv package manager
COPY pyproject.toml uv.lock ./
RUN pip install --no-cache-dir uv

# Install dependencies
RUN uv sync --no-dev

# Copy application code
COPY src/ ./src/
COPY data/ ./data/

# Create directories for data
RUN mkdir -p data/raw data/processed data/chroma_db

# Environment variables
ENV PYTHONPATH=/app/src
ENV PYTHONUNBUFFERED=1

# Expose port for web UI (if added)
EXPOSE 8501

# Default command
CMD ["uv", "run", "eco-policy-agent", "--help"]
