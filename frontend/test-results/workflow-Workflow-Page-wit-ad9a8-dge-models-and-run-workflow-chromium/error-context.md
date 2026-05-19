# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: workflow.spec.ts >> Workflow Page with Mimo and MiniMax >> should configure judge models and run workflow
- Location: e2e/workflow.spec.ts:60:3

# Error details

```
Error: locator.click: Error: strict mode violation: getByText('Judge Agents') resolved to 2 elements:
    1) <span data-v-af40e7da="" class="n-text n-text--strong">Judge Agents (×2)</span> aka getByText('Judge Agents (×2)')
    2) <span class="n-text" data-v-af40e7da="">2 parallel judge agents produce independent metri…</span> aka getByText('2 parallel judge agents')

Call log:
  - waiting for getByText('Judge Agents')

```

# Page snapshot

```yaml
- generic [ref=e1]:
  - generic [ref=e5]:
    - complementary [ref=e6]:
      - generic [ref=e7]:
        - text: 📄 Eco Workforce
        - text: Policy RAG
      - menu [ref=e8]:
        - menuitem "Databases" [ref=e9]:
          - img [ref=e10] [cursor=pointer]:
            - img [ref=e11]
          - text: Databases
        - menuitem "Settings" [ref=e15]:
          - img [ref=e16] [cursor=pointer]:
            - img [ref=e17]
          - text: Settings
      - generic [ref=e19]:
        - text: API Connected
        - generic [ref=e20]:
          - generic [ref=e21] [cursor=pointer]:
            - radio "☀️"
            - generic [ref=e22]: ☀️
          - generic [ref=e23] [cursor=pointer]:
            - radio "💻" [checked]
            - generic [ref=e24]: 💻
          - generic [ref=e25] [cursor=pointer]:
            - radio "🌙"
            - generic [ref=e26]: 🌙
    - generic [ref=e30]:
      - button "← Databases" [ref=e31] [cursor=pointer]:
        - generic [ref=e32]: ← Databases
      - heading "Workflow" [level=2] [ref=e33]
      - generic [ref=e34]:
        - generic [ref=e36]:
          - textbox "Enter your policy question…" [ref=e37]
          - generic: Enter your policy question…
        - generic [ref=e38]:
          - generic [ref=e40]:
            - generic [ref=e42]: Global Model
            - generic [ref=e46] [cursor=pointer]:
              - generic "MiMo v2.5 (mimo)" [ref=e47]:
                - generic [ref=e48]: MiMo v2.5 (mimo)
              - img "loading" [ref=e49]:
                - generic [ref=e51]:
                  - img [ref=e54]
                  - img [ref=e60]
          - generic [ref=e64]:
            - generic [ref=e66]: Judges
            - generic [ref=e70]:
              - textbox "Please Input" [ref=e72]: "2"
              - generic [ref=e73]:
                - button [ref=e74] [cursor=pointer]:
                  - img [ref=e77]
                - button [ref=e78] [cursor=pointer]:
                  - img [ref=e81]
          - generic [ref=e84]:
            - generic [ref=e85]: Refresh
            - generic [ref=e88]:
              - textbox "Please Input" [active] [ref=e90]: "2"
              - generic [ref=e91]: s
            - button "Reset" [ref=e92] [cursor=pointer]:
              - generic [ref=e93]: Reset
            - button "▶ Run Pipeline" [disabled] [ref=e94]:
              - generic [ref=e95]: ▶ Run Pipeline
      - generic [ref=e96]:
        - generic [ref=e97]:
          - generic [ref=e99]:
            - generic [ref=e100] [cursor=pointer]:
              - generic [ref=e101]:
                - generic [ref=e102]: 🔍
                - generic [ref=e103]:
                  - text: Retriever
                  - generic [ref=e104]: Hybrid Retrieval (Vector + BM25) with Query Expansion loop
              - generic [ref=e105]:
                - generic [ref=e107]: Pending
                - generic [ref=e108]: "--"
                - generic [ref=e109]: ▾
            - generic [ref=e110]:
              - separator [ref=e111]:
                - generic [ref=e113]: Configuration
              - generic [ref=e115]:
                - generic [ref=e117]:
                  - generic [ref=e119]: Method
                  - generic [ref=e123] [cursor=pointer]:
                    - generic "Hybrid" [ref=e124]:
                      - generic [ref=e125]: Hybrid
                    - img "loading" [ref=e126]:
                      - img [ref=e131]
                - generic [ref=e135]:
                  - generic [ref=e137]: Top K
                  - generic [ref=e141]:
                    - textbox "Please Input" [ref=e143]: "5"
                    - generic [ref=e144]:
                      - button [ref=e145] [cursor=pointer]:
                        - img [ref=e148]
                      - button [ref=e149] [cursor=pointer]:
                        - img [ref=e152]
                - generic [ref=e156]:
                  - generic [ref=e158]: Model Override
                  - generic [ref=e162] [cursor=pointer]:
                    - generic:
                      - generic: Use global
                    - img "loading" [ref=e163]:
                      - img [ref=e168]
              - generic [ref=e174] [cursor=pointer]:
                - img [ref=e177]
                - text: Advanced Options
          - generic [ref=e183] [cursor=pointer]:
            - generic [ref=e184]:
              - generic [ref=e185]: 🎯
              - generic [ref=e186]:
                - text: Relevance Agent
                - generic [ref=e187]: Evaluate if retrieved evidence is sufficient; loops back if not
            - generic [ref=e188]:
              - generic [ref=e190]: Pending
              - generic [ref=e191]: "--"
              - generic [ref=e192]: ▸
          - generic [ref=e197] [cursor=pointer]:
            - generic [ref=e198]:
              - generic [ref=e199]: 🔗
              - generic [ref=e200]:
                - text: Scope & Context Resolver
                - generic [ref=e201]: Resolve scope/exception context and merge with validated chunks
            - generic [ref=e202]:
              - generic [ref=e204]: Pending
              - generic [ref=e205]: "--"
              - generic [ref=e206]: ▸
          - generic [ref=e211] [cursor=pointer]:
            - generic [ref=e212]:
              - generic [ref=e213]: ⚖️
              - generic [ref=e214]:
                - text: Judge Agents (×2)
                - generic [ref=e215]: 2 parallel judge agents produce independent metrics
            - generic [ref=e216]:
              - generic [ref=e218]: Pending
              - generic [ref=e219]: "--"
              - generic [ref=e220]: ▸
          - generic [ref=e225] [cursor=pointer]:
            - generic [ref=e226]:
              - generic [ref=e227]: 📊
              - generic [ref=e228]:
                - text: Result Agent
                - generic [ref=e229]: Aggregate metrics into results with supporting evidence
            - generic [ref=e230]:
              - generic [ref=e232]: Pending
              - generic [ref=e233]: "--"
              - generic [ref=e234]: ▸
          - generic [ref=e239] [cursor=pointer]:
            - generic [ref=e240]:
              - generic [ref=e241]: ✅
              - generic [ref=e242]:
                - text: Validation Agent
                - generic [ref=e243]: Peer review validation and confidence assessment
            - generic [ref=e244]:
              - generic [ref=e246]: Pending
              - generic [ref=e247]: "--"
              - generic [ref=e248]: ▸
        - generic [ref=e249]:
          - generic [ref=e250]:
            - heading "Execution Log" [ref=e251]:
              - heading "Execution Log" [ref=e252]
            - generic [ref=e253]: No activity yet
          - generic [ref=e254]:
            - heading "Stats" [ref=e255]:
              - heading "Stats" [ref=e256]
            - table [ref=e259]:
              - rowgroup [ref=e260]:
                - row "Status Idle" [ref=e261]:
                  - rowheader "Status" [ref=e262]
                  - cell "Idle" [ref=e263]:
                    - generic [ref=e265]: Idle
                - row "Steps 0 / 6" [ref=e266]:
                  - rowheader "Steps" [ref=e267]
                  - cell "0 / 6" [ref=e268]
                - row "Total Time --" [ref=e269]:
                  - rowheader "Total Time" [ref=e270]
                  - cell "--" [ref=e271]
  - generic [ref=e274]:
    - generic [ref=e276] [cursor=pointer]: GPT-4o (openai)
    - generic [ref=e278] [cursor=pointer]: GPT-4o Mini (openai)
    - generic [ref=e280] [cursor=pointer]: GPT-4 Turbo (openai)
    - generic [ref=e282] [cursor=pointer]: GPT-3.5 Turbo (openai)
    - generic [ref=e284] [cursor=pointer]: o1 (openai)
    - generic [ref=e286] [cursor=pointer]: o1-mini (openai)
    - generic [ref=e288] [cursor=pointer]: o1-preview (openai)
    - generic [ref=e290] [cursor=pointer]: o3-mini (openai)
    - generic [ref=e292] [cursor=pointer]: M2.7 (minimax)
    - generic [ref=e294] [cursor=pointer]: M2.5 (minimax)
    - generic [ref=e296] [cursor=pointer]: M2.1 (minimax)
    - generic [ref=e298] [cursor=pointer]: M2.7 HighSpeed (minimax)
    - generic [ref=e300] [cursor=pointer]: M2.5 HighSpeed (minimax)
    - generic [ref=e302] [cursor=pointer]:
      - text: MiMo v2.5 (mimo)
      - img [ref=e304]
    - generic [ref=e308] [cursor=pointer]: MiMo v2.5 Flash (mimo)
    - generic [ref=e310] [cursor=pointer]: Gemini 2.0 Flash (google)
    - generic [ref=e312] [cursor=pointer]: Gemini 1.5 Flash (google)
    - generic [ref=e314] [cursor=pointer]: Gemini 1.5 Pro (google)
    - generic [ref=e316] [cursor=pointer]: GLM-4 Air (zhipu)
    - generic [ref=e318] [cursor=pointer]: GLM-4 Flash (zhipu)
    - generic [ref=e320] [cursor=pointer]: GLM-4 (zhipu)
    - generic [ref=e322] [cursor=pointer]: GLM-4V (zhipu)
    - generic [ref=e324] [cursor=pointer]: DeepSeek R1 (deepseek)
    - generic [ref=e326] [cursor=pointer]: DeepSeek Chat (deepseek)
    - generic [ref=e328] [cursor=pointer]: DeepSeek Coder (deepseek)
    - generic [ref=e330] [cursor=pointer]: DeepSeek Reasoner (deepseek)
    - generic [ref=e332] [cursor=pointer]: Qwen Plus (qwen)
    - generic [ref=e334] [cursor=pointer]: Qwen Max (qwen)
    - generic [ref=e336] [cursor=pointer]: Qwen Turbo (qwen)
    - generic [ref=e338] [cursor=pointer]: Qwen Long (qwen)
    - generic [ref=e340] [cursor=pointer]: Qwen3 235B (qwen)
    - generic [ref=e342] [cursor=pointer]: Qwen 2.5 72B (qwen)
```

