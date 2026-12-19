# 06 · Stage 5: Final Result agent and advisory post-review

Paper section: *Stage 5, Final Result agent*. The Final Result **adjudicates**
the Judges' arguments against the original text and the codebook. It owns the
final code. A program-side validation and an advisory post-review are recorded
next to the decision. **Neither of them changes the code.**

## Modules

| Module | Responsibility |
|--------|----------------|
| `rag/result_inputs.py` | The input boundary: which Judge fields and originals reach the Final Result |
| `rag/result_validation.py` | Checks citations, scope checks, decision rules and the disagreement review |
| `rag/coding_basis.py` | Fixed source checks plus an LLM reasoning review, appended as `post_review` |
| `rag/coding_decision.py` | (spec 03) Null reasons and `validate_decision` |
| `rag/judge_disagreement.py` | (spec 05) `assess_judge_disagreement` |
| `agents.ResultAgent` | Prompt, staged reading and output assembly. Lands with spec 07. |

## 1. Inputs (`result_context`, `result_judge_handoff`)

The Final Result receives:

* **the complete original task**: question, explanation and coding scheme, as a
  JSON block marked authoritative;
* **each Judge's own output**, labelled `J1`, `J2`, `J3`. Fields written by
  other stages (`score`, `issues`, `scope_validation*`, `basis_validation`) are
  removed. Review flags are already archived by `judge_opinion` (spec 05);
* **the originals the Judges referred to**, collected from every ID field
  (`chunk_id`, `chunk_ids`, `assessed_chunk_ids` and others). If a Judge has
  `delivery_gaps`, or no Judge cites any ID, **all** supplied originals are
  kept. Relevance routing labels (`evidence_role`, `relevance_status`, `score`)
  are removed from the chunks;
* a coverage snapshot restricted to the delivered chunks, the candidate count
  and source availability.

`RESULT_INPUT_RULES` says that retrieval and relevance scores, sufficiency labels
and suggested conclusions are **not evidence**, and that Judge outputs are
unverified opinions. `EXACT_QUESTION_RULES` forbids simplifying the question:
every necessary condition must be checked, and *"shall not preclude imposing"*
is not *"does not impose"*.

## 2. Prompt (`ResultAgent.aggregate`)

The default template (`Result Synthesis Default`) makes the agent a final
adjudicator. In `synthesis_reasoning` it must:

* name each Judge (`J1`, `J2`, `J3`), give its code and central argument;
* say which arguments it accepts, qualifies or rejects, and why, against the
  originals and the exact codebook conditions;
* when Judges disagree, identify the disputed condition, address every
  position including the minority, and give the decisive rule. **Never decide
  by majority vote**;
* when Judges agree, explain the shared basis and whether differing concerns
  matter;
* explain any departure from every Judge's code.

After the template come: the full task, the coding strength and evidence
relation rules, the citation instructions, `RESULT_CONTRACT`, `BASIS_RULES`,
`DECISION_RULES`, `RESULT_INPUT_RULES`, `EXACT_QUESTION_RULES`,
`DISAGREEMENT_RULES`, `OUTPUT_RULES`, the Judge code records, staged findings
when present, material availability and the coverage block.

Custom templates may drop slots. Missing Judge payloads, chunks and the code
scheme are appended so no argument is lost. Legacy `OUTPUT FORMAT` sections and
older copies of the rules are stripped from saved prompts.

### Output fields the model must provide

`final_code` (a scheme code or null), `null_reason` when null, `synthesis_reasoning`,
`citations` (`[{chunk_id: "E1", role: "support" | "context"}]`; the program attaches
the quote and location), `scope_checks` for the cited passages, optional
`evidence_groups`, `negative_assessment`, `review_required` and `review_reasons`,
`review_gaps`, and `disagreement_review` when Judge codes differ.

## 3. Decision rules

* `0` is a reasoned negative finding on the supplied relevant originals. Partial
  retrieval alone is not a reason to withhold it.
* `null` + `no_relevant_evidence`: no relevant originals were supplied. When the
  Judges were skipped (spec 05), the Final Result still runs and returns this.
* `null` + `missing_required_material`: relevant originals exist, but a
  **specific** missing material is essential. `review_gaps` must give
  `missing_material`, `why_material` and a concrete locator or `search_query`.
