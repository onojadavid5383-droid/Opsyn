// Chunk 1.5b: an engineer reuses an existing live pole in a design by hand — found with the map search, then
// "Reuse in this design" in its popup. Nothing new is built or bought: the BOQ lists it as existing, not purchased.
// Real dev backend + reference fixture; a dedicated design ("REF design M (e2e)") keeps this journey independent.
import { expect, test, type APIRequestContext } from '@playwright/test';
import { API, REF_PROJECT, apiClient, loginUi, openLivePopup } from './helpers';

test.describe.configure({ mode: 'serial', timeout: 180_000 });
const DESIGN = 'REF design M (e2e)';
const POLE = 'REF-POLE-EX1';

async function manualDesign(api: APIRequestContext): Promise<string> {
  const list = (await (await api.get(`${API}/projects/${REF_PROJECT}/designs`)).json()).data as { id: string; name: string }[];
  const found = list.find(d => d.name === DESIGN);
  if (found) return found.id;
  const created = await api.post(`${API}/projects/${REF_PROJECT}/designs`, { data: { name: DESIGN } });
  expect(created.status(), await created.text()).toBe(201);
  return (await created.json()).data.id;
}

async function reusedCodes(api: APIRequestContext, id: string): Promise<string[]> {
  return ((await (await api.get(`${API}/designs/${id}/reuses`)).json()).data as { asset_code: string }[]).map(r => r.asset_code);
}

test('an engineer reuses a live pole from the map; the BOQ does not buy it; the choice persists and can be undone',
  async ({ page }) => {
    const api = await apiClient();
    const designId = await manualDesign(api);
    for (const r of ((await (await api.get(`${API}/designs/${designId}/reuses`)).json()).data as { asset_id: string }[])) {
      await api.post(`${API}/designs/${designId}/operations`, { data: { op: 'RELEASE_ASSET', asset_id: r.asset_id } });
    }
    expect(await reusedCodes(api, designId)).toEqual([]);

    await loginUi(page);
    let popup = await openLivePopup(page, designId, POLE);
    await expect(popup.getByText('Use this existing pole in the design instead of planting a new one.')).toBeVisible();
    const done = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${designId}/operations`) && r.request().method() === 'POST');
    await popup.getByRole('button', { name: 'Reuse in this design' }).click();
    expect((await done).status()).toBe(200);
    await expect(popup.getByRole('button', { name: 'Stop reusing' })).toBeVisible({ timeout: 15_000 });
    await expect(popup.getByText('This design reuses this pole: nothing new is built or bought for it.')).toBeVisible();
    expect(await reusedCodes(api, designId)).toEqual([POLE]);                       // persisted

    // The BOQ lists it as already standing, not bought
    await page.getByRole('toolbar', { name: 'Design tools' }).getByRole('button', { name: 'BOQ', exact: true }).click();
    const existing = page.getByRole('complementary', { name: 'Bill of quantities' }).getByRole('region', { name: 'Existing, not purchased' });
    await expect(existing.getByRole('row', { name: /Pole \(reused from the network\)/ })).toBeVisible();

    // After a fresh load the popup still knows; stopping removes the reference
    popup = await openLivePopup(page, designId, POLE);
    const release = popup.getByRole('button', { name: 'Stop reusing' });
    await expect(release).toBeVisible();
    // wait for the server's answer, then for the refetch (under load each takes seconds)
    const released = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${designId}/operations`) && r.request().method() === 'POST');
    await release.click();
    expect((await released).status()).toBe(200);
    await expect(popup.getByRole('button', { name: 'Reuse in this design' })).toBeVisible({ timeout: 15_000 });
    await expect.poll(() => reusedCodes(api, designId)).toEqual([]);
    await api.dispose();
  });
