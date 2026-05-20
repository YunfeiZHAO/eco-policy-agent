# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: workflow.spec.ts >> Workflow Page with Mimo and MiniMax >> direct API test - run workflow with mimo2.5 and minimax2.7 judge
- Location: e2e/workflow.spec.ts:150:3

# Error details

```
Test timeout of 30000ms exceeded.
```

```
Error: apiRequestContext.post: Target page, context or browser has been closed
Call log:
  - → POST http://localhost:8000/api/databases/102ace4b/workflow/run
    - user-agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/148.0.7778.96 Safari/537.36
    - accept: */*
    - accept-encoding: gzip,deflate,br
    - content-type: application/json
    - content-length: 285

```

# Page snapshot

```yaml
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
              - img [ref=e54]
        - generic [ref=e58]:
          - generic [ref=e60]: Judges
          - generic [ref=e64]:
            - textbox "Please Input" [ref=e66]: "3"
            - generic [ref=e67]:
              - button [ref=e68] [cursor=pointer]:
                - img [ref=e71]
              - button [ref=e72] [cursor=pointer]:
                - img [ref=e75]
        - generic [ref=e78]:
          - generic [ref=e79]: Refresh
          - generic [ref=e82]:
            - textbox "Please Input" [ref=e84]: "2"
            - generic [ref=e85]: s
          - button "Reset" [ref=e86] [cursor=pointer]:
            - generic [ref=e87]: Reset
          - button "▶ Run Pipeline" [disabled] [ref=e88]:
            - generic [ref=e89]: ▶ Run Pipeline
    - generic [ref=e90]:
      - generic [ref=e91]:
        - generic [ref=e93]:
          - generic [ref=e94] [cursor=pointer]:
            - generic [ref=e95]:
              - generic [ref=e96]: 🔍
              - generic [ref=e97]:
                - text: Retriever
                - generic [ref=e98]: Hybrid Retrieval (Vector + BM25) with Query Expansion loop
            - generic [ref=e99]:
              - generic [ref=e101]: Pending
              - generic [ref=e102]: "--"
              - generic [ref=e103]: ▾
          - generic [ref=e104]:
            - separator [ref=e105]:
              - generic [ref=e107]: Configuration
            - generic [ref=e109]:
              - generic [ref=e111]:
                - generic [ref=e113]: Method
                - generic [ref=e117] [cursor=pointer]:
                  - generic "Hybrid" [ref=e118]:
                    - generic [ref=e119]: Hybrid
                  - img "loading" [ref=e120]:
                    - img [ref=e125]
              - generic [ref=e129]:
                - generic [ref=e131]: Top K
                - generic [ref=e135]:
                  - textbox "Please Input" [ref=e137]: "5"
                  - generic [ref=e138]:
                    - button [ref=e139] [cursor=pointer]:
                      - img [ref=e142]
                    - button [ref=e143] [cursor=pointer]:
                      - img [ref=e146]
              - generic [ref=e150]:
                - generic [ref=e152]: Model Override
                - generic [ref=e156] [cursor=pointer]:
                  - generic:
                    - generic: Use global
                  - img "loading" [ref=e157]:
                    - img [ref=e162]
            - generic [ref=e168] [cursor=pointer]:
              - img [ref=e171]
              - text: Advanced Options
        - generic [ref=e177] [cursor=pointer]:
          - generic [ref=e178]:
            - generic [ref=e179]: 🎯
            - generic [ref=e180]:
              - text: Relevance Agent
              - generic [ref=e181]: Evaluate if retrieved evidence is sufficient; loops back if not
          - generic [ref=e182]:
            - generic [ref=e184]: Pending
            - generic [ref=e185]: "--"
            - generic [ref=e186]: ▸
        - generic [ref=e191] [cursor=pointer]:
          - generic [ref=e192]:
            - generic [ref=e193]: 🔗
            - generic [ref=e194]:
              - text: Scope & Context Resolver
              - generic [ref=e195]: Resolve scope/exception context and merge with validated chunks
          - generic [ref=e196]:
            - generic [ref=e198]: Pending
            - generic [ref=e199]: "--"
            - generic [ref=e200]: ▸
        - generic [ref=e205] [cursor=pointer]:
          - generic [ref=e206]:
            - generic [ref=e207]: ⚖️
            - generic [ref=e208]:
              - text: Judge Agents (×3)
              - generic [ref=e209]: Three parallel judge agents produce independent metrics
          - generic [ref=e210]:
            - generic [ref=e212]: Pending
            - generic [ref=e213]: "--"
            - generic [ref=e214]: ▸
        - generic [ref=e219] [cursor=pointer]:
          - generic [ref=e220]:
            - generic [ref=e221]: 📊
            - generic [ref=e222]:
              - text: Result Agent
              - generic [ref=e223]: Aggregate metrics into results with supporting evidence
          - generic [ref=e224]:
            - generic [ref=e226]: Pending
            - generic [ref=e227]: "--"
            - generic [ref=e228]: ▸
        - generic [ref=e233] [cursor=pointer]:
          - generic [ref=e234]:
            - generic [ref=e235]: ✅
            - generic [ref=e236]:
              - text: Validation Agent
              - generic [ref=e237]: Peer review validation and confidence assessment
          - generic [ref=e238]:
            - generic [ref=e240]: Pending
            - generic [ref=e241]: "--"
            - generic [ref=e242]: ▸
      - generic [ref=e243]:
        - generic [ref=e244]:
          - heading "Execution Log" [ref=e245]:
            - heading "Execution Log" [ref=e246]
          - generic [ref=e247]: No activity yet
        - generic [ref=e248]:
          - heading "Stats" [ref=e249]:
            - heading "Stats" [ref=e250]
          - table [ref=e253]:
            - rowgroup [ref=e254]:
              - row "Status Idle" [ref=e255]:
                - rowheader "Status" [ref=e256]
                - cell "Idle" [ref=e257]:
                  - generic [ref=e259]: Idle
              - row "Steps 0 / 6" [ref=e260]:
                - rowheader "Steps" [ref=e261]
                - cell "0 / 6" [ref=e262]
              - row "Total Time --" [ref=e263]:
                - rowheader "Total Time" [ref=e264]
                - cell "--" [ref=e265]
```

