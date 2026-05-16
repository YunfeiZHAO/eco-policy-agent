import { chromium } from 'playwright';

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1280, height: 1200 } });

// Navigate to workflow page with database already selected
await page.goto('http://localhost:5173/workflow/42b5e68b');
await page.waitForTimeout(2000);

// Enter query
await page.fill('textarea', 'What are the data protection obligations between parties?');
await page.waitForTimeout(500);
console.log('Query entered');

// Screenshot before running
await page.screenshot({ path: '/tmp/wf_01_before.png', fullPage: true });
console.log('1. Before run screenshot saved');

// Click Run Pipeline
await page.click('button:has-text("Run Pipeline")');
console.log('Clicked Run Pipeline...');

// Wait for workflow to complete (poll for "completed" status or "6 / 6" steps)
let completed = false;
for (let i = 0; i < 25; i++) {
  await page.waitForTimeout(5000);
  const content = await page.textContent('body');
  const has6Steps = content.includes('6 / 6');
  const hasCompleted = content.includes('completed') && !content.includes('running');
  console.log('Poll ' + (i + 1) + ': steps=' + (has6Steps ? '6/6' : 'incomplete') + ', hasCompleted=' + hasCompleted);
  if (has6Steps || hasCompleted) {
    completed = true;
    break;
  }
}

if (!completed) {
  console.log('Timeout waiting for completion');
}

await page.waitForTimeout(2000);

// Screenshot all stages
await page.screenshot({ path: '/tmp/wf_02_all_stages.png', fullPage: true });
console.log('2. All stages screenshot saved');

// Expand and screenshot each stage
const stages = ['Retriever', 'Relevance', 'Resolver', 'Judge', 'Result', 'Validation'];
for (let i = 0; i < stages.length; i++) {
  // Find and click the stage header
  const el = await page.$('text=' + stages[i]);
  if (el) {
    await el.click();
    await page.waitForTimeout(1000);
  }
  const path = '/tmp/wf_03_' + stages[i].toLowerCase().replace(/\s+/g, '_') + '.png';
  await page.screenshot({ path, fullPage: true });
  console.log((i + 3) + '. ' + stages[i] + ' stage screenshot saved');
}

await browser.close();
console.log('Done!');
