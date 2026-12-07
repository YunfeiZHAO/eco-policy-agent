"""Offline size/source-preservation audit, not a model accuracy experiment."""
import argparse
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from schema_to_workforce.agents import agents as module
from schema_to_workforce.agents.agents import CodingOption, DecomposeResult, ResultAgent
from schema_to_workforce.rag.evidence_context import EvidenceContext, select_judge_candidates
from schema_to_workforce.utils.context_budget import conservative_size


def normalize(text):
    return " ".join(str(text).replace(
        "[SEPARATE ARTICLE / UNASSIGNED CONTINUATION; do not merge legal effects]", "").split())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "validation_negative_decision/prompt_budget_replay.json")
    args = parser.parse_args()
    report = []
    for path in sorted(args.run.glob("pdf*/*/workflow.json")):
        workflow = json.loads(path.read_text())
        relevance = workflow.get("stages", {}).get("relevance", {}).get("output", {})
        originals = select_judge_candidates(relevance, relevance.get("best_chunks", []))
        if not originals:
            continue
        saved = workflow["stages"]["result"]["output"]
        raw = saved.get("initial_raw_model_output") or saved.get("raw_model_output")
        if not raw:
            continue
        task_data = json.loads((path.parent / "task.json").read_text())
        task = DecomposeResult(question=task_data["question"], explanation=task_data["explanation"],
                               coding_scheme=[CodingOption(**o) for o in task_data["coding_scheme"]])
        ctx = EvidenceContext([c.get("metadata", {}).get("source") for c in originals if c.get("metadata", {}).get("source")])
        context = {"chunks": originals, "relevance": relevance,
                   "verification_coverage": ctx.coverage_snapshot(originals, task.question, task.explanation)}
        captured = []
        class ReplayChat:
            def __init__(self, system_message, **kwargs):
                self.system_message = system_message
            def step(self, prompt):
                size = conservative_size([{"role": "system", "content": self.system_message.content},
                                          {"role": "user", "content": str(prompt)}])
                preserved = all(normalize(c["content"]) in normalize(prompt) for c in originals)
                captured.append({"units": size, "source_bodies_preserved": preserved})
                assert size <= 196608 and preserved
                return SimpleNamespace(msg=SimpleNamespace(content=raw))
        agent = ResultAgent.__new__(ResultAgent)
        agent.prompt_template = ResultAgent.DEFAULT_PROMPT
        agent.model = SimpleNamespace(evidence_input_budget=196608)
        agent.agent = ReplayChat(SimpleNamespace(content="You are a result aggregation agent for policy coding analysis.\n" + agent.OUTPUT_CONTRACT))
        with patch.object(module, "_source_agent", ReplayChat):
            result = agent.aggregate(task.question, workflow["stages"]["judges"]["output"], context, task)
        assert captured and result.get("review_kind") != "input_budget", str(path)
        assert all(c["source_bodies_preserved"] for c in captured), str(path)
        report.append({"case": str(path.parent.relative_to(args.run)), "requests": captured,
                       "max_units": max(c["units"] for c in captured), "within_qwen_budget": True})
    assert len(report) == 24, "The selected historical batch has 24 actual Result cases"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"kind": "Offline replay of new prompts with historical Judge outputs and fixed historical replies; no API call or new accuracy claim.",
        "cases": report, "all_within_qwen_budget": True, "all_original_bodies_preserved": True}, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"cases": len(report), "max_units": max(r["max_units"] for r in report),
                      "all_originals_preserved": True, "budget": 196608}, ensure_ascii=False))


if __name__ == "__main__":
    main()
