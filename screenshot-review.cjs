const { chromium } = require('playwright');
const path = require('path');

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({
    viewport: { width: 1920, height: 1080 }
  });
  const page = await context.newPage();

  const screenshotDir = path.join(__dirname, '../screenshots');
  
  // Navigate to the app
  await page.goto('http://localhost:5174', { waitUntil: 'networkidle' });
  await page.waitForTimeout(2000);
  
  // Full page - welcome screen (should now have improvements)
  await page.screenshot({ 
    path: path.join(screenshotDir, 'design-review-01-welcome.png'),
    fullPage: true 
  });
  
  // Settings page with tabs
  await page.goto('http://localhost:5174/settings', { waitUntil: 'networkidle' });
  await page.waitForTimeout(1500);
  await page.screenshot({ 
    path: path.join(screenshotDir, 'design-review-02-settings.png'),
    fullPage: true 
  });
  
  // Test dark mode
  const themeToggle = await page.locator('button[aria-label*="theme"], button[class*="theme"]').first();
  if (await themeToggle.isVisible().catch(() => false)) {
    await themeToggle.click();
    await page.waitForTimeout(1000);
    await page.screenshot({ 
      path: path.join(screenshotDir, 'design-review-03-dark-mode.png'),
      fullPage: true 
    });
  }
  
  // Test tab hover states
  const tab = await page.locator('button', { hasText: 'Parsing' }).first();
  if (await tab.isVisible().catch(() => false)) {
    await tab.hover();
    await page.waitForTimeout(500);
    await page.screenshot({ 
      path: path.join(screenshotDir, 'design-review-04-tab-hover.png') 
    });
  }
  
  console.log('Screenshots captured successfully');
  await browser.close();
})();
