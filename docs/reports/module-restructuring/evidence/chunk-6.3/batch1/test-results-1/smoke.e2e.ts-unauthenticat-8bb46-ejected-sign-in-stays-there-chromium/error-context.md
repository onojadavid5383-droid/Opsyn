# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: smoke.e2e.ts >> unauthenticated user is sent to login and a rejected sign-in stays there
- Location: e2e\smoke.e2e.ts:5:1

# Error details

```
Error: page.goto: net::ERR_CONNECTION_REFUSED at http://localhost:4173/
Call log:
  - navigating to "http://localhost:4173/", waiting until "load"

```

# Test source

```ts
  1  | import { expect, test } from '@playwright/test';
  2  | 
  3  | // Harness smoke check: proves the browser drives the real frontend and that a
  4  | // form submission reaches the real backend. Uses an account that cannot exist.
  5  | test('unauthenticated user is sent to login and a rejected sign-in stays there', async ({ page }) => {
  6  |   const consoleErrors: string[] = [];
  7  |   page.on('console', (msg) => { if (msg.type() === 'error') consoleErrors.push(msg.text()); });
  8  | 
> 9  |   await page.goto('/');
     |              ^ Error: page.goto: net::ERR_CONNECTION_REFUSED at http://localhost:4173/
  10 |   await expect(page).toHaveURL(/\/login$/);
  11 |   await expect(page.getByRole('heading', { name: 'Sign in to Opsyn' })).toBeVisible();
  12 | 
  13 |   await page.getByLabel('Email Address').fill('playwright-smoke@example.invalid');
  14 |   await page.getByLabel('Password').fill('not-a-real-password');
  15 | 
  16 |   const loginResponse = page.waitForResponse((r) => r.url().includes('/auth/login') && r.request().method() === 'POST');
  17 |   await page.getByRole('button', { name: 'Sign In to Opsyn' }).click();
  18 |   const response = await loginResponse;
  19 | 
  20 |   expect(response.status()).toBeGreaterThanOrEqual(400);
  21 |   expect(response.status()).toBeLessThan(500);
  22 |   await expect(page).toHaveURL(/\/login$/);
  23 |   await expect(page.getByRole('button', { name: 'Sign In to Opsyn' })).toBeEnabled();
  24 |   expect(await page.evaluate(() => localStorage.length === 0 || !JSON.stringify(localStorage).includes('access_token'))).toBe(true);
  25 | 
  26 |   test.info().annotations.push({ type: 'console-errors', description: JSON.stringify(consoleErrors) });
  27 | });
  28 | 
```