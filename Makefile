.PHONY: setup install dev run backend frontend build start test \
       docker-build docker-run docker-stop

setup:
	uv sync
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

# ── Win ──────────────────────────────────────────────────
run_win:
	pwsh -ExecutionPolicy Bypass -File scripts/run_win.ps1

# ── Docker ──────────────────────────────────────────────────

IMAGE_NAME := eco-policy-agent

docker-build:
	docker build -t $(IMAGE_NAME) .

docker-run: docker-build
	- docker stop eco-policy-agent 2>/dev/null || true
	- docker rm eco-policy-agent 2>/dev/null || true
	docker run -d \
		--name eco-policy-agent \
		--restart unless-stopped \
		-p 8000:8000 \
		-v $$(pwd)/data:/app/data \
		--env-file .env \
		$(IMAGE_NAME)

docker-stop:
	docker stop eco-policy-agent && docker rm eco-policy-agent
