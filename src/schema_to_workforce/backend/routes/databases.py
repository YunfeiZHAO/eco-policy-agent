"""Database CRUD and document indexing routes."""

from __future__ import annotations

import logging
import uuid
from collections import Counter
from pathlib import Path

from fastapi import APIRouter, HTTPException, UploadFile

from schema_to_workforce.backend.deps import (
    agents,
    get_db_manager,
    get_or_create_pipeline,
    pipelines,
)
from schema_to_workforce.backend.schemas import CreateDatabaseRequest
from schema_to_workforce.rag.enhanced_pipeline import EnhancedRAGPipeline

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/databases", tags=["databases"])

UPLOAD_DIR = Path("data/uploads")


# ── CRUD ──────────────────────────────────────────────────────────────────────


@router.get("")
def list_databases():
    """List all databases."""
    mgr = get_db_manager()
    results = []
    for cfg in mgr.list_databases():
        data = cfg.to_dict()
        try:
            pipeline = get_or_create_pipeline(cfg.db_id)
            data["document_count"] = len(pipeline.indexed_docs)
        except Exception:
            data["document_count"] = 0
        results.append(data)
    return results


@router.post("", status_code=201)
def create_database(req: CreateDatabaseRequest):
    """Create a new database."""
    mgr = get_db_manager()
    config = mgr.create_database(
        name=req.name,
        embedding_model=req.embedding_model,
        chunking_strategy=req.chunking_strategy,
        chunk_size=req.chunk_size,
        chunk_overlap=req.chunk_overlap,
        use_enhanced=req.use_enhanced,
        description=req.description,
    )
    return config.to_dict()


@router.get("/{db_id}")
def get_database(db_id: str):
    """Get database details."""
    mgr = get_db_manager()
    config = mgr.get_database(db_id)
    if config is None:
        raise HTTPException(status_code=404, detail="Database not found")
    data = config.to_dict()
    try:
        pipeline = get_or_create_pipeline(db_id)
        data["document_count"] = len(pipeline.indexed_docs)
    except Exception:
        data["document_count"] = 0
    return data


@router.delete("/{db_id}")
def delete_database(db_id: str):
    """Delete a database."""
    mgr = get_db_manager()
    pipelines.pop(db_id, None)
    agents.pop(db_id, None)
    if not mgr.delete_database(db_id):
        raise HTTPException(status_code=404, detail="Database not found")
    return {"detail": "deleted"}


@router.patch("/{db_id}")
def update_database(db_id: str, updates: dict):
    """Update database configuration (e.g., default_model)."""
    mgr = get_db_manager()
    # Only allow specific fields to be updated
    allowed_fields = {"default_model", "description"}
    filtered_updates = {k: v for k, v in updates.items() if k in allowed_fields}
    config = mgr.update_database(db_id, **filtered_updates)
    if config is None:
        raise HTTPException(status_code=404, detail="Database not found")
    return config.to_dict()


@router.get("/{db_id}/stats")
def get_database_stats(db_id: str):
    """Get pipeline statistics for a database."""
    try:
        pipeline = get_or_create_pipeline(db_id)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("get_database_stats: pipeline lookup failed for db=%s", db_id)
        raise HTTPException(status_code=500, detail=f"Failed to load pipeline: {exc}") from exc
    try:
        if isinstance(pipeline, EnhancedRAGPipeline):
            return pipeline.get_enhanced_stats()
        return pipeline.get_stats()
    except Exception as exc:
        logger.exception("get_database_stats failed for db=%s", db_id)
        raise HTTPException(status_code=500, detail=f"Failed to retrieve stats: {exc}") from exc


# ── Indexing ──────────────────────────────────────────────────────────────────


@router.post("/{db_id}/index", tags=["indexing"])
async def index_documents(db_id: str, files: list[UploadFile]):
    """Upload and index PDF documents into a database."""
    pipeline = get_or_create_pipeline(db_id)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

    saved_paths: list[Path] = []
    try:
        for f in files:
            if not f.filename or not f.filename.lower().endswith(".pdf"):
                raise HTTPException(
                    status_code=400,
                    detail=f"Only PDF files are accepted: {f.filename}",
                )
            dest = UPLOAD_DIR / f"{uuid.uuid4().hex}_{f.filename}"
            content = await f.read()
            dest.write_bytes(content)
            saved_paths.append(dest)

        stats = pipeline.index_documents(saved_paths)
        return stats
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("index_documents failed for db=%s", db_id)
        raise HTTPException(status_code=500, detail=f"Indexing failed: {exc}") from exc
    finally:
        for p in saved_paths:
            p.unlink(missing_ok=True)


# ── Documents & Chunks ───────────────────────────────────────────────────────


@router.get("/{db_id}/documents")
def list_documents(db_id: str):
    """List all indexed documents with per-document chunk counts."""
    pipeline = get_or_create_pipeline(db_id)
    try:
        all_chunks = pipeline.vector_store.get_all_documents()
    except Exception as exc:
        logger.exception("list_documents: vector store read failed for db=%s", db_id)
        raise HTTPException(status_code=500, detail=f"Failed to list documents: {exc}") from exc

    # Group by source document
    docs: dict[str, dict] = {}
    for chunk in all_chunks:
        meta = chunk.get("metadata", {})
        source = meta.get("source", "unknown")
        if source not in docs:
            docs[source] = {
                "source": source,
                "document_title": meta.get("document_title", ""),
                "chunk_count": 0,
            }
        docs[source]["chunk_count"] += 1

    return list(docs.values())


@router.get("/{db_id}/documents/{source:path}/chunks")
def list_chunks(db_id: str, source: str, offset: int = 0, limit: int = 50):
    """List chunks belonging to a specific source document."""
    pipeline = get_or_create_pipeline(db_id)
    try:
        all_chunks = pipeline.vector_store.get_all_documents()
    except Exception as exc:
        logger.exception("list_chunks: vector store read failed for db=%s source=%s", db_id, source)
        raise HTTPException(status_code=500, detail=f"Failed to list chunks: {exc}") from exc

    # Filter by source
    matched = [
        c for c in all_chunks
        if c.get("metadata", {}).get("source") == source
    ]
    # Sort by chunk_id for stable ordering
    matched.sort(key=lambda c: c.get("id", ""))

    return {
        "source": source,
        "total": len(matched),
        "offset": offset,
        "limit": limit,
        "chunks": matched[offset : offset + limit],
    }
