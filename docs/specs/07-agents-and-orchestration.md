# 07 · Agents and workflow orchestration

This spec covers the LLM agents (`agents/agents.py`), the rule blocks they share,
and how `MultiAgentPipeline.run_pipeline` wires stages 0–5 together. Specs
03–06 describe the deterministic modules. This commit switches the agents and
the workflow over to them in one step, because every stage reads the evidence
format the previous stage writes.

## 1. Shared agent plumbing

* `_source_agent(**kwargs)` creates every `ChatAgent`. When the model has an
  integer `evidence_input_budget` (Qwen, spec 02), Camel's automatic memory
  summarisation is disabled (`summarize_threshold=None`). Original evidence is
  then never replaced by an LLM summary.
* Every evidence call goes through `budgeted_step` (spec 02).
* Rule blocks appended to prompts:

| Block | Defined in | Used by |
|-------|------------|---------|
| `CODING_STRENGTH_RULES`: hard (`shall`, `must`, …) versus soft (`endeavour`, `cooperate`, …) commitments | `agents.py` | Judges, Result |
| `CODEBOOK_INTERPRETATION_RULES`: `e.g.` examples are illustrations; `coded only if` is a requirement | `agents.py` | Relevance, Judges, Result |
| `EVIDENCE_RELATION_RULES`: answer the exact question first; separate articles in one chunk; supplementary evidence needs a text link | `agents.py` | Judges, Result |
| `SCOPE_OUTPUT_RULES` | `rag/evidence_scope.py` | via `EVIDENCE_RELATION_RULES` |
| `DECISION_RULES` | `rag/coding_decision.py` | all three stages |
| `RELEVANCE_RULES`, `RELEVANCE_CONTRACT`, `RESULT_SCOPE_RULES`, `RESULT_CONTRACT` | `rag/compact_requirements.py` | Relevance, Result |
| `EXACT_QUESTION_RULES`, `RESULT_INPUT_RULES` | `rag/result_inputs.py` | Relevance, Judges, Result |
| `OUTPUT_RULES` | `rag/delivery_gaps.py` | all |
| `BASIS_RULES` | `rag/coding_basis.py` | Judges, Result |
| `DISAGREEMENT_RULES` | `rag/judge_disagreement.py` | Result |

`current_coding_prompt` swaps the old *negative coding* block in saved UI
prompt profiles for the current `DECISION_RULES`. Prompts saved in the browser
therefore follow the current rules without being edited.

## 2. Decompose agent (stage 0)

`DecomposeAgent.decompose(raw)` returns
`DecomposeResult{question, explanation, coding_scheme[{code, label}]}`.

* The default path is an LLM JSON call. If the JSON is invalid, it falls back
  to `_parse_policy_task_text`, which reads `[var] Question?`, an
  `Explanation:` block and `0: no / 2: yes (hard)` code lines. As a last resort
  the whole input becomes the question.
* `deepseek-chat` first tries the text parser, then calls the DeepSeek HTTP API
  directly (`temperature 0`, 60 s timeout).
* The workflow pauses after decomposition (`waiting_confirmation`, up to 300 s)
  so the user can edit the result in the UI.

## 3. Relevance agent (stage 2)

`RelevanceAgent` is the screener that `run_retrieval` (spec 04) calls through
`screen_candidates`.

* **System prompt**: an optional custom scoring prompt, with any outdated rule
  copies and `OUTPUT FORMAT` sections removed, followed by `RELEVANCE_RULES`,
  `CODEBOOK_INTERPRETATION_RULES` and `EXACT_QUESTION_RULES`.
* **One call per candidate**, in parallel (up to 8 threads, each with its own
  `ChatAgent`). The prompt contains the question, the explanation, the passage
  rendered with `format_model_evidence` (together with any passages linked to
  it by `context_for`), `RELEVANCE_CONTRACT` and `OUTPUT_RULES`.
* **Required output**: `{context_status: irrelevant | needs_context | sufficient,
  reasoning, context_requests[]}`. `score` and `confidence` are optional legacy
  display fields. A score outside 1–5 is recorded as a gap.
* Only **transport** failures are retried (up to 3, each in a fresh
  conversation). A reply that arrived but is incomplete is never re-asked. Its
  gaps are recorded (`delivery_gaps`) and the candidate is kept.
