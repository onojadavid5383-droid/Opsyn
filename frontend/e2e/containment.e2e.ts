// Chunk 5.2 (DC-43): containment and support are recorded, never inferred -- in the browser, on plant in service.
// A design (API, as the other journeys enter bulk data) has two manholes, a duct between them, a pole, and an FDT fed
// from the live closure REF-CLO-01 feeding a FAT; the FDT-FAT cable runs in the duct's sub-duct 1 and the FAT is mounted
// on the pole. It is released, built, accepted and handed over. Then, in the UI on the live map:
//   - the FAT's details say what it is mounted on; the pole's say what it carries
//   - a manhole lists the duct that ends at it; the duct lists the cable in it; the cable lists its duct, in order
//   - the cable is recorded in sub-duct 2 instead, and the FAT unmounted then mounted again, read back after a reload,
//     and the cable's timeline shows the change with who made it
// The complete rules run against PostGIS in backend/tests/integration/test_containment_db.py and
// test_containment_lifecycle_db.py.
import { expect, test, type APIRequestContext, type Page } from '@playwright/test';
import { createHash } from 'node:crypto';
import type { DeploymentProgress } from '../shared-types';
import { API, apiClient, loginUi, passFinalInspection } from './helpers';

test.describe.configure({ timeout: 420_000 });
const PROJECT = 'E2E containment';
const RUN = Date.now().toString(36).toUpperCase();

