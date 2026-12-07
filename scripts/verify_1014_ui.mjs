import { chromium } from '../frontend/node_modules/playwright/index.mjs'
import { mkdir, writeFile } from 'node:fs/promises'

const base = 'http://127.0.0.1:5114'
const results = { live_api_called: false }
const models = await fetch(`${base}/api/models`).then(r => r.json())
const health = await fetch(`${base}/health`).then(r => r.json())
if (models.default_model !== 'qwen3.6-27b' || health.demo_version !== '1014') {
  throw new Error('Incorrect demo or default model')
}
results.backend_default_model = models.default_model
results.backend_source_root = health.source_root
results.evidence_version = health.evidence_version
const browser = await chromium.launch({ headless: true, channel: 'chrome' })
try {
  const page = await browser.newPage()
  await page.goto(`${base}/settings`)
  await page.getByText('Qwen API Key', { exact: true }).waitFor()
  await page.getByText('Qwen Base URL', { exact: true }).waitFor()
  await page.getByText('Policy RAG · 1014 Demo', { exact: true }).waitFor()
  results.qwen_settings_visible = true
  results.page_title = await page.title()
  // Read-only: do not fill, save, or expose credentials.
  await page.goto(`${base}/workflow/8b7b1839`)
  await page.getByText('Qwen3.6 27B (qwen)', { exact: true }).first().waitFor()
  results.workflow_default_visible = true
} finally {
  await browser.close()
}
await mkdir(new URL('../validation_1014/', import.meta.url), { recursive: true })
await writeFile(new URL('../validation_1014/frontend_live.json', import.meta.url), JSON.stringify(results, null, 2) + '\n')
console.log(JSON.stringify(results))
