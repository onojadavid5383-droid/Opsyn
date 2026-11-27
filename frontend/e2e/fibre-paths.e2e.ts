// Chunk 5.3: a known fibre path, OLT port → splices → FAT ports, is traceable -- in the browser, on plant in service.
// A design (API) adds an FDT fed from the live closure REF-CLO-01 and a FAT fed from the FDT; it is built, accepted and
// handed over. The live OLT REF-OLT-01's PON-2 carries feeder REF-FDR-01 fibre 2, spliced in the closure to the new
// closure-FDT cable's fibre 1 (API, as the other journeys enter bulk data). Then in the UI:
//   - in the FDT, the splice to the FDT-FAT cable is recorded (with its loss); the FAT's input is connected to it
//   - Trace from the OLT's PON-2 shows the path hop by hop, through both splices and the FAT's splitter, to its 8 ports
//   - after a reload, Trace from a FAT output leads back up to PON-2
// The test clears what it recorded on the reference plant before and after (so it can run again).
// The complete rules run against PostGIS in backend/tests/integration/test_fibre_paths_db.py.
import { expect, test, type APIRequestContext, type Page } from '@playwright/test';
import { createHash } from 'node:crypto';
import type { DeploymentProgress, NetPortList, NetSpliceList } from '../shared-types';
import { API, apiClient, loginUi, passFinalInspection } from './helpers';

test.describe.configure({ timeout: 420_000 });
const PROJECT = 'E2E fibre paths';
const RUN = Date.now().toString(36).toUpperCase();

async function data<T>(res: Awaited<ReturnType<APIRequestContext['get']>>): Promise<T> {
  expect(res.ok(), `${res.url()}: ${res.status()} ${await res.text()}`).toBeTruthy();
  return (await res.json()).data as T;
}

async function live(api: APIRequestContext, code: string): Promise<string> {
  const hits = await data<{ id: string; asset_code: string }[]>(await api.get(`${API}/network/search`, { params: { q: code, field: 'code' } }));
  return hits.find(h => h.asset_code === code)!.id;
}

async function openFromSearch(page: Page, code: string) {
  await page.getByRole('button', { name: 'Open asset search' }).click();
  await page.getByRole('combobox', { name: 'Find an asset' }).fill(code);
  const details = page.getByRole('complementary', { name: 'Asset details' });
  const inspectorOpen = await page.getByRole('complementary', { name: /^(Asset|Cable|Duct) details$/ }).isVisible();
  await page.getByRole('listbox', { name: 'Matching assets' }).getByRole('option', { name: new RegExp(code) }).click();
  // An open inspector follows the new selection (no popup under it, U37); otherwise the popup opens it
  if (!inspectorOpen) await page.getByRole('button', { name: 'Show details' }).click();
  await expect(details.getByRole('heading', { name: code })).toBeVisible({ timeout: 30_000 });
  return details;
}

