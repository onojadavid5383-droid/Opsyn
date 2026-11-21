// Chunk 2.5: the BOQ from preparation to a frozen record.
// In the design's BOQ drawer: the priced lines; one shown on the map; a template loaded; one of its items removed with a
// reason; an item added with a reason. Then (API) design approved, BOQ submitted and approved. In the BOQ Manager: the
// BOQ listed, opened, approved with its amount; after a catalogue rate change and a reload it still shows the approved
// rate; "On map" highlights the line's features. Real dev backend; own design ("REF design B (e2e)"); everything this
// run creates is removed or retired at the end, and the design is reopened.
import { expect, test, type APIRequestContext, type Page } from '@playwright/test';
import { API, REF_PROJECT, apiClient, loginUi, makeEditable } from './helpers';

test.describe.configure({ mode: 'serial', timeout: 300_000 });
const DESIGN = 'REF design B (e2e)';
const RUN = Date.now().toString(36).toUpperCase();
const FAT = `E2E-FAT-${RUN}`, CLAMP = `E2E-CLAMP-${RUN}`, BRACKET = `E2E-BRACKET-${RUN}`, PERMIT = `E2E-PERMIT-${RUN}`;
const KIT = `E2E FAT kit ${RUN}`;
const MAPPING_NOTE = 'e2e boq-manager';

async function data<T>(res: Awaited<ReturnType<APIRequestContext['get']>>): Promise<T> {
  expect(res.ok(), `${res.url()}: ${res.status()} ${await res.text()}`).toBeTruthy();
  return (await res.json()).data as T;
}
const post = <T,>(api: APIRequestContext, path: string, body: unknown) => api.post(`${API}${path}`, { data: body }).then(r => data<T>(r));

async function boqDesign(api: APIRequestContext): Promise<string> {
  const list = await data<{ id: string; name: string }[]>(await api.get(`${API}/projects/${REF_PROJECT}/designs`));
  const found = list.find(d => d.name === DESIGN);
  const id = found?.id ?? (await post<{ id: string }>(api, `/projects/${REF_PROJECT}/designs`, { name: DESIGN })).id;
  await makeEditable(api, id);
  const fc = await data<GeoJSON.FeatureCollection>(await api.get(`${API}/designs/${id}/features`));
  if (!fc.features.some(f => f.properties?.asset_type === 'FAT')) {            // FDT -> FAT -> FAT, once
    const at = (dy: number) => ({ lng: 3.427, lat: 6.448 + dy });
    const op = (b: Record<string, unknown>) => post<{ operation: { asset_id: string } }>(api, `/designs/${id}/operations`, b);
    const fdt = (await op({ op: 'ADD_ASSET', asset_type: 'FDT', ...at(0) })).operation.asset_id;
    const f1 = (await op({ op: 'ADD_ASSET', asset_type: 'FAT', ...at(0.0006) })).operation.asset_id;
    const f2 = (await op({ op: 'ADD_ASSET', asset_type: 'FAT', ...at(0.0012) })).operation.asset_id;
    for (const [a, b] of [[fdt, f1], [f1, f2]]) {
      await op({ op: 'DRAW_CABLE', cable_category: 'BOX_TO_BOX', route: 'straight', fiber_count: 12,
                 from: { asset_id: a }, to: { asset_id: b } });
    }
  }
  return id;
}

async function clearChoices(api: APIRequestContext, id: string) {
  const c = await data<{ templates: { template_id: string }[]; adjustments: { id: string; kind: string }[] }>(
    await api.get(`${API}/designs/${id}/boq-choices`));
  for (const t of c.templates) await data(await api.delete(`${API}/designs/${id}/boq-templates/${t.template_id}`));
  for (const a of (await data<{ adjustments: { id: string }[] }>(await api.get(`${API}/designs/${id}/boq-choices`))).adjustments) {
    await data(await api.delete(`${API}/designs/${id}/boq-adjustments/${a.id}`));
  }
}

