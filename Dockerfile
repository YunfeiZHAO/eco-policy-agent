FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

COPY pyproject.toml uv.lock LICENSE README.md ./
COPY src/ ./src/

RUN uv sync --frozen --no-dev

ENV BACKEND_HOST=0.0.0.0 \
    BACKEND_PORT=8000

EXPOSE 8000

ENTRYPOINT ["sh", "-c", "exec uv run uvicorn schema_to_workforce.backend.app:app --host ${BACKEND_HOST} --port ${BACKEND_PORT}"]