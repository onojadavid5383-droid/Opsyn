// Chunk 5.5 (DC-44..46): a maintenance work item (a ticket) changes live plant only through a controlled change set,
// approved by someone else and published like a handover, keeping provenance -- in the browser.
//   - a live FAT and a ticket are made by API; a direct status edit of the FAT is refused (DC-45)
//   - the engineer proposes a fault on the FAT in the UI, from the ticket (a new change set), and submits it; their
//     own approval is refused and said in words (DC-46)
//   - the inspector account approves (API); the engineer publishes in the UI
//   - after a reload the FAT is faulty, and its timeline says "Changed by maintenance ticket …", approved by whom
// The complete rules run against PostGIS in backend/tests/integration/test_change_sets_db.py.
import { expect, test, type APIRequestContext, type Page } from '@playwright/test';
import { API, apiClient, loginUi } from './helpers';

test.describe.configure({ timeout: 240_000 });
const RUN = Date.now().toString(36).toUpperCase();

async function data<T>(res: Awaited<ReturnType<APIRequestContext['get']>>): Promise<T> {
  expect(res.ok(), `${res.url()}: ${res.status()} ${await res.text()}`).toBeTruthy();
  return (await res.json()).data as T;
}

async function openFromSearch(page: Page, code: string) {
  await page.getByRole('button', { name: 'Open asset search' }).click();
  await page.getByRole('combobox', { name: 'Find an asset' }).fill(code);
  await page.getByRole('listbox', { name: 'Matching assets' }).getByRole('option', { name: new RegExp(code) }).click();
  await page.getByRole('button', { name: 'Show details' }).click();
  const details = page.getByRole('complementary', { name: 'Asset details' });
  await expect(details.getByRole('heading', { name: code })).toBeVisible({ timeout: 30_000 });
  return details;
}

test('a fault is proposed from a ticket, approved by someone else and published, with provenance', async ({ page }) => {
  const api = await apiClient();
  const inspector = await apiClient('inspector');
  const fat = await data<{ id: string; asset_code: string }>(await api.post(`${API}/network/assets`, { data: {
    asset_type: 'FAT', lifecycle_status: 'ACTIVE', capacity: 8, name: `Maintenance E2E ${RUN}`,
    geometry: { type: 'Point', coordinates: [3.4232 + (parseInt(RUN.slice(-3), 36) % 50) * 0.00002, 6.4441] } } }));
  const task = await data<{ id: string; ticket_number: string }>(await api.post(`${API}/tasks`, { data: { title: `Fault on ${fat.asset_code} ${RUN}` } }));

  // ── DC-45: the plant itself isn't edited directly
  const direct = await api.patch(`${API}/network/assets/${fat.id}`, { data: { lifecycle_status: 'FAULTY' } });
  expect(direct.status()).toBe(409);
  expect((await direct.json()).detail).toContain('maintenance change set on a ticket');

  // ── Propose the fault in the UI, from the ticket; submit; the author's own approval is refused
  await loginUi(page);
  await page.goto('/network');
  let details = await openFromSearch(page, fat.asset_code);
  await details.getByRole('tab', { name: 'Maintenance' }).click();
  const maint = details.getByRole('region', { name: 'Maintenance' });
  await maint.getByRole('button', { name: 'Propose a change' }).click();
  const form = details.getByRole('form', { name: 'Propose a change' });
  await form.getByLabel('Ticket number').fill(task.ticket_number);
  await form.getByLabel('Title').fill(`Water ingress ${RUN}`);
  await expect(form.getByLabel('Change', { exact: true })).toHaveValue('0');                       // "Faulty (a fault)" first for a live FAT
  await form.getByLabel('Reason').fill('Water in the box after the storm');
  await form.getByRole('button', { name: 'Add to the change set' }).click();
  const setLink = maint.getByRole('button', { name: `${task.ticket_number}: Water ingress ${RUN}` });
  await expect(setLink).toBeVisible({ timeout: 30_000 });
  await setLink.click();
  const view = details.getByRole('region', { name: `Change set Water ingress ${RUN}` });
  await expect(view.getByRole('list', { name: 'Changes in this set' })).toContainText(`${fat.asset_code}: faulty — Water in the box after the storm`);
  await view.getByRole('button', { name: 'Submit for approval' }).click();
  await expect(view).toContainText('Waiting for approval', { timeout: 30_000 });
  await view.getByRole('button', { name: 'Approve' }).click();
  await expect(view.getByRole('alert')).toContainText('someone else has to approve or reject it');

  // ── Someone else approves (API); the engineer publishes in the UI
  const sets = await data<{ id: string; title: string }[]>(await api.get(`${API}/network/change-sets`, { params: { record_id: fat.id } }));
  const setId = sets.find(x => x.title === `Water ingress ${RUN}`)!.id;
  await data(await inspector.post(`${API}/network/change-sets/${setId}/decide`, { data: { decision: 'APPROVE', note: 'Photos checked' } }));
  await page.reload();
  details = await openFromSearch(page, fat.asset_code);
  await details.getByRole('tab', { name: 'Maintenance' }).click();
  await details.getByRole('region', { name: 'Maintenance' }).getByRole('button', { name: `${task.ticket_number}: Water ingress ${RUN}` }).click();
  const approved = details.getByRole('region', { name: `Change set Water ingress ${RUN}` });
  await expect(approved).toContainText('Approved, not published');
  const published = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/network/change-sets/${setId}/publish`));
  await approved.getByRole('button', { name: 'Publish to the live network' }).click();
  expect((await published).status()).toBe(200);
  await expect(approved).toContainText('Published', { timeout: 30_000 });

  // ── After a reload: faulty, and the timeline names the ticket and who approved
  await page.reload();
  details = await openFromSearch(page, fat.asset_code);
  // The status badge, not the port table's "Faulty" filter button (virtual cabinet inspector)
  await expect(details.locator('[data-state="FAULTY"]').first()).toHaveText('Faulty', { timeout: 30_000 });
  await details.getByRole('tab', { name: 'Details', exact: true }).click();
  await details.getByRole('tab', { name: 'Timeline' }).click();
  const life = details.getByRole('list', { name: 'Life of this record, oldest first' });
  const step = life.getByRole('listitem').filter({ hasText: `Changed by maintenance ticket ${task.ticket_number}` });
  await expect(step).toContainText('status FAULTY');
  await expect(step).toContainText('Water in the box after the storm');
  await expect(step).toContainText('approved by');
  await step.scrollIntoViewIfNeeded();
  await page.screenshot({ path: 'e2e/.artifacts/maintenance.png' });
});
