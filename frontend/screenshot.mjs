import { chromium } from 'playwright';
import { fileURLToPath } from 'url';
import path from 'path';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1400, height: 900 } });

  await page.goto('http://localhost:5173/workflow/test-db-id', { waitUntil: 'networkidle' });
  await page.waitForTimeout(1500); // let Vue render

  const outPath = path.join(__dirname, 'workflow-screenshot.png');
  await page.screenshot({ path: outPath, fullPage: true });
  console.log(`Screenshot saved to ${outPath}`);

  await browser.close();
})();
