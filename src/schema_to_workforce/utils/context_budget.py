"""Conservative local bounds for original-evidence requests; no text truncation."""
import json

# Working ceiling based on the endpoint's recorded input rejection boundary,
# not a claim about every Qwen provider. Individual requests use a much smaller
# budget; evidence agents disable automatic summarization to retain originals.
QWEN_CONTEXT_CEILING = 245_760
QWEN_EVIDENCE_BUDGET = 196_608
QWEN_OUTPUT_RESERVE = 8_192


class ContextBudgetExceeded(ValueError):
    pass


def conservative_size(messages):
    """Use UTF-8 bytes plus message overhead, rather than chars / 4."""
    return sum(64 + len(json.dumps(m, ensure_ascii=False).encode("utf-8"))
               for m in messages)


def evidence_messages(agent, prompt):
    try:
        history = agent.memory.get_context()[0]
    except (AttributeError, TypeError):
        system = getattr(getattr(agent, "system_message", None), "content", "")
        history = [{"role": "system", "content": system}]
    except Exception as exc:
        raise ContextBudgetExceeded("Could not assemble the bounded original-evidence conversation; no API request sent.") from exc
    return [*history, {"role": "user", "content": str(prompt)}]


def fit_coverage_request(agent, prompt, model, coverage, coverage_block, preferred_scope_ids=()):
    """Reduce optional directory metadata only, measuring the entire dialogue."""
    from schema_to_workforce.rag.coding_decision import coverage_prompt
    budget = getattr(model, "evidence_input_budget", None)
    if not isinstance(budget, int):
        return prompt
    for cap in (8000, 6000, 4000, 2000, 1000, 0):
        block = "\nPROGRAM SOURCE COVERAGE:\n" + json.dumps(coverage_prompt(
            coverage, max_bytes=cap, preferred_scope_ids=preferred_scope_ids), ensure_ascii=False)
        candidate = prompt.replace(coverage_block, block, 1)
        if conservative_size(evidence_messages(agent, candidate)) <= budget:
            return candidate
    return candidate


def budgeted_step(agent, prompt, model=None, audit=None):
    """Check the complete conversation before invoking the model."""
    model = model if model is not None else getattr(agent, "model_backend", None)
    budget = getattr(model, "evidence_input_budget", None)
    if isinstance(budget, int):
        messages = evidence_messages(agent, prompt)
        size = conservative_size(messages)
        if audit is not None:
            audit.append({"input_units": size, "budget": budget, "sent": size <= budget})
        if size > budget:
            raise ContextBudgetExceeded(
                f"Original-evidence input budget exceeded: {size} UTF-8/message units "
                f"> {budget}. No API request sent; originals were not truncated.")
    return agent.step(prompt)
