#!/bin/bash
# Developer productivity tools for eco-policy-agent

set -e

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

log_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

# ============================================================================
# Quick Development Commands
# ============================================================================

# Quick install dependencies
dev_install() {
    log_info "Installing dependencies..."
    pip install -e ".[dev]"
    log_info "Dependencies installed!"
}

# Quick index
dev_index() {
    log_info "Indexing documents..."
    python -m eco_policy_agent.cli_enhanced index data/raw/*.pdf 2>/dev/null || \
    python -m eco_policy_agent.cli_enhanced index data/raw/*.txt
}

# Quick query
dev_query() {
    if [ -z "$1" ]; then
        log_warn "Usage: devtools query '<your query>'"
        return 1
    fi
    python -m eco_policy_agent.cli_enhanced query "$1"
}

# Quick serve
dev_serve() {
    log_info "Starting development server..."
    python -m eco_policy_agent.cli_enhanced serve --reload
}

# Quick webui
dev_webui() {
    log_info "Starting web UI..."
    python -m eco_policy_agent.cli_enhanced webui
}

# Quick test
dev_test() {
    log_info "Running tests..."
    pytest tests/ -v
}

# Quick lint
dev_lint() {
    log_info "Running linters..."
    ruff check src/ tests/
    ruff format --check src/ tests/
}

# Quick format
dev_format() {
    log_info "Formatting code..."
    ruff format src/ tests/
    log_info "Code formatted!"
}

# ============================================================================
# Code Quality Commands
# ============================================================================

# Check code quality
dev_check() {
    log_info "Running code quality checks..."
    
    echo "1. Type checking (mypy)..."
    mypy src/eco_policy_agent || true
    
    echo "2. Security check (bandit)..."
    bandit -r src/eco_policy_agent || true
    
    echo "3. Linting (ruff)..."
    ruff check src/ tests/
    
    log_info "Checks complete!"
}

# Fix code quality issues
dev_fix() {
    log_info "Fixing code quality issues..."
    
    echo "1. Auto-fixing with ruff..."
    ruff check --fix src/ tests/
    
    echo "2. Formatting code..."
    ruff format src/ tests/
    
    log_info "Issues fixed!"
}

# ============================================================================
# Database Commands
# ============================================================================

# Reset vector database
dev_reset_db() {
    log_warn "This will delete all indexed data!"
    read -p "Are you sure? [y/N] " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        rm -rf data/chroma_db
        rm -rf data/query_cache
        log_info "Database reset complete!"
    else
        log_info "Cancelled"
    fi
}

# Show database stats
dev_db_stats() {
    log_info "Database statistics:"
    echo "Vector DB:"
    du -sh data/chroma_db 2>/dev/null || echo "  Not found"
    echo "Cache:"
    du -sh data/query_cache 2>/dev/null || echo "  Not found"
}

# ============================================================================
# Testing Commands
# ============================================================================

# Run unit tests
dev_test_unit() {
    log_info "Running unit tests..."
    pytest tests/ -m unit -v
}

# Run integration tests
dev_test_integration() {
    log_info "Running integration tests..."
    pytest tests/ -m integration -v
}

# Run all tests with coverage
dev_test_coverage() {
    log_info "Running tests with coverage..."
    pytest tests/ --cov=src/eco_policy_agent --cov-report=html
    log_info "Coverage report: htmlcov/index.html"
}

# Run performance tests
dev_test_perf() {
    log_info "Running performance tests..."
    pytest tests/benchmark.py -v
}

# ============================================================================
# Docker Commands
# ============================================================================

# Build Docker image
dev_docker_build() {
    log_info "Building Docker image..."
    docker build -t eco-policy-agent:dev .
}

# Run in Docker
dev_docker_run() {
    log_info "Running in Docker..."
    docker run -it --rm \
        -v $(pwd)/data:/app/data \
        -p 8000:8000 \
        -p 8501:8501 \
        eco-policy-agent:dev
}

# ============================================================================
# Monitoring Commands
# ============================================================================

# Show metrics
dev_metrics() {
    log_info "Fetching metrics..."
    curl -s http://localhost:8000/metrics | head -20
}

# Show health
dev_health() {
    log_info "Checking health..."
    curl -s http://localhost:8000/health | python -m json.tool
}

# ============================================================================
# Utilities
# ============================================================================

# Show help
dev_help() {
    cat << EOF
Developer Tools for Eco-Policy-Agent

Quick Commands:
    install     Install dependencies
    index       Index documents
    query       Query system (usage: devtools query '<query>')
    serve       Start API server with auto-reload
    webui       Start web UI
    test        Run all tests
    lint        Run linters
    format      Format code

Code Quality:
    check       Run all code quality checks
    fix         Auto-fix code quality issues

Database:
    reset_db    Reset vector database
    db_stats    Show database statistics

Testing:
    test_unit       Run unit tests
    test_integration Run integration tests
    test_coverage   Run tests with coverage
    test_perf       Run performance tests

Docker:
    docker_build  Build Docker image
    docker_run    Run in Docker

Monitoring:
    metrics       Show Prometheus metrics
    health        Show health status

Examples:
    devtools install
    devtools query "trade provisions"
    devtools serve
    devtools test_coverage
EOF
}

# ============================================================================
# Main
# ============================================================================

case "${1:-help}" in
    install)
        dev_install
        ;;
    index)
        dev_index
        ;;
    query)
        dev_query "$2"
        ;;
    serve)
        dev_serve
        ;;
    webui)
        dev_webui
        ;;
    test)
        dev_test
        ;;
    lint)
        dev_lint
        ;;
    format)
        dev_format
        ;;
    check)
        dev_check
        ;;
    fix)
        dev_fix
        ;;
    reset_db)
        dev_reset_db
        ;;
    db_stats)
        dev_db_stats
        ;;
    test_unit)
        dev_test_unit
        ;;
    test_integration)
        dev_test_integration
        ;;
    test_coverage)
        dev_test_coverage
        ;;
    test_perf)
        dev_test_perf
        ;;
    docker_build)
        dev_docker_build
        ;;
    docker_run)
        dev_docker_run
        ;;
    metrics)
        dev_metrics
        ;;
    health)
        dev_health
        ;;
    help|--help|-h)
        dev_help
        ;;
    *)
        log_warn "Unknown command: $1"
        dev_help
        exit 1
        ;;
esac
