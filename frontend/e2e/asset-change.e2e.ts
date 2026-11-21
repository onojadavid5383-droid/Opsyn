// Chunk 1.5c: an engineer proposes retiring, or changing, an existing live asset from the map (search, then the popup).
// The proposal is stored with the design; the live asset is untouched until handover; the BOQ lists a retirement as
// "To be retired", not bought; validation refuses retiring an asset that still carries a cable. Each proposal survives
// a fresh load and can be withdrawn. Real dev backend + reference fixture, on a dedicated design ("REF design C (e2e)").
import { expect, test, type APIRequestContext, type Page } from '@playwright/test';
import { API, REF_PROJECT, apiClient, loginUi, openLivePopup, settled } from './helpers';

test.describe.configure({ mode: 'serial', timeout: 180_000 });
const DESIGN = 'REF design C (e2e)';
const POLE = 'REF-POLE-EX1';
const CLOSURE = 'REF-CLO-01';

interface Change { asset_id: string; asset_code: string; change_kind: string; proposed: Record<string, unknown> | null;
                   reason: string | null }

async function changeDesign(api: APIRequestContext): Promise<string> {
  const list = (await (await api.get(`${API}/projects/${REF_PROJECT}/designs`)).json()).data as { id: string; name: string }[];
  const found = list.find(d => d.name === DESIGN);
  if (found) return found.id;
  const created = await api.post(`${API}/projects/${REF_PROJECT}/designs`, { data: { name: DESIGN } });
  expect(created.status(), await created.text()).toBe(201);
  return (await created.json()).data.id;
}

async function changes(api: APIRequestContext, id: string): Promise<Change[]> {
  const res = await api.get(`${API}/designs/${id}/asset-changes`);
  expect(res.status(), await res.text()).toBe(200);
  return (await res.json()).data as Change[];
}

async function clear(api: APIRequestContext, id: string) {
  for (const c of await changes(api, id)) {
    await api.post(`${API}/designs/${id}/operations`, { data: { op: 'RELEASE_ASSET', asset_id: c.asset_id } });
  }
  expect(await changes(api, id)).toEqual([]);
}

async function liveAsset(api: APIRequestContext, id: string) {
  return (await (await api.get(`${API}/network/assets/${id}`)).json()).data as { name: string | null; lifecycle_status: string };
}

