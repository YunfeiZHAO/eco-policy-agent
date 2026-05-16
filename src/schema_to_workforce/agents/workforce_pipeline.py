"""
Workforce-based multi-agent pipeline for policy document analysis.

This module implements a "big task" mode where:
1. User provides an objective
2. Workforce coordinator decomposes the task
3. General-purpose workers handle the analysis
4. Results are aggregated into plan + artifacts + final_report
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from typing import Any

from camel.agents import ChatAgent
from camel.messages import BaseMessage
from camel.models import ModelFactory
from camel.societies.workforce import Workforce
from camel.tasks import Task
from camel.types import ModelPlatformType, RoleType

from schema_to_workforce.rag.enhanced_pipeline import EnhancedRAGPipeline
from schema_to_workforce.rag.pipeline import RAGPipeline


def _get_model_and_platform() -> tuple[Any, str | None]:
    """Detect the best available LLM platform and API key."""
    # Use OpenAI platform with mimo endpoint
    mimo_base = os.getenv("ANTHROPIC_BASE_URL")
    mimo_token = os.getenv("ANTHROPIC_AUTH_TOKEN")

    if mimo_base and mimo_token:
        # Convert Anthropic endpoint to OpenAI endpoint if needed
        openai_base = mimo_base.replace("/anthropic", "/v1") if "/anthropic" in mimo_base else mimo_base
        os.environ["OPENAI_API_KEY"] = mimo_token
        os.environ["OPENAI_BASE_URL"] = openai_base
        return ModelPlatformType.OPENAI, mimo_token

    if os.getenv("OPENAI_API_KEY"):
        return ModelPlatformType.OPENAI, os.getenv("OPENAI_API_KEY")

    if os.getenv("ZHIPU_API_KEY"):
        return ModelPlatformType.ZHIPU, os.getenv("ZHIPU_API_KEY")

    return None, None


def _create_model(model_name: str | None, api_key: str, platform: Any) -> Any:
    """Create a model instance."""
    model = model_name or os.getenv("ANTHROPIC_MODEL", "mimo-v2.5")
    return ModelFactory.create(
        model_platform=platform or ModelPlatformType.OPENAI,
        model_type=model,
        api_key=api_key,
    )


@dataclass
class WorkerInfo:
    """Information about a workforce worker."""
    worker_id: str
    worker_type: str
    description: str
    status: str = "pending"
    elapsed_seconds: float = 0.0


# General-purpose Policy Analyst
POLICY_ANALYST_PROMPT = """You are a Policy Analyst AI agent.

Your role is to turn a broad policy objective into a concrete analysis plan and evidence-backed findings.

When given a task with document chunks and an objective, you should:
1. Read and understand all provided document chunks
2. Identify key information relevant to the objective
3. Synthesize findings into a comprehensive analysis
4. Provide evidence with citations to specific chunks

Always respond in JSON format with this structure:
{
    "analysis": {
        "summary": "Brief summary of findings",
        "key_findings": ["Finding 1 with citation", "Finding 2 with citation", ...],
        "scope": "Geographic/temporal scope of the policy",
        "exceptions": ["Any exceptions or limitations mentioned"],
        "cross_references": ["Related policies or agreements mentioned"]
    },
    "scores": {
        "relevance": 0.0-1.0,
        "completeness": 0.0-1.0,
        "accuracy": 0.0-1.0
    },
    "evidence": [
        {"chunk_index": 0, "source": "...", "excerpt": "...", "relevance": "..."}
    ],
    "confidence": 0.0-1.0
}"""

QUALITY_REVIEWER_PROMPT = """You are a Quality Reviewer AI agent.

Your role is to review policy analysis for quality, accuracy, and completeness.

When reviewing an analysis:
1. Check factual accuracy against the source documents
2. Assess completeness of coverage
3. Verify evidence citations are correct
4. Identify any gaps or issues
5. Provide an overall quality score

Always respond in JSON format:
{
    "review": {
        "strengths": ["List of strengths"],
        "weaknesses": ["List of weaknesses or gaps"],
        "recommendations": ["Suggestions for improvement"]
    },
    "quality_score": 0.0-1.0,
    "verified": true/false,
    "notes": "Additional review notes"
}"""

REPORT_WRITER_PROMPT = """You are a Report Writer AI agent.

Your role is to assemble the Workforce output into a final policy report that is useful to a human reviewer.

