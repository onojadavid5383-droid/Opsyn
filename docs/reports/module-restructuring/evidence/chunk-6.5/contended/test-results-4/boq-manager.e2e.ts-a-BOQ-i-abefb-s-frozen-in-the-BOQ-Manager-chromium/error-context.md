# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: boq-manager.e2e.ts >> a BOQ is prepared in the design, approved, and stays frozen in the BOQ Manager
- Location: e2e\boq-manager.e2e.ts:80:1

# Error details

```
Error: apiRequestContext.get: socket hang up (ECONNRESET)
Call log:
  - → GET http://localhost:8000/api/v1/designs/645b2805-4aae-4254-97a4-3ae4b435ed36
    - user-agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/156.0.8078.4 Safari/537.36
    - accept: */*
    - accept-encoding: gzip,deflate,br
    - authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJkNzU4NTRiNi0yOWY4LTQ2MWMtOTRiZS1jMmFmMmI0MjEwMWUiLCJyb2xlIjoiQWRtaW4iLCJyb2xlX2xldmVsIjo1LCJ1c2VybmFtZSI6ImUyZS5lbmdpbmVlciIsInRlbmFudF9pZCI6IjAwMDAwMDAwLTAwMDAtMDAwMC0wMDAwLTAwMDAwMDAwMDAwMSIsImlhdCI6MTc5NTYxNzAxMCwiZXhwIjoxNzk1NjE3OTEwLCJpc3MiOiJvcHN5bi1hcGkiLCJhdWQiOiJvcHN5bi13ZWIiLCJ0eXBlIjoiYWNjZXNzIn0.aA69ntQrSxv5ygt4QdmGSG_sRpY229R06EckDzsmLGM

```

# Page snapshot

