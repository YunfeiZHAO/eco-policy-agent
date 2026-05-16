import { chromium } from 'playwright';
import { fileURLToPath } from 'url';
import path from 'path';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1400, height: 900 } });

  // Go to workforce page with real database ID
  await page.goto('http://localhost:5173/workforce/00a3604e', { waitUntil: 'networkidle' });
  await page.waitForTimeout(1000);

  // Type a query
  const textarea = page.locator('textarea');
  await textarea.fill('What are the requirements for digital trade agreements?');
  await page.waitForTimeout(500);

  // Click Run Workforce
  await page.click('text=Run Workforce');
  console.log('Started workforce run...');

  // Take screenshot immediately after clicking
  await page.waitForTimeout(2000);
  await page.screenshot({ path: path.join(__dirname, 'workforce-started.png'), fullPage: true });
  console.log('Started screenshot saved');

  // Wait for completion (Workforce might take 60-90s with mimo)
  await page.waitForTimeout(90000);
  await page.screenshot({ path: path.join(__dirname, 'workforce-result.png'), fullPage: true });
  console.log('Final screenshot saved');

  await browser.close();
})();
