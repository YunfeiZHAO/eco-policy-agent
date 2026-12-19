# 00 · DCA workflow overview

This folder specifies the Deductive Content Analysis (DCA) workflow described in
the paper *A Human-Aligned Multi-Agent System for Deductive Content Analysis of
Trade Agreements* (Qwen3.6-27B, TAPED coding). Each numbered spec describes one
stage of the pipeline. Each spec landed in its own commit together with the code
and tests that implement it.

The behaviour specified here is the behaviour of the `codex/dca-1207` snapshot
that produced the paper's reported results (95 % accuracy versus 88.33 % for TAPED
and 83.33 % for a single LLM). Where the implementation differs from the paper's
prose, the spec says so in a **Divergence from the paper** section. Those
divergences are intentional: changing them would change the measured results.

## Pipeline

```
raw task ─► Decompose ─► Stage 1 index ─► Stage 2 retrieval ─► Stage 3 relevance + context
                                                                     │
                       Stage 5 Final Result ◄── Stage 4 three Judges ◄┘
                              │
                              └─► advisory post-review (never changes the code)
```

| Step | Workflow id | Spec | Main modules |
|------|-------------|------|--------------|
| Index documents | n/a (upload time) | [01](01-document-indexing.md) | `utils/treaty_structure`, `utils/pdf_parser`, `rag/chunker`, `rag/chunk_coverage`, `rag/pipeline` |
| Models and input budget | all | [02](02-model-providers.md) | `utils/provider_registry`, `utils/model_utils`, `utils/context_budget` |
| Evidence context | 3 `resolver` | [03](03-evidence-context.md) | `rag/evidence_context`, `rag/evidence_scope`, `rag/evidence_bindings`, `rag/article_handoff` |
| Retrieve and screen candidates | 1 `retriever`, 2 `relevance` | [04](04-hybrid-retrieval.md) | `rag/coverage_retrieval` |
| Three Judges | 4 `judges` | [05](05-judges.md) | `rag/judge_inputs`, `rag/judge_opinion`, `rag/judge_disagreement` |
| Final Result and review | 5 `result` | [06](06-final-result.md) | `rag/result_inputs`, `rag/result_validation`, `rag/coding_decision`, `rag/coding_basis` |
| Agents and orchestration | 0–5 | [07](07-agents-and-orchestration.md) | `agents/agents.py`, `agents/multi_agent_workflow.py` |
| Presentation | UI | [08](08-frontend.md) | `frontend/src/components`, `frontend/src/utils` |
| Evaluation | offline | [09](09-evaluation.md) | `scripts/eval` |

Specs 03–06 cover the deterministic modules each stage relies on. Those modules
land first and are unit-tested on their own. Spec 07 then switches the agents and
the workflow over to them in a single commit, because the stages exchange one
evidence format and cannot be switched one at a time.

## Design principles

1. **The program does the bookkeeping and the model does the judging.** Search
   plans, context lookups, article replacement, evidence identifiers and citation
   checks are all deterministic code. LLM calls are used only where a reading of
   legal text is needed: decomposition, relevance screening, the three Judges, the
   Final Result and the advisory review.
2. **Original text is never invented or truncated.** Every chunk must be traceable
   to the parsed source. Indexing refuses to embed a document whose chunks lose
   text. Prompts that would exceed the model's input limit raise
   `ContextBudgetExceeded` or are split into batches. They are never cut short.
3. **Gaps are recorded, not hidden.** Missing referenced text, failed searches and
   unresolved context requests travel downstream as structured gaps. The Final
   Result may decline to code (`null_reason`) instead of guessing.
4. **Adjudication, not voting.** The Final Result agent weighs the Judges'
   arguments against the original text. A majority does not decide the code.
5. **Reproducible retrieval.** A fixed query plan replaces main's LLM-tuned
   retrieval parameters, so the same task and database always issue the same
   searches.

## What changed compared with `main`

| Area | `main` | This workflow |
|------|--------|---------------|
| Chunking | "hierarchical" was an alias of hybrid | Real treaty outline (Title → Article), coverage-verified chunks |
| Retrieval | One hybrid search; an LLM re-tunes top-k, alpha, rerank and threshold on retry | Fixed multi-route query plan, merged and deduplicated |
| Relevance | 1–5 score per chunk, pass at ≥ 4 | Each chunk is `irrelevant`, `needs_context` or `sufficient`, with explicit context requests |
| Scope / context | Always skipped | One-hop context retrieval, full-Article handoff, evidence gaps |
| Judges | Score plus confidence | Identical evidence packet with E/R bindings; output is an unverified opinion |
| Result | Aggregates scores | Adjudicates; may return a null code with a reason; disagreement review |
| Review | None | Advisory post-review that flags human review only |
| Models | Many providers, no input-size check | Adds Qwen3.6-27B (default) and DeepSeek; input-budget guard |

Removed from `main`: the 1–5 relevance score cards and manual score override,
LLM-driven retrieval parameter tuning, judge score percentages and the
confidence bar.

## Tests

* All workflow tests run offline. Model calls are replaced by fakes.
* Tests that read the private research PDFs (`测试/*.pdf`, not in the repo) are
  marked `private_data` and are skipped when the files are absent.
* Test files are named after the stage they cover: `test_indexing_*`,
  `test_providers_*`, `test_context_*`, `test_retrieval_*`, `test_relevance_*`,
  `test_judges_*`, `test_result_*` and `test_eval_*`.
* The three original `main` tests (`test_basic_functionality`, `test_rag_system`,
  `test_evaluation`) download a Hugging Face embedding model and need network
  access.

## Versions

Workflow outputs carry policy and version strings, for example
`evidence_version = "1127-evidence-v2-contextual-structure"` and
`retrieval_policy = "1127-search-all-then-screen-v1"`. They are kept unchanged
because cached workflow stages and saved run histories are matched on them. A
cache whose `evidence_version` differs is re-evaluated from the relevance stage.
