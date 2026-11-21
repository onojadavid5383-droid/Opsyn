// Chunk 4.4 (DC-40, DC-41, DC-42): one approved design built as several construction packages, in the browser.
// A design on the reference plant (the live closure REF-CLO-01 feeds two FDTs, each with a FAT) is released in the UI
// as two packages picked from the suggestions -- the feeder side, then the first FDT area. The area package is built
// and accepted first; the screen then says it waits for the feeder side and offers no handover, and the server refuses
// it too. Once the feeder side is handed over (in the UI), the area package is handed over (in the UI); only those
// items are live, the second FDT area is still unreleased and the design is still open. Read back after reloads.
// The complete rules run against PostGIS in backend/tests/integration/test_packages_db.py.
import { expect, test, type APIRequestContext } from '@playwright/test';
import { createHash } from 'node:crypto';
import type { DeploymentProgress, PromoteResult } from '../shared-types';
import { API, apiClient, loginUi, passFinalInspection } from './helpers';

test.describe.configure({ timeout: 420_000 });
const PROJECT = 'E2E packages';
const RUN = Date.now().toString(36).toUpperCase();

async function data<T>(res: Awaited<ReturnType<APIRequestContext['get']>>): Promise<T> {
  expect(res.ok(), `${res.url()}: ${res.status()} ${await res.text()}`).toBeTruthy();
  return (await res.json()).data as T;
}

