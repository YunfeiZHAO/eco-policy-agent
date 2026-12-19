# 02 · Model providers and input budget

The paper runs every agent on **Qwen3.6-27B**. This spec covers how the model is
selected and configured, and the guard that keeps original evidence from being
silently cut when a prompt is too large.

## Modules

| Module | Responsibility |
|--------|----------------|
| `utils/provider_registry.py` | Adds `qwen3.6-27b` and a default Qwen endpoint; relabels DeepSeek models |
| `utils/model_utils.py` | Default model, Qwen-specific configuration, offline token counters |
| `utils/context_budget.py` | Measures the full conversation before each evidence call |
| `backend/app.py` | Qwen and DeepSeek keys, Qwen base URL, full model list |
| `frontend/src/views/Settings.vue`, `Ask.vue`, `Workforce.vue` | Key fields; use the backend default model |

## 1. Model selection

* `DEFAULT_MODEL_KEY = "qwen3.6-27b"`. `get_default_model_key()` returns it
  whenever the Qwen provider is enabled, **even before a key is entered**. A
  missing key surfaces when the model is created, not as a silent switch to
  another provider. Otherwise the old priority order applies.
* Qwen's base URL defaults to
  `QWEN_DEFAULT_BASE_URL = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"`.
  `QWEN_BASE_URL` or the Settings page overrides it.
* `GET /api/models` lists **all enabled** models (`get_all_model_options`), not
  only configured ones, so Qwen is visible before its key is saved. The
  `default_model` field drives the initial selection in Ask and Workforce. A
  database's saved model still wins in Workforce.
* DeepSeek labels become `DeepSeek-V3` and `DeepSeek-R1 Reasoner`.

## 2. Qwen model configuration (`create_model("qwen3.6-27b")`)

| Setting | Value | Reason |
|---------|-------|--------|
| `extra_body.enable_thinking` | `False`, only when the host ends with `.aliyuncs.com` | Keeps the non-streaming agent interface on Model Studio. Not sent to custom endpoints. |
| `model_type` | `QwenWorkingModelType`, `token_limit = 245 760` | A finite local ceiling, registered without touching Camel's global cache |
| token counter | `ConservativeQwenCounter`: UTF-8 bytes plus message overhead | Never under-counts, and needs no tokenizer download |
| `evidence_input_budget` | `196 608` | The per-request budget enforced by `budgeted_step` |
| `max_tokens` | `8 192` (set if absent) | Output reserve |

Other OpenAI-compatible providers (`deepseek`, `qwen`, `mimo`, `openai_compat`)
get `ApproximateTokenCounter` (about four characters per token). Camel's default
counter downloads the o200k tokenizer at first use, which blocks offline startup.

## 3. Input budget (`context_budget.py`)

* `conservative_size(messages) = Σ (64 + len(json.dumps(m).encode("utf-8")))`.
* `budgeted_step(agent, prompt, model, audit)` assembles the agent's complete
  conversation (system prompt, memory and the new prompt) and measures it. If it
  exceeds `model.evidence_input_budget`, it raises **`ContextBudgetExceeded`**
  **before any API request is sent**. Original text is never truncated. Each
  measurement can be appended to an audit list as
  `{input_units, budget, sent}`.
* Models without an integer budget, meaning every non-Qwen model, are not
  checked.
* `fit_coverage_request` is the only place where text is reduced. It shrinks the
  optional *source coverage* directory block (caps 8000 → 0 bytes) until the
  request fits. Evidence text itself is never reduced.
* Stage code decides what to do with `ContextBudgetExceeded`: Judges and the
  Final Result split evidence into batches (specs 05 and 06), and a failing
  Judge is recorded as a failed opinion without aborting the other Judges.

## 4. Settings API

* `qwen_api_key`, `deepseek_api_key` and `qwen_base_url` join the key payload.
  `GET /api/keys` returns masked keys plus the effective Qwen base URL.
* `PUT /api/keys` returns **400** when no field is provided. It writes the
  `.env` file once after all keys are applied (`main` stopped after the first
  key that SSM did not accept), and reports `updated_fields`.
* Keys are trimmed in the Settings form before they are sent.

## Divergence from the paper

None. The paper does not specify provider plumbing. DeepSeek support exists
because DeepSeek runs were used during development. It is not part of the
reported results.

## Tests

`test_providers_qwen.py`: Qwen is listed and is the default before a key is
entered; the factory uses the selected endpoint and sets the budget;
`enable_thinking` is sent only on Aliyun; selecting DeepSeek keeps its factory
options; Settings persists the Qwen key and base URL.
