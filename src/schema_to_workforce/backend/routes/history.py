"""Query history and annotation routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from schema_to_workforce.backend.deps import get_db_manager
from schema_to_workforce.backend.schemas import AnnotationRequest

router = APIRouter(prefix="/api/databases/{db_id}/history", tags=["history"])


@router.get("")
def get_query_history(db_id: str):
    """Get query history for a database."""
    mgr = get_db_manager()
    records = mgr.get_query_history(db_id)
    return [r.to_dict() for r in records]


@router.put("/{query_id}/results/{result_id}/annotate")
def annotate_result(db_id: str, query_id: str, result_id: str, req: AnnotationRequest):
    """Annotate a query result as good/bad."""
    mgr = get_db_manager()
    ok = mgr.update_annotation(db_id, query_id, result_id, req.is_good)
    if not ok:
        raise HTTPException(status_code=404, detail="Record not found")
    return {"detail": "updated"}