```yaml
- generic [ref=f4e3]:
  - link "Skip to content" [ref=f4e4] [cursor=pointer]:
    - /url: "#main"
  - complementary "Primary" [ref=f4e5]:
    - link "OpSyn — Command Center" [ref=f4e6] [cursor=pointer]:
      - /url: /dashboard
      - img "Opsyn logo mark" [ref=f4e7]
    - group [ref=f4e17]:
      - generic "Toggle app navigation" [ref=f4e18] [cursor=pointer]
    - generic "Network equipment tools" [ref=f4e21]:
      - button "Splitters" [ref=f4e22] [cursor=pointer]
      - button "Cables" [ref=f4e30] [cursor=pointer]
      - button "Core and active equipment" [ref=f4e37] [cursor=pointer]
      - button "Distribution equipment" [ref=f4e43] [cursor=pointer]
      - button "Civil and support structures" [ref=f4e49] [cursor=pointer]
      - button "Customer premises" [ref=f4e57] [cursor=pointer]
  - banner [ref=f4e63]:
    - navigation "Breadcrumb" [ref=f4e64]:
      - list [ref=f4e65]:
        - listitem [ref=f4e66]:
          - generic [ref=f4e67]: Monitor
        - listitem [ref=f4e68]:
          - text: /
          - generic [ref=f4e69]: Network map
    - generic [ref=f4e71]:
      - link "REF lifecycle project /" [ref=f4e72] [cursor=pointer]:
        - /url: /projects/0a000000-0000-4000-8000-0000000000a1
        - generic [ref=f4e73]: REF lifecycle project
        - text: /
      - heading "REF design B (e2e)" [level=1] [ref=f4e74]
    - button "Search pages and commands (Ctrl K)" [ref=f4e75] [cursor=pointer]:
      - generic [ref=f4e79]: Search
      - generic [aria-hidden] [ref=f4e80]: Ctrl K
    - 'button "Theme: Light" [ref=f4e81] [cursor=pointer]'
    - button "Notifications, 1 unread" [ref=f4e88] [cursor=pointer]:
      - generic [aria-hidden] [ref=f4e92]: "1"
    - 'button "Account: e2e.engineer" [ref=f4e93] [cursor=pointer]':
      - generic [aria-hidden] [ref=f4e94]: E2
      - generic [aria-hidden] [ref=f4e95]:
        - generic [ref=f4e96]: e2e.engineer
        - generic [ref=f4e97]: Admin
  - toolbar "Design tools" [ref=f4e99]:
    - generic [ref=f4e100]:
      - group "Build the design" [ref=f4e101]:
        - button "Auto design" [disabled] [ref=f4e102]
        - button "Manual design" [disabled] [pressed] [ref=f4e107]
      - button "Validate" [ref=f4e117] [cursor=pointer]
      - button "Issues 5" [ref=f4e121] [cursor=pointer]:
        - text: Issues
        - generic [ref=f4e124]: "5"
      - button "BOQ" [ref=f4e125] [cursor=pointer]
      - button "Versions" [ref=f4e129] [cursor=pointer]
      - button "Review" [ref=f4e134] [cursor=pointer]
    - generic [ref=f4e138]:
      - group "Design files" [ref=f4e139]:
        - button "Import" [disabled] [ref=f4e140]
        - button "Export KMZ" [ref=f4e144] [cursor=pointer]
      - button "Version 189" [ref=f4e148] [cursor=pointer]
      - generic [ref=f4e153]: Approved
    - region "Design summary" [ref=f4e155]:
      - generic [ref=f4e156]:
        - generic "0 customers" [ref=f4e157]:
          - term [ref=f4e158]: Homepasses
          - definition [ref=f4e159]: "0"
        - generic [ref=f4e160]:
          - term [ref=f4e161]: FDT
          - definition [ref=f4e162]: "1"
        - generic [ref=f4e163]:
          - term [ref=f4e164]: FAT
          - definition [ref=f4e165]: "2"
        - generic [ref=f4e166]:
          - term [ref=f4e167]: Splitters
          - definition [ref=f4e168]: "0"
        - generic [ref=f4e169]:
          - term [ref=f4e170]: Closures
          - definition [ref=f4e171]: "0"
        - generic [ref=f4e172]:
          - term [ref=f4e173]: Cable
          - definition [ref=f4e174]: 133 m
      - generic [ref=f4e175]:
        - generic [ref=f4e176]:
          - button "3 BOQ lines" [ref=f4e177] [cursor=pointer]:
            - generic [ref=f4e178]: "3"
            - generic [ref=f4e179]: BOQ lines
          - button "0 errors" [ref=f4e180] [cursor=pointer]:
            - generic [ref=f4e181]: "0"
            - generic [ref=f4e182]: errors
          - button "3 warnings" [ref=f4e183] [cursor=pointer]:
            - generic [ref=f4e184]: "3"
            - generic [ref=f4e185]: warnings
        - generic [ref=f4e186]: Checked less than a minute ago
  - main [ref=f4e188]:
    - generic [ref=f4e189]:
      - complementary "Design" [ref=f4e190]:
        - generic [ref=f4e191]:
          - generic [ref=f4e192]:
            - link "Back to REF lifecycle project" [ref=f4e193] [cursor=pointer]:
              - /url: /projects/0a000000-0000-4000-8000-0000000000a1
              - generic [ref=f4e196]: Project
            - button "Hide design panel" [ref=f4e197] [cursor=pointer]
          - group "Map mode" [ref=f4e201]:
            - button "Network" [ref=f4e202] [cursor=pointer]
            - button "Design" [pressed] [ref=f4e203] [cursor=pointer]
            - button "Deployment" [ref=f4e204] [cursor=pointer]
        - generic [ref=f4e205]:
          - region [ref=f4e206]:
            - generic [ref=f4e207]:
              - heading "Boundary" [level=2] [ref=f4e208]
              - generic [ref=f4e209]: Not set
          - region [ref=f4e210]:
            - generic [ref=f4e211]:
              - heading "Input layers 0" [level=2] [ref=f4e212]:
                - text: Input layers
                - generic [ref=f4e213]: "0"
              - button "Zoom to design" [ref=f4e214] [cursor=pointer]
            - paragraph [ref=f4e221]: No input layers imported.
            - generic [ref=f4e222]: Read only
          - region [ref=f4e223]:
            - heading "Design layers 5" [level=2] [ref=f4e225]:
              - text: Design layers
              - generic [ref=f4e226]: "5"
            - list [ref=f4e227]:
              - listitem [ref=f4e228]:
                - generic [ref=f4e229] [cursor=pointer]:
                  - generic [ref=f4e230]: FDTs
                  - generic "1 features" [ref=f4e231]: "1"
                  - checkbox "Show fdts on the map" [checked] [ref=f4e232]
                  - generic [ref=f4e233]:
                    - button "Draw fdts above" [disabled] [ref=f4e234]
                    - button "Draw fdts below" [ref=f4e237]
                    - button "Open fdts attribute table" [ref=f4e240]
                - generic [ref=f4e243]:
                  - text: Label
                  - combobox "FDTs label field" [ref=f4e244]:
                    - option "No labels" [selected]
                    - option "asset_code"
                    - option "name"
                    - option "asset_type"
                    - option "capacity"
                    - option "creation_method"
                    - option "lifecycle_status"
                    - option "used_capacity"
              - listitem [ref=f4e245]:
                - generic [ref=f4e246] [cursor=pointer]:
                  - generic [ref=f4e247]: FATs
                  - generic "2 features" [ref=f4e248]: "2"
                  - checkbox "Show fats on the map" [checked] [ref=f4e249]
                  - generic [ref=f4e250]:
                    - button "Draw fats above" [ref=f4e251]
                    - button "Draw fats below" [ref=f4e254]
                    - button "Open fats attribute table" [ref=f4e257]
                - generic [ref=f4e260]:
                  - text: Label
                  - combobox "FATs label field" [ref=f4e261]:
                    - option "No labels" [selected]
                    - option "asset_code"
                    - option "name"
                    - option "asset_type"
                    - option "attributes.parent_fdt_code"
                    - option "capacity"
                    - option "creation_method"
                    - option "lifecycle_status"
                    - option "used_capacity"
              - listitem [ref=f4e262]:
                - generic [ref=f4e263] [cursor=pointer]:
                  - generic [ref=f4e267]: Box-to-box cables
                  - generic "2 features" [ref=f4e268]: "2"
                  - checkbox "Show box-to-box cables on the map" [checked] [ref=f4e269]
                  - generic [ref=f4e270]:
                    - button "Draw box-to-box cables above" [ref=f4e271]
                    - button "Draw box-to-box cables below" [disabled] [ref=f4e274]
                    - button "Open box-to-box cables attribute table" [ref=f4e277]
                - generic [ref=f4e280]:
                  - text: Label
                  - combobox "Box-to-box cables label field" [ref=f4e281]:
                    - option "No labels" [selected]
                    - option "asset_code"
                    - option "name"
                    - option "cable_category"
                    - option "dest_asset_id"
                    - option "dest_code"
                    - option "end_lat"
                    - option "end_lng"
                    - option "fiber_count"
                    - option "length_m"
                    - option "lifecycle_status"
                    - option "route_method"
                    - option "source_asset_id"
                    - option "source_code"
                    - option "start_lat"
                    - option "start_lng"
      - generic [ref=f4e282]:
        - generic [ref=f4e284]:
          - region "Network map" [ref=f4e285]
          - group [ref=f4e286]:
            - generic "Toggle attribution" [ref=f4e287] [cursor=pointer]
            - generic [ref=f4e288]:
              - text: ©
              - link "OpenStreetMap" [ref=f4e289] [cursor=pointer]:
                - /url: https://www.openstreetmap.org/copyright
              - text: contributors
        - generic [ref=f4e291]:
          - generic [ref=f4e292]: Search by
          - combobox "Search by" [ref=f4e293] [cursor=pointer]:
            - option "Code or name" [selected]
            - option "Code"
            - option "Name"
          - combobox "Find an asset" [ref=f4e295]
        - status [ref=f4e296]: Showing 2 BOQ features on the map.
      - navigation "Map tools" [ref=f4e297]:
        - generic [ref=f4e298]:
          - button "Zoom in" [ref=f4e299] [cursor=pointer]
          - button "Zoom out" [ref=f4e301] [cursor=pointer]
        - generic [ref=f4e304]:
          - button "Fit the whole network" [ref=f4e305] [cursor=pointer]
          - button "Go to my location" [ref=f4e313] [cursor=pointer]
          - button "Show capacity rings" [ref=f4e317] [cursor=pointer]
        - generic [ref=f4e322]:
          - button "Basemap" [ref=f4e323] [cursor=pointer]
          - button "Full screen" [ref=f4e326] [cursor=pointer]
      - generic "Map status" [ref=f4e332]:
        - generic [ref=f4e333]: Point at the map for coordinates
        - generic [ref=f4e334]: Zoom 18.0
        - generic "Scale bar 20 m" [ref=f4e335]: 20 m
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
  28  |   await expect(page).not.toHaveURL(/\/login$/);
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
> 55  |   const design = await data<{ status: string }>(await api.get(`${API}/designs/${designId}`), 'design');
      |                                                           ^ Error: apiRequestContext.get: socket hang up (ECONNRESET)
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
  129 | export async function passFinalInspection(inspector: APIRequestContext, designId: string, kind = 'FINAL', pkg?: string): Promise<string> {
  130 |   const { createHash } = await import('node:crypto');
  131 |   const base = `${API}/designs/${designId}/deployment`;
  132 |   // `pkg` (chunk 4.4) names the package when the design has several in construction
  133 |   const i = await data<{ id: string }>(await inspector.post(`${base}/inspections`, { data: { kind, result: 'PASS' }, params: pkg ? { package: pkg } : {} }), 'inspection');
  134 |   const bytes = Buffer.from(`${kind} inspection ${designId} ${Date.now()}`);
  135 |   const e = await data<{ id: string }>(await inspector.post(`${base}/check-evidence`, { data: {
  136 |     filename: 'inspection.txt', content_type: 'text/plain', size_bytes: bytes.length,
  137 |     sha256: createHash('sha256').update(bytes).digest('hex'), inspection_id: i.id } }), 'inspection evidence');
  138 |   await data(await inspector.put(`${base}/evidence/${e.id}/content`, { data: bytes, headers: { 'Content-Type': 'text/plain' } }), 'upload');
  139 |   return i.id;
  140 | }
  141 | 
```