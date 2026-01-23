#!/bin/bash
# Automated deployment script for eco-policy-agent
# Supports: Docker, Kubernetes, and various cloud platforms

set -e  # Exit on error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Configuration
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
COMPOSE_FILE="$PROJECT_ROOT/docker-compose.yml"
K8S_DIR="$PROJECT_ROOT/k8s"

# Functions
log_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

check_dependencies() {
    """Check if required dependencies are installed."""
    log_info "Checking dependencies..."

    # Check Docker
    if ! command -v docker &> /dev/null; then
        log_error "Docker is not installed"
        exit 1
    fi

    # Check Docker Compose
    if ! command -v docker-compose &> /dev/null && ! docker compose version &> /dev/null; then
        log_error "Docker Compose is not installed"
        exit 1
    fi

    log_info "All dependencies found"
}

build_image() {
    """Build Docker image."""
    log_info "Building Docker image..."

    cd "$PROJECT_ROOT"

    # Use docker compose if available, otherwise docker-compose
    if docker compose version &> /dev/null; then
        docker compose build
    else
        docker-compose build
    fi

    log_info "Docker image built successfully"
}

start_services() {
    """Start all services."""
    log_info "Starting services..."

    cd "$PROJECT_ROOT"

    # Create necessary directories
    mkdir -p data/chroma_db
    mkdir -p data/query_cache

    # Start services
    if docker compose version &> /dev/null; then
        docker compose up -d
    else
        docker-compose up -d
    fi

    log_info "Services started"
}

stop_services() {
    """Stop all services."""
    log_info "Stopping services..."

    cd "$PROJECT_ROOT"

    if docker compose version &> /dev/null; then
        docker compose down
    else
        docker-compose down
    fi

    log_info "Services stopped"
}

restart_services() {
    """Restart all services."""
    log_info "Restarting services..."
    stop_services
    start_services
}

show_logs() {
    """Show service logs."""
    log_info "Showing logs (Ctrl+C to exit)..."

    cd "$PROJECT_ROOT"

    if docker compose version &> /dev/null; then
        docker compose logs -f
    else
        docker-compose logs -f
    fi
}

show_status() {
    """Show service status."""
    log_info "Service status:"

    cd "$PROJECT_ROOT"

    if docker compose version &> /dev/null; then
        docker compose ps
    else
        docker-compose ps
    fi
}

run_health_check() {
    """Run health check on services."""
    log_info "Running health check..."

    # Check API
    if curl -s http://localhost:8000/health > /dev/null; then
        log_info "✓ API is healthy"
    else
        log_warn "✗ API is not responding"
    fi

    # Check Web UI
    if curl -s http://localhost:8501 > /dev/null; then
        log_info "✓ Web UI is healthy"
    else
        log_warn "✗ Web UI is not responding"
    fi

    # Check Metrics
    if curl -s http://localhost:9090/metrics > /dev/null; then
        log_info "✓ Metrics endpoint is healthy"
    else
        log_warn "✗ Metrics endpoint is not responding"
    fi
}

deploy_kubernetes() {
    """Deploy to Kubernetes."""
    log_info "Deploying to Kubernetes..."

    # Check kubectl
    if ! command -v kubectl &> /dev/null; then
        log_error "kubectl is not installed"
        exit 1
    fi

    # Apply configurations
    kubectl apply -f "$K8S_DIR/namespace.yaml"
    kubectl apply -f "$K8S_DIR/configmap.yaml"
    kubectl apply -f "$K8S_DIR/secret.yaml"
    kubectl apply -f "$K8S_DIR/deployment.yaml"
    kubectl apply -f "$K8S_DIR/service.yaml"
    kubectl apply -f "$K8S_DIR/ingress.yaml"

    log_info "Kubernetes deployment complete"
    log_info "Waiting for pods to be ready..."
    kubectl wait --for=condition=ready pod -l app=eco-policy-agent -n eco-policy-agent --timeout=300s
}

deploy_cloud_run() {
    """Deploy to Google Cloud Run."""
    log_info "Deploying to Google Cloud Run..."

    # Check gcloud
    if ! command -v gcloud &> /dev/null; then
        log_error "gcloud CLI is not installed"
        exit 1
    fi

    # Build and push image
    PROJECT_ID=$(gcloud config get-value project)
    IMAGE_NAME="eco-policy-agent"
    IMAGE_URI="gcr.io/$PROJECT_ID/$IMAGE_NAME"

    log_info "Building image: $IMAGE_URI"
    docker build -t "$IMAGE_URI" "$PROJECT_ROOT"
    docker push "$IMAGE_URI"

    # Deploy to Cloud Run
    log_info "Deploying to Cloud Run..."
    gcloud run deploy "$IMAGE_NAME" \
        --image="$IMAGE_URI" \
        --platform=managed \
        --region=us-central1 \
        --allow-unauthenticated

    log_info "Cloud Run deployment complete"
}

deploy_aws_ecs() {
    """Deploy to AWS ECS."""
    log_info "Deploying to AWS ECS..."

    # Check AWS CLI
    if ! command -v aws &> /dev/null; then
        log_error "AWS CLI is not installed"
        exit 1
    fi

    log_warn "AWS ECS deployment requires manual setup"
    log_info "Please ensure:"
    log_info "  - ECS cluster is created"
    log_info "  - ECR repository is set up"
    log_info "  - Task definition is configured"
    log_info "See docs/DEPLOYMENT.md for instructions"
}

