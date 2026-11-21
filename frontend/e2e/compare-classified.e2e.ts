// Chunk 1.5d: comparing two versions classifies every difference as added / modified / reused / removed, both the
// design's own features and what it does with live assets. Journey: a saved baseline; then a device added, one removed,
// a live closure proposed for a rename (API); the live pole reused from the map (UI); compare the baseline with current
// in the Versions drawer, see the four kinds and the pole under "Reused"; reload, compare again: same.
// Real dev backend + reference fixture, on a dedicated design ("REF design V (e2e)"), cleaned before and after.
import { expect, test, type APIRequestContext, type Page } from '@playwright/test';
import { API, REF_PROJECT, apiClient, loginUi, openLivePopup } from './helpers';

test.describe.configure({ mode: 'serial', timeout: 240_000 });
const DESIGN = 'REF design V (e2e)';
const POLE = 'REF-POLE-EX1';
const CLOSURE = 'REF-CLO-01';
// Fixture coordinates (scripts/seed_fttx_reference.py: X0, Y0, D) near Ref Street 1
const AT = (dx: number) => ({ lng: 3.43 + dx, lat: 6.45 + 0.001 + 0.00004 });

async function data<T>(res: Awaited<ReturnType<APIRequestContext['get']>>): Promise<T> {
  expect(res.ok(), `${res.url()}: ${res.status()} ${await res.text()}`).toBeTruthy();
  return (await res.json()).data as T;
}

async function versionDesign(api: APIRequestContext): Promise<string> {
  const list = await data<{ id: string; name: string }[]>(await api.get(`${API}/projects/${REF_PROJECT}/designs`));
  const found = list.find(d => d.name === DESIGN);
  if (found) return found.id;
  return (await data<{ id: string }>(await api.post(`${API}/projects/${REF_PROJECT}/designs`, { data: { name: DESIGN } }))).id;
}

async function op(api: APIRequestContext, id: string, body: Record<string, unknown>) {
  return data<{ operation: { asset_id?: string; asset_code?: string } }>(
    await api.post(`${API}/designs/${id}/operations`, { data: body }));
}

async function liveId(api: APIRequestContext, code: string): Promise<string> {
  const hits = await data<{ id: string; asset_code: string }[]>(
    await api.get(`${API}/network/search`, { params: { q: code, field: 'any', limit: 12 } }));
  const hit = hits.find(a => a.asset_code === code);
  expect(hit, `${code} in the live network`).toBeTruthy();
  return hit!.id;
}

/** Empty the design: withdraw live-asset proposals, delete its own devices (their cables go with them) */
async function reset(api: APIRequestContext, id: string) {
  for (const c of await data<{ asset_id: string }[]>(await api.get(`${API}/designs/${id}/asset-changes`))) {
    await op(api, id, { op: 'RELEASE_ASSET', asset_id: c.asset_id });
  }
  const fc = await data<GeoJSON.FeatureCollection>(await api.get(`${API}/designs/${id}/features`));
  for (const f of fc.features.filter(x => x.properties?.kind === 'asset')) {
    const still = await api.post(`${API}/designs/${id}/operations`, { data: { op: 'DELETE_ASSET', id: f.properties!.id } });
    expect([200, 404]).toContain(still.status());              // a child goes with its parent
  }
}

async function reusePoleFromMap(page: Page, designId: string) {
  const popup = await openLivePopup(page, designId, POLE);
  const done = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${designId}/operations`) && r.request().method() === 'POST');
  await popup.getByRole('button', { name: 'Reuse in this design' }).click();
  expect((await done).status()).toBe(200);
  await popup.getByRole('button', { name: 'Close' }).click();
}

async function compareWithBaseline(page: Page, designId: string, label: string) {
  const compared = page.waitForResponse(r => r.url().includes(`/designs/${designId}/compare`) && r.request().method() === 'GET');
  await page.getByRole('toolbar', { name: 'Design tools' }).getByRole('button', { name: 'Versions', exact: true }).click();
  const item = page.getByRole('listitem').filter({ hasText: label });
  await item.getByRole('button', { name: 'Compare with current' }).click();
  expect((await compared).status()).toBe(200);
  return page.getByRole('region', { name: 'Comparing versions' });
}

async function expectClassified(card: ReturnType<Page['getByRole']>, added: string, removed: string) {
  const kinds = card.getByRole('list', { name: 'Changes by kind' });
  await expect(kinds.getByRole('listitem')).toHaveText(['1 added', '1 modified', '1 reused', '1 removed']);
  await expect(card.getByRole('region', { name: 'Added' })).toContainText(added);
  await expect(card.getByRole('region', { name: 'Modified' })).toContainText(`${CLOSURE} existing · change name`);
  await expect(card.getByRole('region', { name: 'Reused' })).toContainText(`${POLE} existing · used as it is`);
  await expect(card.getByRole('region', { name: 'Removed' })).toContainText(removed);
}

test('compare classifies added, modified, reused and removed, including live assets; the result survives a reload',
  async ({ page }) => {
    const api = await apiClient();
    const designId = await versionDesign(api);
    await reset(api, designId);

    // Baseline: FDT + two FATs, saved as a named version
    await op(api, designId, { op: 'ADD_ASSET', asset_type: 'FDT', ...AT(0.0003) });
    await op(api, designId, { op: 'ADD_ASSET', asset_type: 'FAT', ...AT(0.0009) });
    const gone = (await op(api, designId, { op: 'ADD_ASSET', asset_type: 'FAT', ...AT(0.0012) })).operation;
    const label = `e2e baseline ${Date.now()}`;
    await data(await api.post(`${API}/designs/${designId}/versions`, { data: { label } }));

    // Then: one device added, one removed, a live closure proposed for a rename
    const added = (await op(api, designId, { op: 'ADD_ASSET', asset_type: 'FAT', ...AT(0.0015) })).operation;
    await op(api, designId, { op: 'DELETE_ASSET', id: gone.asset_id });
    await op(api, designId, { op: 'MODIFY_ASSET', asset_id: await liveId(api, CLOSURE), changes: { name: 'Ref closure (compare e2e)' } });

    await loginUi(page);
    await reusePoleFromMap(page, designId);                                                   // reuse in the UI

    let card = await compareWithBaseline(page, designId, label);
    await expectClassified(card, `${added.asset_code}`, `${gone.asset_code}`);

    await page.reload();                                                                       // persisted, not UI state
    card = await compareWithBaseline(page, designId, label);
    await expectClassified(card, `${added.asset_code}`, `${gone.asset_code}`);

    await reset(api, designId);
    await api.dispose();
  });
