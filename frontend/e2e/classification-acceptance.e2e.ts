// Chunk C.8: the classification addendum's acceptance journey (§5), end to end and read-only:
//   Tasks       both categories (Internal, External) are reachable, each showing only its own tasks
//   Engineering Infrastructure and Projects are there; the FTTx Designer's runs are under Projects
//   a project   an engineering project exposes both design methods (Auto, Manual) for one design and its BOQ,
//               Deployment and As-built records
//   old links   /fttx-designer, /projects/:id?tab=designs, /network?mode=design&design= still work
// The detailed journeys are navigation, task-scope, project-collections, project-workspace, design-runs and
// hybrid-recalc; the negatives (task completion changes no design/BOQ; permissions; tenancy) are DB suites.
import { expect, test } from '@playwright/test';
import { API, REF_PROJECT, REF_DESIGN_NAME, apiClient, loginUi } from './helpers';

test.describe.configure({ timeout: 180_000 });

test('Tasks (Internal, External) and Engineering (Infrastructure, Projects → Design, BOQ, Deployment, As-built)', async ({ page }) => {
  const api = await apiClient();
  const designs = (await (await api.get(`${API}/projects/${REF_PROJECT}/designs`)).json()).data as { id: string; name: string }[];
  const design = designs.find(d => d.name === REF_DESIGN_NAME)!;
  await api.dispose();

  await loginUi(page);
  await page.goto('/dashboard');
  const main = page.getByRole('navigation', { name: 'Main' });

  // Tasks: both categories
  await main.getByRole('list', { name: 'Operate' }).getByRole('link', { name: /Tasks/ }).click();
  const section = page.getByRole('combobox', { name: 'Task section' });
  await section.click();
  for (const name of ['Internal tasks', 'External tasks', 'Task projects']) await expect(page.getByRole('option', { name, exact: true })).toBeAttached();
  await page.getByRole('option', { name: 'External tasks', exact: true }).click();
  await expect(page).toHaveURL(/\/tasks\/external$/);
  await expect(page.getByRole('heading', { level: 1, name: 'External tasks' })).toBeAttached();

  // Engineering: Infrastructure and Projects
  const eng = main.getByRole('list', { name: 'Engineering' });
  await eng.getByRole('link', { name: /Infrastructure/ }).click();
  await expect(page).toHaveURL(/\/infrastructure$/);
  await eng.getByRole('link', { name: /Projects/ }).click();
  await expect(page.getByRole('heading', { name: 'Engineering projects' })).toBeVisible();

  // A project: open its design, BOQ, Deployment and As-built
  await page.getByText('REF lifecycle project', { exact: true }).first().click();
  const tabs = page.getByRole('tablist', { name: 'Project workspace' });
  await expect(tabs.getByRole('tab', { name: 'Design' })).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByRole('link', { name: `Open design: ${REF_DESIGN_NAME}` }))
    .toHaveAttribute('href', new RegExp(`design=${design.id}(?:&panel=auto)?$`));
  for (const [tab, region] of [['BOQ', 'BOQ chain'], ['Deployment', 'Deployment'], ['As-built', 'As-built']] as const) {
    await tabs.getByRole('tab', { name: tab }).click();
    await expect(page.getByRole('heading', { level: 2, name: region })).toBeVisible();
  }

  // Old links keep working
  await page.goto('/fttx-designer');
  await expect(page.getByRole('heading', { level: 1, name: 'Design runs' })).toBeVisible();
  await expect(page.getByRole('navigation', { name: 'Breadcrumb' })).toContainText('Projects');
  await page.goto(`/projects/${REF_PROJECT}?tab=designs`);
  await expect(page.getByRole('tablist', { name: 'Project workspace' }).getByRole('tab', { name: 'Design' })).toHaveAttribute('aria-selected', 'true');
  const loaded = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/features`) && r.ok(), { timeout: 60_000 });
  await page.goto(`/network?mode=design&design=${design.id}`);
  await loaded;
  await expect(page.getByRole('toolbar', { name: 'Design tools' })).toBeVisible();
});