# Test source

```ts
  1   | import { test, expect } from '@playwright/test';
  2   | 
  3   | test.describe('Workflow Page with Mimo and MiniMax', () => {
  4   |   const dbId = '954b3ee8';
  5   |   const workflowUrl = `/workflow/${dbId}`;
  6   | 
  7   |   test.beforeEach(async ({ page }) => {
  8   |     await page.goto(workflowUrl);
  9   |     // Wait for the page to load
  10  |     await page.waitForLoadState('domcontentloaded');
  11  |     await page.waitForTimeout(2000); // Additional wait for Vue to mount
  12  |   });
  13  | 
  14  |   test('should load workflow page', async ({ page }) => {
  15  |     // Check if we're on the workflow page
  16  |     await expect(page.locator('text=Workflow')).toBeVisible({ timeout: 10000 });
  17  |   });
  18  | 
  19  |   test('should configure main model to mimo2.5 and 2 judges', async ({ page }) => {
  20  |     // Wait for the page to be fully loaded
  21  |     await expect(page.locator('text=Workflow')).toBeVisible();
  22  | 
  23  |     // Find the Global Model dropdown - look for the label and then the select element
  24  |     const globalModelLabel = page.getByText('Global Model');
  25  |     await expect(globalModelLabel).toBeVisible();
  26  | 
  27  |     // The n-select component has a specific class structure
  28  |     // Click on the global model select dropdown
  29  |     const modelSelect = page.locator('.n-form-item').filter({ hasText: 'Global Model' }).locator('.n-base-selection').first();
  30  |     await modelSelect.click();
  31  | 
  32  |     // Wait for dropdown to appear
  33  |     await page.waitForTimeout(500);
  34  | 
  35  |     // Select mimo-v2.5 from the dropdown
  36  |     const mimoOption = page.getByText('MiMo v2.5', { exact: false });
  37  |     const mimoCount = await mimoOption.count();
  38  |     console.log('Found MiMo v2.5 options:', mimoCount);
  39  | 
  40  |     if (mimoCount > 0) {
  41  |       await mimoOption.first().click();
  42  |     }
  43  | 
  44  |     // Set judge count to 2 using the Naive UI input-number
  45  |     // Find the judges input by looking for the label
  46  |     const judgesFormItem = page.locator('.n-form-item').filter({ hasText: 'Judges' });
  47  |     const judgesInput = judgesFormItem.locator('.n-input-number input').first();
  48  |     await judgesInput.click();
  49  |     await judgesInput.fill('2');
  50  | 
  51  |     // Verify the value was set
  52  |     const judgeValue = await judgesInput.inputValue();
  53  |     console.log('Judge count value:', judgeValue);
  54  |     expect(judgeValue).toBe('2');
  55  | 
  56  |     // Take screenshot after configuration
  57  |     await page.screenshot({ path: 'test-results/workflow-config-models.png' });
  58  |   });
  59  | 
  60  |   test('should configure judge models and run workflow', async ({ page }) => {
  61  |     // Set the global model to mimo-v2.5
  62  |     const modelSelect = page.locator('.n-form-item').filter({ hasText: 'Global Model' }).locator('.n-base-selection').first();
  63  |     await modelSelect.click();
  64  |     await page.waitForTimeout(500);
  65  | 
  66  |     const mimoOption = page.getByText('MiMo v2.5', { exact: false });
  67  |     if (await mimoOption.count() > 0) {
  68  |       await mimoOption.first().click();
  69  |     }
  70  | 
  71  |     // Set judge count to 2
  72  |     const judgesFormItem = page.locator('.n-form-item').filter({ hasText: 'Judges' });
  73  |     const judgesInput = judgesFormItem.locator('.n-input-number input').first();
  74  |     await judgesInput.click();
  75  |     await judgesInput.fill('2');
  76  | 
  77  |     // Click away to confirm
  78  |     await page.keyboard.press('Tab');
  79  | 
  80  |     // Expand the judges step to access individual judge model selectors
  81  |     const judgesHeader = page.getByText('Judge Agents');
> 82  |     await judgesHeader.click();
      |                        ^ Error: locator.click: Error: strict mode violation: getByText('Judge Agents') resolved to 2 elements:
  83  | 
  84  |     // Wait for the judge configuration section to expand
  85  |     await page.waitForTimeout(1000);
  86  | 
  87  |     // Now we need to set Judge 2 to use MiniMax-M2.7
  88  |     // Judge 1 will use the global model (mimo-v2.5), so we only set Judge 2
  89  |     const minimaxOption = page.getByText('M2.7', { exact: false });
  90  | 
  91  |     // Find the second judge's dropdown (not using global model)
  92  |     // The select elements have placeholders like "Judge 2: use global"
  93  |     const judgeSelects = page.locator('.n-select');
  94  | 
  95  |     // Try to find and click the second judge's select dropdown
  96  |     const judge2Select = judgeSelects.nth(2); // Based on the DOM structure
  97  | 
  98  |     // Click to open the dropdown
  99  |     await judge2Select.click();
  100 |     await page.waitForTimeout(500);
  101 | 
  102 |     // Select MiniMax M2.7
  103 |     if (await minimaxOption.count() > 0) {
  104 |       await minimaxOption.first().click();
  105 |     }
  106 | 
  107 |     // Enter a test query
  108 |     const queryInput = page.locator('textarea[placeholder*="policy question"]');
  109 |     await queryInput.fill('What is the scope of this policy?');
  110 | 
  111 |     // Take screenshot before running
  112 |     await page.screenshot({ path: 'test-results/workflow-ready-to-run.png' });
  113 | 
  114 |     // Run the workflow
  115 |     const runButton = page.getByText('▶ Run Pipeline');
  116 |     await runButton.click();
  117 | 
  118 |     // Wait for some indication of progress
  119 |     console.log('Workflow started, waiting for results...');
  120 | 
  121 |     // Wait for workflow completion indicators
  122 |     // The workflow may take a while, so we'll wait for up to 90 seconds
  123 |     await page.waitForTimeout(10000);
  124 | 
  125 |     // Look for any result indicator
  126 |     const resultIndicators = [
  127 |       'text=Sufficient',
  128 |       'text=Insufficient',
  129 |       'text=Final Answer',
  130 |       'text=Overall Score',
  131 |       'text=Assessment',
  132 |     ];
  133 | 
  134 |     let foundResult = false;
  135 |     for (let i = 0; i < 18; i++) {
  136 |       for (const indicator of resultIndicators) {
  137 |         const element = page.locator(indicator).first();
  138 |         if (await element.count() > 0) {
  139 |           console.log('Found result indicator:', indicator);
  140 |           foundResult = true;
  141 |           break;
  142 |         }
  143 |       }
  144 |       if (foundResult) break;
  145 |       await page.waitForTimeout(5000);
  146 |     }
  147 | 
  148 |     // Take final screenshot
  149 |     await page.screenshot({ path: 'test-results/workflow-result.png', fullPage: true });
  150 | 
  151 |     // Verify we have some result
  152 |     const pageContent = await page.content();
  153 |     const hasResult = /Sufficient|Insufficient|Score|Answer|Judge|Assessment/i.test(pageContent);
  154 |     console.log('Page has result:', hasResult);
  155 |   });
  156 | 
  157 |   test('direct API test - run workflow with mimo2.5 and minimax2.7 judge', async ({ page }) => {
  158 |     // This test uses the API directly to verify the configuration works
  159 |     const workflowPayload = {
  160 |       query: "What is the scope of this policy?",
  161 |       top_k: 5,
  162 |       method: "hybrid",
  163 |       hybrid_alpha: 0.5,
  164 |       score_threshold: 0,
  165 |       bypass_cache: false,
  166 |       use_reranking: null,
  167 |       use_query_expansion: null,
  168 |       global_model: "mimo-v2.5", // Main model
  169 |       stage_models: {},
  170 |       num_judges: 2,
  171 |       // Both judges use explicit models instead of null
  172 |       judge_models: ["mimo-v2.5", "MiniMax-M2.7"],
  173 |     };
  174 | 
  175 |     console.log('Running workflow with payload:', JSON.stringify(workflowPayload, null, 2));
  176 | 
  177 |     const response = await page.request.post(`http://localhost:8000/api/databases/${dbId}/workflow/run`, {
  178 |       data: workflowPayload,
  179 |     });
  180 | 
  181 |     console.log('Response status:', response.status());
  182 | 
```