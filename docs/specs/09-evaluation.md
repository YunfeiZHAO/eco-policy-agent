# 09 · Evaluation tooling

Offline tools for reproducing the paper's evaluation (section 5): run the full
workflow on one agreement for every codebook question, then score the
published codes against a gold standard. The two steps are separate processes,
so **gold answers never enter a model input**.

```
scripts/eval/
├── run.py              # run the workflow on one PDF, with a full audit trail
├── score.py            # score one or more finished runs against gold files
├── metrics.py          # pure metric and usage functions (tested)
└── tasks/eco_15.json   # the 15 structured codebook questions used in the paper
```

## Running

```bash
uv run python scripts/eval/run.py --pdf path/to/agreement.pdf --model qwen3.6-27b
uv run python scripts/eval/run.py --pdf a.pdf --output runs/a --resume          # continue
uv run python scripts/eval/run.py --pdf a.pdf --failed-from runs/a --output runs/a_retry
uv run python scripts/eval/run.py --pdf a.pdf --db-id 8b7b1839                   # reuse an index
```

| Option | Default | Meaning |
|--------|---------|---------|
| `--pdf` | required | The agreement to code |
| `--tasks` | `tasks/eco_15.json` | List of `{id, question, explanation, coding_scheme}` |
| `--model` | `qwen3.6-27b` | Used for every stage (any provider-registry model, e.g. `deepseek-chat`) |
| `--db-id` | — | Snapshot `data/databases/<id>` (consistent SQLite backup) instead of indexing |
| `--chunk-size` / `--chunk-overlap` | 700 / 120 | Only when building a new index; the paper's settings |
| `--question-ids` | all | Comma-separated subset |
| `--failed-from` | — | Rerun only questions that published no code in an earlier run |
| `--resume` | off | Skip finished questions; rerun a question only when *every* model call failed |
| `--prepare-only` | off | Freeze inputs and the index, make no model calls |

Behaviour:

* Structured tasks bypass Decompose: the task is passed as the cached Decompose
  stage, so the codebook is not reinterpreted by a model.
* Judge, Result and Relevance prompts are read from the frontend defaults in
  `Workflow.vue`, so a CLI run matches what the app sends.
* Without `--db-id`, the PDF gets its own isolated index inside the run
  directory. The index must contain exactly one source, and that source must
  match `--pdf` by SHA-256.
* Source files are hashed at start and checked before every question. If code
  changes mid-run, the run stops instead of mixing versions. `--resume` refuses
  a changed source tree.
* If every model call for a question fails (transport outage), the run stops
  with exit code 3 and status `blocked_model_transport`.
* Observers only record. They wrap `ChatAgent.step` and
  `RelevanceAgent.evaluate` and never change inputs or outputs.

Run directory layout:

| File | Content |
|------|---------|
| `manifest.json` | Evidence version, settings, source hashes, PDF hash, database config, question order, status |
| `questions.json`, `selection.json` | The tasks and which ones ran |
| `frontend_prompts.json`, `runtime_rules.json` | The exact prompts and fixed rule texts in force |
| `indexed_chunks.json`, `indexing_stats.json` | The index that was searched |
| `NN_<id>/workflow.json` | Full workflow output plus `batch_audit` call counts |
| `NN_<id>/model_calls.jsonl` | `model_start` / `model_end` / `model_error` events with system message, input, raw output and provider usage |
| `NN_<id>/relevance_round_NN_{input,output}.json` | Every screening pass |
| `summary.json`, `summary.csv`, `results.md` | Per-question code, status, null reason and Judge codes |

## Scoring

```bash
uv run python scripts/eval/score.py \
    --run runs/pdf4 --gold gold/pdf4.json \
    --run runs/pdf5 --gold gold/pdf5.json \
    --groups gold/task_types.json --output runs/scores
```

A gold file maps question IDs to codes, e.g. `{"1.1.1": 1, "1.7.1": "NA"}`.
`--groups` maps question IDs to a subgroup label (for example provision
existence, legalization, scope/qualification) and adds per-group metrics.
Gold files belong with the private data, not in the repository.

Scoring rules:

* Only the published `assigned_code` is scored. Withheld drafts are never recovered.
* `NA`, `N/A` and `NE` equal `0` (no provision).
* An executed question with no code is **unanswered and incorrect**. It is
  never counted as 0.
* Questions that never ran are listed but excluded from the denominator.

Metrics, as defined in the paper:

| Metric | Definition |
|--------|------------|
| Accuracy | Exact matches / scored items; `accuracy_answered_only` is also reported |
| Cohen's κ | (p_o − p_e) / (1 − p_e) |
| Weighted κ | Quadratic agreement weights w_ij = 1 − (i − j)² / 4 over codes 0/1/2. `UNANSWERED` agrees only with itself (weight 0 otherwise). Chance agreement is estimated within each subgroup. |
| Fleiss' κ | Agreement among the three Judges' codes, P̄ = 1/(6N) Σ n_ic(n_ic − 1). Not computed if Judge counts differ between items. |
| Usage | Provider-reported prompt, completion and total tokens plus model-call counts by role, across all calls including retries. Completed calls without usage are counted in `completed_calls_missing_usage`, never as 0 tokens. Calls archived under `previous_partial_attempts/` are excluded by call ID. |

Output: `scores.json` (overall, per run, per group, Judge agreement, usage) and
`scores.csv` (one row per question).

## Replaced scripts

The snapshot had about a dozen one-off scripts with hardcoded run folders,
database IDs, expected chunk counts and inline gold answers. They are replaced
as follows:

| Snapshot script | Now |
|-----------------|-----|
| `run_pdf_qwen_ordered_audit.py`, `run_pdf_deepseek_ordered_audit.py`, `run_pdf4_ordered_audit.py`, `run_qwen_pdf4_pdf5.py`, `run_1022_pdf1_benchmark.py` | `run.py --pdf … --model …` |
| `score_1022_pdf1_benchmark.py`, `score_qwen_pdf4_pdf5_accuracy.py`, `rescore_na_as_zero.py`, `summarize_1022_pdf1_all15.py`, `summarize_pdf1_qwen.py` | `score.py` + `metrics.py` |
| `pdf4_ordered_tasks.json` | `tasks/eco_15.json` (unchanged content) |
| `check_*`, `verify_*`, `diagnose_*`, `compare_*` | dropped (one-off diagnostics of specific historical runs) |

Differences from the snapshot:

* The snapshot's custom "weighted κ" (squared difference, with NA mismatch and
  unanswered given loss 4) is replaced by the paper's quadratic weighted κ.
* Comparisons against a specific historical baseline run, and the list-price
  cost estimate, are not built in. Score both runs and compare their `scores.json`.
* The per-run HTML audit page is not generated. `workflow.json`,
  `model_calls.jsonl` and `results.md` hold the same information.

Tests: `tests/test_eval_reporting.py` (usage accounting, interrupted attempts,
the κ formulas against hand-computed values, and a synthetic end-to-end `score.py` run).
