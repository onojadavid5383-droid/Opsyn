# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: maintenance.e2e.ts >> a fault is proposed from a ticket, approved by someone else and published, with provenance
- Location: e2e\maintenance.e2e.ts:29:1

# Error details

```
Error: http://localhost:8000/api/v1/network/assets: 500 {"success":false,"detail":"Internal server error."}

expect(received).toBeTruthy()

Received: false
```

# Test source

```ts
  1  | // Chunk 5.5 (DC-44..46): a maintenance work item (a ticket) changes live plant only through a controlled change set,
  2  | // approved by someone else and published like a handover, keeping provenance -- in the browser.
  3  | //   - a live FAT and a ticket are made by API; a direct status edit of the FAT is refused (DC-45)
  4  | //   - the engineer proposes a fault on the FAT in the UI, from the ticket (a new change set), and submits it; their
  5  | //     own approval is refused and said in words (DC-46)
  6  | //   - the inspector account approves (API); the engineer publishes in the UI
  7  | //   - after a reload the FAT is faulty, and its timeline says "Changed by maintenance ticket …", approved by whom
  8  | // The complete rules run against PostGIS in backend/tests/integration/test_change_sets_db.py.
  9  | import { expect, test, type APIRequestContext, type Page } from '@playwright/test';
  10 | import { API, apiClient, loginUi } from './helpers';
  11 | 
  12 | test.describe.configure({ timeout: 240_000 });
  13 | const RUN = Date.now().toString(36).toUpperCase();
  14 | 
  15 | async function data<T>(res: Awaited<ReturnType<APIRequestContext['get']>>): Promise<T> {
> 16 |   expect(res.ok(), `${res.url()}: ${res.status()} ${await res.text()}`).toBeTruthy();
     |                                                                         ^ Error: http://localhost:8000/api/v1/network/assets: 500 {"success":false,"detail":"Internal server error."}
  17 |   return (await res.json()).data as T;
  18 | }
  19 | 
  20 | async function openFromSearch(page: Page, code: string) {
  21 |   await page.getByRole('combobox', { name: 'Find an asset' }).fill(code);
  22 |   await page.getByRole('listbox', { name: 'Matching assets' }).getByRole('option', { name: new RegExp(code) }).click();
  23 |   await page.getByRole('button', { name: 'Show details' }).click();
  24 |   const details = page.getByRole('complementary', { name: 'Asset details' });
  25 |   await expect(details.getByRole('heading', { name: code })).toBeVisible({ timeout: 30_000 });
  26 |   return details;
  27 | }
  28 | 
  29 | test('a fault is proposed from a ticket, approved by someone else and published, with provenance', async ({ page }) => {
  30 |   const api = await apiClient();
  31 |   const inspector = await apiClient('inspector');
  32 |   const fat = await data<{ id: string; asset_code: string }>(await api.post(`${API}/network/assets`, { data: {
  33 |     asset_type: 'FAT', lifecycle_status: 'ACTIVE', capacity: 8, name: `Maintenance E2E ${RUN}`,
  34 |     geometry: { type: 'Point', coordinates: [3.4232 + (parseInt(RUN.slice(-3), 36) % 50) * 0.00002, 6.4441] } } }));
  35 |   const task = await data<{ id: string; ticket_number: string }>(await api.post(`${API}/tasks`, { data: { title: `Fault on ${fat.asset_code} ${RUN}` } }));
  36 | 
  37 |   // ── DC-45: the plant itself isn't edited directly
  38 |   const direct = await api.patch(`${API}/network/assets/${fat.id}`, { data: { lifecycle_status: 'FAULTY' } });
  39 |   expect(direct.status()).toBe(409);
  40 |   expect((await direct.json()).detail).toContain('maintenance change set on a ticket');
  41 | 
  42 |   // ── Propose the fault in the UI, from the ticket; submit; the author's own approval is refused
  43 |   await loginUi(page);
  44 |   await page.goto('/network');
  45 |   let details = await openFromSearch(page, fat.asset_code);
  46 |   await details.getByRole('tab', { name: 'Maintenance' }).click();
  47 |   const maint = details.getByRole('region', { name: 'Maintenance' });
  48 |   await maint.getByRole('button', { name: 'Propose a change' }).click();
  49 |   const form = details.getByRole('form', { name: 'Propose a change' });
  50 |   await form.getByLabel('Ticket number').fill(task.ticket_number);
  51 |   await form.getByLabel('Title').fill(`Water ingress ${RUN}`);
  52 |   await expect(form.getByLabel('Change', { exact: true })).toHaveValue('0');                       // "Faulty (a fault)" first for a live FAT
  53 |   await form.getByLabel('Reason').fill('Water in the box after the storm');
  54 |   await form.getByRole('button', { name: 'Add to the change set' }).click();
  55 |   const setLink = maint.getByRole('button', { name: `${task.ticket_number}: Water ingress ${RUN}` });
  56 |   await expect(setLink).toBeVisible({ timeout: 30_000 });
  57 |   await setLink.click();
  58 |   const view = details.getByRole('region', { name: `Change set Water ingress ${RUN}` });
  59 |   await expect(view.getByRole('list', { name: 'Changes in this set' })).toContainText(`${fat.asset_code}: faulty — Water in the box after the storm`);
  60 |   await view.getByRole('button', { name: 'Submit for approval' }).click();
  61 |   await expect(view).toContainText('Waiting for approval', { timeout: 30_000 });
  62 |   await view.getByRole('button', { name: 'Approve' }).click();
  63 |   await expect(view.getByRole('alert')).toContainText('someone else has to approve or reject it');
  64 | 
  65 |   // ── Someone else approves (API); the engineer publishes in the UI
  66 |   const sets = await data<{ id: string; title: string }[]>(await api.get(`${API}/network/change-sets`, { params: { record_id: fat.id } }));
  67 |   const setId = sets.find(x => x.title === `Water ingress ${RUN}`)!.id;
  68 |   await data(await inspector.post(`${API}/network/change-sets/${setId}/decide`, { data: { decision: 'APPROVE', note: 'Photos checked' } }));
  69 |   await page.reload();
  70 |   details = await openFromSearch(page, fat.asset_code);
  71 |   await details.getByRole('tab', { name: 'Maintenance' }).click();
  72 |   await details.getByRole('region', { name: 'Maintenance' }).getByRole('button', { name: `${task.ticket_number}: Water ingress ${RUN}` }).click();
  73 |   const approved = details.getByRole('region', { name: `Change set Water ingress ${RUN}` });
  74 |   await expect(approved).toContainText('Approved, not published');
  75 |   const published = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/network/change-sets/${setId}/publish`));
  76 |   await approved.getByRole('button', { name: 'Publish to the live network' }).click();
  77 |   expect((await published).status()).toBe(200);
  78 |   await expect(approved).toContainText('Published', { timeout: 30_000 });
  79 | 
  80 |   // ── After a reload: faulty, and the timeline names the ticket and who approved
  81 |   await page.reload();
  82 |   details = await openFromSearch(page, fat.asset_code);
  83 |   await expect(details.getByText('Faulty', { exact: true })).toContainText('Faulty', { timeout: 30_000 });
  84 |   await details.getByRole('tab', { name: 'Details', exact: true }).click();
  85 |   await details.getByRole('tab', { name: 'Timeline' }).click();
  86 |   const life = details.getByRole('list', { name: 'Life of this record, oldest first' });
  87 |   const step = life.getByRole('listitem').filter({ hasText: `Changed by maintenance ticket ${task.ticket_number}` });
  88 |   await expect(step).toContainText('status FAULTY');
  89 |   await expect(step).toContainText('Water in the box after the storm');
  90 |   await expect(step).toContainText('approved by');
  91 |   await step.scrollIntoViewIfNeeded();
  92 |   await page.screenshot({ path: 'e2e/.artifacts/maintenance.png' });
  93 | });
  94 | 
```