import { expect, test } from '@playwright/test';
import { loginUi } from './helpers';

const screens = [
  { link: 'Assigned work', heading: 'Field collection', endpoint: 'work-items', retry: 'Try again' },
  { link: 'Connections', heading: 'Collection connections', endpoint: 'connections', retry: 'Try again' },
  { link: 'Form publications', heading: 'Collection form publications', endpoint: 'publications', retry: 'Try again' },
  { link: 'Assignments', heading: 'Collection assignments', endpoint: 'issued-assignments', retry: 'Refresh access' },
  { link: 'Collector setup', heading: 'Collector setup', endpoint: 'issuance-options/designs', retry: 'Refresh access' },
  { link: 'My ODK setup', heading: 'My ODK setup', endpoint: 'me/collector-identities', retry: 'Try again' },
];

test('unconfigured Field collection explains setup on all six screens', async ({ page }) => {
  test.setTimeout(90_000);
  await loginUi(page);
  for (const { link, heading, endpoint, retry } of screens) {
    await test.step(link, async () => {
      const response = () => page.waitForResponse(r =>
        new URL(r.url()).pathname.endsWith('/field-collection/' + endpoint) && r.request().method() === 'GET');
      const initial = response();
      if (link === 'Assigned work') await page.goto('/field-collection');
      else await page.getByRole('link', { name: link, exact: true }).first().click();
      expect((await initial).status()).toBe(503);
      await expect(page.getByRole('heading', { name: heading, exact: true, level: 1 })).toBeVisible();
      await expect(page.getByText('Field collection is unavailable. Ask your administrator to configure the integration.', { exact: true })).toBeVisible();
      await expect(page.getByText('Not Found', { exact: true })).toHaveCount(0);
      await expect(page.getByText('Connection administration requires permission from your administrator.')).toHaveCount(0);

      const retried = response();
      await page.getByRole('button', { name: retry, exact: true }).click();
      expect((await retried).status()).toBe(503);
    });
  }
});

