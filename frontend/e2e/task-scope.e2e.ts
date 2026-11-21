// Chunk C.2 (classification addendum): Internal and External tasks are both visible under Tasks; each view lists only
// tasks of its stored scope, after a reload too, and "New Task" from a view starts on that scope's form.
// Real dev stack. Two permanent fixture tasks, found by title or created once (an external task auto-creates a project
// and purging the task would leave that project behind, so the fixture is kept, like "REF design B (e2e)").
import { expect, test, type APIRequestContext } from '@playwright/test';
import { API, apiClient, loginUi } from './helpers';

const INTERNAL = 'E2E internal task (C.2)';
const EXTERNAL = 'E2E external task (C.2)';

async function ensureTask(api: APIRequestContext, title: string, scope: 'internal' | 'external') {
  const list = await api.get(`${API}/tasks`, { params: { task_scope: scope, size: 200 } });
  expect(list.ok(), await list.text()).toBeTruthy();
  const items = (await list.json()).data.items as { title: string; is_deleted?: boolean }[];
  if (items.some(t => t.title === title)) return;
  const body: Record<string, unknown> = { title, task_scope: scope, description: 'Fixture for the C.2 scope views' };
  if (scope === 'external') {
    const depts = (await (await api.get(`${API}/departments`)).json()).data as { id: string }[];
    expect(depts.length, 'the tenant needs a department for an external task').toBeGreaterThan(0);
    body.department_id = depts[0].id;
  }
  const res = await api.post(`${API}/tasks`, { data: body });
  expect(res.ok(), `${scope} task: ${res.status()} ${await res.text()}`).toBeTruthy();
}

// Login plus several page loads on a busy dev backend: well past Playwright's 30 s default
test.describe.configure({ timeout: 120_000 });

test('Internal and External views list only their own tasks, after reload too; New Task starts on the view\'s scope', async ({ page }) => {
  const api = await apiClient();
  await ensureTask(api, INTERNAL, 'internal');
  await ensureTask(api, EXTERNAL, 'external');
  await api.dispose();

  await loginUi(page);
  await page.goto('/tasks');
  // Tasks' pages are offered by the "Task section" picker
  const section = page.getByRole('combobox', { name: 'Task section' });
  const go = async (name: string) => {
    const option = page.getByRole('option', { name, exact: true });
    if (!(await option.isVisible())) await section.click();
    await option.click();
  };
  await section.click();
  await expect(page.getByRole('option')).toContainText(['All tasks', 'Internal tasks', 'External tasks']);

  for (const [link, mine, other, form] of [
    ['External tasks', EXTERNAL, INTERNAL, 'New external task'],
    ['Internal tasks', INTERNAL, EXTERNAL, 'New internal task'],
  ] as const) {
    await go(link);
    await expect(page).toHaveURL(link === 'External tasks' ? /\/tasks\/external$/ : /\/tasks\/internal$/);
    await expect(page.getByRole('heading', { name: link })).toBeAttached();
    await expect(page.getByText(mine, { exact: true }).first()).toBeVisible();
    await expect(page.getByText(other, { exact: true })).toHaveCount(0);
    await page.reload();
    // a cold reload of the dev app can take well over 15 s on a loaded host: wait for the page itself first
    await expect(page.getByRole('heading', { name: link })).toBeAttached({ timeout: 60_000 });
    await expect(page.getByText(mine, { exact: true }).first()).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText(other, { exact: true })).toHaveCount(0);

    // "New Task" from this view opens straight on its scope's form (the user can still go back and change it)
    await page.getByRole('button', { name: '+ New Task' }).click();
    const dialog = page.getByRole('dialog', { name: form });
    await expect(dialog).toBeVisible();
    await dialog.getByRole('button', { name: '← Back' }).click();
    await expect(page.getByRole('dialog', { name: 'Create new task' })).toBeVisible();
    await page.keyboard.press('Escape');
    await expect(page.getByRole('dialog')).toHaveCount(0);
  }

  // All tasks keeps both, each labelled with its scope as text
  await go('All tasks');
  await expect(page).toHaveURL(/\/tasks$/);
  await expect(page.getByText(INTERNAL, { exact: true }).first()).toBeVisible();
  await expect(page.getByText(EXTERNAL, { exact: true }).first()).toBeVisible();
  const card = page.getByText(EXTERNAL, { exact: true }).first().locator('xpath=ancestor::div[2]');
  await expect(card.getByText('External', { exact: true })).toBeVisible();
});
