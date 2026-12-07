"""Live check of the three agent types on five saved PDF 5 candidates.

This does not re-run PDF extraction or the complete RAG search, and does not
assert that the model's substantive code is a human-validated gold answer.
"""
import json
import threading
import time
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "validation_1014_2"
OUT.mkdir(exist_ok=True)
load_dotenv(ROOT / ".env", override=True)

from schema_to_workforce.agents import agents as module
from schema_to_workforce.agents.agents import CodingOption, DecomposeResult, JudgeAgent, RelevanceAgent, ResultAgent
from schema_to_workforce.rag.evidence_bindings import BINDING_VERSION
from schema_to_workforce.rag.evidence_context import select_evidence
from schema_to_workforce.utils.provider_registry import get_provider_registry

assert Path(module.__file__).resolve().is_relative_to(ROOT)
get_provider_registry()  # Initialize once before the parallel passage scorers.
seed = json.loads((ROOT.parent / "1014/diagnostics/qwen_scope_20261014/controlled_input.json").read_text())
chosen = {"outline:9f2372a2811b:" + suffix for suffix in ("79", "90", "77", "78", "116")}
chunks = [c for c in seed["chunks"] if c["id"] in chosen]
assert len(chunks) == 5
task = DecomposeResult(question=seed["question"], explanation=seed["explanation"],
    coding_scheme=[CodingOption(code="0", label="no"), CodingOption(code="1", label="yes (soft)"), CodingOption(code="2", label="yes (hard)")])

lock = threading.Lock()
counter = 0
original_step = module.ChatAgent.step
events = OUT / "live_agent_steps.jsonl"
if events.exists():
    raise RuntimeError("Existing live audit found; refusing to overwrite.")


def event(data):
    with lock:
        with events.open("a") as stream:
            stream.write(json.dumps(data, ensure_ascii=False, default=str) + "\n")


def audited_step(agent, prompt, *args, **kwargs):
    global counter
    with lock:
        counter += 1
        cid = counter
    event({"call": cid, "type": "start", "role": agent.system_message.role_name,
           "system": agent.system_message.content, "input": str(prompt)})
    started = time.monotonic()
    try:
        reply = original_step(agent, prompt, *args, **kwargs)
        event({"call": cid, "type": "complete", "seconds": round(time.monotonic() - started, 2),
               "output": reply.msg.content, "info": reply.info})
        return reply
    except Exception as exc:
        event({"call": cid, "type": "error", "error_type": type(exc).__name__})
        raise


module.ChatAgent.step = audited_step
report = {"model": "qwen3.6-27b", "binding_version": BINDING_VERSION,
          "input": {"task": task.model_dump(), "chunks": chunks},
          "limitations": "Five saved source candidates, no new PDF/RAG search. Validating evidence binding does not prove legal coding correctness."}


def save():
    (OUT / "live_three_agents.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")


relevance = RelevanceAgent("qwen3.6-27b")
report["relevance"] = relevance.evaluate(task.question, chunks, task.explanation)
save()
print(json.dumps({"stage": "relevance", "sufficient": report["relevance"]["overall_sufficient"],
                  "passed": report["relevance"]["passed_chunks_count"],
                  "errors": report["relevance"]["validation_errors"]}, ensure_ascii=False), flush=True)
selected = select_evidence(report["relevance"], chunks)
if selected:
    context = {"chunks": selected, "relevance": report["relevance"]}
    judges = []
    for kind in ("accuracy", "compliance", "completeness"):
        judged = JudgeAgent(kind, "qwen3.6-27b").evaluate(task.question, context, {}, task)
        judges.append(judged)
        report["judges"] = judges
        save()
        print(json.dumps({"stage": "judge", "kind": kind, "scope_validation": judged["scope_validation"],
                          "errors": judged["scope_validation_errors"]}, ensure_ascii=False), flush=True)
    report["result"] = ResultAgent("qwen3.6-27b").aggregate(task.question, judges, context, task)
    save()
    result = report["result"]
    print(json.dumps({"stage": "result", "assigned_code": result.get("assigned_code"),
                      "coding_status": result.get("coding_status"), "citation_validation": result.get("citation_validation"),
                      "scope_validation": result.get("scope_validation")}, ensure_ascii=False), flush=True)
else:
    report["downstream_skipped"] = "No validated evidence group; do not force a positive code."
    save()
