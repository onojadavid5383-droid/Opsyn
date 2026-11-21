// Chunk C.4 (classification addendum): an engineering project's workspace. It opens on Design; it has Design, BOQ,
// Deployment and As-built tabs (plus Timeline and Stage comments); old "?tab=designs" links still land on Design.
// From Design, a design opens in its workflow or on its BOQ. BOQ lists the project's
// chain; Deployment lists each design's construction state; As-built says honestly that it isn't available yet.
// Real dev stack, read-only (reference project and its designs).
import { expect, test } from '@playwright/test';
import { API, REF_PROJECT, REF_DESIGN_NAME, apiClient, loginUi } from './helpers';

// Map visits on a busy dev backend can exceed Playwright's 30 s default.
test.describe.configure({ timeout: 180_000 });

/** Leave a map visit only once the design has loaded: abandoned design requests keep the dev backend busy */
const designLoaded = (page: import('@playwright/test').Page, id: string) =>
  page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${id}/features`) && r.ok(), { timeout: 60_000 });

test('an engineering project opens on Design and exposes its map, BOQ chain, deployment and as-built', async ({ page }) => {
  const api = await apiClient();
  const designs = (await (await api.get(`${API}/projects/${REF_PROJECT}/designs`)).json()).data as { id: string; name: string }[];
  const refDesign = designs.find(d => d.name === REF_DESIGN_NAME)!;
  expect(refDesign, 'reference design').toBeTruthy();
  const boqs = (await (await api.get(`${API}/boqs`, { params: { project_id: REF_PROJECT } })).json()).data as { boq_number: string }[];
  await api.dispose();

  await loginUi(page);
  await page.goto(`/projects/${REF_PROJECT}`);
  const tabs = page.getByRole('tablist', { name: 'Project workspace' });
  await expect(tabs.getByRole('tab')).toHaveText(['Design', 'BOQ', 'Deployment', 'As-built', 'Timeline', 'Stage comments']);
  await expect(tabs.getByRole('tab', { name: 'Design' })).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByRole('heading', { name: 'Network designs' })).toBeVisible();

  // BOQ: the project's chain (master first)
  await tabs.getByRole('tab', { name: 'BOQ' }).click();
  await expect(page).toHaveURL(/tab=boq/);
  const chain = page.getByRole('table', { name: 'Project BOQs' });
  if (boqs.length) {
    await expect(chain.getByRole('row')).toHaveCount(boqs.length + 1);
    await expect(chain.getByRole('row').nth(1)).toContainText(/-MBOQ-\d{4}/);
    await expect(chain.getByRole('row').nth(1)).toContainText('Master');
  } else {
    await expect(page.getByText('No BOQ has been submitted for this project yet.')).toBeVisible();
  }

  // Deployment: one row per design
  await tabs.getByRole('tab', { name: 'Deployment' }).click();
  const dep = page.getByRole('table', { name: 'Deployment by design' });
  await expect(dep.getByRole('row')).toHaveCount(designs.length + 1);
  await expect(dep.getByRole('row', { name: new RegExp(REF_DESIGN_NAME) })).toBeVisible();

  // As-built: honest about not being available yet
  await tabs.getByRole('tab', { name: 'As-built' }).click();
  await expect(page.getByText('Accepted as-built revisions and their child BOQs.', { exact: false })).toBeVisible();

  // Timeline stays reachable (and doesn't bounce back to Design)
  await tabs.getByRole('tab', { name: 'Timeline' }).click();
  await expect(tabs.getByRole('tab', { name: 'Timeline' })).toHaveAttribute('aria-selected', 'true');

  // An old bookmark (?tab=designs) lands on Design
  await page.goto(`/projects/${REF_PROJECT}?tab=designs`);
  await expect(page.getByRole('tablist', { name: 'Project workspace' }).getByRole('tab', { name: 'Design' })).toHaveAttribute('aria-selected', 'true');

  const loaded = designLoaded(page, refDesign.id);
  await page.getByRole('link', { name: `Open design: ${REF_DESIGN_NAME}` }).click();
  await expect(page).toHaveURL(new RegExp(`/network\\?mode=design&design=${refDesign.id}`));
  await expect(page.getByRole('toolbar', { name: 'Design tools' })).toBeVisible({ timeout: 30_000 });
  await loaded;

  // BOQ link: the design's own bill of quantities
  await page.goto(`/projects/${REF_PROJECT}`);
  await page.getByRole('link', { name: `BOQ: ${REF_DESIGN_NAME}` }).click();
  await expect(page.getByRole('complementary', { name: 'Bill of quantities' })).toBeVisible({ timeout: 30_000 });
});
