import { chromium } from 'playwright';
import { fileURLToPath } from 'url';
import path from 'path';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1400, height: 900 } });

  // Go to workforce page with database that has documents (42b5e68b)
  await page.goto('http://localhost:5173/workforce/42b5e68b', { waitUntil: 'networkidle' });
  await page.waitForTimeout(1000);

  // Type a query
  const textarea = page.locator('textarea');
  await textarea.fill('What are the requirements for digital trade agreements?');
  await page.waitForTimeout(500);

  // Click Run Workforce
  await page.click('text=Run Workforce');
  console.log('Started workforce run...');

  // Take initial screenshot
  await page.waitForTimeout(2000);
  await page.screenshot({ path: path.join(__dirname, 'workforce-42b-start.png'), fullPage: true });

  // Wait for completion (Workforce might take 60-90s with mimo)
  console.log('Waiting for completion...');
  await page.waitForTimeout(120000);
  await page.screenshot({ path: path.join(__dirname, 'workforce-42b-result.png'), fullPage: true });
  console.log('Final screenshot saved');

  await browser.close();
})();
