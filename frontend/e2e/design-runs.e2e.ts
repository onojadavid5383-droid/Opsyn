// Chunk C.5 (DC-30, DC-31): the FTTx Designer is folded into Projects. Its runs are "Design runs": each names the
// project and design it belongs to; runs not in a project are listed and offered "Attach to a project…"; a run's page says
// where it belongs; a project's designs say which method made them (Auto design = hybrid, or Manual).
// Real dev stack, read-only: attaching would permanently tie a real run to a design, so it is covered by unit tests.
import { expect, test } from '@playwright/test';
import { API, REF_PROJECT, REF_DESIGN_NAME, apiClient, loginUi } from './helpers';

test.describe.configure({ timeout: 120_000 });

test('design runs name their project; loose runs can be attached; designs show their method', async ({ page }) => {
  const api = await apiClient();
  const runs = (await (await api.get(`${API}/fttx-designer/runs`)).json()) as
    { id: string; name: string | null; status: string; project_id: string | null; project_name: string | null; design_name: string | null }[];
  const designs = (await (await api.get(`${API}/projects/${REF_PROJECT}/designs`)).json()).data as { name: string; method: string }[];
  await api.dispose();
  const linked = runs.find(r => r.project_id);
  const loose = runs.filter(r => !r.project_id);
  expect(designs.find(d => d.name === REF_DESIGN_NAME)?.method).toBe('auto');   // engine-generated, then adjusted

  await loginUi(page);
  await page.goto('/fttx-designer');
  await expect(page.getByRole('heading', { level: 1, name: 'Design runs' })).toBeVisible();
  if (linked) {
    await expect(page.getByRole('link', { name: `${linked.project_name} › ${linked.design_name}` }).first())
      .toHaveAttribute('href', `/projects/${linked.project_id}?tab=design`);
  }
  await page.getByRole('button', { name: `Not in a project (${loose.length})` }).click();
  await expect(page).toHaveURL(/show=unlinked/);
  if (linked) await expect(page.getByRole('link', { name: `${linked.project_name} › ${linked.design_name}` })).toHaveCount(0);
  const attachable = loose.filter(r => r.status === 'completed');
  if (attachable.length) {
    await expect(page.getByRole('button', { name: /^Attach .* to a project$/ })).toHaveCount(attachable.length);
    // The form offers engineering projects only, and can be cancelled without changing anything
    await page.getByRole('button', { name: /^Attach .* to a project$/ }).first().click();
    const form = page.getByRole('form', { name: /^Attach .* to a project$/ });
    await expect(form.getByRole('option', { name: 'REF lifecycle project' })).toBeAttached();
    await expect(form.getByRole('option', { name: 'E2E external task (C.2)' })).toHaveCount(0);
    await form.getByRole('button', { name: 'Cancel' }).click();
    await expect(form).toHaveCount(0);
  }

  // A linked run's page says where it belongs
  if (linked) {
    // wait for the run itself: the first visit compiles the wizard page, which can take longer than an assertion waits
    const run = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/fttx-designer/runs/${linked.id}`) && r.ok(), { timeout: 90_000 });
    await page.goto(`/fttx-designer/${linked.id}`);
    await run;
    await expect(page.getByRole('note')).toContainText(`Part of ${linked.project_name} › ${linked.design_name}`);
  }

  // The project's designs say which method made them
  await page.goto(`/projects/${REF_PROJECT}`);
  const item = page.getByRole('listitem').filter({ has: page.getByRole('link', { name: REF_DESIGN_NAME, exact: true }) });
  // A plain label, not a control
  await expect(item.getByLabel('Design method: Hybrid')).toHaveText('Hybrid');
  await expect(item.getByRole('button', { name: /Hybrid/ })).toHaveCount(0);
});
