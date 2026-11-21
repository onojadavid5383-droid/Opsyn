# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: packages.e2e.ts >> a design is released, accepted and handed over package by package, upstream first
- Location: e2e\packages.e2e.ts:22:1

# Error details

```
Error: http://localhost:4173/api/v1/designs/2673e040-e528-4484-8252-e1939d38035e/promote?package=049eac28-ca9c-4f1e-bb66-d370a03d6a3c: 500 {"success":false,"detail":"Internal server error."}

expect(received).toBeTruthy()

Received: false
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
    - button "Search pages and commands (Ctrl K)" [ref=f4e70] [cursor=pointer]:
      - generic [ref=f4e74]: Search
      - generic [aria-hidden] [ref=f4e75]: Ctrl K
    - 'button "Theme: Light" [ref=f4e76] [cursor=pointer]'
    - button "Notifications, 1 unread" [ref=f4e83] [cursor=pointer]:
      - generic [aria-hidden] [ref=f4e87]: "1"
    - 'button "Account: e2e.engineer" [ref=f4e88] [cursor=pointer]':
      - generic [aria-hidden] [ref=f4e89]: E2
      - generic [aria-hidden] [ref=f4e90]:
        - generic [ref=f4e91]: e2e.engineer
        - generic [ref=f4e92]: Admin
  - toolbar "Design tools" [ref=f4e94]:
    - generic [ref=f4e95]:
      - group "Build the design" [ref=f4e96]:
        - button "Auto design" [disabled] [ref=f4e97]
        - button "Manual design" [disabled] [pressed] [ref=f4e102]
      - button "Validate" [ref=f4e112] [cursor=pointer]
      - button "Issues 6" [ref=f4e116] [cursor=pointer]:
        - text: Issues
        - generic [ref=f4e119]: "6"
      - button "BOQ" [ref=f4e120] [cursor=pointer]
      - button "Versions" [ref=f4e124] [cursor=pointer]
      - button "Review" [ref=f4e129] [cursor=pointer]
    - region "Design summary" [ref=f4e133]:
      - generic [ref=f4e134]:
        - generic "0 customers" [ref=f4e135]:
          - term [ref=f4e136]: Homepasses
          - definition [ref=f4e137]: "0"
        - generic [ref=f4e138]:
          - term [ref=f4e139]: FDT
          - definition [ref=f4e140]: "2"
        - generic [ref=f4e141]:
          - term [ref=f4e142]: FAT
          - definition [ref=f4e143]: "2"
        - generic [ref=f4e144]:
          - term [ref=f4e145]: Splitters
          - definition [ref=f4e146]: "0"
        - generic [ref=f4e147]:
          - term [ref=f4e148]: Closures
          - definition [ref=f4e149]: "0"
        - generic [ref=f4e150]:
          - term [ref=f4e151]: Cable
          - definition [ref=f4e152]: 388 m
      - generic [ref=f4e153]:
        - generic [ref=f4e154]:
          - button "4 BOQ lines" [ref=f4e155] [cursor=pointer]:
            - generic [ref=f4e156]: "4"
            - generic [ref=f4e157]: BOQ lines
          - button "0 errors" [ref=f4e158] [cursor=pointer]:
            - generic [ref=f4e159]: "0"
            - generic [ref=f4e160]: errors
          - button "4 warnings" [ref=f4e161] [cursor=pointer]:
            - generic [ref=f4e162]: "4"
            - generic [ref=f4e163]: warnings
        - generic [ref=f4e164]: Not checked yet
  - main [ref=f4e166]:
    - generic [ref=f4e167]:
      - complementary "Design" [ref=f4e168]:
        - generic [ref=f4e169]:
          - generic [ref=f4e170]:
            - link "E2E packages" [ref=f4e171] [cursor=pointer]:
              - /url: /projects/eb41aa99-087f-4654-85fe-378ab033d2fa
            - heading "Packages MWOSKAY5" [level=1] [ref=f4e174]
            - paragraph [ref=f4e175]:
              - button "Version 3" [ref=f4e176] [cursor=pointer]
              - generic [ref=f4e177]: Approved
          - button "Hide design panel" [ref=f4e179] [cursor=pointer]
        - group "Map mode" [ref=f4e183]:
          - button "Network" [ref=f4e184] [cursor=pointer]
          - button "Design" [pressed] [ref=f4e185] [cursor=pointer]
          - button "Deployment" [ref=f4e186] [cursor=pointer]
        - generic [ref=f4e187]:
          - region [ref=f4e188]:
            - generic [ref=f4e189]:
              - heading "Boundary" [level=2] [ref=f4e190]
              - generic [ref=f4e191]: Not set
          - region [ref=f4e192]:
            - generic [ref=f4e193]:
              - heading "Input layers 0" [level=2] [ref=f4e194]:
                - text: Input layers
                - generic [ref=f4e195]: "0"
              - button "Zoom to design" [ref=f4e196] [cursor=pointer]
            - list [ref=f4e197]:
              - listitem [ref=f4e198]:
                - generic [ref=f4e199] [cursor=pointer]:
                  - generic [ref=f4e203]: Roads
                  - generic "0 features" [ref=f4e204]: "0"
                  - checkbox "Show roads on the map" [checked] [ref=f4e205]
              - listitem [ref=f4e206]:
                - generic [ref=f4e207] [cursor=pointer]:
                  - generic [ref=f4e210]: Homepasses
                  - generic "0 features" [ref=f4e211]: "0"
                  - checkbox "Show homepasses on the map" [checked] [ref=f4e212]
              - listitem [ref=f4e213]:
                - generic [ref=f4e214] [cursor=pointer]:
                  - generic [ref=f4e217]: Poles
                  - generic "0 features" [ref=f4e218]: "0"
                  - checkbox "Show poles on the map" [checked] [ref=f4e219]
              - listitem [ref=f4e220]:
                - generic [ref=f4e221] [cursor=pointer]:
                  - generic [ref=f4e224]: Buildings
                  - generic "0 features" [ref=f4e225]: "0"
                  - checkbox "Show buildings on the map" [checked] [ref=f4e226]
              - listitem [ref=f4e227]:
                - generic [ref=f4e228] [cursor=pointer]:
                  - generic [ref=f4e231]: Pickup points
                  - generic "0 features" [ref=f4e232]: "0"
                  - checkbox "Show pickup points on the map" [checked] [ref=f4e233]
              - listitem [ref=f4e234]:
                - generic [ref=f4e235] [cursor=pointer]:
                  - generic [ref=f4e238]: Existing structures
                  - generic "0 features" [ref=f4e239]: "0"
                  - checkbox "Show existing structures on the map" [checked] [ref=f4e240]
              - listitem [ref=f4e241]:
                - generic [ref=f4e242] [cursor=pointer]:
                  - generic [ref=f4e245]: Handholes
                  - generic "0 features" [ref=f4e246]: "0"
                  - checkbox "Show handholes on the map" [checked] [ref=f4e247]
              - listitem [ref=f4e248]:
                - generic [ref=f4e249] [cursor=pointer]:
                  - generic [ref=f4e252]: Manholes
                  - generic "0 features" [ref=f4e253]: "0"
                  - checkbox "Show manholes on the map" [checked] [ref=f4e254]
            - generic [ref=f4e255]: Read only
      - generic [ref=f4e256]:
        - generic [ref=f4e258]:
          - region "Network map" [ref=f4e259]
          - group [ref=f4e260]:
            - generic "Toggle attribution" [ref=f4e261] [cursor=pointer]
            - generic [ref=f4e262]:
              - text: ©
              - link "OpenStreetMap" [ref=f4e263] [cursor=pointer]:
                - /url: https://www.openstreetmap.org/copyright
              - text: contributors
        - generic [ref=f4e265]:
          - generic [ref=f4e266]: Search by
          - combobox "Search by" [ref=f4e267] [cursor=pointer]:
            - option "Code or name" [selected]
            - option "Code"
            - option "Name"
          - combobox "Find an asset" [ref=f4e269]
        - complementary "Deployment" [ref=f4e270]:
          - generic [ref=f4e271]:
            - generic [ref=f4e272]:
              - heading "Deployment" [level=2] [ref=f4e273]
              - paragraph [ref=f4e274]: PRJ-2026-0004-PKG-0084 · As-built accepted, awaiting handover
            - button "Close deployment" [ref=f4e275] [cursor=pointer]
          - generic [ref=f4e279]:
            - region "Packages" [ref=f4e280]:
              - heading "Packages" [level=3] [ref=f4e281]
              - list [ref=f4e282]:
                - listitem "Package PRJ-2026-0004-PKG-0084" [ref=f4e283]:
                  - button "PRJ-2026-0004-PKG-0084" [pressed] [ref=f4e284] [cursor=pointer]
                  - strong [ref=f4e285]: Feeder side ·
                  - text: accepted, awaiting handover · 2 devices and cables
                - listitem "Package PRJ-2026-0004-PKG-0085" [ref=f4e286]:
                  - button "PRJ-2026-0004-PKG-0085" [ref=f4e287] [cursor=pointer]
                  - strong [ref=f4e288]: FDT-0571 area ·
                  - text: accepted, awaiting handover · 3 devices and cables
                  - paragraph [ref=f4e289]: Needs PRJ-2026-0004-PKG-0084 (not in service yet) before handover.
            - region "More to release" [ref=f4e290]:
              - paragraph [ref=f4e291]: 3 devices and cables of this design are not released yet.
              - button "Release another package…" [ref=f4e292] [cursor=pointer]
            - region "Construction package" [ref=f4e298]:
              - generic [ref=f4e299]:
                - generic [ref=f4e300]:
                  - term [ref=f4e301]: Package
                  - definition [ref=f4e302]: PRJ-2026-0004-PKG-0084
                - generic [ref=f4e303]:
                  - term [ref=f4e304]: Design version
                  - definition [ref=f4e305]: "1"
                - generic [ref=f4e306]:
                  - term [ref=f4e307]: BOQ
                  - definition [ref=f4e308]: PRJ-2026-0004-BOQ-0128
                - generic [ref=f4e309]:
                  - term [ref=f4e310]: Fingerprint
                  - definition [ref=f4e311]:
                    - code [ref=f4e312]: 658e3c9c9bd8
            - region "Progress" [ref=f4e313]:
              - img "Not installed 0, Installed 0, Testing 0, Verified 2" [ref=f4e314]:
                - 'generic "Verified: 2" [ref=f4e315]'
              - list [ref=f4e316]:
                - listitem [ref=f4e317]:
                  - text: Not installed
                  - strong [ref=f4e319]: "0"
                - listitem [ref=f4e320]:
                  - text: Installed
                  - strong [ref=f4e322]: "0"
                - listitem [ref=f4e323]:
                  - text: Testing
                  - strong [ref=f4e325]: "0"
                - listitem [ref=f4e326]:
                  - text: Verified
                  - strong [ref=f4e328]: "2"
              - generic [ref=f4e329]:
                - generic [ref=f4e330]:
                  - term [ref=f4e331]: Installed
                  - definition [ref=f4e332]: 100%
                - generic [ref=f4e333]:
                  - term [ref=f4e334]: Verified
                  - definition [ref=f4e335]: 100%
                - generic [ref=f4e336]:
                  - term [ref=f4e337]: FATs installed
                  - definition [ref=f4e338]: 0 / 0
                - generic [ref=f4e339]:
                  - term [ref=f4e340]: Cable installed
                  - definition [ref=f4e341]:
                    - text: 278 m
                    - generic [ref=f4e342]: / 278 m
            - region "Inspections and defects" [ref=f4e343]:
              - heading "Inspections and defects" [level=3] [ref=f4e344]
              - paragraph [ref=f4e345]: Required inspections are complete. Whoever accepts can't be the one who recorded the inspection.
              - list "Inspections" [ref=f4e346]:
                - listitem "FINAL inspection PASS" [ref=f4e347]:
                  - paragraph [ref=f4e348]:
                    - strong [ref=f4e349]: FINAL
                    - text: · passed · E2E Inspector · 11/20/2026, 10:44:01 AM · 1 evidence
                  - group "Evidence files" [ref=f4e350]:
                    - button "Download inspection.txt" [ref=f4e351] [cursor=pointer]: Download inspection.txt (67 B)
              - heading "Defects" [level=4] [ref=f4e352]
              - paragraph [ref=f4e353]: No defects recorded.
              - list "Defects"
            - region "Quantities against the baseline" [ref=f4e354]:
              - heading "Quantities against the baseline" [level=3] [ref=f4e355]
              - paragraph [ref=f4e356]: Baseline PRJ-2026-0004-BOQ-0128 · accepted as built in PRJ-2026-0004-BOQ-0130 (submitted)
              - table "Quantities by BOQ line" [ref=f4e357]:
                - rowgroup [ref=f4e358]:
                  - row [ref=f4e359]:
                    - columnheader "Item" [ref=f4e360]
                    - columnheader "Baseline" [ref=f4e361]
                    - columnheader "Reported" [ref=f4e362]
                    - columnheader "Verified" [ref=f4e363]
                    - columnheader "Accepted" [ref=f4e364]
                    - columnheader "Difference" [ref=f4e365]
                - rowgroup [ref=f4e366]:
                  - row "CLOSURE_FDT Closure to FDT cable, 24 fibres" [ref=f4e367]:
                    - cell [ref=f4e368]:
                      - code [ref=f4e369]: CLOSURE_FDT
                      - text: Closure to FDT cable, 24 fibres
                    - cell "277.46 m" [ref=f4e370]
                    - cell "277.46 m" [ref=f4e371]
                    - cell "277.46 m" [ref=f4e372]
                    - cell "277.46 m" [ref=f4e373]
                    - cell "0 m" [ref=f4e374]
            - region "Materials issued and returned" [ref=f4e375]:
              - heading "Materials" [level=3] [ref=f4e376]
              - paragraph [ref=f4e377]: "Unaccounted = issued − returned − installed. Above zero: material out that nobody has accounted for."
              - table "Materials by BOQ line" [ref=f4e378]:
                - rowgroup [ref=f4e379]:
                  - row [ref=f4e380]:
                    - columnheader "Item" [ref=f4e381]
                    - columnheader "Issued" [ref=f4e382]
                    - columnheader "Returned" [ref=f4e383]
                    - columnheader "Installed" [ref=f4e384]
                    - columnheader "Unaccounted" [ref=f4e385]
                - rowgroup [ref=f4e386]:
                  - row "CLOSURE_FDT Closure to FDT cable, 24 fibres" [ref=f4e387]:
                    - cell [ref=f4e388]:
                      - code [ref=f4e389]: CLOSURE_FDT
                      - text: Closure to FDT cable, 24 fibres
                    - cell "0 m" [ref=f4e390]
                    - cell "0 m" [ref=f4e391]
                    - cell "277.46 m" [ref=f4e392]
                    - cell "-277.46 m" [ref=f4e393]
              - form "Record material" [ref=f4e394]:
                - generic [ref=f4e395]: BOQ line
                - combobox "BOQ line" [ref=f4e396]:
                  - option "Choose a line…" [disabled] [selected]
                  - option "CLOSURE_FDT Closure to FDT cable, 24 fibres (m)"
                - generic [ref=f4e397]: Movement
                - combobox "Movement" [disabled] [ref=f4e398]:
                  - option "Returned to stores" [selected]
                - generic [ref=f4e399]: Quantity
                - textbox "Quantity" [ref=f4e400]
                - generic [ref=f4e401]: Note (optional)
                - textbox "Note (optional)" [ref=f4e402]
                - button "Record" [disabled] [ref=f4e403]
            - region "Accepted as-built" [ref=f4e404]:
              - heading "As-built accepted" [level=3] [ref=f4e405]
              - paragraph [ref=f4e406]: As-built version 3. Approved design version 1 is preserved.
              - paragraph [ref=f4e407]: "As-built BOQ PRJ-2026-0004-BOQ-0130: submitted. Its approval is managed in Review."
            - region "Promote" [ref=f4e408]:
              - heading "Hand over to the live network" [level=3] [ref=f4e409]
              - alertdialog "Confirm promotion" [ref=f4e415]:
                - paragraph [ref=f4e416]: 2 devices and cables become the network in service. Only PRJ-2026-0004-PKG-0084 goes live; the rest of the design carries on. This can't be undone.
                - generic [ref=f4e417]:
                  - button "Promote" [ref=f4e418] [cursor=pointer]
                  - button "Cancel" [ref=f4e419] [cursor=pointer]
              - alert [ref=f4e420]: Internal server error.
      - navigation "Map tools" [ref=f4e421]:
        - generic [ref=f4e422]:
          - button "Zoom in" [ref=f4e423] [cursor=pointer]
          - button "Zoom out" [ref=f4e425] [cursor=pointer]
        - generic [ref=f4e428]:
          - button "Fit the whole network" [ref=f4e429] [cursor=pointer]
          - button "Go to my location" [ref=f4e437] [cursor=pointer]
          - button "Show capacity rings" [ref=f4e441] [cursor=pointer]
        - generic [ref=f4e446]:
          - button "Basemap" [ref=f4e447] [cursor=pointer]
          - button "Full screen" [ref=f4e450] [cursor=pointer]
      - generic "Map status" [ref=f4e456]:
        - generic [ref=f4e457]: Point at the map for coordinates
        - generic [ref=f4e458]: Zoom 17.0
        - generic "Scale bar 50 m" [ref=f4e459]: 50 m
```

