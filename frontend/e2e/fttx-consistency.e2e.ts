// FTTx design-consistency journey (dev stack): Upload Layers saves the
// customer-count field and advances only on an explicit Save and Continue;
// Review keeps the run's metadata; the map's device panel shows a FAT's own
// allocated customers. Builds an isolated run in the E2E tenant from a saved
// run's inputs (JSON {config, layers}) given by FTTX_E2E_INPUTS; skipped
// without it. Never touches the source run.
import { existsSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { expect, test, type APIRequestContext } from '@playwright/test';
import { API, apiClient, loginUi } from './helpers';

const INPUTS = process.env.FTTX_E2E_INPUTS ?? '';
type FC = { features: { geometry: { type: string; coordinates: unknown } | null; properties: Record<string, unknown> }[] };

test.skip(!INPUTS || !existsSync(INPUTS), 'set FTTX_E2E_INPUTS to a saved run export');
test.setTimeout(6 * 60_000);

const LABEL: Record<string, string> = { road: 'Roads', homepass: 'Homepasses', pole: 'Poles', pickup: 'Pickup Points' };

async function waitForRun(api: APIRequestContext, id: string) {
  for (let i = 0; i < 120; i++) {
    const run = await (await api.get(`${API}/fttx-designer/runs/${id}/status`)).json();
    if (['completed', 'failed', 'cancelled'].includes(run.status)) return run;
    await new Promise(r => setTimeout(r, 2000));
  }
  throw new Error('run did not finish');
}

/** Screen position of a lng/lat after fitBounds(box, {padding: 90, maxZoom: 17}). */
function project(box: number[], size: { width: number; height: number }, lng: number, lat: number) {
  const mx = (x: number) => (x + 180) / 360;
  const my = (y: number) => (1 - Math.log(Math.tan(Math.PI / 4 + (y * Math.PI) / 360)) / Math.PI) / 2;
  const [x0, x1, y0, y1] = [mx(box[0]), mx(box[2]), my(box[3]), my(box[1])];
  const scale = Math.min(512 * 2 ** 17,Math.min((size.width - 180) / (x1 - x0), (size.height - 180) / (y1 - y0)));
  return { x: size.width / 2 + (mx(lng) - (x0 + x1) / 2) * scale, y: size.height / 2 + (my(lat) - (y0 + y1) / 2) * scale };
}

test('FTTx upload, review and FAT customer panel', async ({ page }) => {
  const saved = JSON.parse(readFileSync(INPUTS, 'utf-8')) as { config: Record<string, unknown>; layers: Record<string, FC> };
  const api = await apiClient();
  // The saved field is deliberately wrong: the wizard must refuse to continue until a valid one is saved.
  const config = { ...saved.config, homepass_field_name: 'not_a_field' };
  const created = await (await api.post(`${API}/fttx-designer/runs`, { data: { name: 'E2E consistency check', config } })).json();
  const runId = created.id as string;

  const dir = mkdtempSync(join(tmpdir(), 'fttx-e2e-'));
  await loginUi(page);
  await page.goto(`/fttx-designer/${runId}`);
  await expect(page.getByRole('heading', { name: 'Input layers' })).toBeVisible({ timeout: 30_000 });
  for (const key of ['road', 'homepass', 'pole', 'pickup']) {
    if (!saved.layers[key]) continue;
    const file = join(dir, `${key}.geojson`);
    writeFileSync(file, JSON.stringify({ type: 'FeatureCollection', ...saved.layers[key] }));
    await page.getByLabel(`Upload ${LABEL[key]}`).setInputFiles(file);
    await expect(page.getByText(`${key}.geojson`)).toBeVisible({ timeout: 30_000 });
  }
  // The final required upload makes the run ready, but the user stays here.
  await expect(page.getByText('3 of 3 required uploaded')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Input layers' })).toBeVisible();
  const cont = page.getByRole('button', { name: 'Save and Continue' });
  await expect(page.getByText(/The saved field "not_a_field" is not on the current homepass layer/)).toBeVisible();
  await expect(cont).toBeDisabled();

  await page.getByRole('combobox', { name: /Homepass Field/ }).click();
  await page.getByRole('listbox').getByRole('option', { name: 'Name', exact: true }).click();
  await expect(cont).toBeEnabled({ timeout: 15_000 });
  const afterSave = await (await api.get(`${API}/fttx-designer/runs/${runId}`)).json();
  expect(afterSave.name).toBe('E2E consistency check');
  expect(afterSave.config).toMatchObject({ homepass_field_name: 'Name', project_code: saved.config.project_code, region: saved.config.region, state: saved.config.state, country: saved.config.country });

  await page.reload();   // ready, but still on Upload Layers before the click
  await expect(page.getByRole('heading', { name: 'Input layers' })).toBeVisible();

  await page.setViewportSize({ width: 375, height: 812 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
  await page.screenshot({ path: 'e2e/.artifacts/fttx-upload-mobile.png', fullPage: true });
  await page.setViewportSize({ width: 1280, height: 800 });

  await page.getByRole('button', { name: 'Go to Configuration' }).click();
  await expect(page.getByRole('textbox', { name: /splitter library|attenuation/i })).toHaveCount(0);
  await page.getByRole('button', { name: 'Go to Upload Layers' }).click();

  await page.getByRole('button', { name: 'Save and Continue' }).click();
  await expect(page.getByRole('button', { name: /Run Design/ })).toBeVisible();
  for (const v of ['Name', String(saved.config.project_code), String(saved.config.region), String(saved.config.state), String(saved.config.country)]) {
    await expect(page.getByText(v, { exact: true }).first()).toBeVisible();
  }
  await page.screenshot({ path: 'e2e/.artifacts/fttx-review.png', fullPage: true });

  await page.getByRole('button', { name: /Run Design/ }).click();
  const done = await waitForRun(api, runId);
  expect(done.status, done.error_message ?? '').toBe('completed');

  // Device panel: pick a FAT that has later FATs in its cascade.
  const results = await (await api.get(`${API}/fttx-designer/runs/${runId}/results`)).json();
  // A pickup layer declaring its own CRS (UTM) is stored as WGS84, so the
  // feeder cables get real geometry instead of null.
  if (saved.layers.pickup) {
    const feeders = (results.output_layers.feeder?.features ?? []) as FC['features'];
    expect(feeders.length).toBeGreaterThan(0);
    for (const f of feeders) expect(f.geometry, 'feeder geometry').not.toBeNull();
  }
  const fats = results.output_layers.fat.features as FC['features'];
  const byName = new Map(fats.map(f => [String(f.properties.Name), f]));
  const target = fats.find(f => f.properties.to_device && byName.has(String(f.properties.to_device)))!;
  const box = [Infinity, Infinity, -Infinity, -Infinity];
  const visit = (c: unknown): void => { if (Array.isArray(c) && typeof c[0] === 'number') { box[0] = Math.min(box[0], c[0]); box[1] = Math.min(box[1], c[1] as number); box[2] = Math.max(box[2], c[0]); box[3] = Math.max(box[3], c[1] as number); } else if (Array.isArray(c)) c.forEach(visit); };
  for (const layer of Object.values(results.output_layers) as FC[]) for (const f of layer.features ?? []) visit(f.geometry?.coordinates);

  await page.goto(`/network?fttxRun=${runId}`);
  const canvas = page.locator('canvas.maplibregl-canvas').first();
  await expect(canvas).toBeVisible();
  await page.waitForTimeout(4000);
  const size = (await canvas.boundingBox())!;
  const [lng, lat] = target.geometry!.coordinates as number[];
  const at = project(box, size, lng, lat);
  await page.mouse.click(size.x + at.x, size.y + at.y);
  const panel = page.getByRole('complementary', { name: 'Device connections' });
  await expect(panel).toBeVisible({ timeout: 10_000 });
  const shown = (await panel.locator('header strong').innerText()).trim();
  const selected = byName.get(shown);
  test.info().annotations.push({ type: 'selected', description: shown });
  expect(selected, `panel opened ${shown}`).toBeTruthy();
  const metric = panel.getByText('Customers downstream', { exact: true }).locator('xpath=preceding-sibling::strong');
  await expect(metric).toHaveText(String(selected!.properties.total_customers));
  await page.screenshot({ path: 'e2e/.artifacts/fttx-fat-panel.png' });

  // Pole-to-pole mode: box-to-box cables span straight from device pole to
  // device pole (corner poles kept). A vertex off a pole only appears where
  // even a span between neighbouring poles would leave the street, so the
  // cable follows the street there instead: that must stay rare.
  if (saved.config.b2b_routing_mode === 'pole_to_pole') {
    const poles = new Set((results.output_layers.pole_output?.features ?? [] as FC['features'])
      .map((f: FC['features'][number]) => (f.geometry?.coordinates as number[]).map(v => v.toFixed(7)).join(',')));
    const interior = (results.output_layers.b2b.features as FC['features']).flatMap(f =>
      (f.geometry!.coordinates as number[][]).slice(1, -1).map(c => c.map(v => v.toFixed(7)).join(',')));
    const offPole = interior.filter(k => !poles.has(k));
    test.info().annotations.push({ type: 'b2b vertices', description: `${interior.length} interior, ${offPole.length} street-following` });
    expect(offPole.length, 'street-following B2B vertices').toBeLessThanOrEqual(Math.ceil(interior.length * 0.05));
    // Device-to-device spans: far fewer vertices than one per pole.
    expect(interior.length).toBeLessThan((results.output_layers.b2b.features as FC['features']).length * 3);
    await panel.getByRole('button', { name: 'Close device connections' }).click();
    await page.mouse.move(size.x + at.x, size.y + at.y);
    for (let i = 0; i < 6; i++) { await page.mouse.wheel(0, -300); await page.waitForTimeout(250); }
    await page.waitForTimeout(1500);
    await page.screenshot({ path: 'e2e/.artifacts/fttx-pole-hops.png' });
  }
  await api.dispose();
});
