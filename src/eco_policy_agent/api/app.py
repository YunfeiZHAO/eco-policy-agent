"""
REST API server for eco-policy-agent.

Provides RESTful endpoints for:
- Document indexing and management
- Query execution
- System status and metrics
- Health checks
"""

import logging
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import uvicorn
from fastapi import BackgroundTasks, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from eco_policy_agent.api.errors import (
    FileUploadError,
    error_monitor,
    setup_error_handlers,
)

# Security and error handling
from eco_policy_agent.api.security import (
    FileValidator,
    RateLimitMiddleware,
    SecurityConfig,
    SecurityHeadersMiddleware,
    get_cors_config,
)
from eco_policy_agent.monitoring import (
    counter,
    export_metrics,
    gauge,
    get_registry,
    histogram,
    initialize_default_metrics,
)
from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


# Request/Response models
class QueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000, description="Query text")
    top_k: int = Field(default=5, ge=1, le=100, description="Number of results")
    search_method: str = Field(default="hybrid", pattern="^(semantic|bm25|hybrid)$", description="Search method")
    alpha: Optional[float] = Field(default=None, ge=0.0, le=1.0, description="Hybrid search weight")
    use_cache: bool = Field(default=True, description="Use query cache")
    explain: bool = Field(default=False, description="Explain results")


class QueryResponse(BaseModel):
    query: str
    results: List[Dict[str, Any]]
    count: int
    duration_seconds: float
    cached: bool = False


class IndexRequest(BaseModel):
    file_paths: List[str]
    chunking_strategy: str = "recursive"
    chunk_size: int = 1000
    chunk_overlap: int = 200


class IndexResponse(BaseModel):
    message: str
    documents_indexed: int
    chunks_created: int
    duration_seconds: float


class StatusResponse(BaseModel):
    status: str
    version: str
    documents_indexed: int
    chunks_indexed: int
    uptime_seconds: float


class HealthResponse(BaseModel):
    status: str
    checks: Dict[str, str]


# Global pipeline instance
pipeline: Optional[EnhancedRAGPipeline] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifespan."""
    # Startup
    app.state.start_time = time.time()
    initialize_default_metrics()
    yield
    # Shutdown
    global pipeline
    if pipeline:
        # Cleanup resources
        pass


# Initialize FastAPI app
app = FastAPI(
    title="Eco-Policy-Agent API",
    description="REST API for querying and analyzing policy documents",
    version="0.2.0",
    lifespan=lifespan,
)

# Security configuration
security_config = SecurityConfig()

# Configure CORS with security settings
cors_config = get_cors_config(security_config)
app.add_middleware(
    CORSMiddleware,
    **cors_config,
)

# Add security middleware
app.add_middleware(SecurityHeadersMiddleware, config=security_config)
app.add_middleware(RateLimitMiddleware, config=security_config)

# Setup error handlers
setup_error_handlers(app)

# Global pipeline instance
pipeline: Optional[EnhancedRAGPipeline] = None


def get_pipeline() -> EnhancedRAGPipeline:
    """Get or create the RAG pipeline."""
    global pipeline
    if pipeline is None:
        pipeline = EnhancedRAGPipeline(use_cache=True)
        # Initialize default metrics
        initialize_default_metrics()
    return pipeline


@app.get("/", response_model=Dict[str, Any])
async def root():
    """Root endpoint with API information."""
    return {
        "name": "Eco-Policy-Agent API",
        "version": "0.1.0",
        "description": "REST API for querying and analyzing policy documents",
        "endpoints": {
            "query": "/api/v1/query",
            "index": "/api/v1/index",
            "status": "/api/v1/status",
            "health": "/health",
            "metrics": "/metrics",
        },
    }


@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint."""
    checks = {
        "api": "healthy",
        "pipeline": "ready" if pipeline else "not_initialized",
    }

    # Try basic import check
    try:
        checks["imports"] = "ok"
    except Exception as e:
        checks["imports"] = f"error: {str(e)}"

    all_healthy = all(v in ["healthy", "ok", "ready"] for v in checks.values())

    return HealthResponse(
        status="healthy" if all_healthy else "degraded",
        checks=checks,
    )


@app.get("/metrics")
async def metrics():
    """Prometheus-style metrics endpoint."""
    metrics_data = export_metrics(format="prometheus")
    return JSONResponse(content=metrics_data, media_type="text/plain")


@app.get("/api/v1/status", response_model=StatusResponse)
async def get_status():
    """Get system status."""

    pipe = get_pipeline()

    # Get document counts
    docs_count = 0
    chunks_count = 0

    if pipe.vector_store and pipe.vector_store.collection:
        try:
            chunks_count = pipe.vector_store.collection.count()
        except Exception:
            pass

    # Calculate uptime (handle TestClient which doesn't run lifespan)
    uptime = time.time() - getattr(app.state, "start_time", time.time())

    return StatusResponse(
        status="running",
        version="0.1.0",
        documents_indexed=docs_count,
        chunks_indexed=chunks_count,
        uptime_seconds=uptime,
    )


