"""CamelAI policy-agent routes."""

from __future__ import annotations

import time

from fastapi import APIRouter

from schema_to_workforce.backend.deps import get_or_create_agent
from schema_to_workforce.backend.schemas import AgentChatRequest, AgentQueryRequest

router = APIRouter(prefix="/api/databases/{db_id}/agent", tags=["agent"])


@router.post("/query")
def agent_query(db_id: str, req: AgentQueryRequest):
    """Ask the CamelAI policy agent a question (RAG-backed)."""
    agent = get_or_create_agent(db_id)
    t0 = time.perf_counter()
    answer = agent.query(
        req.question,
        top_k=req.top_k,
        max_context_length=req.max_context_length,
        method=req.method,
    )
    elapsed = time.perf_counter() - t0
    return {
        "question": req.question,
        "answer": answer,
        "elapsed_seconds": round(elapsed, 4),
    }


@router.post("/chat")
def agent_chat(db_id: str, req: AgentChatRequest):
    """Chat with the policy agent."""
    agent = get_or_create_agent(db_id)
    answer = agent.chat(req.message, retrieve_context=req.use_context)
    return {"message": req.message, "answer": answer}


@router.post("/compare")
def agent_compare_methods(db_id: str, req: AgentQueryRequest):
    """Compare search methods via the agent."""
    agent = get_or_create_agent(db_id)
    return agent.compare_search_methods(req.question, top_k=req.top_k)
