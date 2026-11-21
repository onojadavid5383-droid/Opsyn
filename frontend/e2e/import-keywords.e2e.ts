// Chunk C.7 (DC-32): each organisation's import keywords, set in the product catalogue, decide whether imported
// structures are new or already exist -- in the browser, against the real dev backend:
//   - in the catalogue's "Import keywords" tab an admin sets the manhole keywords; they persist across a reload
//   - a design's manhole import (API, as the other journeys enter bulk data) is then classified: a file with an unknown
//     code for an "existing" manhole is rejected naming the row; a file with a live manhole's code and a new one is
//     saved, with both counted on the design
//   - the keywords are removed again in the UI (the dev tenant is shared by every journey), and that persists
// The complete rules run against PostGIS in backend/tests/integration/test_import_keywords_db.py.
import { expect, test, type APIRequestContext, type Page } from '@playwright/test';
import { API, apiClient, loginUi } from './helpers';

test.describe.configure({ timeout: 240_000 });
const RUN = Date.now().toString(36).toUpperCase();
const PROJECT = 'E2E import keywords';

async function data<T>(res: Awaited<ReturnType<APIRequestContext['get']>>): Promise<T> {
  expect(res.ok(), `${res.url()}: ${res.status()} ${await res.text()}`).toBeTruthy();
  return (await res.json()).data as T;
}

async function manholes(page: Page) {
  await page.goto('/catalogue');
  await expect(page.getByRole('heading', { name: 'Product catalogue' })).toBeVisible({ timeout: 15_000 });
  await page.getByRole('tab', { name: 'Import keywords' }).click();
  const region = page.getByRole('region', { name: 'Manholes' });
  await expect(region).toBeVisible({ timeout: 15_000 });
  return region;
}

const point = (i: number, props: Record<string, unknown>) =>
  ({ type: 'Feature', properties: props, geometry: { type: 'Point', coordinates: [3.4300 + i * 0.0003, 6.4500] } });

async function upload(api: APIRequestContext, designId: string, features: unknown[]) {
  const body = Buffer.from(JSON.stringify({ type: 'FeatureCollection', features }));
  return data<{ status: string; feature_count: number; errors: { row: number; error: string }[] }>(
    await api.post(`${API}/designs/${designId}/inputs/manhole?mode=replace`, {
      multipart: { file: { name: 'manholes.geojson', mimeType: 'application/geo+json', buffer: body } },
    }));
}

test('an admin sets manhole import keywords; imports are classified by them; removing them persists', async ({ page }) => {
  const api = await apiClient();
  await loginUi(page);
  let region = await manholes(page);
  if (await region.getByRole('button', { name: 'Remove keywords' }).isVisible()) {      // left over by an aborted run
    await region.getByRole('button', { name: 'Remove keywords' }).click();
    await expect(region.getByRole('button', { name: 'Set keywords' })).toBeVisible();
  }

  // ── Set the keywords in the UI; they persist ─────────────
  await region.getByRole('button', { name: 'Set keywords' }).click();
  await region.getByLabel('Attribute that says new or existing').fill('State');
  await region.getByLabel(/Keywords meaning new/).fill('Planned, Proposed');
  await region.getByLabel(/Keywords meaning existing/).fill('Built');
  await region.getByLabel(/asset code/).fill('Code');
  await region.getByRole('button', { name: 'Save' }).click();
  await expect(region.getByText('Planned, Proposed')).toBeVisible();
  region = await manholes(page);
  await expect(region.getByText('Planned, Proposed')).toBeVisible();
  await expect(region.getByText('Built', { exact: true })).toBeVisible();

  try {
    // ── An import under them (API) ─────────────────────────
    const live = await data<{ items: { asset_code: string }[] }>(
      await api.get(`${API}/network/assets`, { params: { type: 'MANHOLE', status: 'ACTIVE', size: 1 } }));
    const projects = await data<{ items: { id: string; name: string }[] }>(await api.get(`${API}/projects`, { params: { category: 'engineering' } }));
    const projectId = projects.items.find(p => p.name === PROJECT)?.id
      ?? (await data<{ id: string }>(await api.post(`${API}/projects`, { data: { name: PROJECT, project_type: 'infrastructure' } }))).id;
    const design = await data<{ id: string }>(await api.post(`${API}/projects/${projectId}/designs`, { data: { name: `Keywords ${RUN}` } }));

    const bad = await upload(api, design.id, [point(0, { State: 'planned' }), point(1, { state: 'BUILT', code: `NOPE-${RUN}` }),
                                              point(2, { State: 'maybe' })]);
    expect(bad.status).toBe('rejected');
    expect(bad.errors.map(e => e.row).sort()).toEqual([2, 3]);
    expect(bad.errors.find(e => e.row === 2)!.error).toContain(`existing manhole 'NOPE-${RUN}' is not a live manhole`);
    expect(bad.errors.find(e => e.row === 3)!.error).toContain("'maybe' in 'State' is neither a new nor an existing keyword");

    const good = [point(0, { State: 'Proposed' }),
                  ...(live.items.length ? [point(1, { State: 'built', Code: live.items[0].asset_code })] : [])];
    const ok = await upload(api, design.id, good);
    expect(ok.status, JSON.stringify(ok.errors)).toBe('saved');
    expect(ok.feature_count).toBe(good.length);
    const saved = await data<{ input_counts: Record<string, number> }>(await api.get(`${API}/designs/${design.id}`));
    expect(saved.input_counts.manhole).toBe(good.length);
  } finally {
    // ── Remove them again in the UI; that persists ─────────
    region = await manholes(page);
    await region.getByRole('button', { name: 'Remove keywords' }).click();
    await expect(region.getByText(/imported without being classified/)).toBeVisible();
    region = await manholes(page);
    await expect(region.getByText(/imported without being classified/)).toBeVisible();
  }
});
