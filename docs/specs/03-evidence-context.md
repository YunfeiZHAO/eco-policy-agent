# 03 · Evidence context: locating, completing and citing originals

Paper section: *Stage 3, Relevance agent: context assessment*. The paper's
Relevance agent "retrieves full Articles plus one level of cross-references".
The model only **asks** for context. This spec covers the program side that
answers those requests and gives every downstream agent the same verifiable
view of the evidence.

## Modules

| Module | Responsibility |
|--------|----------------|
| `rag/evidence_context.py` | `EvidenceContext`: locate chunks in the outline, build reference records, answer context requests, lexical full-Article search, coverage snapshot |
| `rag/article_handoff.py` | Replace fragments by their full Article when that Article is available |
| `rag/evidence_bindings.py` | Short selectors (`E1`, `R1`) for passages and references, mapped back to real IDs |
| `rag/delivery_gaps.py` | Records missing or invalid model output as gaps, without asking the model again |
| `rag/coding_decision.py` | Shared coding rules (`DECISION_RULES`), null reasons, decision validation, coverage prompt block |
| `rag/evidence_scope.py` | (from spec 01) Location packets and scope-check validation |

The version constants are `EVIDENCE_VERSION = "1127-evidence-v2-contextual-structure"`,
`JUDGE_HANDOFF_POLICY = "all_non_irrelevant_candidates"`,
`ARTICLE_HANDOFF_POLICY = "1127-article-handoff-v2-single-article-only"`,
`BINDING_VERSION = "1014-2-bindings-v2-decision-audit"`,
`DELIVERY_POLICY = "1022-output-gaps-v1-no-reanswer"` and
`DECISION_VERSION = "1129-decision-v1-result-owned"`.

## 1. Locating retrieved chunks (`EvidenceContext.expand`)

`expand` never changes a chunk's text. For each chunk it:

1. Drops location fields written by an older parser
   (`location_metadata_version ≠ LOCATION_VERSION`). Old outline ordinals are
   never reused.
2. Finds the outline sections that contain the chunk text (`_locate_original`).
   * **Single Article, verified**: copies the Article's metadata. It sets
     `article_completion_allowed = true` and sets `context_complete = true`
     only if the chunk *is* the whole Article.
   * **Mixed** (spans more than one section): clears the hierarchy and lists
     every section in `source_locations`. It records a non-blocking
     `mixed_source_chunk` review.
   * **Ambiguous** or **unresolved**: keeps the text and records that the
     location is unknown. Completion is not allowed.
3. Records explicit references found in the chunk's own text
   (`_reference_records`):
   * `this Chapter|Title|Section|Part|Module|Annex|Schedule` resolves to the
     nearest ancestor of that kind, or to a verified related scope.
   * `Article 4`, `Articles 3 and 5`, `Chapter II` and similar resolve to
     outline nodes. Duplicate numbers are narrowed to the local parent.
   * `Article XX of GATT/GATS/TRIPS` is marked `external_reference` and is
     never resolved against the local treaty.
   * A split word such as `Part y` in "each Part y" is not a reference.
   * Each reference gets a stable
     `reference_id = "ref:" + sha256(section:offset:expression)[:14]` and a
     status: `resolved`, `ambiguous`, `unresolved` or `external_reference`.
4. Remembers complete Articles so later requests can reuse them.

Structure catalogues that were already generated stay catalogues. Indexed prose
is never turned into a catalogue because of its heading.

## 2. Answering context requests (`retrieve_scope`)

The Relevance agent may attach `context_requests` to a candidate (spec 07). The
program accepts **only justified, verifiable** requests. A request must have a
non-empty `reason`, and its `chunk_id` must be a supplied candidate.

| `request_type` | Fulfilled when | Otherwise |
|----------------|----------------|-----------|
| `continuation` | The chunk lies in exactly one Article, completion is allowed, and the chunk is not already complete. The program supplies the full Article. | `article_completion_not_allowed` (non-blocking), `ambiguous_continuation`, `source_already_complete` |
| `definition` | The `term` (2–120 characters) appears in the chunk, and exactly one Article defines it (`means`, `shall mean`, `refers to`, `is defined`, `:`) | `term_not_in_source`, `unresolved_definition`, `ambiguous_definition` |
| `reference` / `scope` | The target is an ancestor, a resolved reference of the chunk, or an Article inside one of its containers. A `reference_id` is preferred over a raw `target_node_id`. | `unresolved`, `contradictory_target` |
| `container_text` | The target is a Chapter or Section container. Only its **headings catalogue** is supplied. | `not_a_container`. The status is always `metadata_only_body_unread`. |
| `verification` | The target is an Article advertised in the coverage snapshot | `unadvertised_verification_target` |

