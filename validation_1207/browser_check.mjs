import fs from 'node:fs'
import assert from 'node:assert/strict'
import { chromium } from '../frontend/node_modules/playwright/index.mjs'

const root = new URL('./', import.meta.url)
const health = await (await fetch('http://127.0.0.1:8207/health')).json()
assert.equal(health.demo_version, '1207')
assert.ok(health.source_root.endsWith('/1207version'))

const db = { db_id: 'english-check', name: 'English interface check',
  description: 'Read-only browser fixtures', embedding_model: 'test', chunking_strategy: 'hierarchical',
  default_model: 'fixture', document_count: 1 }
const decompose = { question: 'Does the agreement protect personal data?', explanation: 'Check the applicable obligation.',
  coding_scheme: [{ code: '0', label: 'No provision' }, { code: '2', label: 'Binding obligation' }] }
const quote = 'Each Party shall protect personal data.'
const evidence = { id: 'A', content: quote,
  metadata: { source: 'agreement.pdf', section_title: 'Article 1', page_num: 7 } }
const judge = { assigned_code: 2, reasoning: 'The provision establishes a duty.',
  citations: [{ chunk_id: 'A', quote }],
  scope_validation_errors: ['范围检查 A：缺少明确的范围判断状态。'] }
const result = { assigned_code: 2, assigned_label: 'Binding obligation',
  result_decision: { code: 2, reason: 'The operative provision requires protection.' },
  post_review: { status: 'needs_review', issues: [{ message: 'Result 的引文与对应原文不匹配。' }],
    incomplete_reasons: ['逻辑复核未完成：TimeoutError'] } }
const record = { query_id: 'english-ui-check', query: decompose.question, source: 'workflow',
  timestamp: '2026-12-07T12:00:00Z', workflow_name: 'English presentation validation',
  results: [], workflow_output: { ...result, decompose,
    stages: { decompose: { status: 'done', output: decompose },
      retriever: { status: 'done', output: { results: [evidence], num_results: 1 } },
      relevance: { status: 'done', output: { best_chunks: [evidence], judge_candidate_ids: ['A'] } },
      resolver: { status: 'done', output: {} },
      judges: { status: 'done', output: [judge] },
      result: { status: 'done', output: result } } } }

const browser = await chromium.launch({ headless: true, channel: 'chrome' })
const page = await browser.newPage({ viewport: { width: 1440, height: 1100 }, locale: 'en-US' })
const errors = []
const requests = []
page.on('pageerror', error => errors.push(error.message))
await page.route('**/api/**', async route => {
  const request = route.request()
  const path = new URL(request.url()).pathname
  requests.push({ method: request.method(), path })
  let response = {}
  if (path === '/api/databases') response = [db]
  else if (path.endsWith('/history')) response = [record]
  else if (path === '/api/databases/english-check') response = db
  else if (path.endsWith('/features')) response = { enhanced: false }
  else if (path === '/api/models') response = { models: { Test: { fixture: 'Fixture model' } }, default_model: 'fixture' }
  else if (path === '/api/providers') response = []
  else if (path.endsWith('/documents')) response = []
  await route.fulfill({ contentType: 'application/json', body: JSON.stringify(response) })
})

const checks = []
async function check(name) {
  const content = await page.evaluate(() => {
    const text = document.body.innerText
    const attributes = [...document.querySelectorAll('[placeholder], [title], [aria-label]')]
      .filter(el => el.getClientRects().length)
      .flatMap(el => ['placeholder', 'title', 'aria-label'].map(attr => el.getAttribute(attr) || ''))
    return [text, ...attributes].join('\n')
  })
  assert.ok(!/\p{Script=Han}/u.test(content), `Chinese UI text remains on ${name}`)
  assert.match(await page.title(), /1207/)
  checks.push({ page: name, visible_ui_english: true })
}
try {
  for (const [path, name] of [['/', 'databases'], ['/settings', 'settings'], ['/how-to-use', 'how-to-use']]) {
    await page.goto('http://127.0.0.1:5207' + path, { waitUntil: 'networkidle' })
    await check(name)
  }
  await page.goto('http://127.0.0.1:5207/history/english-check', { waitUntil: 'networkidle' })
  await page.getByText(decompose.question, { exact: true }).click()
  await page.locator('.coding-decision').last().waitFor()
  await check('history-expanded')
  assert.match(await page.locator('.expanded-section').innerText(), /The logic review is incomplete: TimeoutError/)
  await page.screenshot({ path: new URL('history-english.png', root).pathname, fullPage: true })

  await page.goto('http://127.0.0.1:5207/workflow/english-check', { waitUntil: 'networkidle' })
  await check('workflow-initial')
  await page.locator('.past-workflows-header').click()
  await page.locator('.past-workflow-row').first().click()
  await page.locator('.side-panel .coding-decision').waitFor()
  await check('workflow-replay')
  assert.match(await page.locator('.side-panel .coding-decision').innerText(), /The Result quotation does not match/)
  await page.screenshot({ path: new URL('workflow-english.png', root).pathname, fullPage: true })

  assert.deepEqual(errors, [])
  fs.writeFileSync(new URL('browser_verification.json', root), JSON.stringify({ health, checks,
    page_errors: errors, api_requests_intercepted: requests.length,
    live_model_calls: 0, live_data_writes: 0 }, null, 2) + '\n')
  console.log(JSON.stringify({ health, checks, page_errors: errors, live_model_calls: 0 }, null, 2))
} finally {
  await browser.close()
}
