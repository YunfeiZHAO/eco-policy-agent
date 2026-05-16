"""CamelAI policy-agent routes."""

from __future__ import annotations

import time

from fastapi import APIRouter, HTTPException

from schema_to_workforce.backend.deps import get_or_create_agent
from schema_to_workforce.backend.schemas import (
    AgentChatRequest,
    AgentQueryRequest,
    AgentQueryWithResultsRequest,
    MultiAgentAnalysisRequest,
)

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
        semantic_explanation=req.semantic_explanation,
        coding_scheme=req.coding_scheme,
        raw_question=req.raw_question,
    )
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
    answer = agent.chat(req.message, retrieve_context=req.use_context)
    elapsed = time.perf_counter() - t0
    return {
        "message": req.message,
        "answer": answer,
        "elapsed_seconds": round(elapsed, 4),
    }


@router.post("/query-with-results")
def agent_query_with_results(db_id: str, req: AgentQueryWithResultsRequest):
    """Ask the agent using pre-selected retrieval results."""
    agent = get_or_create_agent(db_id)
    t0 = time.perf_counter()
    answer = agent.query_with_results(
        req.question,
        req.results,
        semantic_explanation=req.semantic_explanation,
        coding_scheme=req.coding_scheme,
        raw_question=req.raw_question,
    )
    elapsed = time.perf_counter() - t0
    return {
        "question": req.question,
        "answer": answer,
        "num_results": len(req.results),
        "elapsed_seconds": round(elapsed, 4),
    }


@router.post("/multi-analysis")
def agent_multi_analysis(db_id: str, req: MultiAgentAnalysisRequest):
    """Run multiple answer agents over an evidence bundle and synthesize the result."""
    agent = get_or_create_agent(db_id)
    t0 = time.perf_counter()
    try:
        analysis = agent.analyze_with_multi_agents(
            req.question,
            req.results,
            role_models={
                "answer": req.answer_model_name,
                "boundary": req.boundary_model_name,
                "challenge": req.challenge_model_name,
                "result": req.result_model_name,
            },
            semantic_explanation=req.semantic_explanation,
            coding_scheme=req.coding_scheme,
            raw_question=req.raw_question,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    elapsed = time.perf_counter() - t0
    return {
        "question": req.question,
        "analysis": analysis,
        "elapsed_seconds": round(elapsed, 4),
    }


@router.post("/compare")
def agent_compare_methods(db_id: str, req: AgentQueryRequest):
    """Compare search methods via the agent."""
    agent = get_or_create_agent(db_id, model_name=req.model_name)
    return agent.compare_search_methods(req.question, top_k=req.top_k)