async function catalogue(api: APIRequestContext) {
  // a FAT mapping left by an interrupted run of this journey goes first (only ours: matched by its note)
  for (const m of await data<{ id: string; note: string | null }[]>(await api.get(`${API}/catalogue/mappings`))) {
    if (m.note === MAPPING_NOTE) await data(await api.delete(`${API}/catalogue/mappings/${m.id}`));
  }
  const prod = (code: string, rate: string) => post<{ id: string }>(api, '/catalogue/products',
    { product_code: code, product_name: `${code.split('-')[1].toLowerCase()} (${RUN})`, unit: 'each', standard_cost: rate });
  const ids = { fat: (await prod(FAT, '29547')).id, clamp: (await prod(CLAMP, '75.50')).id,
                bracket: (await prod(BRACKET, '1250')).id, permit: (await prod(PERMIT, '50000')).id };
  const mapping = await post<{ id: string }>(api, '/catalogue/mappings',
    { feature_kind: 'asset', feature_type: 'FAT', product_id: ids.fat, note: MAPPING_NOTE });
  const kit = await post<{ id: string }>(api, '/catalogue/templates', { name: KIT, feature_kind: 'asset', feature_type: 'FAT',
    items: [{ product_id: ids.clamp, quantity: 4 }, { product_id: ids.bracket, quantity: 1 }] });
  return { ids, mapping: mapping.id, kit: kit.id };
}

/** Click, then wait for the server's answer before checking the screen (under load a reply can take seconds) */
async function clickAndWait(page: Page, button: ReturnType<Page['getByRole']>, path: RegExp) {
  const answered = page.waitForResponse(r => path.test(new URL(r.url()).pathname) && r.request().method() !== 'GET');
  await button.click();
  expect((await answered).status()).toBeLessThan(300);
}

function drawerLine(page: Page, group: string, code: string) {
  return page.getByRole('region', { name: 'Priced BOQ' }).getByRole('region', { name: group })
    .getByRole('row', { name: new RegExp(`^${code} `) });
}