# Test source

```ts
  70  |       await mimoOption.first().click();
  71  |     }
  72  | 
  73  |     // Set judge count to 2
  74  |     const judgesFormItem = page.locator('.n-form-item').filter({ hasText: 'Judges' });
  75  |     const judgesInput = judgesFormItem.locator('.n-input-number input').first();
  76  |     await judgesInput.click();
  77  |     await judgesInput.fill('2');
  78  | 
  79  |     // Click away to confirm
  80  |     await page.keyboard.press('Tab');
  81  | 
  82  |     // Expand the judges step to access individual judge model selectors
  83  |     // Use more specific selector to avoid matching description text
  84  |     const judgesHeader = page.locator('.agent-header').filter({ hasText: 'Judge Agents' });
  85  |     await judgesHeader.click();
  86  | 
  87  |     // Wait for the judge configuration section to expand
  88  |     await page.waitForTimeout(1000);
  89  | 
  90  |     // Verify judge configuration dropdowns are visible
  91  |     const judgeSelects = page.locator('.agent-body .n-select');
  92  |     const judgeCount = await judgeSelects.count();
  93  |     console.log(`Found ${judgeCount} judge select dropdowns`);
  94  | 
  95  |     // For now, just verify the dropdowns exist without selecting specific models
  96  |     // The individual judge model selection can be tested separately
  97  |     // Judge 1 will use the global model (mimo-v2.5), Judge 2 will also use global
  98  |     await page.waitForTimeout(500);
  99  | 
  100 |     // Enter a test query
  101 |     const queryInput = page.locator('textarea[placeholder*="policy question"]');
  102 |     await queryInput.fill('What is the scope of this policy?');
  103 | 
  104 |     // Take screenshot before running
  105 |     await page.screenshot({ path: 'test-results/workflow-ready-to-run.png' });
  106 | 
  107 |     // Run the workflow
  108 |     const runButton = page.getByText('▶ Run Pipeline');
  109 |     await runButton.click();
  110 | 
  111 |     // Wait for some indication of progress
  112 |     console.log('Workflow started, waiting for results...');
  113 | 
  114 |     // Wait for workflow completion indicators
  115 |     // The workflow may take a while, so we'll wait for up to 90 seconds
  116 |     await page.waitForTimeout(10000);
  117 | 
  118 |     // Look for any result indicator
  119 |     const resultIndicators = [
  120 |       'text=Sufficient',
  121 |       'text=Insufficient',
  122 |       'text=Final Answer',
  123 |       'text=Overall Score',
  124 |       'text=Assessment',
  125 |     ];
  126 | 
  127 |     let foundResult = false;
  128 |     for (let i = 0; i < 18; i++) {
  129 |       for (const indicator of resultIndicators) {
  130 |         const element = page.locator(indicator).first();
  131 |         if (await element.count() > 0) {
  132 |           console.log('Found result indicator:', indicator);
  133 |           foundResult = true;
  134 |           break;
  135 |         }
  136 |       }
  137 |       if (foundResult) break;
  138 |       await page.waitForTimeout(5000);
  139 |     }
  140 | 
  141 |     // Take final screenshot
  142 |     await page.screenshot({ path: 'test-results/workflow-result.png', fullPage: true });
  143 | 
  144 |     // Verify we have some result
  145 |     const pageContent = await page.content();
  146 |     const hasResult = /Sufficient|Insufficient|Score|Answer|Judge|Assessment/i.test(pageContent);
  147 |     console.log('Page has result:', hasResult);
  148 |   });
  149 | 
  150 |   test('direct API test - run workflow with mimo2.5 and minimax2.7 judge', async ({ page }) => {
  151 |     // This test uses the API directly to verify the configuration works
  152 |     const workflowPayload = {
  153 |       query: "What is the scope of this policy?",
  154 |       top_k: 5,
  155 |       method: "hybrid",
  156 |       hybrid_alpha: 0.5,
  157 |       score_threshold: 0,
  158 |       bypass_cache: false,
  159 |       use_reranking: null,
  160 |       use_query_expansion: null,
  161 |       global_model: "mimo-v2.5", // Main model
  162 |       stage_models: {},
  163 |       num_judges: 2,
  164 |       // Both judges use explicit models instead of null
  165 |       judge_models: ["mimo-v2.5", "MiniMax-M2.7"],
  166 |     };
  167 | 
  168 |     console.log('Running workflow with payload:', JSON.stringify(workflowPayload, null, 2));
  169 | 
> 170 |     const response = await page.request.post(`http://localhost:8000/api/databases/${dbId}/workflow/run`, {
      |                                         ^ Error: apiRequestContext.post: Target page, context or browser has been closed
  171 |       data: workflowPayload,
  172 |     });
  173 | 
  174 |     console.log('Response status:', response.status());
  175 | 
  176 |     // The API might return 422 for validation, let's check what we get
  177 |     const responseText = await response.text();
  178 |     console.log('Response body:', responseText);
  179 | 
  180 |     if (response.status() === 200) {
  181 |       const result = await response.json();
  182 |       console.log('Workflow started:', JSON.stringify(result, null, 2));
  183 |       expect(result).toHaveProperty('run_id');
  184 |     } else {
  185 |       console.log('API returned status:', response.status(), '- this might indicate validation requirements');
  186 |       // Don't fail the test, just document the response
  187 |     }
  188 |   });
  189 | });
  190 | 
```