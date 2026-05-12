.PHONY: setup install dev run backend frontend build start test

setup:
	uv sync --all-extras --dev
	cd frontend && npm install

install: setup

dev:
	uv run honcho start -f Procfile.dev

run: dev

backend:
	set -a; [ ! -f .env ] || . ./.env; set +a; uv run uvicorn schema_to_workforce.backend.app:app --reload --reload-exclude .env --host $${BACKEND_HOST:-0.0.0.0} --port $${BACKEND_PORT:-8000}

frontend:
	set -a; [ ! -f .env ] || . ./.env; set +a; cd frontend && npm run dev -- --host $${FRONTEND_HOST:-0.0.0.0} --port $${FRONTEND_PORT:-5173}

build:
	cd frontend && npm run build

start:
	set -a; [ ! -f .env ] || . ./.env; set +a; uv run uvicorn schema_to_workforce.backend.app:app --host $${BACKEND_HOST:-0.0.0.0} --port $${BACKEND_PORT:-8000}

test:
	uv run pytest