async function data<T>(res: Awaited<ReturnType<APIRequestContext['get']>>): Promise<T> {
  expect(res.ok(), `${res.url()}: ${res.status()} ${await res.text()}`).toBeTruthy();
  return (await res.json()).data as T;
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

test('a duct, the cable in it and a box on its pole are recorded explicitly and can be changed on live plant', async ({ page }) => {
  const api = await apiClient();
  const inspector = await apiClient('inspector');
  const hits = await data<{ id: string; asset_code: string }[]>(await api.get(`${API}/network/search`, { params: { q: 'REF-CLO-01', field: 'code' } }));
  const closure = hits.find(h => h.asset_code === 'REF-CLO-01')!.id;
  const projects = await data<{ items: { id: string; name: string }[] }>(await api.get(`${API}/projects`, { params: { category: 'engineering' } }));
  const projectId = projects.items.find(p => p.name === PROJECT)?.id
    ?? (await data<{ id: string }>(await api.post(`${API}/projects`, { data: { name: PROJECT, project_type: 'infrastructure' } }))).id;
  const design = await data<{ id: string }>(await api.post(`${API}/projects/${projectId}/designs`, { data: { name: `Containment ${RUN}` } }));
  const base = `${API}/designs/${design.id}`;
  type Op = { operation: { asset_id: string; asset_code: string; duct_id: string; cable_id: string } };
  const op = (b: Record<string, unknown>) => api.post(`${base}/operations`, { data: b }).then(r => data<Op>(r)).then(r => r.operation);
  const [x, y] = [3.4206, 6.44255];
  const mh1 = await op({ op: 'ADD_ASSET', asset_type: 'MANHOLE', lng: x, lat: y });
  const mh2 = await op({ op: 'ADD_ASSET', asset_type: 'MANHOLE', lng: x + 0.0008, lat: y });
  const pole = await op({ op: 'ADD_ASSET', asset_type: 'POLE', lng: x + 0.0012, lat: y });
  const fdt = await op({ op: 'ADD_ASSET', asset_type: 'FDT', lng: x - 0.0002, lat: y + 0.0001 });
  const fat = await op({ op: 'ADD_ASSET', asset_type: 'FAT', lng: x + 0.0012, lat: y });
  const duct = await op({ op: 'ADD_DUCT', route: 'straight', size_mm: 110, subduct_count: 2, from: { asset_id: mh1.asset_id }, to: { asset_id: mh2.asset_id } });
  await op({ op: 'DRAW_CABLE', cable_category: 'CLOSURE_FDT', route: 'straight', fiber_count: 24, from: { asset_id: closure }, to: { asset_id: fdt.asset_id } });
  const cable = await op({ op: 'DRAW_CABLE', cable_category: 'BOX_TO_BOX', route: 'straight', fiber_count: 12, from: { asset_id: fdt.asset_id }, to: { asset_id: fat.asset_id } });
  await op({ op: 'ROUTE_IN_DUCTS', cable_id: cable.cable_id, ducts: [{ duct_id: duct.duct_id, subduct: 1 }] });
  await op({ op: 'MOUNT', asset_id: fat.asset_id, host_id: pole.asset_id });
  const approve = async (id: string) => { for (let i = 0; i < 2; i++) await data(await api.post(`${API}/approvals/${id}/decide`, { data: { decision: 'APPROVE' } })); };
  for (const path of ['submit', 'boq/submit']) await approve((await data<{ id: string }>(await api.post(`${base}/${path}`, { data: {} }))).id);

  // ── Release, build, accept, hand over (API)
  await data(await api.post(`${base}/deploy`, { data: {} }));
  const progress = () => api.get(`${base}/deployment`).then(r => data<DeploymentProgress>(r));
  const pkg = (await progress()).deployment!.id;
  const features = (await data<{ features: { properties: { kind: string; id: string } }[] }>(await api.get(`${base}/features`))).features;
  const all = features.map(f => ({ kind: f.properties.kind, id: f.properties.id }));
  expect(all.filter(i => i.kind === 'duct')).toEqual([{ kind: 'duct', id: duct.duct_id }]);
  await data(await api.post(`${base}/deployment/progress`, { data: { items: all, action: 'install' }, params: { package: pkg } }));
  const bytes = Buffer.from(`containment evidence ${RUN}`);
  for (const item of (await progress()).quality!) {
    for (const kind of item.required) {
      const t = await data<{ id: string }>(await api.post(`${base}/deployment/tests`, { data: { kind: item.kind, id: item.id, test_kind: kind, result: 'PASS' } }));
      const e = await data<{ id: string }>(await api.post(`${base}/deployment/evidence`, { data: { kind: item.kind, id: item.id, test_id: t.id,
        filename: 'evidence.txt', content_type: 'text/plain', size_bytes: bytes.length, sha256: createHash('sha256').update(bytes).digest('hex') } }));
      await data(await api.put(`${base}/deployment/evidence/${e.id}/content`, { data: bytes, headers: { 'Content-Type': 'text/plain' } }));
    }
  }
  await data(await api.post(`${base}/deployment/progress`, { data: { items: all, action: 'verify', override_reason: `Inspector override ${RUN}` }, params: { package: pkg } }));
  expect((await progress()).not_verified).toBe(0);
  await passFinalInspection(inspector, design.id, 'FINAL', pkg);
  await data(await api.post(`${base}/deployment/accept`, { data: {}, params: { package: pkg } }));
  const handed = await data<{ promoted: { ducts: number } }>(await api.post(`${base}/promote`, { params: { package: pkg } }));
  expect(handed.promoted.ducts).toBe(1);

  // ── On the live map: what it is mounted on, what the pole carries
  await loginUi(page);
  await page.goto('/network');
  let details = await openFromSearch(page, fat.asset_code);
  await details.getByRole('tab', { name: 'Details' }).click();
  const support = details.getByRole('region', { name: 'Support' });
  await support.getByRole('button', { name: pole.asset_code }).click();
  details = page.getByRole('complementary', { name: 'Asset details' });
  await expect(details.getByRole('heading', { name: pole.asset_code })).toBeVisible({ timeout: 30_000 });
  await details.getByRole('tab', { name: 'Details' }).click();
  await expect(details.getByRole('region', { name: 'Support' }).getByRole('button', { name: fat.asset_code })).toBeVisible();

  // ── A manhole → its duct → the cable in it → the cable's ducts, in order
  const followToCable = async () => {
    const mh = await openFromSearch(page, mh1.asset_code);
    await mh.getByRole('tab', { name: 'Details' }).click();
    await mh.getByRole('region', { name: 'Support' }).getByRole('button', { name: duct.asset_code }).click();
    const d = page.getByRole('complementary', { name: 'Duct details' });
    await expect(d.getByRole('heading', { name: duct.asset_code })).toBeVisible({ timeout: 30_000 });
    await expect(d).toContainText('110 mm');
    await d.getByRole('list', { name: 'Cables in this duct' }).getByRole('button', { name: cable.asset_code }).click();
    const c = page.getByRole('complementary', { name: 'Cable details' });
    await expect(c.getByRole('heading', { name: cable.asset_code })).toBeVisible({ timeout: 30_000 });
    await c.getByRole('tab', { name: 'Route' }).click();
    return c;
  };
  let c = await followToCable();
  await expect(c.getByRole('list', { name: 'Ducts it runs through, in order' })).toHaveText(`${duct.asset_code} · sub-duct 1 of 2 · 110 mm`);

  // ── Recorded on the live cable: sub-duct 2 instead, read back after a reload, in its timeline with who did it
  await c.getByRole('button', { name: 'Change ducts' }).click();
  await c.getByLabel('Sub-duct', { exact: true }).fill('2');
  const saved = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/network/cables/${cable.cable_id}/ducts`) && r.request().method() === 'PUT');
  await c.getByRole('button', { name: 'Save ducts' }).click();
  expect((await saved).status()).toBe(200);
  await expect(c.getByRole('list', { name: 'Ducts it runs through, in order' })).toContainText('sub-duct 2 of 2');
  await page.reload();
  c = await followToCable();
  await expect(c.getByRole('list', { name: 'Ducts it runs through, in order' })).toContainText('sub-duct 2 of 2');
  await c.getByRole('tab', { name: 'Details', exact: true }).click();
  await c.getByRole('tab', { name: 'Timeline' }).click();
  const edit = c.getByRole('list', { name: 'Life of this record, oldest first' }).getByRole('listitem').filter({ hasText: 'Edited' });
  await expect(edit).toContainText('ducts');
  await expect(edit).not.toContainText('Unknown person');

  // ── The FAT unmounted, then mounted again by the pole's code; read back after a reload
  details = await openFromSearch(page, fat.asset_code);
  await details.getByRole('tab', { name: 'Details' }).click();
  await details.getByRole('button', { name: 'Change pole' }).click();
  const unmount = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/network/assets/${fat.asset_id}/mount`) && r.request().method() === 'PUT');
  await details.getByRole('button', { name: 'Not mounted' }).click();
  expect((await unmount).status()).toBe(200);
  await expect(details.getByRole('region', { name: 'Support' })).toContainText('Not recorded');
  await details.getByRole('button', { name: 'Record pole' }).click();
  await details.getByLabel('Pole code').fill(pole.asset_code);
  await details.getByRole('button', { name: 'Save pole' }).click();
  await expect(details.getByRole('region', { name: 'Support' }).getByRole('button', { name: pole.asset_code })).toBeVisible({ timeout: 30_000 });
  await page.reload();
  details = await openFromSearch(page, fat.asset_code);
  await details.getByRole('tab', { name: 'Details' }).click();
  await expect(details.getByRole('region', { name: 'Support' }).getByRole('button', { name: pole.asset_code })).toBeVisible();
  await details.getByRole('region', { name: 'Support' }).scrollIntoViewIfNeeded();
  await page.screenshot({ path: 'e2e/.artifacts/containment.png' });
});
