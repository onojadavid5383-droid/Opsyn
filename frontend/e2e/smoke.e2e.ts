import { expect, test } from '@playwright/test';

// Harness smoke check: proves the browser drives the real frontend and that a
// form submission reaches the real backend. Uses an account that cannot exist.
test('unauthenticated user is sent to login and a rejected sign-in stays there', async ({ page }) => {
  const consoleErrors: string[] = [];
  page.on('console', (msg) => { if (msg.type() === 'error') consoleErrors.push(msg.text()); });

  await page.goto('/');
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole('heading', { name: 'Sign in to Opsyn' })).toBeVisible();

  await page.getByLabel('Email Address').fill('playwright-smoke@example.invalid');
  await page.getByLabel('Password').fill('not-a-real-password');

  const loginResponse = page.waitForResponse((r) => r.url().includes('/auth/login') && r.request().method() === 'POST');
  await page.getByRole('button', { name: 'Sign In to Opsyn' }).click();
  const response = await loginResponse;

  expect(response.status()).toBeGreaterThanOrEqual(400);
  expect(response.status()).toBeLessThan(500);
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole('button', { name: 'Sign In to Opsyn' })).toBeEnabled();
  expect(await page.evaluate(() => localStorage.length === 0 || !JSON.stringify(localStorage).includes('access_token'))).toBe(true);

  test.info().annotations.push({ type: 'console-errors', description: JSON.stringify(consoleErrors) });
});