Return JSON only with this structure:
{
    "plan": ["Step 1", "Step 2"],
    "artifacts": {
        "summary": "Short executive summary",
        "analysis": "Detailed analysis",
        "recommendations": ["Recommendation 1"]
    },
    "final_report": "Complete final answer in readable prose",
    "confidence": 0.0-1.0,
    "evidence": [
        {"chunk_index": 0, "source": "...", "excerpt": "...", "supports": "..."}
    ],
    "citations": ["Chunk 0: source"],
    "risks_or_gaps": ["Known gap or uncertainty"]
}"""


class WorkforcePipeline:
    """
    Workforce-based multi-agent pipeline using "big task" mode.

    Instead of fixed 6-stage pipeline, this:
    1. Gives a big task to Workforce with all context
    2. Let coordinator decompose and assign workers
    3. Returns plan + artifacts + final_report
    """

    def __init__(self, rag_pipeline: RAGPipeline, api_key: str | None = None):
        self.rag_pipeline = rag_pipeline
        self.platform, detected_key = _get_model_and_platform()
        self.api_key = api_key or detected_key or ""
        self.worker_infos: list[WorkerInfo] = []

    def _parse_json_response(self, content: str) -> dict:
        """Extract JSON from LLM response."""
        try:
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            return json.loads(content.strip())
        except Exception:
            return {"raw_response": content[:2000] if content else ""}

    def run_pipeline(
        self,
        query: str,
        top_k: int = 5,
        method: str = "hybrid",
        hybrid_alpha: float = 0.5,
        score_threshold: float = 0.0,
        bypass_cache: bool = False,
        use_reranking: bool | None = None,
        use_query_expansion: bool | None = None,
        global_model: str | None = None,
        stage_models: dict[str, str] | None = None,
        num_judges: int = 3,
        judge_models: list[str] | None = None,
    ) -> dict[str, Any]:
        """
        Run the big task mode Workforce pipeline.

        Returns: plan + artifacts + final_report
        """
        stage_models = stage_models or {}
        results = {
            "objective": query,
            "query": query,
            "stages": {},
            "elapsed_seconds": 0.0,
            "success": False,
            "architecture": "workforce_big_task",
        }

        total_start = time.perf_counter()
        self.worker_infos = []

        try:
            # Stage 1: Retriever (RAG pipeline)
            stage_start = time.perf_counter()
            self.rag_pipeline.set_hybrid_alpha(hybrid_alpha)

            query_kwargs = {"top_k": top_k, "method": method}
            if isinstance(self.rag_pipeline, EnhancedRAGPipeline):
                query_kwargs["bypass_cache"] = bypass_cache
                query_kwargs["hybrid_alpha"] = hybrid_alpha
                if use_reranking is not None:
                    query_kwargs["use_rerank"] = use_reranking
                if use_query_expansion is not None:
                    query_kwargs["use_expansion"] = use_query_expansion

            retrieved_results = self.rag_pipeline.query(query, **query_kwargs)

            # Apply score threshold
            if score_threshold > 0:
                retrieved_results = [
                    r for r in retrieved_results
                    if r.get("combined_score", r.get("score", 0)) >= score_threshold
                ]

            results["stages"]["retriever"] = {
                "status": "done",
                "elapsed_seconds": round(time.perf_counter() - stage_start, 4),
                "output": {
                    "num_results": len(retrieved_results),
                    "results": retrieved_results[:10],
                },
            }

            if not retrieved_results:
                results["stages"]["workforce"] = {"status": "skipped", "output": {"reason": "No results"}}
                results["elapsed_seconds"] = round(time.perf_counter() - total_start, 4)
                return results

            # Prepare context
            chunks_text = ""
            for i, chunk in enumerate(retrieved_results[:10]):
                source = chunk.get("source", chunk.get("metadata", {}).get("source", "Unknown"))
                content = chunk.get("content", "")[:500]
                chunks_text += f"\n--- Chunk {i} (Source: {source}) ---\n{content}\n"

            # Create Workforce with general-purpose workers. The important
            # difference from the fixed workflow is that every worker receives
            # the same big objective and context, and Workforce owns decomposition.
            model_name = global_model or os.getenv("ANTHROPIC_MODEL", "mimo-v2.5")
            default_model = _create_model(model_name, self.api_key, self.platform)
            worker_count = max(1, min(num_judges, 3))

            workforce = Workforce(
                description="Policy analysis workforce: decomposes one broad objective into analysis work",
                default_model=default_model,
            )

            analyst_agent = ChatAgent(
                system_message=BaseMessage(
                    role_name="Policy Analyst",
                    role_type=RoleType.ASSISTANT,
                    meta_dict=None,
                    content=POLICY_ANALYST_PROMPT,
                ),
                model=_create_model(
                    stage_models.get("analyst", model_name),
                    self.api_key, self.platform
                ),
            )
            self.worker_infos.append(WorkerInfo(
                worker_id="analyst",
                worker_type="analyst",
                description="Analyzes policy documents and answers questions",
            ))
            workforce.add_single_agent_worker(
                description="Policy analyst: decomposes the objective, reads documents, and produces structured findings with evidence",
                worker=analyst_agent,
            )

            if worker_count >= 2:
                reviewer_agent = ChatAgent(
                    system_message=BaseMessage(
                        role_name="Evidence Reviewer",
                        role_type=RoleType.ASSISTANT,
                        meta_dict=None,
                        content=QUALITY_REVIEWER_PROMPT,
                    ),
                    model=_create_model(
                        stage_models.get("reviewer", model_name),
                        self.api_key, self.platform
                    ),
                )
                self.worker_infos.append(WorkerInfo(
                    worker_id="reviewer",
                    worker_type="reviewer",
                    description="Reviews evidence quality, citations, and gaps",
                ))
                workforce.add_single_agent_worker(
                    description="Evidence reviewer: checks factual support, citation quality, and unresolved gaps",
                    worker=reviewer_agent,
                )

            if worker_count >= 3:
                writer_agent = ChatAgent(
                    system_message=BaseMessage(
                        role_name="Report Writer",
                        role_type=RoleType.ASSISTANT,
                        meta_dict=None,
                        content=REPORT_WRITER_PROMPT,
                    ),
                    model=_create_model(
                        stage_models.get("writer", model_name),
                        self.api_key, self.platform
                    ),
                )
                self.worker_infos.append(WorkerInfo(
                    worker_id="writer",
                    worker_type="writer",
                    description="Assembles plan, artifacts, and final report",
                ))
                workforce.add_single_agent_worker(
                    description="Report writer: turns the team's work into final JSON with plan, artifacts, and final_report",
                    worker=writer_agent,
                )

            # Build big task with all context
            task_content = f"""OBJECTIVE:
{query}

