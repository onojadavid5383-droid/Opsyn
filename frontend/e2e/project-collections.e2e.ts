// Chunk C.3 (classification addendum, DC-28): Engineering › Projects lists engineering projects (engineering types or
// any project with a design); Tasks › Task projects lists the rest. A task project opened from there leads back to it.
// Real dev stack. Uses the reference project (type "internal" but it has designs, so it is engineering) and the C.2
// external-task fixture, whose auto-generated project is a task project; creates nothing else.
import { expect, test } from '@playwright/test';
import { API, REF_PROJECT, apiClient, loginUi } from './helpers';

const EXTERNAL = 'E2E external task (C.2)';

// Login plus several page loads on a busy dev backend: well past Playwright's 30 s default
test.describe.configure({ timeout: 120_000 });

test('engineering and task projects are listed apart; a task project leads back to Task projects', async ({ page }) => {
  const api = await apiClient();
  const tasks = (await (await api.get(`${API}/tasks`, { params: { task_scope: 'external', size: 200 } })).json()).data.items as { title: string }[];
  if (!tasks.some(t => t.title === EXTERNAL)) {                       // the C.2 fixture, created once
    const depts = (await (await api.get(`${API}/departments`)).json()).data as { id: string }[];
    const res = await api.post(`${API}/tasks`, { data: { title: EXTERNAL, task_scope: 'external', department_id: depts[0].id,
                                                        description: 'Fixture for the C.2 scope views' } });
    expect(res.ok(), await res.text()).toBeTruthy();
  }
  const ref = (await (await api.get(`${API}/projects/${REF_PROJECT}`)).json()).data as { name: string; project_type: string; engineering: boolean };
  expect(ref.project_type).toBe('internal');
  expect(ref.engineering).toBe(true);                                  // it owns designs
  await api.dispose();

  await loginUi(page);
  const main = page.getByRole('navigation', { name: 'Main' });
  await main.getByRole('list', { name: 'Engineering' }).getByRole('link', { name: /Projects/ }).click();
  await expect(page).toHaveURL(/\/projects$/);
  await expect(page.getByRole('heading', { name: 'Engineering projects' })).toBeVisible();
  await expect(page.getByText(ref.name, { exact: true }).first()).toBeVisible();
  await expect(page.getByText(EXTERNAL, { exact: true })).toHaveCount(0);
  await expect(page.getByRole('button', { name: /New engineering project/ })).toBeVisible();

  // Tasks › Task projects
  await page.goto('/tasks/projects');
  await expect(page.getByRole('heading', { name: 'Task projects' })).toBeVisible();
  await expect(page.getByText(EXTERNAL, { exact: true }).first()).toBeVisible();
  await expect(page.getByText(ref.name, { exact: true })).toHaveCount(0);
  await expect(page.getByRole('navigation', { name: 'Breadcrumb' })).toContainText('Task projects');

  // Open it: it stays in the Tasks context (URL and breadcrumb), and the breadcrumb leads back to Task projects
  await page.getByText(EXTERNAL, { exact: true }).first().click();
  await expect(page).toHaveURL(/\/tasks\/projects\/[0-9a-f-]{36}\/pipeline$/);
  const id = new URL(page.url()).pathname.split('/')[3];
  const crumbs = page.getByRole('navigation', { name: 'Breadcrumb' });
  await expect(crumbs).toContainText('Task projects');
  await crumbs.getByRole('link', { name: 'Task projects' }).click();
  await expect(page).toHaveURL(/\/tasks\/projects$/);

  // The detail page's back link follows the project's collection too
  // ...after its activity feed has loaded: the feed is a page ({items, …}), and reading it as a list crashed the page
  const feed = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/projects/${id}/timeline`) && r.request().method() === 'GET' && r.ok());
  await page.goto(`/tasks/projects/${id}`);
  await feed;
  await expect(page.getByText('No activity yet')).toBeVisible();
  await expect(page.getByText("This page couldn't be displayed")).toHaveCount(0);
  await page.getByRole('button', { name: '← Task projects' }).click();
  await expect(page).toHaveURL(/\/tasks\/projects$/);
});
