# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: fibre-paths.e2e.ts >> an OLT port is traced through splices and a splitter to every FAT port, and back up
- Location: e2e\fibre-paths.e2e.ts:40:1

# Error details

```
Error: http://localhost:8000/api/v1/network/assets/77229d23-b2f1-441e-af9f-6c2005302362/splices: 500 {"success":false,"detail":"Internal server error."}

expect(received).toBeTruthy()

Received: false
```

# Test source

```ts
  1   | // Chunk 5.3: a known fibre path, OLT port → splices → FAT ports, is traceable -- in the browser, on plant in service.
  2   | // A design (API) adds an FDT fed from the live closure REF-CLO-01 and a FAT fed from the FDT; it is built, accepted and
  3   | // handed over. The live OLT REF-OLT-01's PON-2 carries feeder REF-FDR-01 fibre 2, spliced in the closure to the new
  4   | // closure-FDT cable's fibre 1 (API, as the other journeys enter bulk data). Then in the UI:
  5   | //   - in the FDT, the splice to the FDT-FAT cable is recorded (with its loss); the FAT's input is connected to it
  6   | //   - Trace from the OLT's PON-2 shows the path hop by hop, through both splices and the FAT's splitter, to its 8 ports
  7   | //   - after a reload, Trace from a FAT output leads back up to PON-2
  8   | // The test clears what it recorded on the reference plant before and after (so it can run again).
  9   | // The complete rules run against PostGIS in backend/tests/integration/test_fibre_paths_db.py.
  10  | import { expect, test, type APIRequestContext, type Page } from '@playwright/test';
  11  | import { createHash } from 'node:crypto';
  12  | import type { DeploymentProgress, NetPortList, NetSpliceList } from '../shared-types';
  13  | import { API, apiClient, loginUi, passFinalInspection } from './helpers';
  14  | 
  15  | test.describe.configure({ timeout: 420_000 });
  16  | const PROJECT = 'E2E fibre paths';
  17  | const RUN = Date.now().toString(36).toUpperCase();
  18  | 
  19  | async function data<T>(res: Awaited<ReturnType<APIRequestContext['get']>>): Promise<T> {
> 20  |   expect(res.ok(), `${res.url()}: ${res.status()} ${await res.text()}`).toBeTruthy();
      |                                                                         ^ Error: http://localhost:8000/api/v1/network/assets/77229d23-b2f1-441e-af9f-6c2005302362/splices: 500 {"success":false,"detail":"Internal server error."}
  21  |   return (await res.json()).data as T;
  22  | }
  23  | 
  24  | async function live(api: APIRequestContext, code: string): Promise<string> {
  25  |   const hits = await data<{ id: string; asset_code: string }[]>(await api.get(`${API}/network/search`, { params: { q: code, field: 'code' } }));
  26  |   return hits.find(h => h.asset_code === code)!.id;
  27  | }
  28  | 
  29  | async function openFromSearch(page: Page, code: string) {
  30  |   await page.getByRole('combobox', { name: 'Find an asset' }).fill(code);
  31  |   const details = page.getByRole('complementary', { name: 'Asset details' });
  32  |   const inspectorOpen = await page.getByRole('complementary', { name: /^(Asset|Cable|Duct) details$/ }).isVisible();
  33  |   await page.getByRole('listbox', { name: 'Matching assets' }).getByRole('option', { name: new RegExp(code) }).click();
  34  |   // An open inspector follows the new selection (no popup under it, U37); otherwise the popup opens it
  35  |   if (!inspectorOpen) await page.getByRole('button', { name: 'Show details' }).click();
  36  |   await expect(details.getByRole('heading', { name: code })).toBeVisible({ timeout: 30_000 });
  37  |   return details;
  38  | }
  39  | 
  40  | test('an OLT port is traced through splices and a splitter to every FAT port, and back up', async ({ page }) => {
  41  |   const api = await apiClient();
  42  |   const inspector = await apiClient('inspector');
  43  |   const [olt, closure] = [await live(api, 'REF-OLT-01'), await live(api, 'REF-CLO-01')];
  44  |   const clear = async () => {                         // what this test records on the reference plant
  45  |     for (const p of (await data<NetPortList>(await api.get(`${API}/network/assets/${olt}/ports`))).ports.filter(x => x.fibre)) {
  46  |       await data(await api.put(`${API}/network/ports/${p.id}/fibre`, { data: { cable_id: null } }));
  47  |     }
  48  |     for (const s of (await data<NetSpliceList>(await api.get(`${API}/network/assets/${closure}/splices`))).splices) {
  49  |       await data(await api.delete(`${API}/network/splices/${s.id}`));
  50  |     }
  51  |   };
  52  |   await clear();
  53  | 
  54  |   // ── A design: FDT fed from the live closure, FAT fed from the FDT; built and handed over (API)
  55  |   const projects = await data<{ items: { id: string; name: string }[] }>(await api.get(`${API}/projects`, { params: { category: 'engineering' } }));
  56  |   const projectId = projects.items.find(p => p.name === PROJECT)?.id
  57  |     ?? (await data<{ id: string }>(await api.post(`${API}/projects`, { data: { name: PROJECT, project_type: 'infrastructure' } }))).id;
  58  |   const design = await data<{ id: string }>(await api.post(`${API}/projects/${projectId}/designs`, { data: { name: `Fibre paths ${RUN}` } }));
  59  |   const base = `${API}/designs/${design.id}`;
  60  |   type Op = { operation: { asset_id: string; asset_code: string; cable_id: string } };
  61  |   const op = (b: Record<string, unknown>) => api.post(`${base}/operations`, { data: b }).then(r => data<Op>(r)).then(r => r.operation);
  62  |   const fdt = await op({ op: 'ADD_ASSET', asset_type: 'FDT', lng: 3.4196, lat: 6.44275 });
  63  |   const fat = await op({ op: 'ADD_ASSET', asset_type: 'FAT', lng: 3.4201, lat: 6.44275 });
  64  |   const c2f = await op({ op: 'DRAW_CABLE', cable_category: 'CLOSURE_FDT', route: 'straight', fiber_count: 24, from: { asset_id: closure }, to: { asset_id: fdt.asset_id } });
  65  |   const b2b = await op({ op: 'DRAW_CABLE', cable_category: 'BOX_TO_BOX', route: 'straight', fiber_count: 12, from: { asset_id: fdt.asset_id }, to: { asset_id: fat.asset_id } });
  66  |   const approve = async (id: string) => { for (let i = 0; i < 2; i++) await data(await api.post(`${API}/approvals/${id}/decide`, { data: { decision: 'APPROVE' } })); };
  67  |   for (const path of ['submit', 'boq/submit']) await approve((await data<{ id: string }>(await api.post(`${base}/${path}`, { data: {} }))).id);
  68  |   await data(await api.post(`${base}/deploy`, { data: {} }));
  69  |   const progress = () => api.get(`${base}/deployment`).then(r => data<DeploymentProgress>(r));
  70  |   const pkg = (await progress()).deployment!.id;
  71  |   const features = (await data<{ features: { properties: { kind: string; id: string } }[] }>(await api.get(`${base}/features`))).features;
  72  |   const all = features.map(f => ({ kind: f.properties.kind, id: f.properties.id }));
  73  |   await data(await api.post(`${base}/deployment/progress`, { data: { items: all, action: 'install' }, params: { package: pkg } }));
  74  |   const bytes = Buffer.from(`fibre paths evidence ${RUN}`);
  75  |   for (const item of (await progress()).quality!) {
  76  |     for (const kind of item.required) {
  77  |       const t = await data<{ id: string }>(await api.post(`${base}/deployment/tests`, { data: { kind: item.kind, id: item.id, test_kind: kind, result: 'PASS' } }));
  78  |       const e = await data<{ id: string }>(await api.post(`${base}/deployment/evidence`, { data: { kind: item.kind, id: item.id, test_id: t.id,
  79  |         filename: 'evidence.txt', content_type: 'text/plain', size_bytes: bytes.length, sha256: createHash('sha256').update(bytes).digest('hex') } }));
  80  |       await data(await api.put(`${base}/deployment/evidence/${e.id}/content`, { data: bytes, headers: { 'Content-Type': 'text/plain' } }));
  81  |     }
  82  |   }
  83  |   await data(await api.post(`${base}/deployment/progress`, { data: { items: all, action: 'verify', override_reason: `Inspector override ${RUN}` }, params: { package: pkg } }));
  84  |   await passFinalInspection(inspector, design.id, 'FINAL', pkg);
  85  |   await data(await api.post(`${base}/deployment/accept`, { data: {}, params: { package: pkg } }));
  86  |   await data(await api.post(`${base}/promote`, { params: { package: pkg } }));
  87  | 
  88  |   // ── The OLT side (API): PON-2 carries feeder fibre 2, spliced in the closure to the new cable's fibre 1
  89  |   const feeder = (await data<{ items: { id: string; asset_code: string }[] }>(await api.get(`${API}/network/cables`, { params: { q: 'REF-FDR-01' } })))
  90  |     .items.find(c => c.asset_code === 'REF-FDR-01')!.id;
  91  |   const pon2 = (await data<NetPortList>(await api.get(`${API}/network/assets/${olt}/ports`))).ports.find(p => p.label === 'PON-2')!;
  92  |   await data(await api.put(`${API}/network/ports/${pon2.id}/fibre`, { data: { cable_id: feeder, fiber_no: 2 } }));
  93  |   await data(await api.post(`${API}/network/assets/${closure}/splices`, { data: {
  94  |     a: { cable_id: feeder, fiber_no: 2 }, b: { cable_id: c2f.cable_id, fiber_no: 1 } } }));
  95  | 
  96  |   try {
  97  |     // ── In the UI: the FDT's splice, then the FAT's input
  98  |     await loginUi(page);
  99  |     await page.goto('/network');
  100 |     let details = await openFromSearch(page, fdt.asset_code);
  101 |     await details.getByRole('tab', { name: 'Fibre layout' }).click();
  102 |     const splices = details.getByRole('region', { name: 'Splices' });
  103 |     await splices.getByRole('button', { name: 'Record a splice' }).click();
  104 |     const form = details.getByRole('form', { name: 'Record a splice' });
  105 |     await form.getByLabel('From cable').selectOption({ label: c2f.asset_code });
  106 |     await form.locator('#sp-af').fill('1');
  107 |     await form.getByLabel('To cable').selectOption({ label: b2b.asset_code });
  108 |     await form.locator('#sp-bf').fill('1');
  109 |     await form.getByLabel('Measured loss (dB, optional)').fill('0.05');
  110 |     await form.getByRole('button', { name: 'Save splice' }).click();
  111 |     await expect(splices.getByRole('list', { name: 'Splices in this device' }))
  112 |       .toContainText(`${c2f.asset_code} fibre 1 (Blue tube, Blue) ↔ ${b2b.asset_code} fibre 1 (Blue tube, Blue) · 0.05 dB`, { timeout: 30_000 });
  113 | 
  114 |     details = await openFromSearch(page, fat.asset_code);
  115 |     const in1 = details.getByRole('rowgroup', { name: 'Port IN 1' });
  116 |     await in1.getByRole('button', { name: 'Connect' }).click();
  117 |     const connect = details.getByRole('form', { name: 'Connect a fibre to IN 1' });
  118 |     await connect.getByLabel('Fibre').fill('1');
  119 |     await connect.getByRole('button', { name: 'Connect' }).click();
  120 |     await expect(in1).toContainText(`${b2b.asset_code} fibre 1 (Blue tube, Blue)`, { timeout: 30_000 });
```