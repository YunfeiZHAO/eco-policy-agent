"""Query history and annotation routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from schema_to_workforce.backend.deps import get_db_manager
from schema_to_workforce.backend.schemas import (
    AnnotationRequest,
    FeedbackRequest,
    ImportHistoryRequest,
    ValidationRequest,
    WorkflowNameRequest,
)

router = APIRouter(prefix="/api/databases/{db_id}/history", tags=["history"])


@router.get("")
def get_query_history(db_id: str, source: str | None = Query(default=None)):
    """Get query history for a database, optionally filtered by source."""
    mgr = get_db_manager()
    records = mgr.get_query_history(db_id)
    if source is not None:
        records = [r for r in records if r.source == source]
    return [r.to_dict() for r in records]


@router.get("/{query_id}")
def get_query_record(db_id: str, query_id: str):
    """Get a single query record by ID."""
    mgr = get_db_manager()
    records = mgr.get_query_history(db_id)
    for r in records:
        if r.query_id == query_id:
            return r.to_dict()
    raise HTTPException(status_code=404, detail="Record not found")


@router.put("/{query_id}/feedback")
def submit_feedback(db_id: str, query_id: str, req: FeedbackRequest):
    """Save user feedback (1–5 star rating and optional comment) for a query."""
    if not 1 <= req.rating <= 5:
        raise HTTPException(status_code=422, detail="rating must be between 1 and 5")
    mgr = get_db_manager()
    ok = mgr.update_feedback(db_id, query_id, req.rating, req.comment)
    if not ok:
        raise HTTPException(status_code=404, detail="Record not found")
    return {"detail": "feedback saved"}


@router.put("/{query_id}/results/{result_id}/annotate")
def annotate_result(db_id: str, query_id: str, result_id: str, req: AnnotationRequest):
    """Annotate a query result as good/bad."""
    mgr = get_db_manager()
    ok = mgr.update_annotation(db_id, query_id, result_id, req.is_good)
    if not ok:
        raise HTTPException(status_code=404, detail="Record not found")
    return {"detail": "updated"}


@router.put("/{query_id}/name")
def save_workflow_name(db_id: str, query_id: str, req: WorkflowNameRequest):
    """Set a user-supplied name on an existing workflow record."""
    mgr = get_db_manager()
    ok = mgr.update_workflow_name(db_id, query_id, req.name)
    if not ok:
        raise HTTPException(status_code=404, detail="Record not found")
    return {"detail": "name saved"}


@router.post("/import")
def import_history(db_id: str, req: ImportHistoryRequest):
    """Import a list of QueryRecord dicts into history, deduplicating by query_id."""
    mgr = get_db_manager()
    if not mgr.database_exists(db_id):
        raise HTTPException(status_code=404, detail="Database not found")
    result = mgr.import_query_records(db_id, req.records)
    return result


@router.put("/{query_id}/validation")
def submit_validation(db_id: str, query_id: str, req: ValidationRequest):
    """Save human reviewer validation rating and comment for a workflow record."""
    if not 1 <= req.rating <= 5:
        raise HTTPException(status_code=422, detail="rating must be between 1 and 5")
    mgr = get_db_manager()
    ok = mgr.update_validation(db_id, query_id, req.rating, req.comment)
    if not ok:
        raise HTTPException(status_code=404, detail="Record not found")
    return {"detail": "validation saved"}