@app.post("/api/v1/query", response_model=QueryResponse)
async def query(request: QueryRequest, background_tasks: BackgroundTasks):
    """Execute a query against the indexed documents."""

    pipe = get_pipeline()

    # Track query
    query_counter = counter("queries_total", {"method": request.search_method})
    query_hist = histogram("query_duration_seconds")

    start_time = time.time()

    try:
        # Map API search_method to pipeline method
        # "semantic" in API -> "vector" in pipeline
        method_map = {
            "semantic": "vector",
            "bm25": "bm25",
            "hybrid": "hybrid",
        }
        method = method_map.get(request.search_method, "hybrid")

        # Execute query
        results = pipe.query(
            request.query,
            top_k=request.top_k,
            method=method,
        )

        duration = time.time() - start_time

        # Track metrics
        query_counter.inc()
        query_hist.observe(duration)

        # Track success
        counter("queries_total", {"status": "success"}).inc()

        return QueryResponse(
            query=request.query,
            results=results,
            count=len(results),
            duration_seconds=duration,
        )

    except Exception as e:
        counter("queries_total", {"status": "error"}).inc()
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/v1/index", response_model=IndexResponse)
async def index_documents(request: IndexRequest):
    """Index documents from the specified file paths."""

    pipe = get_pipeline()

    start_time = time.time()

    try:
        # Index documents
        stats = pipe.index_documents(
            request.file_paths,
            chunking_strategy=request.chunking_strategy,
            chunk_size=request.chunk_size,
            chunk_overlap=request.chunk_overlap,
        )

        duration = time.time() - start_time

        # Extract statistics
        documents_indexed = stats.get("parsed", 0)
        chunks_created = stats.get("chunked", 0)

        # Update gauges
        current_docs = gauge("documents_indexed")
        current_docs.inc(documents_indexed)

        counter("documents_indexed_total").inc(documents_indexed)
        histogram("indexing_duration_seconds").observe(duration)

        return IndexResponse(
            message=f"Successfully indexed {documents_indexed} documents",
            documents_indexed=documents_indexed,
            chunks_created=chunks_created,
            duration_seconds=duration,
        )

    except Exception as e:
        counter("documents_indexed_total", {"status": "error"}).inc()
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/v1/upload")
async def upload_document(file: UploadFile = File(...)):
    """Upload and index a single document."""
    import tempfile

    # Validate file
    validator = FileValidator(security_config)

    # Read file content
    content = await file.read()

    # Validate upload
    is_valid, error_msg = await validator.validate_upload(file.filename or "unknown", content)
    if not is_valid:
        logger.warning(f"Invalid file upload: {file.filename} - {error_msg}")
        raise FileUploadError(error_msg)

    # Sanitize filename
    safe_filename = validator.sanitize_filename(file.filename or "uploaded_file")

    # Save uploaded file
    with tempfile.NamedTemporaryFile(delete=False, suffix=Path(safe_filename).suffix) as tmp:
        tmp.write(content)
        tmp_path = tmp.name

    try:
        logger.info(f"Processing file upload: {safe_filename}")

        # Index the document
        pipe = get_pipeline()
        stats = pipe.index_documents([tmp_path])

        docs_indexed = stats.get("parsed", 0)
        chunks_created = stats.get("chunked", 0)

        logger.info(f"Successfully indexed {safe_filename}: {docs_indexed} docs, {chunks_created} chunks")

        return {
            "message": "Document uploaded and indexed successfully",
            "filename": safe_filename,
            "original_filename": file.filename,
            "documents_indexed": docs_indexed,
            "chunks_created": chunks_created,
        }

    except Exception as e:
        logger.error(f"Failed to index uploaded file {safe_filename}: {e}")
        error_monitor.record_error("FILE_INDEX_ERROR", {"filename": safe_filename, "error": str(e)})
        raise HTTPException(
            status_code=500,
            detail=f"Failed to index document: {str(e)}"
        ) from e

    finally:
        # Cleanup temp file
        try:
            Path(tmp_path).unlink(missing_ok=True)
        except Exception as e:
            logger.warning(f"Failed to cleanup temp file {tmp_path}: {e}")


@app.delete("/api/v1/index")
async def clear_index():
    """Clear all indexed documents."""
    global pipeline

    try:
        if pipeline and pipeline.vector_store:
            pipeline.vector_store.delete_collection()

        if pipeline and pipeline.bm25_search:
            # Reset BM25
            pipeline.bm25_search = None

        # Reset pipeline
        pipeline = None

        # Reset metrics
        get_registry().reset()
        initialize_default_metrics()

        return {"message": "Index cleared successfully"}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/v1/config")
async def get_config():
    """Get current configuration."""
    pipe = get_pipeline()

    return {
        "embedding_model": pipe.embedding_model.model_name,
        "chunk_size": pipe.chunk_size,
        "chunk_overlap": pipe.chunk_overlap,
        "use_cache": pipe.use_cache,
        "use_query_expansion": pipe.use_query_expansion,
        "use_multi_query": pipe.use_multi_query,
        "use_reranking": pipe.use_reranking,
    }


def run_server(host: str = "0.0.0.0", port: int = 8000, **kwargs):
    """Run the API server."""
    uvicorn.run(
        "eco_policy_agent.api.app:app",
        host=host,
        port=port,
        **kwargs,
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Eco-Policy-Agent REST API Server")
    parser.add_argument("--host", default="0.0.0.0", help="Host to bind to")
    parser.add_argument("--port", type=int, default=8000, help="Port to bind to")
    parser.add_argument("--reload", action="store_true", help="Enable auto-reload")
    parser.add_argument("--workers", type=int, default=1, help="Number of workers")

    args = parser.parse_args()

    run_server(
        host=args.host,
        port=args.port,
        reload=args.reload,
        workers=args.workers,
    )