test('a design is released, accepted and handed over package by package, upstream first', async ({ page }) => {
  const api = await apiClient();
  const inspector = await apiClient('inspector');
  const hits = await data<{ id: string; asset_code: string }[]>(await api.get(`${API}/network/search`, { params: { q: 'REF-CLO-01', field: 'code' } }));
  const closure = hits.find(h => h.asset_code === 'REF-CLO-01')!.id;
  const projects = await data<{ items: { id: string; name: string }[] }>(await api.get(`${API}/projects`, { params: { category: 'engineering' } }));
  const projectId = projects.items.find(p => p.name === PROJECT)?.id
    ?? (await data<{ id: string }>(await api.post(`${API}/projects`, { data: { name: PROJECT, project_type: 'infrastructure' } }))).id;
  const design = await data<{ id: string }>(await api.post(`${API}/projects/${projectId}/designs`, { data: { name: `Packages ${RUN}` } }));
  const base = `${API}/designs/${design.id}`;
  const op = (b: Record<string, unknown>) => api.post(`${base}/operations`, { data: b }).then(r => data<{ operation: { asset_id: string } }>(r));
  const approve = async (id: string) => { for (let i = 0; i < 2; i++) await data(await api.post(`${API}/approvals/${id}/decide`, { data: { decision: 'APPROVE' } })); };
  const area: { fdt: string; fat: string }[] = [];
  for (const dx of [0, 0.0012]) {
    const fdt = (await op({ op: 'ADD_ASSET', asset_type: 'FDT', lng: 3.4204 + dx, lat: 6.44135 })).operation.asset_id;
    const fat = (await op({ op: 'ADD_ASSET', asset_type: 'FAT', lng: 3.4209 + dx, lat: 6.44135 })).operation.asset_id;
    await op({ op: 'DRAW_CABLE', cable_category: 'CLOSURE_FDT', route: 'straight', fiber_count: 24, from: { asset_id: closure }, to: { asset_id: fdt } });
    await op({ op: 'DRAW_CABLE', cable_category: 'BOX_TO_BOX', route: 'straight', fiber_count: 12, from: { asset_id: fdt }, to: { asset_id: fat } });
    area.push({ fdt, fat });
  }
  for (const path of ['submit', 'boq/submit']) {
    await approve((await data<{ id: string }>(await api.post(`${base}/${path}`, { data: {} }))).id);
  }
  const progress = (pkg?: string) => api.get(`${base}/deployment`, { params: pkg ? { package: pkg } : {} }).then(r => data<DeploymentProgress>(r));

  // ── Release two packages in the UI, each picked from the suggestions
  await loginUi(page);
  const show = async (navigate: () => Promise<unknown>) => {
    const loaded = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/deployment`)
      && r.request().method() === 'GET' && r.ok(), { timeout: 60_000 });
    await navigate();
    await loaded;
  };
  const release = async (opener: string, choice: RegExp) => {
    await page.getByRole('button', { name: opener }).click();
    const box = page.getByRole('dialog', { name: 'Release construction package' });
    await box.getByRole('radio', { name: choice }).first().check();
    const done = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/deploy`) && r.request().method() === 'POST');
    await box.getByRole('button', { name: 'Release package' }).click();
    expect((await done).status()).toBe(201);
    await expect(box).toHaveCount(0, { timeout: 30_000 });
  };
  await show(() => page.goto(`/network?mode=design&design=${design.id}&panel=deployment`));
  await release('Release construction package…', /^Feeder side — 2 cables$/);
  await expect(page.getByRole('region', { name: 'More to release' })).toContainText('6 devices and cables of this design are not released yet.', { timeout: 30_000 });
  await release('Release another package…', /area — 2 devices, 1 cable$/);

  const both = (await progress()).packages!;
  expect(both.map(x => [x.label, x.items, x.status])).toEqual([['Feeder side', 2, 'IN_PROGRESS'], [expect.stringMatching(/ area$/), 3, 'IN_PROGRESS']]);
  const [feeder, areaPkg] = both;
  expect(areaPkg.depends_on.map(u => [u.package_number, u.origin, u.in_service])).toEqual([[feeder.package_number, 'connectivity', false]]);
  await show(() => page.reload());
  const list = page.getByRole('region', { name: 'Packages' });
  await expect(list.getByRole('listitem', { name: `Package ${areaPkg.package_number}` }))
    .toContainText(`Needs ${feeder.package_number} (not in service yet) before handover.`, { timeout: 30_000 });
  await expect(page.getByRole('region', { name: 'More to release' })).toContainText('3 devices and cables');

  // ── Build and accept a package (API: installs, tests with evidence, verification, the inspector's FINAL inspection)
  const bytes = Buffer.from(`packages evidence ${RUN}`);
  const buildAndAccept = async (pkg: string) => {
    const p = await progress(pkg);
    const features = (await data<{ features: { properties: { kind: string; id: string } }[] }>(await api.get(`${base}/features`))).features;
    const mine = new Set(p.quality!.map(i => i.id));
    // Field steps follow each item's own package, so stepping every design item is safe: what is in a package in
    // construction moves, what is unreleased or already accepted is refused by name and left alone.
    const all = features.map(f => ({ kind: f.properties.kind, id: f.properties.id }));
    await data(await api.post(`${base}/deployment/progress`, { data: { items: all, action: 'install' }, params: { package: pkg } }));
    for (const item of (await progress(pkg)).quality!.filter(i => mine.has(i.id))) {
      for (const kind of item.required) {
        const t = await data<{ id: string }>(await api.post(`${base}/deployment/tests`, { data: { kind: item.kind, id: item.id, test_kind: kind, result: 'PASS' } }));
        const e = await data<{ id: string }>(await api.post(`${base}/deployment/evidence`, { data: { kind: item.kind, id: item.id, test_id: t.id,
          filename: 'evidence.txt', content_type: 'text/plain', size_bytes: bytes.length, sha256: createHash('sha256').update(bytes).digest('hex') } }));
        await data(await api.put(`${base}/deployment/evidence/${e.id}/content`, { data: bytes, headers: { 'Content-Type': 'text/plain' } }));
      }
    }
    await data(await api.post(`${base}/deployment/progress`, { data: { items: all, action: 'verify', override_reason: `Inspector override ${RUN}` }, params: { package: pkg } }));
    expect((await progress(pkg)).not_verified).toBe(0);
    await passFinalInspection(inspector, design.id, 'FINAL', pkg);
    await data(await api.post(`${base}/deployment/accept`, { data: {}, params: { package: pkg } }));
  };

  // ── DC-42: the downstream package is accepted first, and waits
  await buildAndAccept(areaPkg.id);
  expect((await progress(areaPkg.id)).deployment!.status).toBe('ACCEPTED');
  const early = await api.post(`${base}/promote`, { params: { package: areaPkg.id } });
  expect(early.status()).toBe(409);
  expect(await early.text()).toContain(`depends on ${feeder.package_number}`);
  await show(() => page.reload());
  await list.getByRole('button', { name: areaPkg.package_number }).click();
  const handover = page.getByRole('region', { name: 'Promote' });
  await expect(handover).toContainText(`${areaPkg.package_number} can't be handed over yet: it waits for ${feeder.package_number} to be in service first.`, { timeout: 30_000 });
  await expect(handover.getByRole('button')).toHaveCount(0);

  // ── The upstream package goes live in the UI; then the downstream one can
  await buildAndAccept(feeder.id);
  const promoteInUi = async (pkg: { id: string; package_number: string }) => {
    await show(() => page.reload());
    await list.getByRole('button', { name: pkg.package_number }).click();
    await handover.getByRole('button', { name: 'Promote to the live network…' }).click({ timeout: 30_000 });
    const confirm = page.getByRole('alertdialog', { name: 'Confirm promotion' });
    await expect(confirm).toContainText(`Only ${pkg.package_number} goes live; the rest of the design carries on`);
    const published = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/promote`) && r.request().method() === 'POST');
    await confirm.getByRole('button', { name: 'Promote', exact: true }).click();
    return data<PromoteResult>(await published);
  };
  const first = await promoteInUi(feeder);
  expect(first.handover!.id_map.filter(m => m.kind === 'cable')).toHaveLength(2);
  expect(first.design_status).toBe('APPROVED');                                    // the design is not finished
  const second = await promoteInUi(areaPkg);
  expect(second.handover!.id_map.filter(m => m.kind === 'asset').map(m => m.operational_id).sort()).toEqual([area[0].fdt, area[0].fat].sort());

  // ── Persisted: only those two packages are live; the second FDT area is untouched and still to release
  await show(() => page.reload());
  await expect(list.getByRole('listitem', { name: `Package ${feeder.package_number}` })).toContainText('in service', { timeout: 30_000 });
  await expect(list.getByRole('listitem', { name: `Package ${areaPkg.package_number}` })).toContainText('in service');
  await expect(page.getByRole('region', { name: 'More to release' })).toContainText('3 devices and cables of this design are not released yet.');
  const live = async (id: string) => (await api.get(`${API}/network/assets/${id}`)).status();
  expect([await live(area[0].fdt), await live(area[0].fat)]).toEqual([200, 200]);
  const after = await progress();
  expect(after.packages!.map(x => x.status)).toEqual(['PROMOTED', 'PROMOTED']);
  expect(after.release).toMatchObject({ can_release: true, unreleased: 3 });
  expect((await data<{ status: string }>(await api.get(base))).status).toBe('APPROVED');
  const trace = await data<{ reached_root: boolean; path_ids: string[] }>(await api.get(`${API}/network/assets/${area[0].fat}/trace`, { params: { direction: 'upstream' } }));
  expect(trace.reached_root).toBe(true);
  expect(trace.path_ids).toContain(closure);
  await page.screenshot({ path: 'e2e/.artifacts/packages.png', fullPage: true });
});