deploy_heroku() {
    """Deploy to Heroku."""
    log_info "Deploying to Heroku..."

    # Check Heroku CLI
    if ! command -v heroku &> /dev/null; then
        log_error "Heroku CLI is not installed"
        exit 1
    fi

    # Create app if needed
    if ! heroku apps:info -j &> /dev/null; then
        log_info "Creating Heroku app..."
        heroku create
    fi

    # Set buildpack
    heroku buildpacks:set heroku/python

    # Deploy
    log_info "Deploying to Heroku..."
    git push heroku main

    log_info "Heroku deployment complete"
}

backup_data() {
    """Backup data directories."""
    log_info "Creating backup..."

    BACKUP_DIR="$PROJECT_ROOT/backups/$(date +%Y%m%d_%H%M%S)"
    mkdir -p "$BACKUP_DIR"

    # Backup ChromaDB
    if [ -d "$PROJECT_ROOT/data/chroma_db" ]; then
        log_info "Backing up ChromaDB..."
        cp -r "$PROJECT_ROOT/data/chroma_db" "$BACKUP_DIR/"
    fi

    # Backup cache
    if [ -d "$PROJECT_ROOT/data/query_cache" ]; then
        log_info "Backing up cache..."
        cp -r "$PROJECT_ROOT/data/query_cache" "$BACKUP_DIR/"
    fi

    log_info "Backup created: $BACKUP_DIR"
}

restore_data() {
    """Restore data from backup."""
    if [ -z "$1" ]; then
        log_error "Please specify backup directory"
        exit 1
    fi

    BACKUP_DIR="$1"

    if [ ! -d "$BACKUP_DIR" ]; then
        log_error "Backup directory not found: $BACKUP_DIR"
        exit 1
    fi

    log_info "Restoring from $BACKUP_DIR..."

    # Stop services
    stop_services

    # Restore data
    if [ -d "$BACKUP_DIR/chroma_db" ]; then
        log_info "Restoring ChromaDB..."
        rm -rf "$PROJECT_ROOT/data/chroma_db"
        cp -r "$BACKUP_DIR/chroma_db" "$PROJECT_ROOT/data/"
    fi

    if [ -d "$BACKUP_DIR/query_cache" ]; then
        log_info "Restoring cache..."
        rm -rf "$PROJECT_ROOT/data/query_cache"
        cp -r "$BACKUP_DIR/query_cache" "$PROJECT_ROOT/data/"
    fi

    # Start services
    start_services

    log_info "Restore complete"
}

update_dependencies() {
    """Update Python dependencies."""
    log_info "Updating dependencies..."

    cd "$PROJECT_ROOT"

    # Check if uv is available
    if command -v uv &> /dev/null; then
        uv sync
    elif command -v pip &> /dev/null; then
        pip install --upgrade -r requirements.txt
    else
        log_error "No package manager found (uv or pip)"
        exit 1
    fi

    log_info "Dependencies updated"
}

run_tests() {
    """Run test suite."""
    log_info "Running tests..."

    cd "$PROJECT_ROOT"

    if [ -d "tests" ]; then
        python -m pytest tests/ -v
        log_info "Tests complete"
    else
        log_warn "No tests found"
    fi
}

print_usage() {
    """Print usage information."""
    cat << EOF
Eco-Policy-Agent Deployment Script

Usage: $0 <command>

Commands:
    build       Build Docker image
    start       Start all services
    stop        Stop all services
    restart     Restart all services
    logs        Show service logs
    status      Show service status
    health      Run health check
    deploy-k8s  Deploy to Kubernetes
    deploy-gcp  Deploy to Google Cloud Run
    deploy-ecs  Deploy to AWS ECS
    deploy-heroku Deploy to Heroku
    backup      Backup data directories
    restore     Restore from backup
    update      Update dependencies
    test        Run test suite
    help        Show this help message

Examples:
    $0 start
    $0 logs
    $0 backup
    $0 restore /path/to/backup

EOF
}

# Main
main() {
    case "${1:-help}" in
        build)
            check_dependencies
            build_image
            ;;
        start)
            check_dependencies
            start_services
            show_status
            ;;
        stop)
            stop_services
            ;;
        restart)
            restart_services
            ;;
        logs)
            show_logs
            ;;
        status)
            show_status
            ;;
        health)
            run_health_check
            ;;
        deploy-k8s)
            deploy_kubernetes
            ;;
        deploy-gcp)
            deploy_cloud_run
            ;;
        deploy-ecs)
            deploy_aws_ecs
            ;;
        deploy-heroku)
            deploy_heroku
            ;;
        backup)
            backup_data
            ;;
        restore)
            restore_data "$2"
            ;;
        update)
            update_dependencies
            ;;
        test)
            run_tests
            ;;
        help|--help|-h)
            print_usage
            ;;
        *)
            log_error "Unknown command: $1"
            print_usage
            exit 1
            ;;
    esac
}

main "$@"
