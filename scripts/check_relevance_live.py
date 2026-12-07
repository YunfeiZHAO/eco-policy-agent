"""Replay evidence-set selection with DeepSeek and saved individual judgments.

This makes real API calls for the set evaluator, not a complete coding rerun.
No query history or database is changed.
"""
import argparse
import json
from pathlib import Path
import sys

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
load_dotenv(ROOT / ".env")

from schema_to_workforce.agents.agents import RelevanceAgent
from schema_to_workforce.rag.evidence_context import EVIDENCE_VERSION

parser = argparse.ArgumentParser()
parser.add_argument("input", type=Path, help="Saved workflow JSON")
args = parser.parse_args()
run = json.loads(args.input.read_text())
previous = run["stages"]["relevance"]["output"]
task = run["stages"]["decompose"]["output"]
chunks = previous["best_chunks"]
judgments = previous["chunks"]
agent = RelevanceAgent("deepseek-chat")
# Reuse the individual semantic judgments from the user's actual run; only
# the evidence-set evaluator and downstream validation execute afresh.
agent._evaluate_chunk = lambda index, *unused: dict(judgments[index])
result = agent.evaluate(task["question"], chunks, task.get("explanation", ""))
report = {"evidence_version": EVIDENCE_VERSION, "original_run_id": run.get("run_id"),
    "notice": "Live DeepSeek evidence-set evaluation; individual scores reused from saved run. No final coding rerun.",
    "real_model_calls": len(result["bundle_evaluations"]),
    "previous_passed_count": previous["passed_chunks_count"],
    "evaluation": result}
target = ROOT / "validation/relevance_live_replay.json"
target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"report": str(target), "real_model_calls": report["real_model_calls"],
    "overall_sufficient": result["overall_sufficient"],
    "passed_chunks_count": result["passed_chunks_count"],
    "retained": [c["chunk_id"] for c in result["chunks"] if c["retained_for_judges"]],
    "validation_errors": result["validation_errors"]}, ensure_ascii=False), flush=True)
raise SystemExit(0 if result["overall_sufficient"] else 1)
