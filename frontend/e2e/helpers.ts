// Shared setup for the browser journeys (dev stack + the FTTx reference fixture).
// Credentials come from OPSYN_E2E_EMAIL / OPSYN_E2E_PASSWORD, else from the gitignored file written by
// backend/scripts/create_e2e_user.py. They are never logged.
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { expect, request, type APIRequestContext, type Page } from '@playwright/test';

export const API = process.env.OPSYN_E2E_API ?? 'http://localhost:8000/api/v1';
export const REF_PROJECT = '0a000000-0000-4000-8000-0000000000a1';
export const REF_DESIGN_NAME = 'REF design A';

export function credentials(which: 'engineer' | 'inspector' = 'engineer'): { email: string; password: string } {
  if (which === 'engineer' && process.env.OPSYN_E2E_EMAIL && process.env.OPSYN_E2E_PASSWORD) {
    return { email: process.env.OPSYN_E2E_EMAIL, password: process.env.OPSYN_E2E_PASSWORD };
  }
  // chunk 4.3 (DC-38): a second account records inspections and verifies fixes -- never the one who accepts
  const name = which === 'engineer' ? '.e2e-credentials.json' : '.e2e-inspector-credentials.json';
  const file = resolve(process.cwd(), '../backend', name);   // playwright runs from frontend/
  return JSON.parse(readFileSync(file, 'utf-8'));
}

export async function loginUi(page: Page): Promise<void> {
  const { email, password } = credentials();
  await page.goto('/login');
  await page.getByLabel('Email Address').fill(email);
  await page.getByLabel('Password').fill(password);
  await page.getByRole('button', { name: 'Sign In to Opsyn' }).click();
  await expect(page).not.toHaveURL(/\/login$/);
}

export async function apiClient(which: 'engineer' | 'inspector' = 'engineer'): Promise<APIRequestContext> {
  const { email, password } = credentials(which);
  const anon = await request.newContext();
  const res = await anon.post(`${API}/auth/login`, { data: { email, password } });
  expect(res.status(), 'e2e login').toBe(200);
  const token = (await res.json()).data.access_token as string;
  await anon.dispose();
  return request.newContext({ extraHTTPHeaders: { authorization: `Bearer ${token}` } });
}

async function data<T>(res: Awaited<ReturnType<APIRequestContext['get']>>, what: string): Promise<T> {
  expect(res.ok(), `${what}: ${res.status()} ${await res.text()}`).toBeTruthy();
  return (await res.json()).data as T;
}

export async function refDesignId(api: APIRequestContext): Promise<string> {
  const designs = await data<{ id: string; name: string }[]>(await api.get(`${API}/projects/${REF_PROJECT}/designs`), 'designs');
  const d = designs.find(x => x.name === REF_DESIGN_NAME);
  expect(d, 'reference design seeded (scripts/seed_fttx_reference.py)').toBeTruthy();
  return d!.id;
}

/** Back to an editable state: withdraw a pending design review, reopen an approved design. */
export async function makeEditable(api: APIRequestContext, designId: string): Promise<void> {
  const design = await data<{ status: string }>(await api.get(`${API}/designs/${designId}`), 'design');
  if (design.status === 'UNDER_REVIEW') {
    const a = await data<{ requests: { id: string; status: string; subject_type: string }[] }>(
      await api.get(`${API}/designs/${designId}/approvals`), 'approvals');
    for (const r of a.requests.filter(x => x.status === 'PENDING' && x.subject_type === 'DESIGN_VERSION')) {
      await data(await api.post(`${API}/approvals/${r.id}/withdraw`), 'withdraw');
    }
  } else if (design.status === 'APPROVED') {
    await data(await api.post(`${API}/designs/${designId}/reopen`), 'reopen');
  }
}

