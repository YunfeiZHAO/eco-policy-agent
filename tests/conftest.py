"""Keep legacy delivery tests isolated from the new external semantic checker.

These tests already mock model answers and exercise citation/repair mechanics.
Their factual support is an explicit test assumption. The independent verifier,
unsupported decisions and publication gate are tested without this stub in
test_coding_basis.py, using controlled verifier responses and real source binding.
"""
import pytest


@pytest.fixture(autouse=True)
def legacy_delivery_basis_assumption(monkeypatch, request):
    legacy = {"test_result_delivery.py", "test_negative_decision.py", "test_related_handoff.py",
              "test_compact_inputs.py", "test_1012_evidence.py", "test_1013_scope.py", "test_1014_2_bindings.py"}
    if request.node.path.name not in legacy:
        return
    from schema_to_workforce.agents import agents
    from copy import deepcopy
    from schema_to_workforce.rag.coding_basis import fixed_checks, combine_review
    def review(candidate, context, task, model):
        # Old delivery fixtures intentionally omit narrative fields. Their reasoning
        # is assumed here; production reasoning behavior is tested in test_1129_*.
        sample = deepcopy(candidate)
        sample.setdefault("synthesis_reasoning", "Fixture reasoning: inspect the selected operative originals.")
        fixed = fixed_checks(sample, context.get("chunks", []), task, context.get("verification_coverage"))
        return combine_review(fixed, {"status": "no_concern", "reason": "Fixture reasoning assumption; actual source facts checked."})
    monkeypatch.setattr(agents, "_assess_coding_basis", review)
