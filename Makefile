.PHONY: help setup install dev run backend frontend build start \
       test test-py test-private test-network test-frontend lint lint-all check \
       eval-prepare eval-smoke eval-run eval-score \
       docker-build docker-run docker-stop

# ── Variables (override on the command line, e.g. make eval-smoke PDF=...) ──
MODEL     ?= qwen3.6-27b
PDF       ?=
QUESTIONS ?= 1.1.1,1.3.5,2.2.1
OUT       ?= runs/$(basename $(notdir $(PDF)))_$(MODEL)
RUN       ?= $(OUT)
GOLD      ?=
DATA      ?= $(DCA_PRIVATE_DATA)
NETWORK_TESTS := tests/test_basic_functionality.py tests/test_rag_system.py
LOAD_ENV  := set -a; [ ! -f .env ] || . ./.env; set +a;

help:
	@echo "Setup / run"
	@echo "  make setup                       install Python (with dev extra) and frontend deps"
	@echo "  make run                         backend :8000 + frontend :5173"
	@echo "Tests"
	@echo "  make test                        offline Python tests + frontend tests"
	@echo "  make test-private DATA=/path/测试  also run tests that need the private PDFs"
	@echo "  make test-network                tests that download the embedding model"
	@echo "  make lint                        ruff on scripts/eval (lint-all: whole repo, report only)"
	@echo "  make check                       lint + test + frontend build"
	@echo "Evaluation (spec 09)"
	@echo "  make eval-prepare PDF=...        index + freeze inputs, no model calls"
	@echo "  make eval-smoke PDF=...          run QUESTIONS ($(QUESTIONS)) on PDF"
	@echo "  make eval-run PDF=...            run all 15 questions on PDF"
	@echo "  make eval-score RUN=... GOLD=... score a run against a gold JSON"
	@echo "  vars: MODEL=$(MODEL) OUT=runs/<pdf>_<model>"

setup:
	uv sync --extra dev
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

# ── Tests ────────────────────────────────────────────────
test: test-py test-frontend

test-py:
	uv run pytest tests -q $(addprefix --deselect ,$(NETWORK_TESTS))

test-private:
	@[ -n "$(DATA)" ] || { echo "Set DATA=/path/to/测试 (folder with the private PDFs)"; exit 1; }
	DCA_PRIVATE_DATA="$(DATA)" uv run pytest tests -q -rs $(addprefix --deselect ,$(NETWORK_TESTS))

test-network:
	uv run pytest -q $(NETWORK_TESTS)

test-frontend:
	cd frontend && npx vitest run

# Gate only code that is lint-clean today (main already carries ~60 ruff
# findings in src/ and tests/). lint-all shows everything, without failing.
lint:
	uv run ruff check scripts/eval tests/test_eval_reporting.py

lint-all:
	-uv run ruff check src tests scripts/eval --statistics

check: lint test build

# ── Evaluation (docs/specs/09-evaluation.md) ─────────────
eval-prepare:
	@[ -n "$(PDF)" ] || { echo "Set PDF=/path/to/agreement.pdf"; exit 1; }
	$(LOAD_ENV) uv run python scripts/eval/run.py --pdf "$(PDF)" --model $(MODEL) --output "$(OUT)_prepare" --prepare-only

eval-smoke:
	@[ -n "$(PDF)" ] || { echo "Set PDF=/path/to/agreement.pdf"; exit 1; }
	$(LOAD_ENV) uv run python scripts/eval/run.py --pdf "$(PDF)" --model $(MODEL) --question-ids $(QUESTIONS) --output "$(OUT)_smoke"

eval-run:
	@[ -n "$(PDF)" ] || { echo "Set PDF=/path/to/agreement.pdf"; exit 1; }
	$(LOAD_ENV) uv run python scripts/eval/run.py --pdf "$(PDF)" --model $(MODEL) --output "$(OUT)"

eval-score:
	@[ -n "$(GOLD)" ] || { echo "Set GOLD=/path/to/gold.json (and RUN=runs/...)"; exit 1; }
	uv run python scripts/eval/score.py --run "$(RUN)" --gold "$(GOLD)"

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
