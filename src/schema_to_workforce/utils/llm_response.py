"""Utilities for parsing and normalizing LLM responses."""

from __future__ import annotations

import json
import re
from typing import Any

_SCORE_PATTERN = re.compile(
    r"(?:\*\*)?Score(?:\s*\([^)]*\))?\s*:?\s*\*?\*?\s*([\d.]+)(?:\s*/\s*([\d.]+))?",
    re.IGNORECASE,
)
_SCORE_JSON_PATTERN = re.compile(
    r'["\']?(?:score|overall_score|accuracy_score|compliance_score)["\']?\s*[:=]\s*([\d.]+)',
    re.IGNORECASE,
)

MAX_JUDGE_ISSUES = 5
MAX_ISSUE_LENGTH = 240


def extract_json_from_llm(content: str) -> Any | None:
    """Extract JSON object or array from an LLM response."""
    if not content or not content.strip():
        return None

    text = content.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    for fence in ("```json", "```JSON", "```"):
        if fence in text:
            block = text.split(fence, 1)[1].split("```")[0].strip()
            if block:
                try:
                    return json.loads(block)
                except json.JSONDecodeError:
                    pass

    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            pass

    start = text.find("[")
    end = text.rfind("]")
    if start >= 0 and end > start:
        try:
            return json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            pass

    return None


def normalize_score(value: Any) -> float | None:
    """Normalize a score to 0.0–1.0."""
    if value is None:
        return None
    try:
        if isinstance(value, str):
            value = value.strip().rstrip("%")
            if "/" in value:
                num, denom = value.split("/", 1)
                num_f = float(num.strip())
                denom_f = float(denom.strip()) or 1.0
                value = num_f / denom_f
            else:
                value = float(value)
        else:
            value = float(value)
    except (TypeError, ValueError):
        return None

    if value > 1:
        if value <= 10:
            value /= 10
        elif value <= 100:
            value /= 100
    return max(0.0, min(1.0, value))


def extract_score_from_text(raw: str, parsed: dict[str, Any] | None = None) -> float | None:
    """Extract a numeric score from parsed JSON and/or raw markdown text."""
    if parsed:
        for key in (
            "score",
            "overall_score",
            "accuracy_score",
            "compliance_score",
            "completeness_score",
            "rating",
        ):
            if key in parsed and parsed[key] is not None:
                normalized = normalize_score(parsed[key])
                if normalized is not None:
                    return normalized

    for pattern in (_SCORE_PATTERN, _SCORE_JSON_PATTERN):
        match = pattern.search(raw)
        if match:
            num = float(match.group(1))
            if match.lastindex and match.lastindex >= 2 and match.group(2):
                denom = float(match.group(2)) or 1.0
                return normalize_score(num / denom)
            return normalize_score(num)

    return None


def extract_feedback(parsed: dict[str, Any] | None, raw: str) -> str:
    """Collect human-readable evaluation text from structured or raw response."""
    if parsed:
        for key in (
            "feedback",
            "evaluation",
            "analysis",
            "summary",
            "detailed_feedback",
            "review",
            "rationale",
        ):
            val = parsed.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()

        extra = {
            k: v
            for k, v in parsed.items()
            if k not in {"score", "overall_score", "judge_type", "issues", "problems", "model", "index"}
            and isinstance(v, str)
            and v.strip()
        }
        if extra:
            return "\n\n".join(f"{k}: {v}" for k, v in extra.items())

    return raw.strip()


def cap_judge_issues(issues: list[Any]) -> list[str]:
    """Limit issue count and per-item length for UI and downstream agents."""
    capped: list[str] = []
    for item in issues:
        if len(capped) >= MAX_JUDGE_ISSUES:
            break
        text = (item if isinstance(item, str) else str(item)).strip()
        if not text:
            continue
        if len(text) > MAX_ISSUE_LENGTH:
            text = text[: MAX_ISSUE_LENGTH - 1].rstrip() + "…"
        capped.append(text)
    return capped


def normalize_judge_result(
    parsed: dict[str, Any] | None,
    raw: str,
    judge_type: str,
) -> dict[str, Any]:
    """Normalize a judge LLM response to a consistent schema."""
    parsed = dict(parsed) if parsed else {}
    score = extract_score_from_text(raw, parsed)
    feedback = extract_feedback(parsed, raw)

    issues = parsed.get("issues") or parsed.get("problems") or []
    if not isinstance(issues, list):
        issues = [str(issues)] if issues else []
    issues = cap_judge_issues(issues)

    result: dict[str, Any] = {
        **parsed,
        "judge_type": parsed.get("judge_type") or judge_type,
        "score": score,
        "feedback": feedback,
        "issues": issues,
    }
    return result
