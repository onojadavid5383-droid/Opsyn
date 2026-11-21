# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: containment.e2e.ts >> a duct, the cable in it and a box on its pole are recorded explicitly and can be changed on live plant
- Location: e2e\containment.e2e.ts:36:1

# Error details

```
Error: http://localhost:8000/api/v1/designs/ca34e767-2c79-41b5-a34d-bea86ecaf22b/promote?package=1c569271-6067-44ff-a7ed-15a5b9e7f19d: 500 {"success":false,"detail":"Internal server error."}

expect(received).toBeTruthy()

Received: false
```

# Test source

```ts
  1   | // Chunk 5.2 (DC-43): containment and support are recorded, never inferred -- in the browser, on plant in service.
  2   | // A design (API, as the other journeys enter bulk data) has two manholes, a duct between them, a pole, and an FDT fed
  3   | // from the live closure REF-CLO-01 feeding a FAT; the FDT-FAT cable runs in the duct's sub-duct 1 and the FAT is mounted
  4   | // on the pole. It is released, built, accepted and handed over. Then, in the UI on the live map:
  5   | //   - the FAT's details say what it is mounted on; the pole's say what it carries
  6   | //   - a manhole lists the duct that ends at it; the duct lists the cable in it; the cable lists its duct, in order
  7   | //   - the cable is recorded in sub-duct 2 instead, and the FAT unmounted then mounted again, read back after a reload,
  8   | //     and the cable's timeline shows the change with who made it
  9   | // The complete rules run against PostGIS in backend/tests/integration/test_containment_db.py and
  10  | // test_containment_lifecycle_db.py.
  11  | import { expect, test, type APIRequestContext, type Page } from '@playwright/test';
  12  | import { createHash } from 'node:crypto';
  13  | import type { DeploymentProgress } from '../shared-types';
  14  | import { API, apiClient, loginUi, passFinalInspection } from './helpers';
  15  | 
  16  | test.describe.configure({ timeout: 420_000 });
  17  | const PROJECT = 'E2E containment';
  18  | const RUN = Date.now().toString(36).toUpperCase();
  19  | 
  20  | async function data<T>(res: Awaited<ReturnType<APIRequestContext['get']>>): Promise<T> {
> 21  |   expect(res.ok(), `${res.url()}: ${res.status()} ${await res.text()}`).toBeTruthy();
      |                                                                         ^ Error: http://localhost:8000/api/v1/designs/ca34e767-2c79-41b5-a34d-bea86ecaf22b/promote?package=1c569271-6067-44ff-a7ed-15a5b9e7f19d: 500 {"success":false,"detail":"Internal server error."}
  22  |   return (await res.json()).data as T;
  23  | }
  24  | 
  25  | async function openFromSearch(page: Page, code: string) {
  26  |   await page.getByRole('combobox', { name: 'Find an asset' }).fill(code);
  27  |   const details = page.getByRole('complementary', { name: 'Asset details' });
  28  |   const inspectorOpen = await page.getByRole('complementary', { name: /^(Asset|Cable|Duct) details$/ }).isVisible();
  29  |   await page.getByRole('listbox', { name: 'Matching assets' }).getByRole('option', { name: new RegExp(code) }).click();
  30  |   // An open inspector follows the new selection (no popup under it, U37); otherwise the popup opens it
  31  |   if (!inspectorOpen) await page.getByRole('button', { name: 'Show details' }).click();
  32  |   await expect(details.getByRole('heading', { name: code })).toBeVisible({ timeout: 30_000 });
  33  |   return details;
  34  | }
  35  | 
  36  | test('a duct, the cable in it and a box on its pole are recorded explicitly and can be changed on live plant', async ({ page }) => {
  37  |   const api = await apiClient();
  38  |   const inspector = await apiClient('inspector');
  39  |   const hits = await data<{ id: string; asset_code: string }[]>(await api.get(`${API}/network/search`, { params: { q: 'REF-CLO-01', field: 'code' } }));
  40  |   const closure = hits.find(h => h.asset_code === 'REF-CLO-01')!.id;
  41  |   const projects = await data<{ items: { id: string; name: string }[] }>(await api.get(`${API}/projects`, { params: { category: 'engineering' } }));
  42  |   const projectId = projects.items.find(p => p.name === PROJECT)?.id
  43  |     ?? (await data<{ id: string }>(await api.post(`${API}/projects`, { data: { name: PROJECT, project_type: 'infrastructure' } }))).id;
  44  |   const design = await data<{ id: string }>(await api.post(`${API}/projects/${projectId}/designs`, { data: { name: `Containment ${RUN}` } }));
  45  |   const base = `${API}/designs/${design.id}`;
  46  |   type Op = { operation: { asset_id: string; asset_code: string; duct_id: string; cable_id: string } };
  47  |   const op = (b: Record<string, unknown>) => api.post(`${base}/operations`, { data: b }).then(r => data<Op>(r)).then(r => r.operation);
  48  |   const [x, y] = [3.4206, 6.44255];
  49  |   const mh1 = await op({ op: 'ADD_ASSET', asset_type: 'MANHOLE', lng: x, lat: y });
  50  |   const mh2 = await op({ op: 'ADD_ASSET', asset_type: 'MANHOLE', lng: x + 0.0008, lat: y });
  51  |   const pole = await op({ op: 'ADD_ASSET', asset_type: 'POLE', lng: x + 0.0012, lat: y });
  52  |   const fdt = await op({ op: 'ADD_ASSET', asset_type: 'FDT', lng: x - 0.0002, lat: y + 0.0001 });
  53  |   const fat = await op({ op: 'ADD_ASSET', asset_type: 'FAT', lng: x + 0.0012, lat: y });
  54  |   const duct = await op({ op: 'ADD_DUCT', route: 'straight', size_mm: 110, subduct_count: 2, from: { asset_id: mh1.asset_id }, to: { asset_id: mh2.asset_id } });
  55  |   await op({ op: 'DRAW_CABLE', cable_category: 'CLOSURE_FDT', route: 'straight', fiber_count: 24, from: { asset_id: closure }, to: { asset_id: fdt.asset_id } });
  56  |   const cable = await op({ op: 'DRAW_CABLE', cable_category: 'BOX_TO_BOX', route: 'straight', fiber_count: 12, from: { asset_id: fdt.asset_id }, to: { asset_id: fat.asset_id } });
  57  |   await op({ op: 'ROUTE_IN_DUCTS', cable_id: cable.cable_id, ducts: [{ duct_id: duct.duct_id, subduct: 1 }] });
  58  |   await op({ op: 'MOUNT', asset_id: fat.asset_id, host_id: pole.asset_id });
  59  |   const approve = async (id: string) => { for (let i = 0; i < 2; i++) await data(await api.post(`${API}/approvals/${id}/decide`, { data: { decision: 'APPROVE' } })); };
  60  |   for (const path of ['submit', 'boq/submit']) await approve((await data<{ id: string }>(await api.post(`${base}/${path}`, { data: {} }))).id);
  61  | 
  62  |   // ── Release, build, accept, hand over (API)
  63  |   await data(await api.post(`${base}/deploy`, { data: {} }));
  64  |   const progress = () => api.get(`${base}/deployment`).then(r => data<DeploymentProgress>(r));
  65  |   const pkg = (await progress()).deployment!.id;
  66  |   const features = (await data<{ features: { properties: { kind: string; id: string } }[] }>(await api.get(`${base}/features`))).features;
  67  |   const all = features.map(f => ({ kind: f.properties.kind, id: f.properties.id }));
  68  |   expect(all.filter(i => i.kind === 'duct')).toEqual([{ kind: 'duct', id: duct.duct_id }]);
  69  |   await data(await api.post(`${base}/deployment/progress`, { data: { items: all, action: 'install' }, params: { package: pkg } }));
  70  |   const bytes = Buffer.from(`containment evidence ${RUN}`);
  71  |   for (const item of (await progress()).quality!) {
  72  |     for (const kind of item.required) {
  73  |       const t = await data<{ id: string }>(await api.post(`${base}/deployment/tests`, { data: { kind: item.kind, id: item.id, test_kind: kind, result: 'PASS' } }));
  74  |       const e = await data<{ id: string }>(await api.post(`${base}/deployment/evidence`, { data: { kind: item.kind, id: item.id, test_id: t.id,
  75  |         filename: 'evidence.txt', content_type: 'text/plain', size_bytes: bytes.length, sha256: createHash('sha256').update(bytes).digest('hex') } }));
  76  |       await data(await api.put(`${base}/deployment/evidence/${e.id}/content`, { data: bytes, headers: { 'Content-Type': 'text/plain' } }));
  77  |     }
  78  |   }
  79  |   await data(await api.post(`${base}/deployment/progress`, { data: { items: all, action: 'verify', override_reason: `Inspector override ${RUN}` }, params: { package: pkg } }));
  80  |   expect((await progress()).not_verified).toBe(0);
  81  |   await passFinalInspection(inspector, design.id, 'FINAL', pkg);
  82  |   await data(await api.post(`${base}/deployment/accept`, { data: {}, params: { package: pkg } }));
  83  |   const handed = await data<{ promoted: { ducts: number } }>(await api.post(`${base}/promote`, { params: { package: pkg } }));
  84  |   expect(handed.promoted.ducts).toBe(1);
  85  | 
  86  |   // ── On the live map: what it is mounted on, what the pole carries
  87  |   await loginUi(page);
  88  |   await page.goto('/network');
  89  |   let details = await openFromSearch(page, fat.asset_code);
  90  |   await details.getByRole('tab', { name: 'Details' }).click();
  91  |   const support = details.getByRole('region', { name: 'Support' });
  92  |   await support.getByRole('button', { name: pole.asset_code }).click();
  93  |   details = page.getByRole('complementary', { name: 'Asset details' });
  94  |   await expect(details.getByRole('heading', { name: pole.asset_code })).toBeVisible({ timeout: 30_000 });
  95  |   await details.getByRole('tab', { name: 'Details' }).click();
  96  |   await expect(details.getByRole('region', { name: 'Support' }).getByRole('button', { name: fat.asset_code })).toBeVisible();
  97  | 
  98  |   // ── A manhole → its duct → the cable in it → the cable's ducts, in order
  99  |   const followToCable = async () => {
  100 |     const mh = await openFromSearch(page, mh1.asset_code);
  101 |     await mh.getByRole('tab', { name: 'Details' }).click();
  102 |     await mh.getByRole('region', { name: 'Support' }).getByRole('button', { name: duct.asset_code }).click();
  103 |     const d = page.getByRole('complementary', { name: 'Duct details' });
  104 |     await expect(d.getByRole('heading', { name: duct.asset_code })).toBeVisible({ timeout: 30_000 });
  105 |     await expect(d).toContainText('110 mm');
  106 |     await d.getByRole('list', { name: 'Cables in this duct' }).getByRole('button', { name: cable.asset_code }).click();
  107 |     const c = page.getByRole('complementary', { name: 'Cable details' });
  108 |     await expect(c.getByRole('heading', { name: cable.asset_code })).toBeVisible({ timeout: 30_000 });
  109 |     await c.getByRole('tab', { name: 'Route' }).click();
  110 |     return c;
  111 |   };
  112 |   let c = await followToCable();
  113 |   await expect(c.getByRole('list', { name: 'Ducts it runs through, in order' })).toHaveText(`${duct.asset_code} · sub-duct 1 of 2 · 110 mm`);
  114 | 
  115 |   // ── Recorded on the live cable: sub-duct 2 instead, read back after a reload, in its timeline with who did it
  116 |   await c.getByRole('button', { name: 'Change ducts' }).click();
  117 |   await c.getByLabel('Sub-duct', { exact: true }).fill('2');
  118 |   const saved = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/network/cables/${cable.cable_id}/ducts`) && r.request().method() === 'PUT');
  119 |   await c.getByRole('button', { name: 'Save ducts' }).click();
  120 |   expect((await saved).status()).toBe(200);
  121 |   await expect(c.getByRole('list', { name: 'Ducts it runs through, in order' })).toContainText('sub-duct 2 of 2');
```