# 08 · Frontend presentation

The UI shows what each stage actually decided, in the terms the backend uses
(screening status, opinions, adjudicated decision, post-review). It never
re-derives a decision from scores. Presentation code **never mutates** a saved
run.

## Components and utilities

| File | Role |
|------|------|
| `components/CodingDecision.vue` | One card for a decision: code and label (or a null label from `null_reason`), reasoning (collapsible over 360 characters), review state. Judge mode adds references and specific uncertainties. Result mode adds required additional material and review comments marked *Result code unchanged*. |
| `components/RelevanceEvidence.vue` | The originals handed to the Judges (`judge_candidate_ids` minus `excluded_chunk_ids`), with source file, heading and pages. Original text is shown untranslated. |
| `utils/resultPresentation.js` | `finalEvidence`, `judgeResults` (accepts list, nested and keyed formats), `decisionCode` (prefers `result_decision.code`; an explicit null stays null), `decisionReason`, `reviewState` (from `post_review.status`: `clear`, `required` or `incomplete`), and source, page and title helpers |
| `utils/judgePresentation.js` | Judge references and uncertainties from opinion fields |
| `utils/diagnosticPresentation.js` | `diagnosticText`: translates the backend's fixed Chinese diagnostic messages to English (about 76 exact pairs plus patterned messages with IDs, such as `第 2 条引用：…` → `Citation 2: …`). Unknown text, uploaded source text and quotations are returned unchanged. |

The backend keeps its diagnostics in Chinese, and saved runs contain them. The
UI translates only at display time.

## Views

* **Workflow.vue**
  * Shows seven step cards: decompose, retriever, relevance, resolver, judges,
    result and validation. Step descriptions match specs 04–06.
  * The relevance step shows `RelevanceEvidence`. Judges and the Final Result
    are each shown with `CodingDecision`.
  * Removed from `main`: the 1–5 relevance score cards with manual override, the
    retrieval attempts timeline, the checkbox lists, the judge score
    percentages, the confidence bar and the separate sources list.
  * The default Judge prompts carry the current `DECISION_RULES` text. The
    backend strips that exact block again before appending its own copy, so it
    is never duplicated in a request.
* **History.vue** shows saved runs with the same two components instead of the
  old score layout.
* **HowToUse.vue** updates the Relevance description (screen once, request
  missing originals, supplements go directly to the Judges).
* **Settings, Ask, Workforce** are covered by spec 02.

## Not carried over from the snapshot

* `EvidenceAudit.vue` and `RetrievalProgress.vue` were not used by any view.
  They are dropped together with their tests. Translation of the validation
  messages they displayed is still tested through `diagnosticText`.
* The "1207 version" labels, the ports 5207/8207 in `vite.config.js` and the
  `--configLoader native` flags in `package.json`.

## Tests (vitest)

* `components/__tests__/EnglishPresentation.spec.js`: English rendering of
  saved diagnostics without changing the record; source quotations untouched.
* `components/__tests__/FinalPresentation.spec.js`: decision code and null
  handling, review states and required material.
* `components/__tests__/JudgeOpinion.spec.js`: Judge references and
  uncertainties, with no review status on Judges.
* `views/__tests__/Workflow.spec.js`: the seven steps and the new step
  descriptions. On `main` this test already failed (it expected 6 steps, but
  the view has 7).
