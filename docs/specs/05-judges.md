# 05 · Stage 4: three Judge agents

Paper section: *Stage 4, multi-perspective judgement*. Three Judges with
different reading styles code the same evidence independently. Their outputs
are **unverified opinions** for the Final Result. They are not votes and not
validated decisions.

## Modules

| Module | Responsibility |
|--------|----------------|
| `rag/judge_inputs.py` | Builds the Judge input: originals, location facts, gaps and a coverage receipt |
| `rag/prompt_payloads.py` | Compact model handoffs, batch partitioning, restricted coverage |
| `rag/judge_opinion.py` | Normalises a Judge result into an opinion: archives any review flags |
| `rag/judge_disagreement.py` | Detects code disagreement and checks the Final Result's disagreement report |
| `agents.JudgeAgent` | Prompts and the model call. Lands with spec 07. |

## 1. Personas

`multi_agent_workflow` runs `num_judges = 3` Judges in parallel. Judge *i* uses
`judge_types[i]` from
`["accuracy", "compliance", "completeness", "consistency", "relevance"]`.

| Type | Persona (paper name) | Reading style | Extra output field |
|------|----------------------|---------------|--------------------|
| `accuracy` | Explicit Evidence | Explicit wording only; no implied effects; conservative when in doubt | `key_evidence` |
| `compliance` | Institutional Interpretation | Legal function, implied effects, cross-references, enforceability, grounded in the chunks | `legal_interpretation` |
| `completeness` | Robustness / Conservative | Ambiguity, missing evidence, qualified language, carve-outs; avoids overclaiming | `concerns` |

`consistency` and `relevance` are the old `main` prompts. They are used only
when more than three Judges are configured. Any Judge prompt can be overridden
from the UI (`judge_prompts`).

## 2. One evidence packet for all Judges

`judge_context(chunks, relevance, resolver, coverage)` is built once and given
to every Judge:

* `chunks`: every candidate that was not excluded (`select_judge_candidates`):
  retained search hits, full-Article replacements and first-hop supplements.
* `context_retrieval`: concrete caveats only (`judge_handoff_facts`). These are
  failed, rejected or pending context requests, unfollowed references, delivery
  gaps, article handoff notes, unread container bodies and source errors.
  Success logs, query plans, scores and raw replies are **not** forwarded. When
  the evidence is split into packets, a gap is hidden from a packet only if its
  source is known to sit in another packet.
* `verification_coverage`: the coverage snapshot, reduced to a receipt
  (`judge_coverage`): per scope `complete`, unit counts and source health. It
  carries no target catalogue and no long missing-ID lists. The receipt states
  that partial retrieval is normal and is not a coding veto.

`format_judge_evidence` renders each original as:

```
[Chunk n; ID=<id>]
SOURCE FACTS: {"selector":"E1", "heading", "source", "pages", "location_status",
               "hierarchy", "passage_complete", "structural_only",
               "references":[{"selector":"R1", "expression", "status", "target_node_id",
                              "target_supplied", "target_complete", …}], …}
ORIGINAL:
<unchanged text>
```

Containers show `STRUCTURE METADATA ONLY; container body is unread.`

## 3. Prompt assembly (`JudgeAgent._request`)

The order is: the persona template, with `{question}`, `{explanation}` and
`{validated_chunks}` filled in (any placeholder missing from a custom template is
appended) → `CODING_STRENGTH_RULES` → `EVIDENCE_RELATION_RULES` → the coding scheme
→ the instruction to return JSON with `scope_checks` for every passage → the
context-retrieval facts → `EXACT_QUESTION_RULES` → `OUTPUT_RULES` → the coverage
receipt.

The system message adds `JUDGE_JSON_SCHEMA`, `BASIS_RULES` and `DECISION_RULES`
(spec 03). Its key line is: *"Your code is an unverified Judge opinion for
Result; do not claim independent verification."*

## 4. Output

* The reply is parsed as JSON. Selectors are mapped back to IDs
  (`EvidenceBindings.output`). `scope_checks` are validated against the supplied
  chunks (`require_support = false`). Failures are recorded in
  `scope_validation_errors` and `delivery_gaps` and are **not** retried.
* A `confidence` of `low`, `medium` or `high` fills `score` when `score` is
  absent. `feedback` falls back to the first non-empty reasoning field.
* Non-JSON replies are kept in `unparsed_reply` (markdown fallback parsing).
* `_deliver_opinion` → `judge_opinion`:
  * any `review_required`, `review_status`, `post_review` and similar flags a
    Judge wrote are moved into `judge_review_audit`, and their reasons are kept
    as `uncertainties`. **Only the Final Result's post-review sets review
    status**;
  * `code_validated = false`, `code_withheld = false`,
    `basis_verification = "not_run"`;
  * an explicit null code stays null. It is never promoted from
    `model_proposed_code`.

## 5. Input budget and batches

If the full Judge request exceeds `evidence_input_budget` (spec 02),
`_evaluate_batches` splits the originals with `partition_originals`. It packs
whole, unchanged passages greedily, and it raises if a single original does not
fit. Each packet is judged separately with a batch notice: the code is
provisional for that packet, and a missing feature does not prove global
absence. The combined opinion has `assigned_code = null`, the packet opinions in
`batch_assessments`, and all scope checks and gaps. The Final Result synthesises
the packets. If one Judge still fails with `ContextBudgetExceeded`, the workflow
records a failed opinion for that Judge only.

## 6. Skipping

If no candidate survives relevance screening, the Judges are **skipped** (stage
status `skipped`, `reason = no_relevant_evidence`). The Final Result still runs
and returns `null_reason = no_relevant_evidence`.

## 7. Disagreement detection (`judge_disagreement.py`)

`judge_code_summary` gives Judges stable IDs `J1…Jn` in their supplied order.
Codes that are null or not in the coding scheme are abstentions, not votes. A
disagreement exists when at least two valid codes differ. The Final Result must
then return a `disagreement_review` (spec 06). `assess_judge_disagreement`
checks it:

* every coded Judge is assessed exactly once, with its **actual** code;
* each assessment is `supported`, `rejected` or `uncertain`, with reasoning;
* `evidence_chunk_ids` are supplied, non-empty originals, and a `supported`
  position cites at least one;
* `resolved` is accepted only if the selected final code is the **only**
  supported code and nothing is uncertain. Otherwise the status is
  `unresolved` and `review_required = true`.

The program never picks a code and never counts votes.

## Divergence from the paper

* The paper describes the three Judges as receiving "the same evidence". Here
  they also receive the same structured gap list and coverage receipt.
* Judges are skipped, rather than run on empty input, when relevance excludes
  every candidate.

## Tests

* `test_judges_disagreement.py`: disagreement detection and report validation,
  with no model calls.
* Judge prompt, input and opinion tests that need `JudgeAgent` or the result
  inputs land with specs 06 and 07.
