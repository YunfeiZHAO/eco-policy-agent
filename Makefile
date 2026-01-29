.PHONY: help install install-dev install-web test lint format clean build run run-web run-web-enhanced run-api benchmark docker-build docker-run docs setup check-env quickstart dev-mode backup backup-restore backup-list backup-cleanup perf-test analytics health

# Default target
help:
	@echo "Eco-Policy-Agent - Available Commands:"
	@echo ""
	@echo "Setup & Installation:"
	@echo "  make setup         - Run interactive setup wizard"
	@echo "  make check-env     - Validate environment configuration"
	@echo "  make quickstart    - Run interactive quickstart guide"
	@echo "  make install       - Install dependencies"
	@echo "  make install-dev   - Install development dependencies"
	@echo "  make install-web   - Install web UI dependencies"
	@echo ""
	@echo "Development:"
	@echo "  make test          - Run tests"
	@echo "  make lint          - Run linting"
	@echo "  make format        - Format code"
	@echo "  make clean         - Clean build artifacts"
	@echo ""
	@echo "Running:"
	@echo "  make build         - Build the project"
	@echo "  make run           - Run CLI (interactive mode)"
	@echo "  make run-web       - Run web UI (original)"
	@echo "  make run-web-enhanced - Run enhanced web UI with hyperparameters"
	@echo "  make run-api       - Run REST API server"
	@echo "  make benchmark     - Run performance benchmarks"
	@echo ""
	@echo "Docker:"
	@echo "  make docker-build  - Build Docker image"
	@echo "  make docker-run    - Run Docker container"
	@echo ""
	@echo "Documentation:"
	@echo "  make docs          - Show documentation links"
	@echo ""
	@echo "Utilities:"
	@echo "  make backup        - Create data backup"
	@echo "  make backup-list   - List all backups"
	@echo "  make backup-restore - Restore from backup"
	@echo "  make backup-cleanup - Remove old backups"
	@echo "  make perf-test     - Run performance tests"
	@echo "  make analytics     - Show code analytics"
	@echo "  make health        - Run project health check"

# Installation
install:
	uv sync

install-dev:
	uv sync --dev
	pre-commit install

install-web:
	uv sync --extra web

# Testing
test:
	uv run pytest tests/ -v

test-coverage:
	uv run pytest tests/ --cov=src/eco_policy_agent --cov-report=html --cov-report=term

test-integration:
	uv run pytest tests/test_integration_sample_data.py -v -s

test-unit:
	uv run pytest tests/test_rag_system.py -v

# Code quality
lint:
	uv run ruff check .
	uv run mypy src/ --ignore-missing-imports
	uv run bandit -r src/

format:
	uv run ruff check . --fix
	uv run ruff format .

format-check:
	uv run ruff format --check .

# Security
security:
	uv run safety check
	uv run bandit -r src/ -f json -o bandit-report.json

# Cleaning
clean:
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".ruff_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
	rm -rf htmlcov/ .coverage benchmarks/*.json

clean-all: clean
	rm -rf .venv/ uv.lock
	rm -rf data/chroma_db/
	rm -rf data/processed/*

# Building
build:
	uv build

# Running
run:
	uv run eco-policy-agent interactive

run-web:
	uv run eco-policy-agent-web

run-web-enhanced:
	uv run eco-policy-agent-web-enhanced

run-api:
	uv run eco-policy-agent-api

# Indexing
index-sample:
	uv run eco-policy-agent index

# Benchmarking
benchmark:
	uv run python tests/benchmark.py

# Docker
docker-build:
	docker build -t eco-policy-agent:latest .

docker-build-no-cache:
	docker build --no-cache -t eco-policy-agent:latest .

docker-run:
	docker-compose up

docker-run-dev:
	docker-compose --profile dev up

docker-stop:
	docker-compose down

# Documentation
docs:
	@echo "Documentation available at:"
	@echo "  - User Guide: docs/USER_GUIDE.md"
	@echo "  - API Reference: docs/API.md"
	@echo "  - Development: docs/DEVELOPMENT.md"
	@echo "  - Architecture: docs/ARCHITECTURE.md"

# Pre-commit
pre-commit:
	uv run pre-commit run --all-files

pre-commit-update:
	uv run pre-commit autoupdate

# Development helpers
dev-setup: install-dev
	@echo "Development environment ready!"
	@echo "Pre-commit hooks installed:"
	@pre-commit --version

# CI/CD local testing
ci-local: lint test-coverage security
	@echo "Local CI checks passed!"

# Quality checks
quality: lint test-coverage
	@echo "Quality checks completed!"

# Release (requires git tag)
release:
	@if [ -z "$(VERSION)" ]; then \
		echo "Usage: make release VERSION=v0.1.0"; \
		exit 1; \
	fi
	@echo "Creating release $(VERSION)"
	git tag $(VERSION)
	git push origin $(VERSION)

# Setup & Validation
setup:
	uv run python scripts/setup.py

check-env:
	uv run python scripts/check_environment.py

quickstart:
	uv run python scripts/quickstart.py

# Quick start (legacy)
quickstart-legacy: install
	@echo "Quick start complete!"
	@echo ""
	@echo "1. Place PDF documents in data/raw/"
	@echo "2. Run: make index-sample"
	@echo "3. Run: make run"
	@echo ""
	@echo "Or launch web UI: make run-web"

# Backup and Restore
backup:
	uv run python scripts/backup.py create

backup-list:
	uv run python scripts/backup.py list

backup-restore:
	@read -p "Enter backup name to restore: " name; \
	uv run python scripts/backup.py restore $$name

backup-cleanup:
	uv run python scripts/backup.py cleanup --keep 5

# Performance Testing
perf-test:
	@echo "Running performance tests..."
	@if [ -z "$(FILE)" ]; then \
		echo "Usage: make perf-test FILE=data/raw/sample.txt"; \
		exit 1; \
	fi
	uv run python scripts/performance_test.py $(FILE)

# Analytics and Health
analytics:
	uv run python scripts/code_analytics.py

health:
	uv run python scripts/project_health.py

# Help
.DEFAULT_GOAL := help
