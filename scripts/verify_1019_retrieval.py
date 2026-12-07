"""Replay the saved source-code duplicate with frozen judgments; no model calls."""
from copy import deepcopy
import json
from pathlib import Path

from schema_to_workforce.agents.agents import RelevanceAgent
from schema_to_workforce.rag.evidence_context import EvidenceContext
from schema_to_workforce.rag.retrieval_control import original_identity

ROOT = Path(__file__).resolve().parents[1]
CASE = ROOT / "runs/pdf1_qwen_v7_disagreement_20261018_182740/09_1_9_1"
OUT = ROOT / "validation_1019"


def read(name):
    return json.loads((CASE / name).read_text())


def main():
    task = read("task.json")
    original_workflow = read("workflow.json")
    inputs = [read(f"relevance_round_{n:02d}_input.json") for n in (1, 2, 3)]
    outputs = [read(f"relevance_round_{n:02d}_output.json") for n in (1, 2)]
    initial = inputs[0]["chunks"]
    context = EvidenceContext(sorted({c["metadata"]["source"] for c in initial}))
    seen = []
    agent = RelevanceAgent.__new__(RelevanceAgent)
    agent.max_retries = 3

    def no_search(**kwargs):
        raise AssertionError("This duplicate case needs no new semantic search")

    def frozen_evaluate(question, chunks, explanation):
        index = len(seen)
        assert index < 2, "Unchanged originals were evaluated a third time"
        assert {original_identity(c) for c in chunks} == {
            original_identity(c) for c in inputs[index]["chunks"]}
        seen.append([c["id"] for c in chunks])
        return deepcopy(outputs[index])

    agent.retrieve_fn, agent.evaluate = no_search, frozen_evaluate
    result = agent.evaluate_with_retrieval(task["question"], task.get("explanation", ""),
        deepcopy(initial), {"top_k": 5}, context_expander=context.expand,
        scope_retriever=context.retrieve_scope, retrieval_policy="legacy_1019")
    before = original_workflow["stages"]["relevance"]["output"]
    same = lambda a, b: {c["id"]: c["content"] for c in a} == {c["id"]: c["content"] for c in b}
    assert same(inputs[1]["chunks"], inputs[2]["chunks"])
    assert len(seen) == 2 and len(result["best_chunks"]) == 7
    assert result["context_attempts"][-1]["new_results"] == 0
    assert result["context_attempts"][-1]["reassessed"] is False
    report = {"mode": "offline_control_flow_replay_with_frozen_model_judgments",
        "inference_calls": 0, "source_case": str(CASE), "question_id": task["id"],
        "before": {"mixed_rounds": len(before["retrieval_attempts"]),
            "relevance_evaluations": 3, "last_reported_new_results": before["retrieval_attempts"][-1]["new_results"],
            "last_actual_new_originals": 0, "round_2_and_3_same_ids_and_originals": True},
        "after": {**result["retrieval_summary"], "retained_original_count": len(result["best_chunks"])},
        "events": result["evidence_attempts"], "context_outcomes": result["context_retrieval_outcomes"],
        "actual_evaluated_inputs": seen}
    OUT.mkdir(exist_ok=True)
    (OUT / "saved_duplicate_replay.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"before": report["before"], "after": report["after"], "inference_calls": 0},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