function operation(page: Page, designId: string) {
  return page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${designId}/operations`) && r.request().method() === 'POST');
}

test('an engineer proposes retiring a live pole; it stays live, the BOQ lists it, and the proposal persists and can be withdrawn',
  async ({ page }) => {
    const api = await apiClient();
    const designId = await changeDesign(api);
    await clear(api, designId);

    await loginUi(page);
    let popup = await openLivePopup(page, designId, POLE);
    await popup.getByRole('button', { name: 'Propose retirement' }).click();
    const form = popup.getByRole('form', { name: 'Propose retirement' });
    await form.getByLabel('Why is it to be retired?').fill('Leaning; replaced by the new route (e2e)');
    await settled(popup); // the expanded form changes the map popup's anchor and size
    const done = operation(page, designId);
    await form.getByRole('button', { name: 'Propose retirement' }).click();
    expect((await done).status()).toBe(200);
    await expect(popup.getByText('This design retires this asset at handover. Nothing is bought for it.')).toBeVisible();
    await expect(popup.getByText('Reason: Leaning; replaced by the new route (e2e)')).toBeVisible();

    const [c] = await changes(api, designId);                                                   // persisted
    expect([c.asset_code, c.change_kind, c.reason]).toEqual([POLE, 'RETIRE', 'Leaning; replaced by the new route (e2e)']);
    expect((await liveAsset(api, c.asset_id)).lifecycle_status).toBe('ACTIVE');                 // not before handover

    await page.getByRole('toolbar', { name: 'Design tools' }).getByRole('button', { name: 'BOQ', exact: true }).click();
    const retiring = page.getByRole('complementary', { name: 'Bill of quantities' }).getByRole('region', { name: 'To be retired' });
    await expect(retiring.getByRole('row', { name: /Pole \(existing, to be retired\)/ })).toBeVisible();

    popup = await openLivePopup(page, designId, POLE);                                               // fresh load
    const withdraw = popup.getByRole('button', { name: 'Withdraw retirement' });
    await expect(withdraw).toBeVisible();
    const released = operation(page, designId);                      // wait for the server, then for the popup
    await withdraw.click();
    expect((await released).status()).toBe(200);
    await expect(popup.getByRole('button', { name: 'Propose retirement' })).toBeVisible();
    await expect.poll(() => changes(api, designId)).toEqual([]);
    await api.dispose();
  });

test('retiring an asset that still carries a cable is a validation error; a proposed change shows before and after',
  async ({ page }) => {
    const api = await apiClient();
    const designId = await changeDesign(api);
    await clear(api, designId);
    await loginUi(page);

    // The closure ends the live feeder: retiring it is refused by validation (the proposal itself is recorded)
    let popup = await openLivePopup(page, designId, CLOSURE);
    await popup.getByRole('button', { name: 'Propose retirement' }).click();
    await popup.getByLabel('Why is it to be retired?').fill('e2e');
    await settled(popup);
    let done = operation(page, designId);
    await popup.getByRole('form', { name: 'Propose retirement' }).getByRole('button', { name: 'Propose retirement' }).click();
    expect((await done).status()).toBe(200);
    await expect(popup.getByRole('button', { name: 'Withdraw retirement' })).toBeVisible();
    const stored = (await (await api.get(`${API}/designs/${designId}/validation`)).json()).data;
    const issue = (stored.issues as { code: string; message: string }[]).find(i => i.code === 'RETIRED_ASSET_IN_USE');
    expect(issue?.message).toContain(`${CLOSURE} is to be retired but still carries`);
    let released = operation(page, designId);
    await popup.getByRole('button', { name: 'Withdraw retirement' }).click();
    expect((await released).status()).toBe(200);
    await expect.poll(() => changes(api, designId)).toEqual([]);

    // A proposed rename: the live closure keeps its name; the popup reads before -> after, also after a reload
    popup = await openLivePopup(page, designId, CLOSURE);
    await popup.getByRole('button', { name: 'Propose a change' }).click();
    const form = popup.getByRole('form', { name: 'Propose a change' });
    await form.getByLabel('Name').fill('Ref closure (renamed, e2e)');
    await form.getByLabel('Note (optional)').fill('survey name');
    await settled(popup);
    done = operation(page, designId);
    await form.getByRole('button', { name: 'Propose change' }).click();
    expect((await done).status()).toBe(200);
    const list = popup.getByRole('list', { name: 'Proposed changes' });
    await expect(list.getByText(/Name: .* → Ref closure \(renamed, e2e\)/)).toBeVisible();

    const [c] = await changes(api, designId);
    expect([c.change_kind, c.proposed, c.reason]).toEqual(['MODIFY', { name: 'Ref closure (renamed, e2e)' }, 'survey name']);
    expect((await liveAsset(api, c.asset_id)).name).not.toBe('Ref closure (renamed, e2e)');

    popup = await openLivePopup(page, designId, CLOSURE);
    await expect(popup.getByRole('list', { name: 'Proposed changes' }).getByText(/→ Ref closure \(renamed, e2e\)/)).toBeVisible();
    released = operation(page, designId);
    await popup.getByRole('button', { name: 'Withdraw change' }).click();
    expect((await released).status()).toBe(200);
    await expect(popup.getByRole('button', { name: 'Propose a change' })).toBeVisible();
    await expect.poll(() => changes(api, designId)).toEqual([]);
    await api.dispose();
  });

// Chunk 4.3: a popup whose form made it taller than the room around the asset used to run off the map, its submit
// button out of reach (found as an intermittent failure of the journeys above). In a short window that always happened.
test.describe('in a short window', () => {
  test.use({ viewport: { width: 1280, height: 560 } });

  test('the retire form stays inside the map and can be submitted', async ({ page }) => {
    const api = await apiClient();
    const designId = await changeDesign(api);
    await clear(api, designId);
    await loginUi(page);
    const popup = await openLivePopup(page, designId, POLE);
    await popup.getByRole('button', { name: 'Propose retirement' }).click();
    const form = popup.getByRole('form', { name: 'Propose retirement' });
    await form.getByLabel('Why is it to be retired?').fill('Short window (e2e)');
    await settled(popup);
    const map = (await page.locator('.maplibregl-map').first().boundingBox())!;
    const box = (await popup.boundingBox())!;
    expect(box.y, 'popup top inside the map').toBeGreaterThanOrEqual(map.y);
    expect(box.y + box.height, 'popup bottom inside the map').toBeLessThanOrEqual(map.y + map.height);
    const done = operation(page, designId);
    await form.getByRole('button', { name: 'Propose retirement' }).click();
    expect((await done).status()).toBe(200);
    expect((await changes(api, designId)).map(c => c.change_kind)).toEqual(['RETIRE']);
    await clear(api, designId);
  });
});