Rules:

* **One hop only.** Supplied originals carry `context_for` links to the
  requesting chunk. They can never become the origin of further requests (spec 04).
* A container never delivers its own body. It becomes a `structural_only`
  catalogue with the text "headings only; not operative text".
* An already supplied original is reused (`already_available` or `reused`) and
  never duplicated.
* Every outcome is appended to `scope_requests` with its status. `report()`
  returns those outcomes together with the cross-references and source errors
  as stage 3's `resolver` output.

## 3. Full-Article lexical search (`search`)

`search` scores every outline Article with IDF-weighted term overlap plus 2 per
term found in the Article title. It returns the top `top_k` (default 4) as
complete-Article chunks with `context_reason = "targeted_source_search"`. It
needs no re-embedding and supplements each formal search (spec 04).

## 4. Coverage snapshot (`coverage_snapshot`)

The snapshot lists, for the agreement and for the containers relevant to the
question, which non-empty sections are present **in full** in the supplied
evidence. A scope is `complete` only if every unit is supplied and its pages
extracted cleanly. It also advertises up to 40 Article targets that the Final
Result may request for verification. The snapshot is an audit record. A search
miss never certifies absence.

## 5. Article handoff (`collapse_articles`)

When a complete Article and fragments of that same Article (same source, single
`section_id`, location not mixed) are both in the pool, only the full Article is
delivered downstream. The fragments are recorded as aliases
(`replaces_chunk_ids`), and their provenance (`context_for`, queries, fulfilled
requests) is merged into the Article. A fragment whose text cannot be found in
the Article is kept and noted (`fragment_not_contained`). Two different full
texts for one Article are never merged (`conflicting_full_articles`). The
screening audit always keeps the original fragments.

## 6. Evidence bindings (`EvidenceBindings`, `format_model_evidence`)

* Each supplied passage gets a selector `E1…En`, or `S1…` if real IDs already
  look like `E\d+`. Each resolved reference within a passage gets `R1…`.
* Models answer with selectors. `resolve()` maps them back to real IDs, and an
  actual ID takes precedence. `scope()` fills in the original text
  (`basis_use_source_text`) and the location node IDs. **The program supplies
  IDs, locations and original text. Scope status, reasons and legal
  relationships always come from the model.**
* `format_model_evidence` prints the selector catalogue, a table of shared
  metadata (repeated location blocks over 160 bytes become `{"$context":"C1"}`
  aliases) and the passages with their location packets.

## 7. Output gaps (`delivery_gaps.output_gaps`)

Missing required fields, empty scope explanations, context requests without a
reason, unparseable JSON and validation errors become structured gaps
`{stage, field, kind, message}`. The program **never re-asks the model and never
writes a substitute reason**. Gaps and the originals travel downstream.
`OUTPUT_RULES` tells every agent to return all fields on the first response.

## 8. Coding rules (`coding_decision.py`)

`DECISION_RULES` is appended to the Relevance, Judge and Result prompts:

* `0` is the Final Result's negative finding on the supplied relevant originals.
  It is not a claim that the whole agreement was read.
* **No relevant originals**: null with `null_reason = no_relevant_evidence`.
* **Relevant originals, but specific essential material is missing**: null with
  `null_reason = missing_required_material`, plus `review_gaps` that give
  `missing_material`, `why_material` and a concrete locator or `search_query`.
* A source-supported code is kept when an unread auxiliary reference *might*
  change it. The issue is recorded with `review_required` and `review_gaps`.
* The post-review is advisory. Only the Final Result selects the code.

`validate_decision` rejects null codes without a valid reason, generic gap texts
("insufficient evidence", "not found") and gaps that point at nothing.
`coverage_prompt` renders the coverage snapshot within a byte cap. Only this
metadata is ever shortened, never original text.

## Divergence from the paper

* The paper's agent "retrieves" full Articles. Here the agent **requests** them
  and the program fulfils the request, and only for one hop. A full Article
  replaces fragments only when it is already in the pool (from a full-Article
  search hit or an earlier request) or is explicitly requested. Fragments are
  not upgraded automatically.
* Containers (Chapter, Section) deliver headings only, never their introductory
  body text.

## Tests

* `test_context_primary.py`: chunk location and completeness flags.
* `test_context_numbered_chapters.py`: numbered chapter aliases and annex
  ownership. The real-PDF case is `private_data`.
* `test_context_structure_repair.py`: wrapped references, nested parts and
  annexes, ambiguous identical text, split words. The saved-run replays are
  `private_data`.
* Agent-level context tests (`test_context_*` that use `RelevanceAgent`) land
  with spec 07.