* A source-supported code is kept when an unread auxiliary reference *might*
  matter. The concern is recorded with `review_required` and `review_gaps`.

## 4. Validation (`validate_result_delivery`), recorded and not enforced

Checks:

* there is one consistent code within the scheme;
* `review_required` is a boolean with reasons;
* `citations` is an array of supplied IDs with role `support` or `context`, and
  each quote matches the original;
* `scope_checks` exist for the cited passages and group members;
* `validate_decision` passes (spec 03);
* a non-zero code has a verified support group, either one independently
  sufficient Article or every member of a combined group;
* the disagreement review is valid (spec 05).

There are **no repairs** (`MAX_REPAIRS = 0`, a single attempt). Errors are
stored in `result_delivery_report`, `citation_validation_errors`,
`scope_validation_errors`, `decision_validation_errors` and `delivery_gaps`.
Only valid citations are published in `citations` (with source and page).
Invalid ones go to `unverified_citations`.

## 5. Immutable decision

Before any review runs, the Final Result's own output is frozen:

* `result_original_output` is the parsed JSON exactly as returned;
* `result_decision = {code, reason, null_reason, review_gaps}`;
* `assigned_code = final_code = model_proposed_code = result_decision.code`;
* `answer`, `final_answer` and `code_explanation` hold the Final Result's own
  words;
* `coding_status` is `coded`, or the null reason, or `result_output_error`.

`DELIVERY_VERSION = "1129-result-delivery-v1-immutable-decision"`.

## 6. Advisory post-review (`coding_basis`)

`assess_basis` runs after the decision is frozen:

1. **Fixed checks** (`fixed_checks`): source facts only, never legal necessity.
   * *Issues* (these make the status `needs_review`): a code outside the
     scheme; conflicting code fields; an unknown or empty cited source; a quote
     mismatch; a heading or catalogue used as a rule; a code without any
     selected source; a reference target that contradicts the source
     location; a null reason that contradicts the supplied material; a code
     with no relevant original; gaps or concerns the Final Result itself
     declared; retrieval or source failures; suspect extraction pages.
   * *Errors* (these make the status `incomplete`): missing code or reason
     fields, malformed citations or gaps, a review flag without a reason.
   * Partial coverage and optional references are recorded as observations,
     **not** warnings (`coverage_policy = partial_retrieval_is_not_a_risk_by_itself`).
2. **Reasoning review**: one LLM call with `VERIFIER_RULES`. It audits the
   existing argument for unsupported premises, logical jumps, misread
   obligation strength and omitted conditions. It must **not** recode, and it
   returns only `{status: no_concern | concern | unable_to_assess, reason}`.
   Any other returned field is ignored.
3. `combine_review` gives `trusted`, `needs_review` (a fixed issue or a
   reasoning concern) or `incomplete` (a check could not run).
   `apply_basis_policy` then writes `post_review`, `review_status`,
   `review_required = (status ≠ trusted)`, `review_reasons` and
   `code_validated = (status = trusted)`. **It never touches the code, the
   rationale or the null reason.** A Result call error forces at least
   `incomplete`.

## 7. Input budget: staged reading

If the full request exceeds the budget and there is more than one original,
`_stage_originals` runs:

1. It reads every original in whole-passage packets.
2. Each packet reply must assess every passage once and list
   `selected_chunk_ids`, `required_chunk_ids` (which may name originals in
   other packets) and `unresolved_issues`.
3. A packet that fails keeps all of its originals.
4. The final request receives only the selected originals, in full, plus the
   packet notes marked as unvalidated.

Staged reading never assigns a synthetic `0` or NA. If nothing is selected, it
raises.

## Divergence from the paper

* The paper's post-review "flags human review". Here it also records *why*
  (fixed issues versus reasoning concerns versus incomplete checks). It still
  never changes the code.
* Validation failures do not trigger a repair round. The paper's results were
  produced with `MAX_REPAIRS = 0`.

## Tests

* `test_result_coding_basis.py`: review aggregation, immutability of the
  decision, explicit null handling, reviewer output ignored beyond
  status/reason, budget failure, optional versus material missing references.
* Result prompt, input, delivery and staged-reading tests that need
  `ResultAgent` land with spec 07.
