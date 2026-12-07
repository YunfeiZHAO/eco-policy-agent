"""Real DeepSeek checks for Article 167 with source-derived location context.

Uses a known source article, not a complete RAG accuracy evaluation. Does not
write workflow history or preset the coding answer.
"""
import json
import os
from pathlib import Path
import sys
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
load_dotenv(ROOT / ".env")
from schema_to_workforce.agents.agents import CodingOption, DecomposeResult, JudgeAgent, RelevanceAgent, ResultAgent
from schema_to_workforce.rag.evidence_context import EVIDENCE_VERSION, EvidenceContext, select_evidence
from schema_to_workforce.utils.treaty_structure import read_outline

source = ROOT / "data/uploads/4_original_d3cee9b395b1.pdf"
ctx = EvidenceContext([str(source)])
outline = read_outline(source)
article = next(s for s in outline if s.kind == "ARTICLE" and s.number == "167")
chunk = ctx._as_chunk(article)
task = DecomposeResult(question="Does the agreement include provisions on data protection as a least restrictive measure?",
    explanation="The treaty recognises the importance of ensuring compliance with measures to protect personal information "
    "and ensuring that any restrictions on the cross-border flows of personal information are necessary and proportionate "
    "to the risks presented. Also coded is the application 'mutatis mutandis' of Article XX GATT and Article XIV GATS.",
    coding_scheme=[CodingOption(code="0", label="no"), CodingOption(code="1", label="yes (soft)"), CodingOption(code="2", label="yes (hard)")])
report = {"evidence_version": EVIDENCE_VERSION,
    "notice": "Live model responses using known Article 167 and its source context, not a complete retrieval benchmark.",
    "task": task.model_dump(), "candidate": chunk, "stages": {}}
target = ROOT / "validation/live_scope_agents.json"
def save():
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")

print("Evaluating relevance with real DeepSeek...", flush=True)
relevance = RelevanceAgent("deepseek-chat").evaluate(task.question, [chunk], task.explanation)
report["stages"]["relevance"] = relevance
save()
print("Relevance sufficient:", relevance["overall_sufficient"], "retained:", relevance["passed_chunks_count"], flush=True)
retained = select_evidence(relevance, [chunk])
if not retained:
    raise SystemExit("Relevance did not retain Article 167; actual reply saved for diagnosis")
context = {"chunks": retained, "relevance": relevance}
print("Evaluating judge with real DeepSeek...", flush=True)
judge = JudgeAgent("accuracy", "deepseek-chat").evaluate(task.question, context, ctx.report(), task)
report["stages"]["judge"] = judge
save()
print("Judge scope check:", judge.get("scope_validation"), flush=True)
print("Evaluating result with real DeepSeek...", flush=True)
result = ResultAgent("deepseek-chat").aggregate(task.question, [judge], context, task)
report["stages"]["result"] = result
report["checks"] = {"relevance_scope_checked": bool(relevance["evidence_groups"]),
    "judge_scope_checked": judge.get("scope_validation") == "passed",
    "result_scope_checked": result.get("scope_validation") == "passed",
    "citation_checked": result.get("citation_validation") == "passed"}
save()
print(json.dumps({"report": str(target), "assigned_code": result.get("assigned_code"), **report["checks"]}, ensure_ascii=False), flush=True)
raise SystemExit(0 if all(report["checks"].values()) else 1)
