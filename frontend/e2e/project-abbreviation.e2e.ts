// Chunk C.9 (user, 2026-11-21): a project abbreviation identifies the project's devices -- in the browser, against the
// real dev backend:
//   - a new engineering project is given an abbreviation in the form (typed in any case, kept in capitals); it shows
//     next to the project name, after a reload too
//   - typing the same abbreviation for another project says it already exists and the project can't be created
//   - a device added to the project's design carries it (FAT-<TAG>-0001)
//   - at as-built capture the field engineer enters the id written on the installed device ("Device id"); it is a
//     submission for review, and once accepted it is the device's code
// Each run uses its own abbreviation (E + the run's time), so runs never collide. The database rules (uniqueness while
// held, release at handover, refusals) run against PostGIS in backend/tests/integration/test_project_abbreviation_db.py.
import { expect, test, type APIRequestContext } from '@playwright/test';
import { API, apiClient, loginUi } from './helpers';

test.describe.configure({ timeout: 240_000 });
const RUN = Date.now().toString(36).toUpperCase();
const TAG = `E${RUN}`.slice(0, 10);

async function data<T>(res: Awaited<ReturnType<APIRequestContext['get']>>): Promise<T> {
  expect(res.ok(), `${res.url()}: ${res.status()} ${await res.text()}`).toBeTruthy();
  return (await res.json()).data as T;
}

test('a project abbreviation is unique, identifies the project\'s devices, and gives way to the id on site', async ({ page }) => {
  const api = await apiClient();
  await loginUi(page);
  await page.goto('/projects');
  await expect(page.getByRole('heading', { name: 'Engineering projects' })).toBeVisible({ timeout: 20_000 });

  // ── Create a project with an abbreviation ─────────────────
  await page.getByRole('button', { name: /New engineering project/ }).click();
  const form = page.getByRole('form', { name: 'New engineering project' });
  await form.getByLabel('Project name').fill(`Abbreviation ${RUN}`);
  await form.getByRole('textbox', { name: /Abbreviation \(optional\)/ }).fill(TAG.toLowerCase());
  await expect(form.getByRole('textbox', { name: /Abbreviation \(optional\)/ })).toHaveValue(TAG);
  const created = page.waitForResponse(r => new URL(r.url()).pathname.endsWith('/projects') && r.request().method() === 'POST');
  await form.getByRole('button', { name: /Create project and open designs/ }).click();
  const project = (await (await created).json()).data as { id: string; abbreviation: string };
  expect(project.abbreviation).toBe(TAG);
  await expect(page).toHaveURL(new RegExp(`/projects/${project.id}`));
  await page.reload();
  await expect(page.getByLabel(`Abbreviation ${TAG}`)).toHaveText(`(${TAG})`, { timeout: 20_000 });

  // ── The same abbreviation for another project: it already exists ──
  await page.goto('/projects');
  await page.getByRole('button', { name: /New engineering project/ }).click();
  const second = page.getByRole('form', { name: 'New engineering project' });
  await second.getByLabel('Project name').fill(`Abbreviation again ${RUN}`);
  await second.getByRole('textbox', { name: /Abbreviation \(optional\)/ }).fill(TAG);
  await expect(second.getByRole('alert')).toContainText(`${TAG} already exists in your organisation`, { timeout: 15_000 });
  await expect(second.getByRole('button', { name: /Create project and open designs/ })).toBeDisabled();
  const direct = await api.post(`${API}/projects`, { data: { name: `Direct ${RUN}`, project_type: 'infrastructure', abbreviation: TAG } });
  expect(direct.status()).toBe(409);                                                   // the server refuses it too

  // ── A device added to the project's design carries the abbreviation ──
  const design = await data<{ id: string }>(await api.post(`${API}/projects/${project.id}/designs`, { data: { name: `Devices ${RUN}` } }));
  const op = (b: Record<string, unknown>) => api.post(`${API}/designs/${design.id}/operations`, { data: b })
    .then(r => data<{ operation: { asset_id: string } }>(r));
  const at = (dy: number) => ({ lng: 3.4268, lat: 6.4479 + dy });
  const fdt = (await op({ op: 'ADD_ASSET', asset_type: 'FDT', ...at(0) })).operation.asset_id;
  const fat = (await op({ op: 'ADD_ASSET', asset_type: 'FAT', ...at(0.0006) })).operation.asset_id;
  await op({ op: 'DRAW_CABLE', cable_category: 'BOX_TO_BOX', route: 'straight', fiber_count: 12, from: { asset_id: fdt }, to: { asset_id: fat } });
  type Feature = { properties: { kind: string; id: string; asset_code: string; asset_type?: string } };
  const features = async () => (await data<{ features: Feature[] }>(await api.get(`${API}/designs/${design.id}/features`))).features;
  const fatCode = (await features()).find(f => f.properties.id === fat)!.properties.asset_code;
  expect(fatCode).toMatch(new RegExp(`^FAT-${TAG}-\\d{4}$`));

  // ── Release, install, and enter the id written on the device ──
  for (const path of ['submit', 'boq/submit']) {
    const r = await data<{ id: string }>(await api.post(`${API}/designs/${design.id}/${path}`, { data: {} }));
    for (let i = 0; i < 2; i++) await data(await api.post(`${API}/approvals/${r.id}/decide`, { data: { decision: 'APPROVE' } }));
  }
  await data(await api.post(`${API}/designs/${design.id}/deploy`, { data: {} }));
  await data(await api.post(`${API}/designs/${design.id}/deployment/progress`, {
    data: { items: (await features()).map(f => ({ kind: f.properties.kind, id: f.properties.id })), action: 'install' } }));

  const loaded = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/deployment`) && r.ok(), { timeout: 60_000 });
  await page.goto(`/network?mode=design&design=${design.id}&panel=deployment`);
  await loaded;
  const updates = page.getByRole('region', { name: 'Field updates' });
  await updates.getByRole('button', { name: `Device id on site for ${fatCode}` }).click({ timeout: 30_000 });
  const entry = page.getByRole('form', { name: 'Device id on site' });
  await entry.getByLabel('Device id').fill(`SITE-${RUN}`);
  const sent = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/deployment/submissions`) && r.request().method() === 'POST');
  await entry.getByRole('button', { name: 'Submit for review' }).click();
  expect((await sent).status()).toBe(201);
  expect((await features()).find(f => f.properties.id === fat)!.properties.asset_code).toBe(fatCode);   // not before review

  const review = page.getByRole('region', { name: 'Field submissions' });
  const item = review.getByRole('listitem', { name: /^Device id on site/ });
  await expect(item).toContainText(`Its id on site is SITE-${RUN}`, { timeout: 30_000 });
  await expect(item).toContainText('no variation needed');
  await item.getByRole('button', { name: 'Accept' }).click();
  await expect(item).toContainText('Accepted', { timeout: 30_000 });
  expect((await features()).find(f => f.properties.id === fat)!.properties.asset_code).toBe(`SITE-${RUN}`);
});