# Test source

```ts
  1   | // Chunk 4.4 (DC-40, DC-41, DC-42): one approved design built as several construction packages, in the browser.
  2   | // A design on the reference plant (the live closure REF-CLO-01 feeds two FDTs, each with a FAT) is released in the UI
  3   | // as two packages picked from the suggestions -- the feeder side, then the first FDT area. The area package is built
  4   | // and accepted first; the screen then says it waits for the feeder side and offers no handover, and the server refuses
  5   | // it too. Once the feeder side is handed over (in the UI), the area package is handed over (in the UI); only those
  6   | // items are live, the second FDT area is still unreleased and the design is still open. Read back after reloads.
  7   | // The complete rules run against PostGIS in backend/tests/integration/test_packages_db.py.
  8   | import { expect, test, type APIRequestContext } from '@playwright/test';
  9   | import { createHash } from 'node:crypto';
  10  | import type { DeploymentProgress, PromoteResult } from '../shared-types';
  11  | import { API, apiClient, loginUi, passFinalInspection } from './helpers';
  12  | 
  13  | test.describe.configure({ timeout: 420_000 });
  14  | const PROJECT = 'E2E packages';
  15  | const RUN = Date.now().toString(36).toUpperCase();
  16  | 
  17  | async function data<T>(res: Awaited<ReturnType<APIRequestContext['get']>>): Promise<T> {
> 18  |   expect(res.ok(), `${res.url()}: ${res.status()} ${await res.text()}`).toBeTruthy();
      |                                                                         ^ Error: http://localhost:4173/api/v1/designs/2673e040-e528-4484-8252-e1939d38035e/promote?package=049eac28-ca9c-4f1e-bb66-d370a03d6a3c: 500 {"success":false,"detail":"Internal server error."}
  19  |   return (await res.json()).data as T;
  20  | }
  21  | 
  22  | test('a design is released, accepted and handed over package by package, upstream first', async ({ page }) => {
  23  |   const api = await apiClient();
  24  |   const inspector = await apiClient('inspector');
  25  |   const hits = await data<{ id: string; asset_code: string }[]>(await api.get(`${API}/network/search`, { params: { q: 'REF-CLO-01', field: 'code' } }));
  26  |   const closure = hits.find(h => h.asset_code === 'REF-CLO-01')!.id;
  27  |   const projects = await data<{ items: { id: string; name: string }[] }>(await api.get(`${API}/projects`, { params: { category: 'engineering' } }));
  28  |   const projectId = projects.items.find(p => p.name === PROJECT)?.id
  29  |     ?? (await data<{ id: string }>(await api.post(`${API}/projects`, { data: { name: PROJECT, project_type: 'infrastructure' } }))).id;
  30  |   const design = await data<{ id: string }>(await api.post(`${API}/projects/${projectId}/designs`, { data: { name: `Packages ${RUN}` } }));
  31  |   const base = `${API}/designs/${design.id}`;
  32  |   const op = (b: Record<string, unknown>) => api.post(`${base}/operations`, { data: b }).then(r => data<{ operation: { asset_id: string } }>(r));
  33  |   const approve = async (id: string) => { for (let i = 0; i < 2; i++) await data(await api.post(`${API}/approvals/${id}/decide`, { data: { decision: 'APPROVE' } })); };
  34  |   const area: { fdt: string; fat: string }[] = [];
  35  |   for (const dx of [0, 0.0012]) {
  36  |     const fdt = (await op({ op: 'ADD_ASSET', asset_type: 'FDT', lng: 3.4204 + dx, lat: 6.44135 })).operation.asset_id;
  37  |     const fat = (await op({ op: 'ADD_ASSET', asset_type: 'FAT', lng: 3.4209 + dx, lat: 6.44135 })).operation.asset_id;
  38  |     await op({ op: 'DRAW_CABLE', cable_category: 'CLOSURE_FDT', route: 'straight', fiber_count: 24, from: { asset_id: closure }, to: { asset_id: fdt } });
  39  |     await op({ op: 'DRAW_CABLE', cable_category: 'BOX_TO_BOX', route: 'straight', fiber_count: 12, from: { asset_id: fdt }, to: { asset_id: fat } });
  40  |     area.push({ fdt, fat });
  41  |   }
  42  |   for (const path of ['submit', 'boq/submit']) {
  43  |     await approve((await data<{ id: string }>(await api.post(`${base}/${path}`, { data: {} }))).id);
  44  |   }
  45  |   const progress = (pkg?: string) => api.get(`${base}/deployment`, { params: pkg ? { package: pkg } : {} }).then(r => data<DeploymentProgress>(r));
  46  | 
  47  |   // ── Release two packages in the UI, each picked from the suggestions
  48  |   await loginUi(page);
  49  |   const show = async (navigate: () => Promise<unknown>) => {
  50  |     const loaded = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/deployment`)
  51  |       && r.request().method() === 'GET' && r.ok(), { timeout: 60_000 });
  52  |     await navigate();
  53  |     await loaded;
  54  |   };
  55  |   const release = async (opener: string, choice: RegExp) => {
  56  |     await page.getByRole('button', { name: opener }).click();
  57  |     const box = page.getByRole('dialog', { name: 'Release construction package' });
  58  |     await box.getByRole('radio', { name: choice }).first().check();
  59  |     const done = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/deploy`) && r.request().method() === 'POST');
  60  |     await box.getByRole('button', { name: 'Release package' }).click();
  61  |     expect((await done).status()).toBe(201);
  62  |     await expect(box).toHaveCount(0, { timeout: 30_000 });
  63  |   };
  64  |   await show(() => page.goto(`/network?mode=design&design=${design.id}&panel=deployment`));
  65  |   await release('Release construction package…', /^Feeder side — 2 cables$/);
  66  |   await expect(page.getByRole('region', { name: 'More to release' })).toContainText('6 devices and cables of this design are not released yet.', { timeout: 30_000 });
  67  |   await release('Release another package…', /area — 2 devices, 1 cable$/);
  68  | 
  69  |   const both = (await progress()).packages!;
  70  |   expect(both.map(x => [x.label, x.items, x.status])).toEqual([['Feeder side', 2, 'IN_PROGRESS'], [expect.stringMatching(/ area$/), 3, 'IN_PROGRESS']]);
  71  |   const [feeder, areaPkg] = both;
  72  |   expect(areaPkg.depends_on.map(u => [u.package_number, u.origin, u.in_service])).toEqual([[feeder.package_number, 'connectivity', false]]);
  73  |   await show(() => page.reload());
  74  |   const list = page.getByRole('region', { name: 'Packages' });
  75  |   await expect(list.getByRole('listitem', { name: `Package ${areaPkg.package_number}` }))
  76  |     .toContainText(`Needs ${feeder.package_number} (not in service yet) before handover.`, { timeout: 30_000 });
  77  |   await expect(page.getByRole('region', { name: 'More to release' })).toContainText('3 devices and cables');
  78  | 
  79  |   // ── Build and accept a package (API: installs, tests with evidence, verification, the inspector's FINAL inspection)
  80  |   const bytes = Buffer.from(`packages evidence ${RUN}`);
  81  |   const buildAndAccept = async (pkg: string) => {
  82  |     const p = await progress(pkg);
  83  |     const features = (await data<{ features: { properties: { kind: string; id: string } }[] }>(await api.get(`${base}/features`))).features;
  84  |     const mine = new Set(p.quality!.map(i => i.id));
  85  |     // Field steps follow each item's own package, so stepping every design item is safe: what is in a package in
  86  |     // construction moves, what is unreleased or already accepted is refused by name and left alone.
  87  |     const all = features.map(f => ({ kind: f.properties.kind, id: f.properties.id }));
  88  |     await data(await api.post(`${base}/deployment/progress`, { data: { items: all, action: 'install' }, params: { package: pkg } }));
  89  |     for (const item of (await progress(pkg)).quality!.filter(i => mine.has(i.id))) {
  90  |       for (const kind of item.required) {
  91  |         const t = await data<{ id: string }>(await api.post(`${base}/deployment/tests`, { data: { kind: item.kind, id: item.id, test_kind: kind, result: 'PASS' } }));
  92  |         const e = await data<{ id: string }>(await api.post(`${base}/deployment/evidence`, { data: { kind: item.kind, id: item.id, test_id: t.id,
  93  |           filename: 'evidence.txt', content_type: 'text/plain', size_bytes: bytes.length, sha256: createHash('sha256').update(bytes).digest('hex') } }));
  94  |         await data(await api.put(`${base}/deployment/evidence/${e.id}/content`, { data: bytes, headers: { 'Content-Type': 'text/plain' } }));
  95  |       }
  96  |     }
  97  |     await data(await api.post(`${base}/deployment/progress`, { data: { items: all, action: 'verify', override_reason: `Inspector override ${RUN}` }, params: { package: pkg } }));
  98  |     expect((await progress(pkg)).not_verified).toBe(0);
  99  |     await passFinalInspection(inspector, design.id, 'FINAL', pkg);
  100 |     await data(await api.post(`${base}/deployment/accept`, { data: {}, params: { package: pkg } }));
  101 |   };
  102 | 
  103 |   // ── DC-42: the downstream package is accepted first, and waits
  104 |   await buildAndAccept(areaPkg.id);
  105 |   expect((await progress(areaPkg.id)).deployment!.status).toBe('ACCEPTED');
  106 |   const early = await api.post(`${base}/promote`, { params: { package: areaPkg.id } });
  107 |   expect(early.status()).toBe(409);
  108 |   expect(await early.text()).toContain(`depends on ${feeder.package_number}`);
  109 |   await show(() => page.reload());
  110 |   await list.getByRole('button', { name: areaPkg.package_number }).click();
  111 |   const handover = page.getByRole('region', { name: 'Promote' });
  112 |   await expect(handover).toContainText(`${areaPkg.package_number} can't be handed over yet: it waits for ${feeder.package_number} to be in service first.`, { timeout: 30_000 });
  113 |   await expect(handover.getByRole('button')).toHaveCount(0);
  114 | 
  115 |   // ── The upstream package goes live in the UI; then the downstream one can
  116 |   await buildAndAccept(feeder.id);
  117 |   const promoteInUi = async (pkg: { id: string; package_number: string }) => {
  118 |     await show(() => page.reload());
```