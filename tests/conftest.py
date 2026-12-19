"""Shared test configuration.

Private research inputs
-----------------------
Some regression tests read the agreements used in the paper (``测试/1.pdf`` …
``测试/6.pdf``) and saved run records. They are not distributed with the
repository. Point ``DCA_PRIVATE_DATA`` at the folder that holds them, or keep a
``测试`` folder in the repository root or any parent directory. Tests marked
``private_data`` are skipped when the folder cannot be found.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest


def _find_private_data() -> Path | None:
    configured = os.environ.get("DCA_PRIVATE_DATA")
    if configured:
        path = Path(configured).expanduser()
        return path if path.is_dir() else None
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "测试"
        if candidate.is_dir():
            return candidate
    return None


PRIVATE_DATA = _find_private_data()


@pytest.fixture
def private_data() -> Path:
    """Folder with the private research PDFs; skips the test when absent."""
    if PRIVATE_DATA is None:
        pytest.skip("private research PDFs (测试/) are not available")
    return PRIVATE_DATA


def pytest_collection_modifyitems(config, items):
    if PRIVATE_DATA is not None:
        return
    skip = pytest.mark.skip(reason="private research PDFs (测试/) are not available")
    for item in items:
        if "private_data" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(autouse=True)
def _assume_result_reasoning(request, monkeypatch):
    """Replace the advisory reasoning reviewer for tests marked ``assume_result_reasoning``.

    These tests mock model answers to exercise citation, scope and delivery
    mechanics, and their fixtures omit narrative fields. The fixed source checks
    still run; only the LLM reasoning review is assumed to find no concern. The
    reviewer itself is tested without this stub in test_result_coding_basis.py
    and test_result_advisory_review.py.
    """
    if request.node.get_closest_marker("assume_result_reasoning") is None:
        return
    from copy import deepcopy

    from schema_to_workforce.agents import agents
    from schema_to_workforce.rag.coding_basis import combine_review, fixed_checks

    def review(candidate, context, task, model):
        sample = deepcopy(candidate)
        sample.setdefault("synthesis_reasoning", "Fixture reasoning: inspect the selected operative originals.")
        fixed = fixed_checks(sample, context.get("chunks", []), task, context.get("verification_coverage"))
        return combine_review(fixed, {"status": "no_concern",
                                      "reason": "Fixture reasoning assumption; actual source facts checked."})

    monkeypatch.setattr(agents, "_assess_coding_basis", review)
