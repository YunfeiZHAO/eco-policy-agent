"""Workflow pipeline routes for the visual multi-agent page."""

from __future__ import annotations

import statistics
import time
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from schema_to_workforce.backend.deps import get_or_create_pipeline
from schema_to_workforce.rag.enhanced_pipeline import EnhancedRAGPipeline

router = APIRouter(prefix="/api/databases/{db_id}/workflow", tags=["workflow"])


class WorkflowRunRequest(BaseModel):
    query: str = Field(min_length=1)
    top_k: int = Field(default=5, ge=1, le=20)
    method: str = "hybrid"
    hybrid_alpha: float = Field(default=0.5, ge=0.0, le=1.0)
    score_threshold: float = Field(default=0.0, ge=0.0, le=1.0)
    bypass_cache: bool = False
    use_reranking: bool | None = None
    use_query_expansion: bool | None = None
    model_name: str | None = None


def _score(result: dict[str, Any]) -> float | None:
    for key in ("final_score", "combined_score", "rerank_score", "score"):
        value = result.get(key)
        if isinstance(value, int | float):
            return float(value)
    return None


def _normalized_score(result: dict[str, Any], rank: int, total: int) -> float:
    score = _score(result)
    if score is None:
        return max(0.0, 1.0 - (rank / max(total, 1)))
    if 0.0 <= score <= 1.0:
        return score
    if score > 1.0:
        return score / (score + 1.0)
    return 0.0


def _source(result: dict[str, Any]) -> str:
    metadata = result.get("metadata") or {}
    return str(result.get("source") or metadata.get("source") or "unknown")


def _title(result: dict[str, Any]) -> str:
    metadata = result.get("metadata") or {}
    return str(metadata.get("document_title") or metadata.get("section_title") or _source(result))


def _run_retriever(db_id: str, req: WorkflowRunRequest) -> dict[str, Any]:
    pipeline = get_or_create_pipeline(db_id)
    pipeline.set_hybrid_alpha(req.hybrid_alpha)

    query_kwargs: dict[str, Any] = {
        "top_k": req.top_k,
        "method": req.method,
    }
    if isinstance(pipeline, EnhancedRAGPipeline):
        query_kwargs["bypass_cache"] = req.bypass_cache
        query_kwargs["hybrid_alpha"] = req.hybrid_alpha
        if req.use_reranking is not None:
            query_kwargs["use_rerank"] = req.use_reranking
        if req.use_query_expansion is not None:
            query_kwargs["use_expansion"] = req.use_query_expansion

    t0 = time.perf_counter()
    results = pipeline.query(req.query, **query_kwargs)
    if req.score_threshold > 0:
        results = [
            result
            for result in results
            if _normalized_score(result, rank=1, total=max(len(results), 1)) >= req.score_threshold
        ]

    return {
        "query": req.query,
        "method": req.method,
        "hybrid_alpha": req.hybrid_alpha,
        "score_threshold": req.score_threshold,
        "num_results": len(results),
        "elapsed_seconds": round(time.perf_counter() - t0, 4),
        "results": results,
    }


def _run_relevance(retriever: dict[str, Any], req: WorkflowRunRequest) -> dict[str, Any]:
    results = retriever["results"]
    total = len(results)
    scored: list[dict[str, Any]] = []
    threshold = req.score_threshold if req.score_threshold > 0 else 0.15

    for rank, result in enumerate(results, start=1):
        relevance_score = _normalized_score(result, rank, total)
        reason = "passes score threshold" if relevance_score >= threshold else "below score threshold"
        scored.append(
            {
                **result,
                "rank": rank,
                "relevance_score": round(relevance_score, 4),
                "relevance_reason": reason,
            }
        )

    validated = [result for result in scored if result["relevance_score"] >= threshold]
    if not validated and scored:
        validated = [scored[0]]

    avg_score = statistics.fmean(result["relevance_score"] for result in validated) if validated else 0.0
    sufficient = len(validated) >= 2 or (len(validated) == 1 and avg_score >= 0.45)

    return {
        "sufficient_evidence": sufficient,
        "threshold": threshold,
        "validated_count": len(validated),
        "rejected_count": max(total - len(validated), 0),
        "average_relevance": round(avg_score, 4),
        "validated_chunks": validated,
        "rationale": (
            "Evidence is sufficient for downstream review."
            if sufficient
            else "Evidence is thin; consider enabling query expansion or increasing Top K."
        ),
    }