test('an OLT port is traced through splices and a splitter to every FAT port, and back up', async ({ page }) => {
  const api = await apiClient();
  const inspector = await apiClient('inspector');
  const [olt, closure] = [await live(api, 'REF-OLT-01'), await live(api, 'REF-CLO-01')];
  const clear = async () => {                         // what this test records on the reference plant
    for (const p of (await data<NetPortList>(await api.get(`${API}/network/assets/${olt}/ports`))).ports.filter(x => x.fibre)) {
      await data(await api.put(`${API}/network/ports/${p.id}/fibre`, { data: { cable_id: null } }));
    }
    for (const s of (await data<NetSpliceList>(await api.get(`${API}/network/assets/${closure}/splices`))).splices) {
      await data(await api.delete(`${API}/network/splices/${s.id}`));
    }
  };
  await clear();

  // ── A design: FDT fed from the live closure, FAT fed from the FDT; built and handed over (API)
  const projects = await data<{ items: { id: string; name: string }[] }>(await api.get(`${API}/projects`, { params: { category: 'engineering' } }));
  const projectId = projects.items.find(p => p.name === PROJECT)?.id
    ?? (await data<{ id: string }>(await api.post(`${API}/projects`, { data: { name: PROJECT, project_type: 'infrastructure' } }))).id;
  const design = await data<{ id: string }>(await api.post(`${API}/projects/${projectId}/designs`, { data: { name: `Fibre paths ${RUN}` } }));
  const base = `${API}/designs/${design.id}`;
  type Op = { operation: { asset_id: string; asset_code: string; cable_id: string } };
  const op = (b: Record<string, unknown>) => api.post(`${base}/operations`, { data: b }).then(r => data<Op>(r)).then(r => r.operation);
  const fdt = await op({ op: 'ADD_ASSET', asset_type: 'FDT', lng: 3.4196, lat: 6.44275 });
  const fat = await op({ op: 'ADD_ASSET', asset_type: 'FAT', lng: 3.4201, lat: 6.44275 });
  const c2f = await op({ op: 'DRAW_CABLE', cable_category: 'CLOSURE_FDT', route: 'straight', fiber_count: 24, from: { asset_id: closure }, to: { asset_id: fdt.asset_id } });
  const b2b = await op({ op: 'DRAW_CABLE', cable_category: 'BOX_TO_BOX', route: 'straight', fiber_count: 12, from: { asset_id: fdt.asset_id }, to: { asset_id: fat.asset_id } });
  const approve = async (id: string) => { for (let i = 0; i < 2; i++) await data(await api.post(`${API}/approvals/${id}/decide`, { data: { decision: 'APPROVE' } })); };
  for (const path of ['submit', 'boq/submit']) await approve((await data<{ id: string }>(await api.post(`${base}/${path}`, { data: {} }))).id);
  await data(await api.post(`${base}/deploy`, { data: {} }));
  const progress = () => api.get(`${base}/deployment`).then(r => data<DeploymentProgress>(r));
  const pkg = (await progress()).deployment!.id;
  const features = (await data<{ features: { properties: { kind: string; id: string } }[] }>(await api.get(`${base}/features`))).features;
  const all = features.map(f => ({ kind: f.properties.kind, id: f.properties.id }));
  await data(await api.post(`${base}/deployment/progress`, { data: { items: all, action: 'install' }, params: { package: pkg } }));
  const bytes = Buffer.from(`fibre paths evidence ${RUN}`);
  for (const item of (await progress()).quality!) {
    for (const kind of item.required) {
      const t = await data<{ id: string }>(await api.post(`${base}/deployment/tests`, { data: { kind: item.kind, id: item.id, test_kind: kind, result: 'PASS' } }));
      const e = await data<{ id: string }>(await api.post(`${base}/deployment/evidence`, { data: { kind: item.kind, id: item.id, test_id: t.id,
        filename: 'evidence.txt', content_type: 'text/plain', size_bytes: bytes.length, sha256: createHash('sha256').update(bytes).digest('hex') } }));
      await data(await api.put(`${base}/deployment/evidence/${e.id}/content`, { data: bytes, headers: { 'Content-Type': 'text/plain' } }));
    }
  }
  await data(await api.post(`${base}/deployment/progress`, { data: { items: all, action: 'verify', override_reason: `Inspector override ${RUN}` }, params: { package: pkg } }));
  await passFinalInspection(inspector, design.id, 'FINAL', pkg);
  await data(await api.post(`${base}/deployment/accept`, { data: {}, params: { package: pkg } }));
  await data(await api.post(`${base}/promote`, { params: { package: pkg } }));

  // ── The OLT side (API): PON-2 carries feeder fibre 2, spliced in the closure to the new cable's fibre 1
  const feeder = (await data<{ items: { id: string; asset_code: string }[] }>(await api.get(`${API}/network/cables`, { params: { q: 'REF-FDR-01' } })))
    .items.find(c => c.asset_code === 'REF-FDR-01')!.id;
  const pon2 = (await data<NetPortList>(await api.get(`${API}/network/assets/${olt}/ports`))).ports.find(p => p.label === 'PON-2')!;
  await data(await api.put(`${API}/network/ports/${pon2.id}/fibre`, { data: { cable_id: feeder, fiber_no: 2 } }));
  await data(await api.post(`${API}/network/assets/${closure}/splices`, { data: {
    a: { cable_id: feeder, fiber_no: 2 }, b: { cable_id: c2f.cable_id, fiber_no: 1 } } }));

  try {
    // ── In the UI: the FDT's splice, then the FAT's input
    await loginUi(page);
    await page.goto('/network');
    let details = await openFromSearch(page, fdt.asset_code);
    await details.getByRole('tab', { name: 'Fibre layout' }).click();
    const splices = details.getByRole('region', { name: 'Splices' });
    await splices.getByRole('button', { name: 'Record a splice' }).click();
    const form = details.getByRole('form', { name: 'Record a splice' });
    await form.getByLabel('From cable').selectOption({ label: c2f.asset_code });
    await form.locator('#sp-af').fill('1');
    await form.getByLabel('To cable').selectOption({ label: b2b.asset_code });
    await form.locator('#sp-bf').fill('1');
    await form.getByLabel('Measured loss (dB, optional)').fill('0.05');
    await form.getByRole('button', { name: 'Save splice' }).click();
    await expect(splices.getByRole('list', { name: 'Splices in this device' }))
      .toContainText(`${c2f.asset_code} fibre 1 (Blue tube, Blue) ↔ ${b2b.asset_code} fibre 1 (Blue tube, Blue) · 0.05 dB`, { timeout: 30_000 });

    details = await openFromSearch(page, fat.asset_code);
    const in1 = details.getByRole('rowgroup', { name: 'Port IN 1' });
    await in1.getByRole('button', { name: 'Connect' }).click();
    const connect = details.getByRole('form', { name: 'Connect a fibre to IN 1' });
    await connect.getByLabel('Fibre').fill('1');
    await connect.getByRole('button', { name: 'Connect' }).click();
    await expect(in1).toContainText(`${b2b.asset_code} fibre 1 (Blue tube, Blue)`, { timeout: 30_000 });

    // ── Trace from the OLT port: through both splices and the splitter, to the FAT's 8 ports
    details = await openFromSearch(page, 'REF-OLT-01');
    await details.getByRole('rowgroup', { name: 'Port PON-2' }).getByRole('button', { name: 'Trace' }).click();
    const box = details.getByRole('region', { name: 'Fibre path' });
    await expect(box).toContainText('8 paths, all recorded to the end', { timeout: 30_000 });
    expect(await box.getByRole('list', { name: 'Path 1' }).getByRole('listitem').allTextContents()).toEqual([
      'REF-OLT-01 PON-2', 'REF-FDR-01 fibre 2 (Blue tube, Orange) → REF-CLO-01', 'Splice in REF-CLO-01',
      `${c2f.asset_code} fibre 1 (Blue tube, Blue) → ${fdt.asset_code}`, `Splice in ${fdt.asset_code} (0.05 dB)`,
      `${b2b.asset_code} fibre 1 (Blue tube, Blue) → ${fat.asset_code}`, `${fat.asset_code} IN 1`, `Splitter in ${fat.asset_code}: 1 to 8`,
      `${fat.asset_code} OUT 1`, 'Free port: no fibre on it']);
    await expect(box.getByText('Splice loss on path 1: 0.05 dB')).toBeVisible();

    // ── After a reload, from a FAT output back up to the OLT port
    await page.reload();
    details = await openFromSearch(page, fat.asset_code);
    await details.getByRole('rowgroup', { name: 'Port OUT 5' }).getByRole('button', { name: 'Trace' }).click();
    const up = details.getByRole('region', { name: 'Fibre path' });
    await expect(up).toContainText('1 path, all recorded to the end', { timeout: 30_000 });
    const hops = await up.getByRole('list', { name: 'Path 1' }).getByRole('listitem').allTextContents();
    expect([hops[0], hops.at(-1)]).toEqual([`${fat.asset_code} OUT 5`, 'REF-OLT-01 PON-2']);
    await up.scrollIntoViewIfNeeded();
    await page.screenshot({ path: 'e2e/.artifacts/fibre-paths.png' });
  } finally {
    await clear();
  }
});
