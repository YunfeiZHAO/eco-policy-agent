"""CamelAI policy-agent routes."""

from __future__ import annotations

import logging
import time

from fastapi import APIRouter, HTTPException

from schema_to_workforce.backend.deps import get_or_create_agent
from schema_to_workforce.backend.schemas import AgentChatRequest, AgentQueryRequest

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/databases/{db_id}/agent", tags=["agent"])


@router.post("/query")
def agent_query(db_id: str, req: AgentQueryRequest):
    """Ask the CamelAI policy agent a question (RAG-backed)."""
    agent = get_or_create_agent(db_id, model_name=req.model_name)
    t0 = time.perf_counter()
    try:
        answer = agent.query(
            req.question,
            top_k=req.top_k,
            max_context_length=req.max_context_length,
            method=req.method,
            hybrid_alpha=req.hybrid_alpha,
        )
    except Exception as exc:
        logger.exception("agent_query failed for db=%s query=%r", db_id, req.question)
        raise HTTPException(status_code=500, detail=f"Agent query failed: {exc}") from exc
    elapsed = time.perf_counter() - t0
    return {
        "question": req.question,
        "answer": answer,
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
    try:
        answer = agent.chat(req.message, retrieve_context=req.use_context)
    except Exception as exc:
        logger.exception("agent_chat failed for db=%s", db_id)
        raise HTTPException(status_code=500, detail=f"Agent chat failed: {exc}") from exc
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
    try:
        return agent.compare_search_methods(req.question, top_k=req.top_k)
    except Exception as exc:
        logger.exception("agent_compare_methods failed for db=%s query=%r", db_id, req.question)
        raise HTTPException(status_code=500, detail=f"Agent comparison failed: {exc}") from exc