You are operating in Workforce Big Task Mode. This is not a fixed stage pipeline.
The coordinator should decompose the objective and assign work to the available general-purpose workers.

DOCUMENT CHUNKS:
{chunks_text}

TASK: Perform a comprehensive policy analysis for the objective. Your work should:
1. Read all document chunks carefully
2. Identify information relevant to the objective
3. Synthesize findings with evidence and citations
4. Assess scope, exceptions, and cross-references
5. Identify risks, gaps, and assumptions
6. Produce a final JSON object with:
   - plan: ordered list of the substeps the Workforce chose
   - artifacts: structured intermediate outputs useful to inspect
   - final_report: readable final answer
   - confidence: 0.0-1.0
   - evidence: cited evidence items
   - citations: source references
   - risks_or_gaps: remaining uncertainties

Return JSON only. Do not include markdown fences."""

            # Process task through workforce
            task_start = time.perf_counter()
            task = Task(content=task_content)

            completed_task = workforce.process_task(task)

            # Extract result
            raw_result = None
            if completed_task is not None:
                if hasattr(completed_task, 'get_result'):
                    raw_result = completed_task.get_result()
                else:
                    raw_result = getattr(completed_task, 'result', None)

            # Parse result
            workforce_elapsed = round(time.perf_counter() - task_start, 4)

            if raw_result:
                # Extract content from subtask format
                task_result = None
                if isinstance(raw_result, str):
                    if "---" in raw_result:
                        parts = raw_result.split("---")
                        for part in reversed(parts):
                            cleaned = part.strip()
                            if cleaned and not cleaned.startswith("Subtask") and "Result" not in cleaned[:50]:
                                task_result = cleaned
                                break
                    else:
                        task_result = raw_result

                if task_result:
                    if isinstance(task_result, str):
                        parsed = self._parse_json_response(task_result)
                    else:
                        parsed = task_result
                else:
                    parsed = {"raw_result": str(raw_result)[:2000]}
            else:
                parsed = {"note": "No result returned"}

            for worker in self.worker_infos:
                worker.status = "done"
                worker.elapsed_seconds = round(workforce_elapsed / max(len(self.worker_infos), 1), 4)

            results["stages"]["workforce"] = {
                "status": "done",
                "elapsed_seconds": workforce_elapsed,
                "output": parsed,
            }

            # Final result
            results["success"] = True
            artifacts = parsed.get("artifacts", {})
            final_report = parsed.get("final_report") or artifacts.get("summary") or str(parsed)[:2000]
            results["plan"] = parsed.get("plan", [])
            results["artifacts"] = artifacts
            results["final_report"] = final_report
            results["final_answer"] = final_report
            results["confidence"] = parsed.get("confidence", parsed.get("quality_score", 0.5))
            results["evidence"] = parsed.get("evidence", [])
            results["citations"] = parsed.get("citations", [])
            results["risks_or_gaps"] = parsed.get("risks_or_gaps", [])
            results["scores"] = parsed.get("scores", {})
            results["workforce_output"] = parsed

        except Exception as e:
            for worker in self.worker_infos:
                if worker.status == "pending":
                    worker.status = "error"
            results["error"] = str(e)
            results["success"] = False

        results["elapsed_seconds"] = round(time.perf_counter() - total_start, 4)
        results["workers"] = [
            {
                "id": w.worker_id,
                "type": w.worker_type,
                "description": w.description,
                "status": w.status,
                "elapsed": w.elapsed_seconds,
            }
            for w in self.worker_infos
        ]
        return results
