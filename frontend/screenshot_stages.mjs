import { chromium } from 'playwright';

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });

// Go to databases page first to select a database
await page.goto('http://localhost:5173/');
await page.waitForTimeout(2000);

// Click on the database card to select it
const dbCard = page.locator('text=代表treatyaustralia-singapore').first();
if (await dbCard.count() > 0) {
  await dbCard.click();
  console.log('Selected database');
  await page.waitForTimeout(2000);
}

// Now navigate to workflow page for this database
await page.goto('http://localhost:5173/workflow/42b5e68b');
await page.waitForTimeout(2000);

// Take initial screenshot
await page.screenshot({ path: '/tmp/workflow_01_overview.png', fullPage: true });
console.log('1. Overview screenshot saved');

// Enter query
const queryInput = page.locator('textarea[placeholder*="policy question"]').first();
if (await queryInput.count() > 0) {
  await queryInput.fill('What are the data protection obligations between parties?');
  await page.waitForTimeout(500);
  console.log('Query entered');
}

// Take screenshot with query
await page.screenshot({ path: '/tmp/workflow_02_query_entered.png', fullPage: true });
console.log('2. Query entered screenshot saved');

// Click run button
const runBtn = page.locator('button:has-text("Run Pipeline")');
if (await runBtn.count() > 0) {
  await runBtn.click();
  console.log('Clicked Run Pipeline, waiting for completion...');
}

// Wait for workflow to complete (about 75-85 seconds)
for (let i = 0; i < 17; i++) {
  await page.waitForTimeout(5000);
  const status = await page.locator('text=running').count();
  const done = await page.locator('text=completed').count();
  const error = await page.locator('text=error').count();
  console.log('Poll ' + (i+1) + ': running=' + status + ', done=' + done + ', error=' + error);

  // Check if all 6 steps are done
  const stepText = await page.locator('.stats').textContent().catch(() => '');
  if (stepText.includes('6 / 6') || stepText.includes('6/6')) {
    console.log('All 6 steps completed!');
    await page.waitForTimeout(2000);
    break;
  }
}

// Take full screenshot of results
await page.screenshot({ path: '/tmp/workflow_03_all_stages.png', fullPage: true });
console.log('3. All stages screenshot saved');

// Click each stage header to expand and screenshot
const stageHeaders = [
  { name: 'Retriever', idx: 0 },
  { name: 'Relevance', idx: 1 },
  { name: 'Resolver', idx: 2 },
  { name: 'Judge', idx: 3 },
  { name: 'Result', idx: 4 },
  { name: 'Validation', idx: 5 }
];

for (let i = 0; i < stageHeaders.length; i++) {
  const stage = stageHeaders[i];

  // Click the stage header to expand
  const header = page.locator('text=' + stage.name).first();
  if (await header.count() > 0) {
    await header.click();
    await page.waitForTimeout(800);
  }

  const path = '/tmp/workflow_04_stage_' + stage.name.toLowerCase() + '.png';
  await page.screenshot({ path: path, fullPage: true });
  console.log((i + 4) + '. ' + stage.name + ' stage screenshot saved');
}

await browser.close();
console.log('All screenshots completed!');
