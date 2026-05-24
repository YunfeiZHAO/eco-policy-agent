"""CamelAI policy-agent routes."""

from __future__ import annotations

import time
import uuid

from fastapi import APIRouter

from schema_to_workforce.backend.deps import get_db_manager, get_or_create_agent
from schema_to_workforce.backend.schemas import AgentChatRequest, AgentQueryRequest
from schema_to_workforce.rag.database_manager import QueryRecord

router = APIRouter(prefix="/api/databases/{db_id}/agent", tags=["agent"])


@router.post("/query")
def agent_query(db_id: str, req: AgentQueryRequest):
    """Ask the CamelAI policy agent a question (RAG-backed)."""
    agent = get_or_create_agent(db_id, model_name=req.model_name)
    t0 = time.perf_counter()
    answer = agent.query(
        req.question,
        top_k=req.top_k,
        max_context_length=req.max_context_length,
        method=req.method,
        hybrid_alpha=req.hybrid_alpha,
    )
    elapsed = time.perf_counter() - t0

    query_id = uuid.uuid4().hex[:12]
    try:
        mgr = get_db_manager()
        record = QueryRecord(
            query_id=query_id,
            query=req.question,
            timestamp=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            num_results=req.top_k,
            query_time=round(elapsed, 4),
            score_threshold=0.0,
            results=[],
            annotations={},
            llm_response=answer,
            source="ask",
        )
        mgr.save_query_record(db_id, record)
    except Exception:
        pass  # history save is best-effort

    return {
        "question": req.question,
        "answer": answer,
        "query_id": query_id,
        "method": req.method,
        "hybrid_alpha": req.hybrid_alpha,
        "top_k": req.top_k,
        "elapsed_seconds": round(elapsed, 4),
    }


@router.post("/chat")
def agent_chat(db_id: str, req: AgentChatRequest):
    """Chat with the policy agent."""
    agent = get_or_create_agent(db_id)
    t0 = time.perf_counter()
    answer = agent.chat(req.message, retrieve_context=req.use_context)
    elapsed = time.perf_counter() - t0
    return {
        "message": req.message,
        "answer": answer,
        "elapsed_seconds": round(elapsed, 4),
    }


@router.post("/compare")
def agent_compare_methods(db_id: str, req: AgentQueryRequest):
    """Compare search methods via the agent."""
    agent = get_or_create_agent(db_id, model_name=req.model_name)
    return agent.compare_search_methods(req.question, top_k=req.top_k)
