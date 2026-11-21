// Chunk C.6 (DC-30, the hybrid): on an engine-made design (REF design A), a drop cable adjusted by hand gets its new
// length, and the design's Bill of quantities shows the drop metres changed by exactly that difference; undoing the
// adjustment puts the old metres back. The adjustment is the design's own manual operation (EDIT_CABLE_GEOM, as the
// "Redraw a cable" tool sends it), applied through the API; the screen is read after a reload. Real dev stack; the
// edit is undone at the end.
import { expect, test, type APIRequestContext, type Page } from '@playwright/test';
import { API, apiClient, ensureReuseDesign, loginUi } from './helpers';

test.describe.configure({ timeout: 240_000 });

type Feature = { geometry: { coordinates: number[][] }; properties: { kind: string; id: string; cable_category?: string; fiber_count?: number; length_m?: number; route_method?: string } };

/**
 * An interrupted run (the worker process died between the edit and its undo) leaves a drop redrawn by hand, and the next
 * run would then measure no change. The engine's drops on this design run straight to the premises (DIRECT, two
 * points), so any hand-drawn one is such a leftover: put it back straight before starting.
 */
async function restoreLeftovers(api: APIRequestContext, id: string): Promise<void> {
  for (const f of (await drops(api, id)).filter(d => d.properties.route_method === 'MANUAL_GEOMETRY')) {
    const c = f.geometry.coordinates;
    const res = await api.post(`${API}/designs/${id}/operations`, { data: { op: 'EDIT_CABLE_GEOM', id: f.properties.id, coordinates: [c[0], c.at(-1)] } });
    expect(res.ok(), await res.text()).toBeTruthy();
  }
  expect((await drops(api, id)).filter(d => d.properties.route_method === 'MANUAL_GEOMETRY')).toEqual([]);
}

async function drops(api: APIRequestContext, id: string): Promise<Feature[]> {
  const fc = (await (await api.get(`${API}/designs/${id}/features`)).json()).data as { features: Feature[] };
  return fc.features.filter(f => f.properties.kind === 'cable' && f.properties.cable_category === 'DROP');
}

/** The drop line's metres as the BOQ drawer shows them (e.g. "1,234.5 m") */
async function shownMetres(page: Page, id: string, item: RegExp): Promise<number> {
  const loaded = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${id}/features`) && r.ok(), { timeout: 60_000 });
  await page.goto(`/network?mode=design&design=${id}&panel=boq`);
  await loaded;
  const drawer = page.getByRole('complementary', { name: 'Bill of quantities' });
  const row = drawer.getByRole('row').filter({ has: page.getByRole('cell', { name: item }) }).first();
  await expect(row).toBeVisible({ timeout: 30_000 });
  const text = (await row.getByRole('cell').nth(1).innerText()).replace(/[^0-9.]/g, '');
  return Number(text);
}

test('a hand-adjusted engine cable gets its new length in the bill of quantities; undo restores it', async ({ page }) => {
  const api = await apiClient();
  const id = await ensureReuseDesign(api);                       // the engine-made reference design, editable
  const design = (await (await api.get(`${API}/designs/${id}`)).json()).data as { method: string };
  expect(design.method).toBe('auto');
  await restoreLeftovers(api, id);
  const drop = (await drops(api, id)).sort((a, b) => (b.properties.length_m ?? 0) - (a.properties.length_m ?? 0))[0];
  const fibres = drop.properties.fiber_count;
  const item = new RegExp(`^Drop cable${fibres ? `, ${fibres} fibres` : ''}`);
  const oldLength = drop.properties.length_m!;

  await loginUi(page);
  const before = await shownMetres(page, id, item);

  // Redraw it by hand with a dog-leg in the middle (several metres longer)
  const [[x0, y0], [x1, y1]] = [drop.geometry.coordinates[0], drop.geometry.coordinates.at(-1)!];
  const bend = [(x0 + x1) / 2 + 0.00008, (y0 + y1) / 2 + 0.00008];
  let res = await api.post(`${API}/designs/${id}/operations`, { data: { op: 'EDIT_CABLE_GEOM', id: drop.properties.id, coordinates: [[x0, y0], bend, [x1, y1]] } });
  expect(res.ok(), await res.text()).toBeTruthy();
  try {
    const newLength = (await drops(api, id)).find(f => f.properties.id === drop.properties.id)!.properties.length_m!;
    expect(newLength - oldLength).toBeGreaterThan(1);           // the cable has its new metres

    const after = await shownMetres(page, id, item);
    expect(after - before).toBeCloseTo(newLength - oldLength, 0); // the BOQ changed by exactly that (to its 0.1 m display)
    expect(Math.abs(after - before - (newLength - oldLength))).toBeLessThanOrEqual(0.15);
  } finally {
    res = await api.post(`${API}/designs/${id}/operations/undo`);
    expect(res.ok(), await res.text()).toBeTruthy();
  }
  expect((await drops(api, id)).find(f => f.properties.id === drop.properties.id)!.properties.length_m).toBe(oldLength);
  expect(await shownMetres(page, id, item)).toBe(before);
  await api.dispose();
});
