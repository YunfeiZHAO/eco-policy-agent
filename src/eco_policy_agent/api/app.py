"""
REST API server for eco-policy-agent.

Provides RESTful endpoints for:
- Document indexing and management
- Query execution
- System status and metrics
- Health checks
"""

import os
import sys
from pathlib import Path
from typing import Dict, List, Any, Optional

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from fastapi import FastAPI, HTTPException, UploadFile, File, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
import uvicorn

from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline
from eco_policy_agent.monitoring import (
    get_registry,
    initialize_default_metrics,
    export_metrics,
    counter,
    histogram,
    gauge,
)
from eco_policy_agent.exceptions import EcoPolicyAgentError


# Request/Response models
class QueryRequest(BaseModel):
    query: str
    top_k: int = 5
    search_method: str = "hybrid"
    alpha: Optional[float] = None
    use_cache: bool = True
    explain: bool = False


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


# Initialize FastAPI app
app = FastAPI(
    title="Eco-Policy-Agent API",
    description="REST API for querying and analyzing policy documents",
    version="0.1.0",
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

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


@app.on_event("startup")
async def startup_event():
    """Initialize on startup."""
    import time

    app.state.start_time = time.time()
    initialize_default_metrics()


@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown."""
    global pipeline
    if pipeline:
        # Cleanup resources
        pass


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
        from eco_policy_agent.rag.pipeline import RAGPipeline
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
    import time

    pipe = get_pipeline()

    # Get document counts
    docs_count = 0
    chunks_count = 0

    if pipe.vector_store and pipe.vector_store.collection:
        try:
            chunks_count = pipe.vector_store.collection.count()
        except Exception:
            pass

    # Calculate uptime
    uptime = time.time() - app.state.start_time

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
    import time

    pipe = get_pipeline()

    # Track query
    query_counter = counter("queries_total", {"method": request.search_method})
    query_hist = histogram("query_duration_seconds")

    start_time = time.time()

    try:
        # Execute query
        results = pipe.query(
            request.query,
            top_k=request.top_k,
            search_method=request.search_method,
            alpha=request.alpha,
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
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/index", response_model=IndexResponse)
async def index_documents(request: IndexRequest):
    """Index documents from the specified file paths."""
    import time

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
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/upload")
async def upload_document(file: UploadFile = File(...)):
    """Upload and index a single document."""
    import tempfile

    # Save uploaded file
    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = tmp.name

    try:
        # Index the document
        pipe = get_pipeline()
        docs_indexed = pipe.index_documents([tmp_path])

        return {
            "message": "Document uploaded and indexed successfully",
            "filename": file.filename,
            "documents_indexed": docs_indexed,
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    finally:
        # Cleanup temp file
        Path(tmp_path).unlink(missing_ok=True)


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
        raise HTTPException(status_code=500, detail=str(e))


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
