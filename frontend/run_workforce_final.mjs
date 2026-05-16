import { chromium } from 'playwright';
import { fileURLToPath } from 'url';
import path from 'path';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1400, height: 900 } });

  // Go to workforce page with database that has documents
  await page.goto('http://localhost:5173/workforce/42b5e68b', { waitUntil: 'domcontentloaded' });
  await page.waitForTimeout(3000); // Wait for Vue to render
  await page.waitForTimeout(1000);

  // Type a query
  const textarea = page.locator('textarea');
  await textarea.fill('What are the requirements for digital trade agreements?');
  await page.waitForTimeout(500);

  // Click Run Workforce
  await page.click('text=Run Workforce');
  console.log('Started workforce run at ' + new Date().toISOString());

  // Take initial screenshot
  await page.waitForTimeout(2000);
  await page.screenshot({ path: path.join(__dirname, 'final-start.png'), fullPage: true });

  // Poll for completion or timeout after 3 minutes
  const startTime = Date.now();
  const timeout = 180000; // 3 minutes
  let completed = false;

  while (Date.now() - startTime < timeout && !completed) {
    await page.waitForTimeout(10000); // Check every 10 seconds
    const elapsedTime = Math.round((Date.now() - startTime) / 1000);
    console.log(`Checking status at ${elapsedTime}s...`);

    // Check if we have a result (not running anymore)
    const statusText = await page.locator('text=Complete').count().catch(() => 0);
    const errorText = await page.locator('text=Error').count().catch(() => 0);
    const failedText = await page.locator('.n-tag:has-text("Failed")').count().catch(() => 0);

    if (statusText > 0 || errorText > 0 || failedText > 0) {
      completed = true;
      console.log('Pipeline completed!');
    }
  }

  // Take final screenshot
  await page.screenshot({ path: path.join(__dirname, 'final-result.png'), fullPage: true });
  console.log('Final screenshot saved at ' + new Date().toISOString());

  await browser.close();
})();
