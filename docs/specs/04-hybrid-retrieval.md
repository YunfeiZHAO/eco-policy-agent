# 04 · Stage 2: hybrid retrieval and candidate screening control

Paper section: *Stage 2, hybrid retrieval in up to three rounds*. `main` ran one
hybrid search and, on retry, let an LLM pick new `top_k`, `alpha`, rerank and
threshold values. This stage replaces that with a **fixed, reproducible query
plan**. The plan is followed by **one** screening pass and **one** batch of
first-hop context lookups.

## Module

`rag/coverage_retrieval.py`, with
`POLICY = "1127-search-all-then-screen-v1"` and
`CONTEXT_POLICY = "1127-single-first-hop-batch"`.

| Function | Role |
|----------|------|
| `search_plan(question, explanation, initial_query)` | Builds the deterministic query list |
| `run_retrieval(agent, …)` | Runs the plan, screens once, fetches context once, and builds the stage 2 output |
| `merge_originals(*batches)` / `original_identity(chunk)` | Deduplicate the same original text that arrives under different IDs (index chunk versus outline node) |
| `unfollowed_references(chunks, …)` | Lists references nobody asked to fetch, for the Judges' information |
| `SearchHits` | A list of hits that also carries per-route errors |

`run_retrieval` only needs an object with `max_retries`, `retrieve_fn` and
`screen_candidates(question, chunks, explanation)`. In the workflow this object
is `RelevanceAgent` (spec 07).

## 1. Query plan

The initial search is run by the workflow before the controller starts (spec
07). It is a hybrid search (`alpha = 0.5`) on
`"Core question: <q>\nCoding criteria and context: <explanation>"`.

`search_plan` then lists, in order and deduplicated by `(method, query)`:

| # | Method | Query | Purpose |
|---|--------|-------|---------|
| 1 | `vector` | question | `question_semantic` |
| 2 | `bm25` | initial query (question + codebook) | `question_and_codebook_lexical` |
| 3 | `hybrid` | question + `definitions scope application exceptions limitations` | `qualifications` |
| 4… | `hybrid` | question + each explanation clause (split on newlines, `;`, sentence ends; at least 2 content words) | `codebook_facet` |
| … | `hybrid` | `QueryExpander` synonym variants (up to 4) | `fixed_synonym` |

## 2. Rounds

* `search_limit = max_retries = 3` formal rounds. The initial search is
  round 1.
* Each later round executes the **next two** plan entries, so a full run is
  1 + 2 + 2 = 5 searches. Round 2 is the separate semantic and BM25 searches.
  Round 3 is the qualifications query plus the first codebook facet (or the
  first synonym).
* Every search goes through `retrieve_fn(top_k, …, query_override,
  method_override, exclude_ids, program_search=True)`.
  * `exclude_ids` lists every candidate already in the pool, so new hits are
    genuinely new.
  * With `program_search`, the workflow runs the ranking chain directly, with no
    query rewriting or reranking.
  * The workflow adds up to **4 full-Article lexical hits**
    (`EvidenceContext.search`) to every search.
* A positive first hit, an empty round or an all-irrelevant round **does not
  stop** the plan. Search completion never depends on scores or opinions.
* Entries that were not executed stay `pending` and are reported as
  `unexecuted_queries`. Failed routes are recorded per query (`failed` or
  `partial`) and the remaining routes still run.

## 3. Screening (once, after all searches)

1. Every returned batch is passed through `EvidenceContext.expand` (spec 03),
   then merged into the pool with `merge_originals`.
2. When all rounds are done, `collapse_articles` marks fragments covered by a
   full Article that is already in the pool. Those fragments are **not
   screened**. They follow their Article.
3. All remaining pool candidates go to **one** `screen_candidates` call. A
   candidate is excluded only when it is explicitly `irrelevant` **with a
   non-empty reason**. A missing or failed evaluation keeps the candidate, so an
   API failure never counts as irrelevance. Exclusions are listed in
   `excluded_evidence_audit`.
4. Context requests are accepted only from screened candidates (others are
   logged in `rejected_context_requests` as `origin_not_screened`). They are
   remapped to the delivering Article when the origin was a replaced fragment.

## 4. Context batch (once, one hop)

All pending requests go to **one** `scope_retriever` call
(`EvidenceContext.retrieve_scope`).

* Each request is attempted once. Its outcome is recorded in
  `context_retrieval_outcomes`.
* Supplied originals are marked `supplement`, retained for the Judges **without
  re-screening**, and can never originate new requests.
* Unfulfilled requests that are not non-blocking remain in `scope_requests`
  and `missing_evidence`.
* References nobody requested are listed in `unfollowed_references` with
  status `not_requested_by_relevance`, `beyond_first_hop` (inside a supplement)
  or `first_hop_unresolved`, plus `potential_dependency` when the sentence
  contains *subject to*, *except*, *as defined* and similar wording.

## 5. Output (stage 2 `relevance` output)

| Field | Meaning |
|-------|---------|
| `best_chunks` | Delivered originals (after article handoff): every retained candidate and supplement |
| `judge_candidate_ids` | IDs of `best_chunks`. With `handoff_policy = all_non_irrelevant_candidates`, all of them go to the Judges |
| `chunks` | Per-candidate screening records, including replaced fragments (`replaced_by`) and supplements |
| `overall_sufficient = false`, `sufficiency_assessed = false`, `evidence_groups = []` | Relevance does not decide sufficiency; the Judges do |
| `retrieval_attempts`, `context_attempts`, `evidence_attempts` | Timeline records (kind, round, queries, new IDs, screened count, skip reason) |
| `search_coverage` | Query plan with statuses, `plan_completed`, `unexecuted_queries`, `failed_queries`, examined and supplement IDs, `agreement_exhaustive = false` |
| `retrieval_summary` | Counts and `stop_reason`: `search_plan_completed`, `search_limit`, `search_errors`, `search_unavailable` or `context_unresolved` |
| `verification_coverage` | Coverage snapshot (spec 03) |
| `article_replacements`, `article_handoff_notes`, `unread_container_bodies`, `delivery_gaps` | Audit records |

## Divergence from the paper

| Paper | Implementation |
|-------|----------------|
| Round 2 runs semantic and BM25 separately, each "on the question and codebook" | The vector search uses the **question only**, as in the paper's appendix. BM25 uses question plus codebook. |
| Round 3 is hybrid plus definitions, scope and exceptions | Also runs the first codebook facet in the same round |
| Screening happens per round | Screening runs **once, after all rounds** |
| top-k = 5 | top-k = 5 per search, plus up to 4 full-Article lexical hits per search |
| Up to three rounds | Exactly three rounds; plan entries beyond them are reported as unexecuted, never silently dropped |

## Tests

`test_retrieval_plan.py` drives `run_retrieval` with a stand-in screener:

* every candidate is screened exactly once;
* empty or irrelevant rounds do not cancel later searches;
* excluded duplicates are not re-screened;
* supplements skip screening, and there is one context batch and one hop;
* references are not expanded automatically, and containers stay metadata-only;
* the search limit and search failures are reported honestly;
* the plan is deterministic and keeps every codebook facet;
* original aliases merge but fragments do not.
