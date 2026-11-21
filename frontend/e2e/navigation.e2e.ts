// Chunk C.1 (classification addendum): the sidebar has an Engineering section holding Infrastructure, Projects, BOQs and the
// Product catalogue; the FTTx Designer has no entry of its own any more but is reached through Projects (its routes and
// bookmarks unchanged). Tasks stay under Operate. Real dev stack; read-only.
import { expect, test } from '@playwright/test';
import { loginUi } from './helpers';

// Login plus several page loads on a busy dev backend: well past Playwright's 30 s default
test.describe.configure({ timeout: 120_000 });

test('Engineering holds Infrastructure and Projects; design runs open through Projects; old links still work', async ({ page }) => {
  await loginUi(page);
  await page.goto('/dashboard');
  const main = page.getByRole('navigation', { name: 'Main' });

  const engineering = main.getByRole('list', { name: 'Engineering' });
  await expect(engineering.getByRole('link')).toHaveText([/Infrastructure/, /Projects/, /BOQs/, /Product catalogue/]);
  await expect(main.getByRole('link', { name: /FTTx Designer/ })).toHaveCount(0);
  await expect(main.getByRole('list', { name: 'Operate' }).getByRole('link', { name: /Tasks/ })).toBeVisible();

  // Projects, then its design runs (the former FTTx Designer), from the section menu
  await engineering.getByRole('link', { name: /Projects/ }).click();
  await expect(page).toHaveURL(/\/projects$/);
  const projectPages = page.getByRole('navigation', { name: 'Projects', exact: true });
  await projectPages.getByRole('link', { name: 'Design runs' }).click();
  await expect(page).toHaveURL(/\/fttx-designer$/);
  await expect(page.getByRole('heading', { name: 'Design runs', level: 1 })).toBeVisible();
  await expect(main.getByRole('link', { name: /Projects/ })).toHaveAttribute('aria-current', 'page');

  // A bookmarked old route resolves under Engineering › Projects
  await page.goto('/fttx-designer');
  const crumbs = page.getByRole('navigation', { name: 'Breadcrumb' });
  await expect(crumbs).toContainText('Projects');
  await expect(crumbs).toContainText('Design runs');
  await expect(page.getByRole('heading', { name: 'Design runs', level: 1 })).toBeVisible();

  // The other Engineering entries still open their pages
  for (const [name, url] of [[/Infrastructure/, /\/infrastructure$/], [/BOQs/, /\/boqs$/], [/Product catalogue/, /\/catalogue$/]] as const) {
    await main.getByRole('list', { name: 'Engineering' }).getByRole('link', { name }).click();
    await expect(page).toHaveURL(url);
  }
});
