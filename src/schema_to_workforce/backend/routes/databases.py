"""Database CRUD and document indexing routes."""

from __future__ import annotations

import logging
import uuid
from collections import Counter
from pathlib import Path

from fastapi import APIRouter, HTTPException, UploadFile
from chromadb.errors import NotFoundError
from langchain_chroma import Chroma

from schema_to_workforce.backend.deps import (
    agents,
    get_db_manager,
    get_or_create_pipeline,
    multi_agent_pipelines,
    pipelines,
    workforce_pipelines,
)
from schema_to_workforce.backend.schemas import CreateDatabaseRequest
from schema_to_workforce.rag.enhanced_pipeline import EnhancedRAGPipeline

router = APIRouter(prefix="/api/databases", tags=["databases"])

UPLOAD_DIR = Path("data/uploads")
_logger = logging.getLogger(__name__)


def _document_count(mgr, db_id: str) -> int:
    """Read persisted sources without initializing a retrieval/embedding model."""
    db_path = mgr.get_database_path(db_id) / "chroma_db"
    if not (db_path / "chroma.sqlite3").exists():
        return 0
    try:
        store = Chroma(
            collection_name=db_id,
            persist_directory=str(db_path),
            embedding_function=None,
            create_collection_if_not_exists=False,
        )
        result = store.get(include=["metadatas"])
        return len({
            meta["source"] for meta in result.get("metadatas", [])
            if meta and meta.get("source")
        })
    except NotFoundError:
        # A newly created database has no collection until its first upload.
        return 0
    except Exception:
        _logger.exception("Could not read document count for database %s", db_id)
        return 0


# ── CRUD ──────────────────────────────────────────────────────────────────────


@router.get("")
def list_databases():
    """List all databases."""
    mgr = get_db_manager()
    results = []
    for cfg in mgr.list_databases():
        data = cfg.to_dict()
        data["document_count"] = _document_count(mgr, cfg.db_id)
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
    data["document_count"] = _document_count(mgr, db_id)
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
    pipeline = get_or_create_pipeline(db_id)
    if isinstance(pipeline, EnhancedRAGPipeline):
        return pipeline.get_enhanced_stats()
    return pipeline.get_stats()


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
        if stats.get("errors"):
            raise HTTPException(status_code=422,
                detail="Indexing stopped before embedding: " + "; ".join(stats["errors"]))
        for key in list(agents):
            if key.startswith(f"{db_id}:"):
                agents.pop(key, None)
        multi_agent_pipelines.pop(db_id, None)
        multi_agent_pipelines.pop(f"single:{db_id}", None)
        workforce_pipelines.pop(db_id, None)
        return stats
    except Exception:
        # Keep the source even after partial indexing: context expansion needs
        # the original PDF referenced by any chunks already stored.
        raise


# ── Documents & Chunks ───────────────────────────────────────────────────────


@router.get("/{db_id}/documents")
def list_documents(db_id: str):
    """List all indexed documents with per-document chunk counts."""
    pipeline = get_or_create_pipeline(db_id)
    all_chunks = pipeline.vector_store.get_all_documents()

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
    all_chunks = pipeline.vector_store.get_all_documents()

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