* **Aggregation** (`evaluate`):
  * a candidate is excluded only when it is `irrelevant` *with a reason*;
  * `context_requests` from `needs_context` candidates with a reason are
    deduplicated into `scope_requests`;
  * the output carries `handoff_policy = all_non_irrelevant_candidates`,
    `judge_candidate_ids`, `excluded_chunk_ids` and `context_triage`, plus
    `overall_sufficient = false` and `evidence_groups = []`. **Relevance never
    decides sufficiency.**

## 4. Judges and Final Result

`JudgeAgent` (spec 05) and `ResultAgent` (spec 06) live in `agents.py`.
`_assess_coding_basis` is the injection point for the advisory reviewer. The
test suite replaces it for tests marked `assume_result_reasoning`.

## 5. Workflow (`MultiAgentPipeline.run_pipeline`)

| Step | Stage key | What happens |
|------|-----------|--------------|
| 0 | `decompose` | Decompose, then wait for user confirmation or override |
| 1 | `retriever` | Initial `rag_pipeline.query` on `"Core question: …\nCoding criteria and context: …"` with the UI's `top_k`, `method`, `alpha`, rerank and expansion settings. A failure is recorded in `search_errors` and the plan continues. |
| 2 | `relevance` | `RelevanceAgent.evaluate_with_retrieval(...)` with `retrieve_fn` (program searches + 4 full-Article lexical hits), `context_expander = EvidenceContext.expand`, `scope_retriever = EvidenceContext.retrieve_scope` and `max_retries = 3`. Live progress is pushed per attempt (search rounds 1–3, one context batch). |
| 3 | `resolver` | `EvidenceContext.report()`: source lookups and cross-references. Its elapsed time is the time spent in context code. |
| 4 | `judges` | `select_judge_candidates` → `judge_context` → `num_judges` Judges in parallel. Skipped when there are no candidates. A Judge's `ContextBudgetExceeded` becomes a failed opinion for that Judge only. |
| 5 | `result` | `ResultAgent.aggregate(question, judges, result_context(judge_input, judges), task)`. It always runs again, even when earlier stages come from the cache. |

* **Run outputs** include the final decision fields (`assigned_code`,
  `assigned_label`, `coding_status`, `null_reason`, `result_decision`,
  `post_review`, `review_*`, `judge_disagreement`, `disagreement_review`,
  `review_gaps`, citations and validation reports) together with
  `evidence_version`, `basis_verification_policy` and `requirements_version`.
* **Re-running from a step** (`from_step`, `cached_stages`): when the cached
  `relevance.evidence_version ≠ EVIDENCE_VERSION`, the run restarts from stage 2
  and sets `cache_notice`. Older evidence formats are never fed to the current
  Judges.
* The sources for `EvidenceContext` are the `source` values of the retrieved
  chunks plus `rag_pipeline.indexed_docs`. If neither yields anything, the
  sources stored in the vector store are used.
* `/health` reports `evidence_version`.

## 6. Removed from the snapshot

The `codex/dca-1207` snapshot carried code that the published workflow never
runs. It is not carried over:

| Removed | Was |
|---------|-----|
| `RelevanceAgent._evaluate_bundle`, `_evaluate_bundle_packets`, the `triage_only` switch, `INDEPENDENT_BUNDLE_RULES` | 1012–1019 evidence-set sufficiency evaluator. Since 1022, Relevance only screens. |
| `RelevanceAgent._decide_next_params` | `main`'s LLM retrieval parameter tuner |
| `evaluate_with_retrieval(retrieval_policy=...)` and `rag/retrieval_control.run_retrieval` (`legacy_1019`) | Replay of historical audit records |
| `ScopeContextResolver` | `main`'s placeholder stage 3 LLM resolver (always skipped) |
| `RELEVANCE_EVIDENCE_RULES` | An unused 1–5 score rubric |
| `/health` `demo_version` and `source_root` | Demo-snapshot labels |

Tests that covered only these paths were dropped. The remaining tests were
updated where they had stubbed the removed methods.

## Tests

* `test_relevance_screening.py`: screening never calls a set evaluator; an
  end-to-end workflow delivers late exceptions and supplements to every Judge,
  including after search failures.
* `test_context_*.py`: agent-level context handling (evidence, scope, bindings,
  article handoff, first hop, on-demand context, related handoff, workflow).
* `test_judges_inputs.py`, `test_judges_opinion.py`: Judge prompts and
  opinions.
* `test_result_*.py`: Result inputs, delivery, output gaps, negative decisions,
  advisory review and result-only basis.
* `test_prompts_compact_*.py`: compact prompt payloads and requirements.