/** The reference design with an auto design that reuses the live pole; generated only when it doesn't yet. */
export async function ensureReuseDesign(api: APIRequestContext): Promise<string> {
  const id = await refDesignId(api);
  await makeEditable(api, id);
  const boq = await data<{ quantities: { item: string }[] }>(await api.get(`${API}/designs/${id}/boq`), 'boq');
  if (boq.quantities.some(q => q.item === 'Pole (reused from the network)')) return id;
  await data(await api.post(`${API}/designs/${id}/generate`, { data: { engine_config: { coverage_pct: 100 }, replace: true } }),
    'generate');
  await expect.poll(async () => {
    const s = await data<{ status: string; error_message: string | null }>(await api.get(`${API}/designs/${id}/generate/status`), 'status');
    if (s.status === 'failed') throw new Error(`auto design failed: ${s.error_message}`);
    return s.status;
  }, { timeout: 180_000, intervals: [2_000] }).toBe('completed');
  return id;
}

/**
 * Open a design on the map and pick a LIVE asset with the map search (design mode: live assets aren't clickable).
 * Returns its popup. The first result may take a while: in Vite dev mode the page's first load sends hundreds of
 * module, tile and API requests to one origin, and the search queues behind them (the endpoint itself takes ~30 ms;
 * measured in chunk 1.5d). So the first match gets 15 s, not the default 5.
 */
export async function openLivePopup(page: Page, designId: string, code: string) {
  const loaded = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${designId}/asset-changes`) && r.request().method() === 'GET');
  await page.goto(`/network?mode=design&design=${designId}`);
  await loaded;
  await page.getByRole('button', { name: 'Open asset search' }).click();
  const search = page.getByRole('combobox', { name: 'Find an asset' });
  await search.fill(code);
  // Wait for the match to be the highlighted option, then choose it with the keyboard (Enter chooses)
  await expect(page.getByRole('listbox', { name: 'Matching assets' })
    .getByRole('option', { name: new RegExp(code), selected: true })).toBeVisible({ timeout: 45_000 });   // the search can take seconds on a loaded dev stack
  await search.press('Enter');
  const popup = page.getByRole('dialog', { name: code });
  await expect(popup).toBeVisible();
  await settled(popup);
  return popup;
}

/**
 * Wait until a map popup stops moving. The popup is anchored to the map, which is still flying to the asset (and may
 * re-frame when the design loads); on a slow host that takes seconds, and a click made meanwhile can land on whatever
 * slides under the pointer (seen: the button took focus but no click fired). A person waits for it to settle; so do we.
 */
export async function settled(locator: ReturnType<Page['getByRole']>, timeoutMs = 20_000): Promise<void> {
  const deadline = Date.now() + timeoutMs;
  let last = '';
  let same = 0;
  while (Date.now() < deadline) {
    const b = await locator.boundingBox();
    const key = b ? [b.x, b.y, b.width, b.height].map(v => Math.round(v)).join(',') : '';
    same = key && key === last ? same + 1 : 0;
    if (same >= 3) return;                       // unchanged across ~750 ms
    last = key;
    await locator.page().waitForTimeout(250);
  }
  throw new Error(`The popup kept moving for ${timeoutMs} ms`);
}

/**
 * Chunk 4.3 (DC-38): the inspector account records a PASSED inspection (FINAL by default) with uploaded evidence, so
 * the engineer account (the acceptor) can accept. Returns the inspection id.
 */
export async function passFinalInspection(inspector: APIRequestContext, designId: string, kind = 'FINAL', pkg?: string): Promise<string> {
  const { createHash } = await import('node:crypto');
  const base = `${API}/designs/${designId}/deployment`;
  // `pkg` (chunk 4.4) names the package when the design has several in construction
  const i = await data<{ id: string }>(await inspector.post(`${base}/inspections`, { data: { kind, result: 'PASS' }, params: pkg ? { package: pkg } : {} }), 'inspection');
  const bytes = Buffer.from(`${kind} inspection ${designId} ${Date.now()}`);
  const e = await data<{ id: string }>(await inspector.post(`${base}/check-evidence`, { data: {
    filename: 'inspection.txt', content_type: 'text/plain', size_bytes: bytes.length,
    sha256: createHash('sha256').update(bytes).digest('hex'), inspection_id: i.id } }), 'inspection evidence');
  await data(await inspector.put(`${base}/evidence/${e.id}/content`, { data: bytes, headers: { 'Content-Type': 'text/plain' } }), 'upload');
  return i.id;
}
