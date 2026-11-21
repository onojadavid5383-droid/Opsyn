# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: capacity.e2e.ts >> a port is reserved, allocated to the same customer, observed and released, with every measure sourced
- Location: e2e\capacity.e2e.ts:31:1

# Error details

```
Error: expect(page).not.toHaveURL(expected) failed

Expected pattern: not /\/login$/
Received string: "http://localhost:4173/login"
Timeout: 15000ms

Call log:
  - Expect "not toHaveURL" with timeout 15000ms
    33 × locator resolved to <html lang="en" data-theme="light">…</html>
       - unexpected value "http://localhost:4173/login"

```

```yaml
- img "Opsyn logo mark"
- text: Opsyn Operational Intelligence Platform powered by SlimTech
- heading "Sign in to Opsyn" [level=2]
- text: Email Address
- textbox "Email Address":
  - /placeholder: your.name@opsyn.ng
  - text: e2e.engineer@opsyn.ng
- text: Password
- textbox "Password":
  - /placeholder: ••••••••
  - text: FhqnemuC7TYACm2Hbbff53IXhrORgjat
- button "Authenticating…" [disabled]
- text: Need access? Ask your organisation's administrator. Opsyn v2.0 · Operational Intelligence Platform
```

# Test source

```ts
  1   | // Shared setup for the browser journeys (dev stack + the FTTx reference fixture).
  2   | // Credentials come from OPSYN_E2E_EMAIL / OPSYN_E2E_PASSWORD, else from the gitignored file written by
  3   | // backend/scripts/create_e2e_user.py. They are never logged.
  4   | import { readFileSync } from 'node:fs';
  5   | import { resolve } from 'node:path';
  6   | import { expect, request, type APIRequestContext, type Page } from '@playwright/test';
  7   | 
  8   | export const API = process.env.OPSYN_E2E_API ?? 'http://localhost:8000/api/v1';
  9   | export const REF_PROJECT = '0a000000-0000-4000-8000-0000000000a1';
  10  | export const REF_DESIGN_NAME = 'REF design A';
  11  | 
  12  | export function credentials(which: 'engineer' | 'inspector' = 'engineer'): { email: string; password: string } {
  13  |   if (which === 'engineer' && process.env.OPSYN_E2E_EMAIL && process.env.OPSYN_E2E_PASSWORD) {
  14  |     return { email: process.env.OPSYN_E2E_EMAIL, password: process.env.OPSYN_E2E_PASSWORD };
  15  |   }
  16  |   // chunk 4.3 (DC-38): a second account records inspections and verifies fixes -- never the one who accepts
  17  |   const name = which === 'engineer' ? '.e2e-credentials.json' : '.e2e-inspector-credentials.json';
  18  |   const file = resolve(process.cwd(), '../backend', name);   // playwright runs from frontend/
  19  |   return JSON.parse(readFileSync(file, 'utf-8'));
  20  | }
  21  | 
  22  | export async function loginUi(page: Page): Promise<void> {
  23  |   const { email, password } = credentials();
  24  |   await page.goto('/login');
  25  |   await page.getByLabel('Email Address').fill(email);
  26  |   await page.getByLabel('Password').fill(password);
  27  |   await page.getByRole('button', { name: 'Sign In to Opsyn' }).click();
> 28  |   await expect(page).not.toHaveURL(/\/login$/);
      |                          ^ Error: expect(page).not.toHaveURL(expected) failed
  29  | }
  30  | 
  31  | export async function apiClient(which: 'engineer' | 'inspector' = 'engineer'): Promise<APIRequestContext> {
  32  |   const { email, password } = credentials(which);
  33  |   const anon = await request.newContext();
  34  |   const res = await anon.post(`${API}/auth/login`, { data: { email, password } });
  35  |   expect(res.status(), 'e2e login').toBe(200);
  36  |   const token = (await res.json()).data.access_token as string;
  37  |   await anon.dispose();
  38  |   return request.newContext({ extraHTTPHeaders: { authorization: `Bearer ${token}` } });
  39  | }
  40  | 
  41  | async function data<T>(res: Awaited<ReturnType<APIRequestContext['get']>>, what: string): Promise<T> {
  42  |   expect(res.ok(), `${what}: ${res.status()} ${await res.text()}`).toBeTruthy();
  43  |   return (await res.json()).data as T;
  44  | }
  45  | 
  46  | export async function refDesignId(api: APIRequestContext): Promise<string> {
  47  |   const designs = await data<{ id: string; name: string }[]>(await api.get(`${API}/projects/${REF_PROJECT}/designs`), 'designs');
  48  |   const d = designs.find(x => x.name === REF_DESIGN_NAME);
  49  |   expect(d, 'reference design seeded (scripts/seed_fttx_reference.py)').toBeTruthy();
  50  |   return d!.id;
  51  | }
  52  | 
  53  | /** Back to an editable state: withdraw a pending design review, reopen an approved design. */
  54  | export async function makeEditable(api: APIRequestContext, designId: string): Promise<void> {
  55  |   const design = await data<{ status: string }>(await api.get(`${API}/designs/${designId}`), 'design');
  56  |   if (design.status === 'UNDER_REVIEW') {
  57  |     const a = await data<{ requests: { id: string; status: string; subject_type: string }[] }>(
  58  |       await api.get(`${API}/designs/${designId}/approvals`), 'approvals');
  59  |     for (const r of a.requests.filter(x => x.status === 'PENDING' && x.subject_type === 'DESIGN_VERSION')) {
  60  |       await data(await api.post(`${API}/approvals/${r.id}/withdraw`), 'withdraw');
  61  |     }
  62  |   } else if (design.status === 'APPROVED') {
  63  |     await data(await api.post(`${API}/designs/${designId}/reopen`), 'reopen');
  64  |   }
  65  | }
  66  | 
  67  | /** The reference design with an auto design that reuses the live pole; generated only when it doesn't yet. */
  68  | export async function ensureReuseDesign(api: APIRequestContext): Promise<string> {
  69  |   const id = await refDesignId(api);
  70  |   await makeEditable(api, id);
  71  |   const boq = await data<{ quantities: { item: string }[] }>(await api.get(`${API}/designs/${id}/boq`), 'boq');
  72  |   if (boq.quantities.some(q => q.item === 'Pole (reused from the network)')) return id;
  73  |   await data(await api.post(`${API}/designs/${id}/generate`, { data: { engine_config: { coverage_pct: 100 }, replace: true } }),
  74  |     'generate');
  75  |   await expect.poll(async () => {
  76  |     const s = await data<{ status: string; error_message: string | null }>(await api.get(`${API}/designs/${id}/generate/status`), 'status');
  77  |     if (s.status === 'failed') throw new Error(`auto design failed: ${s.error_message}`);
  78  |     return s.status;
  79  |   }, { timeout: 180_000, intervals: [2_000] }).toBe('completed');
  80  |   return id;
  81  | }
  82  | 
  83  | /**
  84  |  * Open a design on the map and pick a LIVE asset with the map search (design mode: live assets aren't clickable).
  85  |  * Returns its popup. The first result may take a while: in Vite dev mode the page's first load sends hundreds of
  86  |  * module, tile and API requests to one origin, and the search queues behind them (the endpoint itself takes ~30 ms;
  87  |  * measured in chunk 1.5d). So the first match gets 15 s, not the default 5.
  88  |  */
  89  | export async function openLivePopup(page: Page, designId: string, code: string) {
  90  |   const loaded = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${designId}/asset-changes`) && r.request().method() === 'GET');
  91  |   await page.goto(`/network?mode=design&design=${designId}`);
  92  |   await loaded;
  93  |   const search = page.getByRole('combobox', { name: 'Find an asset' });
  94  |   await search.fill(code);
  95  |   // Wait for the match to be the highlighted option, then choose it with the keyboard (Enter chooses)
  96  |   await expect(page.getByRole('listbox', { name: 'Matching assets' })
  97  |     .getByRole('option', { name: new RegExp(code), selected: true })).toBeVisible({ timeout: 45_000 });   // the search can take seconds on a loaded dev stack
  98  |   await search.press('Enter');
  99  |   const popup = page.getByRole('dialog', { name: code });
  100 |   await expect(popup).toBeVisible();
  101 |   await settled(popup);
  102 |   return popup;
  103 | }
  104 | 
  105 | /**
  106 |  * Wait until a map popup stops moving. The popup is anchored to the map, which is still flying to the asset (and may
  107 |  * re-frame when the design loads); on a slow host that takes seconds, and a click made meanwhile can land on whatever
  108 |  * slides under the pointer (seen: the button took focus but no click fired). A person waits for it to settle; so do we.
  109 |  */
  110 | export async function settled(locator: ReturnType<Page['getByRole']>, timeoutMs = 20_000): Promise<void> {
  111 |   const deadline = Date.now() + timeoutMs;
  112 |   let last = '';
  113 |   let same = 0;
  114 |   while (Date.now() < deadline) {
  115 |     const b = await locator.boundingBox();
  116 |     const key = b ? [b.x, b.y, b.width, b.height].map(v => Math.round(v)).join(',') : '';
  117 |     same = key && key === last ? same + 1 : 0;
  118 |     if (same >= 3) return;                       // unchanged across ~750 ms
  119 |     last = key;
  120 |     await locator.page().waitForTimeout(250);
  121 |   }
  122 |   throw new Error(`The popup kept moving for ${timeoutMs} ms`);
  123 | }
  124 | 
  125 | /**
  126 |  * Chunk 4.3 (DC-38): the inspector account records a PASSED inspection (FINAL by default) with uploaded evidence, so
  127 |  * the engineer account (the acceptor) can accept. Returns the inspection id.
  128 |  */
```