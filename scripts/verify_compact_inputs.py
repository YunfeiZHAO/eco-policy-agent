"""Offline replay of the three saved PDF1 input failures; never call an API."""
from __future__ import annotations

import argparse
from copy import deepcopy
import gzip
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from camel.messages import BaseMessage
from camel.types import RoleType
from schema_to_workforce.agents import agents as module
from schema_to_workforce.agents.agents import DecomposeResult, JudgeAgent, ResultAgent
from schema_to_workforce.rag.evidence_context import select_judge_candidates
from schema_to_workforce.utils.context_budget import conservative_size, QWEN_EVIDENCE_BUDGET


def read(path):
    return json.loads(path.read_text())


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def context_for(workflow):
    relevance = workflow["stages"]["relevance"]["output"]
    originals = relevance.get("best_chunks", [])
    return {"chunks": select_judge_candidates(relevance, originals), "relevance": relevance,
        "resolver": workflow["stages"]["resolver"]["output"],
        "verification_coverage": workflow.get("verification_coverage"),
        "context_retrieval": {"policy": relevance.get("handoff_policy"),
            "pending_requests": relevance.get("scope_requests", []),
            "outcomes": [{key: value for key, value in item.items() if key in {
                "chunk_id", "request_type", "reference_id", "target_node_id", "term",
                "status", "retrieved_ids", "error_type", "requests"}}
                for item in relevance.get("context_retrieval_outcomes", [])],
            "missing_evidence": relevance.get("missing_evidence", []),
            "relevance_validation_errors": relevance.get("validation_errors", []),
            "individual_evaluation_errors": relevance.get("individual_evaluation_errors", [])}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--saved-run", type=Path, default=ROOT / "runs/pdf1_qwen_v5_15questions_20261017_171508_network_retry")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    prompts = read(args.saved_run / "frontend_prompts.json")
    reports = []

    class OfflineChat:
        def __init__(self, system_message, model, response=None):
            self.system_message, self.model, self.response = system_message, model, response
            self.history = [{"role": "system", "content": system_message.content}]
            self.memory = SimpleNamespace(get_context=lambda: (deepcopy(self.history), 0))
            self.requests = []
        def step(self, prompt):
            messages = [*self.history, {"role": "user", "content": str(prompt)}]
            self.requests.append({"prompt": str(prompt), "input_units": conservative_size(messages)})
            assert self.requests[-1]["input_units"] <= self.model.evidence_input_budget
            if self.response is None:
                raise RuntimeError("Offline input capture only; no model or API was called.")
            self.history.extend([messages[-1], {"role": "assistant", "content": self.response}])
            return SimpleNamespace(msg=SimpleNamespace(content=self.response))

    for name in ("04_2_1_1", "10_2_2_3", "15_5_7"):
        folder = args.saved_run / name
        workflow = read(folder / "workflow.json")
        task_data = read(folder / "task.json")
        task = DecomposeResult(question=task_data["question"], explanation=task_data["explanation"],
                               coding_scheme=task_data["coding_scheme"])
        context = context_for(workflow)
        before = digest(context)
        sessions = []
        def new_chat(**kwargs):
            chat = OfflineChat(**kwargs)
            sessions.append(chat)
            return chat

        if name != "15_5_7":
            judges = workflow["stages"]["judges"]["output"]
            judges_before = digest(judges)
            agent = ResultAgent.__new__(ResultAgent)
            agent.model = SimpleNamespace(evidence_input_budget=QWEN_EVIDENCE_BUDGET)
            agent.prompt_template = prompts["result"]
            system = BaseMessage(role_name="Result Aggregator", role_type=RoleType.ASSISTANT, meta_dict=None,
                content="You are a result aggregation agent for policy coding analysis.\n" + ResultAgent.OUTPUT_CONTRACT)
            agent.agent = new_chat(system_message=system, model=agent.model)
            with patch.object(module, "_source_agent", new_chat):
                agent.aggregate(task.question, judges, context, task)
            assert digest(judges) == judges_before
            old_size = int(workflow["review_reasons"][0].split(": ")[1].split()[0])
            phase = "Result initial request"
        else:
            source = folder / "model_calls.jsonl"
            data = source.read_text() if source.exists() else gzip.decompress(source.with_suffix(".jsonl.gz").read_bytes()).decode()
            events = [json.loads(line) for line in data.splitlines()]
            ends = {event["call_id"]: event for event in events if event["event"] == "model_end"}
            for kind, slot in (("accuracy", "judge_1"), ("compliance", "judge_2"), ("completeness", "judge_3")):
                start = next(event for event in events if event["event"] == "model_start" and event.get("role") == f"Judge Agent ({kind})")
                response = ends[start["call_id"]]["raw_response"]
                current_sessions = []
                def replay_chat(**kwargs):
                    chat = OfflineChat(**kwargs, response=response)
                    sessions.append(chat)
                    current_sessions.append(chat)
                    return chat
                agent = JudgeAgent.__new__(JudgeAgent)
                agent.judge_type, agent.prompt_template = kind, prompts[slot]
                agent.model = SimpleNamespace(evidence_input_budget=QWEN_EVIDENCE_BUDGET)
                system = BaseMessage(role_name=start["role"], role_type=RoleType.ASSISTANT, meta_dict=None, content=start["system_message"])
                agent.agent = replay_chat(system_message=system, model=agent.model)
                with patch.object(module, "_source_agent", replay_chat):
                    agent.evaluate(task.question, context, context["resolver"], task)
                assert all(len(chat.requests) == 1 for chat in current_sessions), "A repair reused prior source history."
            old_size = int(workflow["error"].split(": ")[1].split()[0])
            phase = "Judge initial and fresh repair requests"

        requests = [request for chat in sessions for request in chat.requests]
        assert requests and digest(context) == before
        marker = "[SEPARATE ARTICLE / UNASSIGNED CONTINUATION; do not merge legal effects]"
        normal = lambda value: " ".join(str(value).replace(marker, "").split())
        for request in requests:
            assert all(normal(c["content"]) in normal(request["prompt"]) for c in context["chunks"])
        maximum = max(request["input_units"] for request in requests)
        reports.append({"case": task_data["id"], "phase": phase, "old_input_units": old_size,
            "new_max_input_units": maximum, "budget": QWEN_EVIDENCE_BUDGET,
            "below_budget": maximum <= QWEN_EVIDENCE_BUDGET, "all_originals_preserved": True,
            "local_inputs_unchanged": True, "request_count": len(requests),
            "request_sizes": [request["input_units"] for request in requests]})
        for i, request in enumerate(requests, 1):
            (args.output / f"{name}_request_{i:02d}.txt").write_text(request["prompt"])

    report = {"verification_type": "offline_request_replay", "live_model_calls": 0,
        "saved_run": str(args.saved_run.resolve()), "cases": reports,
        "verified_source_sha256": {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "src/schema_to_workforce/agents/agents.py",
                         ROOT / "src/schema_to_workforce/agents/multi_agent_workflow.py",
                         ROOT / "src/schema_to_workforce/rag/prompt_payloads.py",
                         ROOT / "src/schema_to_workforce/utils/context_budget.py")},
        "note": "Input packaging only; saved Judge replies are reused. No new codes or accuracy measurements are claimed."}
    (args.output / "verification.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