def _run_resolver(db_id: str, relevance: dict[str, Any]) -> dict[str, Any]:
    pipeline = get_or_create_pipeline(db_id)
    all_chunks = pipeline.vector_store.get_all_documents()
    by_source: dict[str, list[dict[str, Any]]] = {}
    for chunk in all_chunks:
        by_source.setdefault(_source(chunk), []).append(chunk)

    enriched = []
    added_context_ids: set[str] = set()
    for chunk in relevance["validated_chunks"]:
        source = _source(chunk)
        siblings = by_source.get(source, [])
        chunk_id = chunk.get("id")
        same_source_context = [
            sibling
            for sibling in siblings
            if sibling.get("id") != chunk_id and sibling.get("id") not in added_context_ids
        ][:2]
        for sibling in same_source_context:
            added_context_ids.add(str(sibling.get("id")))
        enriched.append(
            {
                **chunk,
                "resolved_context": {
                    "source": source,
                    "same_source_context": same_source_context,
                    "context_count": len(same_source_context),
                },
            }
        )

    return {
        "resolved_count": len(enriched),
        "added_context_count": len(added_context_ids),
        "chunks": enriched,
        "summary": (
            f"Resolved metadata context for {len(enriched)} chunks and added "
            f"{len(added_context_ids)} same-source context chunks."
        ),
    }


def _run_judges(req: WorkflowRunRequest, resolver: dict[str, Any]) -> dict[str, Any]:
    chunks = resolver["chunks"]
    evidence_count = len(chunks)
    sources = {_source(chunk) for chunk in chunks}
    avg_relevance = statistics.fmean(chunk.get("relevance_score", 0.0) for chunk in chunks) if chunks else 0.0
    query_terms = {token.lower() for token in req.query.split() if len(token) > 3}
    evidence_text = " ".join(chunk.get("content", "") for chunk in chunks).lower()
    coverage_hits = sum(1 for term in query_terms if term in evidence_text)
    coverage = coverage_hits / max(len(query_terms), 1)

    metrics = [
        {
            "agent": "Judge Agent 1",
            "metric": "factual_support",
            "score": round(min(1.0, avg_relevance + 0.1), 4),
            "rationale": "Scores how strongly the retrieved chunks support direct factual claims.",
        },
        {
            "agent": "Judge Agent 2",
            "metric": "source_coverage",
            "score": round(min(1.0, 0.35 + (len(sources) * 0.2)), 4) if evidence_count else 0.0,
            "rationale": f"Uses {len(sources)} distinct source(s) across validated evidence.",
        },
        {
            "agent": "Judge Agent 3",
            "metric": "question_coverage",
            "score": round(coverage, 4),
            "rationale": "Checks whether important query terms appear in the validated evidence.",
        },
    ]
    aggregate = statistics.fmean(metric["score"] for metric in metrics) if metrics else 0.0
    return {
        "metrics": metrics,
        "aggregate_score": round(aggregate, 4),
        "summary": f"Three judges reviewed {evidence_count} resolved evidence chunk(s).",
    }


def _run_result(req: WorkflowRunRequest, resolver: dict[str, Any], judges: dict[str, Any]) -> dict[str, Any]:
    chunks = resolver["chunks"]
    evidence = [
        {
            "id": chunk.get("id"),
            "source": _source(chunk),
            "title": _title(chunk),
            "excerpt": chunk.get("content", "")[:360],
            "relevance_score": chunk.get("relevance_score"),
        }
        for chunk in chunks[:5]
    ]
    answer = (
        "The workflow found validated evidence for the question. Review the evidence excerpts "
        "and judge metrics before treating this as a final policy answer."
        if evidence
        else "The workflow did not find enough evidence to answer the question."
    )
    return {
        "answer": answer,
        "evidence": evidence,
        "confidence": judges["aggregate_score"],
        "metrics_summary": judges["summary"],
        "query": req.query,
    }


def _run_validation(relevance: dict[str, Any], judges: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    checks = [
        {
            "name": "evidence_present",
            "passed": bool(result["evidence"]),
            "detail": f"{len(result['evidence'])} evidence excerpt(s) attached.",
        },
        {
            "name": "relevance_sufficient",
            "passed": relevance["sufficient_evidence"],
            "detail": relevance["rationale"],
        },
        {
            "name": "judge_confidence",
            "passed": judges["aggregate_score"] >= 0.45,
            "detail": f"Aggregate judge score: {judges['aggregate_score']:.2f}.",
        },
    ]
    passed = sum(1 for check in checks if check["passed"])
    confidence = round((passed / len(checks) + result["confidence"]) / 2, 4)
    status = "validated" if passed == len(checks) else "needs_review"
    return {
        "status": status,
        "confidence": confidence,
        "checks": checks,
        "final_answer": result["answer"],
    }


@router.post("/run")
def run_workflow(db_id: str, req: WorkflowRunRequest):
    """Run the visual workflow pipeline using retrieval-backed deterministic agents."""
    t0 = time.perf_counter()
    retriever = _run_retriever(db_id, req)
    relevance = _run_relevance(retriever, req)
    resolver = _run_resolver(db_id, relevance)
    judges = _run_judges(req, resolver)
    result = _run_result(req, resolver, judges)
    validation = _run_validation(relevance, judges, result)

    return {
        "query": req.query,
        "elapsed_seconds": round(time.perf_counter() - t0, 4),
        "steps": {
            "retriever": retriever,
            "relevance": relevance,
            "resolver": resolver,
            "judges": judges,
            "result": result,
            "validation": validation,
        },
    }
