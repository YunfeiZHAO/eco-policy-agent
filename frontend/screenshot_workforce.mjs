import { chromium } from 'playwright';
import { fileURLToPath } from 'url';
import path from 'path';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1400, height: 900 } });

  // First visit home to see the Workforce button
  await page.goto('http://localhost:5173/', { waitUntil: 'networkidle' });
  await page.waitForTimeout(1000);
  await page.screenshot({ path: path.join(__dirname, 'workforce-home.png'), fullPage: true });
  console.log('Home screenshot saved');

  // Now go to workforce page (using test-db-id)
  await page.goto('http://localhost:5173/workforce/test-db-id', { waitUntil: 'networkidle' });
  await page.waitForTimeout(1500);
  await page.screenshot({ path: path.join(__dirname, 'workforce-page.png'), fullPage: true });
  console.log('Workforce page screenshot saved');

  await browser.close();
})();