test('a BOQ is prepared in the design, approved, and stays frozen in the BOQ Manager', async ({ page }) => {
  const api = await apiClient();
  const designId = await boqDesign(api);
  await clearChoices(api, designId);
  const cat = await catalogue(api);
  try {
    await loginUi(page);
    await page.goto(`/network?mode=design&design=${designId}`);
    await page.getByRole('toolbar', { name: 'Design tools' }).getByRole('button', { name: 'BOQ', exact: true }).click({ timeout: 30_000 });
    const priced = page.getByRole('region', { name: 'Priced BOQ' });

    // The design's two FATs, priced through the mapping; shown on the map
    await expect(drawerLine(page, 'From the design', FAT)).toContainText('59,094.00', { timeout: 15_000 });
    await drawerLine(page, 'From the design', FAT).getByRole('button', { name: `Show ${FAT} on the map` }).click();
    await expect(priced.getByRole('status')).toHaveText(`Showing 2 features of ${FAT} on the map.`);

    // A template linked to FATs: its items for both
    await priced.getByLabel('Template to load').selectOption({ label: KIT });
    await clickAndWait(page, priced.getByRole('button', { name: 'Load template' }), /\/boq-templates$/);
    await expect(drawerLine(page, 'From templates', CLAMP)).toContainText('8 each');
    await expect(drawerLine(page, 'From templates', BRACKET)).toContainText('2 each');

    // Remove the bracket, with a reason; it stays listed as removed
    await drawerLine(page, 'From templates', BRACKET).getByRole('button', { name: 'Remove…' }).click();
    const remove = priced.getByRole('form', { name: new RegExp(`^Remove ${BRACKET}`) });
    await remove.getByLabel("Why isn't it needed?").fill('Brackets come with the FAT enclosure');
    await clickAndWait(page, remove.getByRole('button', { name: 'Remove it' }), /\/boq-adjustments$/);
    await expect(drawerLine(page, 'From templates', BRACKET)).toHaveCount(0);
    await expect(priced.getByRole('list', { name: 'Removed template items' })).toContainText('Brackets come with the FAT enclosure');

    // Add a permit by hand, with a reason
    await priced.getByRole('button', { name: 'Add an item…' }).click();
    const add = priced.getByRole('form', { name: 'Add an item' });
    await add.getByLabel('Product').selectOption({ label: `${PERMIT} · permit (${RUN})` });
    await add.getByLabel('Why is it needed?').fill('LGA road-crossing permit');
    await clickAndWait(page, add.getByRole('button', { name: 'Add item' }), /\/boq-adjustments$/);
    await expect(drawerLine(page, 'Added by hand', PERMIT)).toContainText('LGA road-crossing permit');
    // 2 x 29,547 + 8 x 75.50 + 50,000 = 109,698.00
    await expect(priced.getByLabel('BOQ amount')).toContainText('NGN 109,698.00');

    // Approve the design and the BOQ (API; the e2e account is an admin, who may decide their own requests)
    const design = await post<{ id: string }>(api, `/designs/${designId}/submit`, {});
    for (let i = 0; i < 2; i++) await post(api, `/approvals/${design.id}/decide`, { decision: 'APPROVE' });
    const boq = await post<{ id: string }>(api, `/designs/${designId}/boq/submit`, {});
    for (let i = 0; i < 2; i++) await post(api, `/approvals/${boq.id}/decide`, { decision: 'APPROVE' });

    // 2.8: release names exactly what goes to construction -- this approved BOQ, for this design version
    const boqNumber = (await data<{ baseline: { boq_number: string } }>(await api.get(`${API}/boqs/${boq.id}`))).baseline.boq_number;
    const deployLoaded = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${designId}/deployment`) && r.ok(), { timeout: 60_000 });
    await page.goto(`/network?mode=design&design=${designId}&panel=deployment`);
    await deployLoaded;
    await expect(page.getByLabel('What is released')).toContainText(`Released with BOQ ${boqNumber}`, { timeout: 30_000 });

    // The BOQ Manager: listed, opened, approved with its amount
    await page.goto('/boqs');
    await page.getByLabel('Search BOQs').fill(DESIGN);
    const row = page.getByRole('table', { name: 'BOQs' }).getByRole('row').filter({ hasText: 'NGN 109,698.00' }).first();
    await expect(row).toContainText('Approved', { timeout: 15_000 });
    await expect(row).toContainText('Child');                         // 2.6: the project already had an approved BOQ
    await row.click();
    await expect(page).toHaveURL(new RegExp(`/boqs/${boq.id}$`));
    const summary = page.getByLabel('BOQ summary');
    await expect(summary).toContainText('Approved');
    await expect(summary).toContainText('NGN 109,698.00');
    const fatRow = page.getByRole('table', { name: 'Priced products' }).getByRole('row', { name: new RegExp(`^${FAT} `) });
    await expect(fatRow).toContainText('29,547.00');

    // 2.6: its place in the project's chain, and what changed against its parent
    const chain = page.getByRole('navigation', { name: 'BOQ chain' });
    await expect(chain).toContainText('Child BOQ');
    const me = chain.locator('[aria-current="page"]');
    await expect(me).toHaveText(/-BOQ-\d{4}$/);
    await page.getByRole('tab', { name: /Changes vs parent/ }).click();
    await expect(page.getByText(/Compared with its parent .*-(M)?BOQ-\d{4}/)).toBeVisible();
    await page.getByRole('tab', { name: /Products/ }).click();

    // The catalogue rate goes up; after a reload the approved BOQ keeps its rate and amount
    await api.patch(`${API}/catalogue/products/${cat.ids.fat}`, { data: { standard_cost: '31000' } }).then(r => data(r));
    await page.reload();
    await expect(page.getByRole('table', { name: 'Priced products' }).getByRole('row', { name: new RegExp(`^${FAT} `) }))
      .toContainText('29,547.00', { timeout: 15_000 });
    await expect(page.getByLabel('BOQ summary')).toContainText('NGN 109,698.00');

    // "On map": the design opens with the line's features highlighted
    await page.getByRole('table', { name: 'Priced products' }).getByRole('link', { name: `Show ${FAT} on the map` }).click();
    await expect(page.getByRole('status').filter({ hasText: 'BOQ' })).toHaveText('Showing 2 BOQ features on the map.', { timeout: 20_000 });
  } finally {
    await makeEditable(api, designId);
    await clearChoices(api, designId);
    await api.delete(`${API}/catalogue/mappings/${cat.mapping}`);
    await api.patch(`${API}/catalogue/templates/${cat.kit}`, { data: { is_active: false } });
    for (const pid of Object.values(cat.ids)) await api.patch(`${API}/catalogue/products/${pid}`, { data: { is_active: false } });
    await api.dispose();
  }
});
