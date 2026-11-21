# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: reference-journey.e2e.ts >> reference journey: live plant reused, reviewed, released, changed in the field, accepted and published once
- Location: e2e\reference-journey.e2e.ts:31:1

# Error details

```
TimeoutError: page.waitForResponse: Timeout 60000ms exceeded while waiting for event "response"
```

# Page snapshot

```yaml
- generic [ref=f12e3]:
  - link "Skip to content" [ref=f12e4] [cursor=pointer]:
    - /url: "#main"
  - complementary "Primary" [ref=f12e5]:
    - link "OpSyn — Command Center" [ref=f12e6] [cursor=pointer]:
      - /url: /dashboard
      - img "Opsyn logo mark" [ref=f12e7]
    - group [ref=f12e17]:
      - generic "Toggle app navigation" [ref=f12e18] [cursor=pointer]
    - generic "Network equipment tools" [ref=f12e21]:
      - button "Splitters" [ref=f12e22] [cursor=pointer]
      - button "Cables" [ref=f12e30] [cursor=pointer]
      - button "Core and active equipment" [ref=f12e37] [cursor=pointer]
      - button "Distribution equipment" [ref=f12e43] [cursor=pointer]
      - button "Civil and support structures" [ref=f12e49] [cursor=pointer]
      - button "Customer premises" [ref=f12e57] [cursor=pointer]
  - banner [ref=f12e63]:
    - navigation "Breadcrumb" [ref=f12e64]:
      - list [ref=f12e65]:
        - listitem [ref=f12e66]:
          - generic [ref=f12e67]: Monitor
        - listitem [ref=f12e68]:
          - text: /
          - generic [ref=f12e69]: Network map
    - button "Search pages and commands (Ctrl K)" [ref=f12e70] [cursor=pointer]:
      - generic [ref=f12e74]: Search
      - generic [aria-hidden] [ref=f12e75]: Ctrl K
    - 'button "Theme: Light" [ref=f12e76] [cursor=pointer]'
    - button "Notifications, 1 unread" [ref=f12e83] [cursor=pointer]:
      - generic [aria-hidden] [ref=f12e87]: "1"
    - 'button "Account: e2e.engineer" [ref=f12e88] [cursor=pointer]':
      - generic [aria-hidden] [ref=f12e89]: E2
      - generic [aria-hidden] [ref=f12e90]:
        - generic [ref=f12e91]: e2e.engineer
        - generic [ref=f12e92]: Admin
  - toolbar "Design tools" [ref=f12e94]:
    - generic [ref=f12e95]:
      - group "Build the design" [ref=f12e96]:
        - button "Auto design" [disabled] [ref=f12e97]
        - button "Manual design" [disabled] [pressed] [ref=f12e102]
      - button "Validate" [ref=f12e112] [cursor=pointer]
      - button "Issues" [ref=f12e116] [cursor=pointer]
      - button "BOQ" [ref=f12e119] [cursor=pointer]
      - button "Versions" [ref=f12e123] [cursor=pointer]
      - button "Review" [ref=f12e128] [cursor=pointer]
    - generic "Design summary" [ref=f12e132]
  - main [ref=f12e134]:
    - generic [ref=f12e135]:
      - complementary "Design" [ref=f12e136]:
        - generic [ref=f12e137]:
          - generic [ref=f12e138]:
            - link "E2E reference journey" [ref=f12e139] [cursor=pointer]:
              - /url: /projects/0a6d2362-23be-40ba-96b6-ba8bb57ee9fe
            - heading "Reference MWOR19T3" [level=1] [ref=f12e142]
            - paragraph [ref=f12e143]:
              - button "Version 3" [ref=f12e144] [cursor=pointer]
              - generic [ref=f12e145]: Approved
          - button "Hide design panel" [ref=f12e147] [cursor=pointer]
        - group "Map mode" [ref=f12e151]:
          - button "Network" [ref=f12e152] [cursor=pointer]
          - button "Design" [pressed] [ref=f12e153] [cursor=pointer]
          - button "Deployment" [ref=f12e154] [cursor=pointer]
        - generic [ref=f12e155]:
          - region [ref=f12e156]:
            - generic [ref=f12e157]:
              - heading "Boundary" [level=2] [ref=f12e158]
              - generic [ref=f12e159]: Not set
          - region [ref=f12e160]:
            - generic [ref=f12e161]:
              - heading "Input layers 0" [level=2] [ref=f12e162]:
                - text: Input layers
                - generic [ref=f12e163]: "0"
              - button "Zoom to design" [ref=f12e164] [cursor=pointer]
            - alert [ref=f12e165]: timeout of 30000ms exceeded
            - list [ref=f12e166]:
              - listitem [ref=f12e167]:
                - generic [ref=f12e168] [cursor=pointer]:
                  - generic [ref=f12e172]: Roads
                  - generic "0 features" [ref=f12e173]: "0"
                  - checkbox "Show roads on the map" [checked] [ref=f12e174]
              - listitem [ref=f12e175]:
                - generic [ref=f12e176] [cursor=pointer]:
                  - generic [ref=f12e179]: Homepasses
                  - generic "0 features" [ref=f12e180]: "0"
                  - checkbox "Show homepasses on the map" [checked] [ref=f12e181]
              - listitem [ref=f12e182]:
                - generic [ref=f12e183] [cursor=pointer]:
                  - generic [ref=f12e186]: Poles
                  - generic "0 features" [ref=f12e187]: "0"
                  - checkbox "Show poles on the map" [checked] [ref=f12e188]
              - listitem [ref=f12e189]:
                - generic [ref=f12e190] [cursor=pointer]:
                  - generic [ref=f12e193]: Buildings
                  - generic "0 features" [ref=f12e194]: "0"
                  - checkbox "Show buildings on the map" [checked] [ref=f12e195]
              - listitem [ref=f12e196]:
                - generic [ref=f12e197] [cursor=pointer]:
                  - generic [ref=f12e200]: Pickup points
                  - generic "0 features" [ref=f12e201]: "0"
                  - checkbox "Show pickup points on the map" [checked] [ref=f12e202]
              - listitem [ref=f12e203]:
                - generic [ref=f12e204] [cursor=pointer]:
                  - generic [ref=f12e207]: Existing structures
                  - generic "0 features" [ref=f12e208]: "0"
                  - checkbox "Show existing structures on the map" [checked] [ref=f12e209]
              - listitem [ref=f12e210]:
                - generic [ref=f12e211] [cursor=pointer]:
                  - generic [ref=f12e214]: Handholes
                  - generic "0 features" [ref=f12e215]: "0"
                  - checkbox "Show handholes on the map" [checked] [ref=f12e216]
              - listitem [ref=f12e217]:
                - generic [ref=f12e218] [cursor=pointer]:
                  - generic [ref=f12e221]: Manholes
                  - generic "0 features" [ref=f12e222]: "0"
                  - checkbox "Show manholes on the map" [checked] [ref=f12e223]
            - generic [ref=f12e224]: Read only
      - generic [ref=f12e225]:
        - generic [ref=f12e227]:
          - region "Network map" [ref=f12e228]
          - group [ref=f12e229]:
            - generic "Toggle attribution" [ref=f12e230] [cursor=pointer]
            - generic [ref=f12e231]:
              - text: ©
              - link "OpenStreetMap" [ref=f12e232] [cursor=pointer]:
                - /url: https://www.openstreetmap.org/copyright
              - text: contributors
        - generic [ref=f12e234]:
          - generic [ref=f12e235]: Search by
          - combobox "Search by" [ref=f12e236] [cursor=pointer]:
            - option "Code or name" [selected]
            - option "Code"
            - option "Name"
          - combobox "Find an asset" [ref=f12e238]
        - complementary "Deployment" [ref=f12e239]:
          - generic [ref=f12e240]:
            - generic [ref=f12e241]:
              - heading "Deployment" [level=2] [ref=f12e242]
              - paragraph [ref=f12e243]: Not released
            - button "Close deployment" [ref=f12e244] [cursor=pointer]
          - alert [ref=f12e249]: timeout of 30000ms exceeded
      - navigation "Map tools" [ref=f12e250]:
        - generic [ref=f12e251]:
          - button "Zoom in" [ref=f12e252] [cursor=pointer]
          - button "Zoom out" [ref=f12e254] [cursor=pointer]
        - generic [ref=f12e257]:
          - button "Fit the whole network" [ref=f12e258] [cursor=pointer]
          - button "Go to my location" [ref=f12e266] [cursor=pointer]
          - button "Show capacity rings" [ref=f12e270] [cursor=pointer]
        - generic [ref=f12e275]:
          - button "Basemap" [ref=f12e276] [cursor=pointer]
          - button "Full screen" [ref=f12e279] [cursor=pointer]
      - generic "Map status" [ref=f12e285]:
        - generic [ref=f12e286]: Point at the map for coordinates
        - generic [ref=f12e287]: Zoom 17.0
        - generic "Scale bar 50 m" [ref=f12e288]: 50 m
```

# Test source

```ts
  3   | // A new design is fed from the LIVE closure and references the LIVE pole; it is reviewed, reopened while its BOQ is in
  4   | // review (the BOQ is withdrawn as superseded), approved again, released, changed in the field twice (both variations in
  5   | // review at once), blocked from acceptance until everything is verified, accepted as built, published, and published
  6   | // again with the same result. The live pole keeps its identity and the new FAT traces back to the live OLT.
  7   | // Decisions and the user-visible states are driven and read in the UI and re-read after a reload; bulk data entry
  8   | // (devices, field reports, test evidence) goes through the API, as the other journeys do.
  9   | // The complete negative matrix runs against PostGIS in backend/tests/integration/test_reference_scenario_db.py.
  10  | import { expect, test, type APIRequestContext, type Page } from '@playwright/test';
  11  | import { createHash } from 'node:crypto';
  12  | import type { PromoteResult } from '../shared-types';
  13  | import { API, apiClient, loginUi, passFinalInspection } from './helpers';
  14  | 
  15  | test.describe.configure({ timeout: 420_000 });                      // the whole §15 journey: ~5 min on this host
  16  | const PROJECT = 'E2E reference journey';
  17  | const RUN = Date.now().toString(36).toUpperCase();
  18  | 
  19  | async function data<T>(res: Awaited<ReturnType<APIRequestContext['get']>>): Promise<T> {
  20  |   expect(res.ok(), `${res.url()}: ${res.status()} ${await res.text()}`).toBeTruthy();
  21  |   return (await res.json()).data as T;
  22  | }
  23  | 
  24  | async function live(api: APIRequestContext, code: string): Promise<string> {
  25  |   const hits = await data<{ id: string; asset_code: string }[]>(await api.get(`${API}/network/search`, { params: { q: code, field: 'code' } }));
  26  |   const hit = hits.find(h => h.asset_code === code);
  27  |   expect(hit, `${code} is in the live network (scripts/seed_fttx_reference.py)`).toBeTruthy();
  28  |   return hit!.id;
  29  | }
  30  | 
  31  | test('reference journey: live plant reused, reviewed, released, changed in the field, accepted and published once', async ({ page }) => {
  32  |   const api = await apiClient();
  33  |   const [olt, closure, pole] = [await live(api, 'REF-OLT-01'), await live(api, 'REF-CLO-01'), await live(api, 'REF-POLE-EX1')];
  34  |   const projects = await data<{ items: { id: string; name: string }[] }>(await api.get(`${API}/projects`, { params: { category: 'engineering' } }));
  35  |   const projectId = projects.items.find(p => p.name === PROJECT)?.id
  36  |     ?? (await data<{ id: string }>(await api.post(`${API}/projects`, { data: { name: PROJECT, project_type: 'infrastructure' } }))).id;
  37  |   const name = `Reference ${RUN}`;
  38  |   const design = await data<{ id: string }>(await api.post(`${API}/projects/${projectId}/designs`, { data: { name } }));
  39  |   const base = `${API}/designs/${design.id}`;
  40  |   const op = (b: Record<string, unknown>) => api.post(`${base}/operations`, { data: b }).then(r => data<{ operation: { asset_id: string } }>(r));
  41  |   const approve = async (id: string) => { for (let i = 0; i < 2; i++) await data(await api.post(`${API}/approvals/${id}/decide`, { data: { decision: 'APPROVE' } })); };
  42  | 
  43  |   // 1–2. Fed from the live closure; the live pole is referenced, not copied. The feeder route is then adjusted by hand.
  44  |   const fdt = (await op({ op: 'ADD_ASSET', asset_type: 'FDT', lng: 3.4204, lat: 6.44125 })).operation.asset_id;
  45  |   const fat = (await op({ op: 'ADD_ASSET', asset_type: 'FAT', lng: 3.4212, lat: 6.44125 })).operation.asset_id;
  46  |   await op({ op: 'DRAW_CABLE', cable_category: 'CLOSURE_FDT', route: 'straight', fiber_count: 24, from: { asset_id: closure }, to: { asset_id: fdt } });
  47  |   await op({ op: 'DRAW_CABLE', cable_category: 'BOX_TO_BOX', route: 'straight', fiber_count: 12, from: { asset_id: fdt }, to: { asset_id: fat } });
  48  |   await op({ op: 'REUSE_ASSET', asset_id: pole });
  49  |   type Feature = { geometry: { type: string; coordinates: number[] | number[][] }; properties: { kind: string; id: string; asset_type?: string; cable_category?: string; asset_code?: string } };
  50  |   const features = async () => (await data<{ features: Feature[] }>(await api.get(`${base}/features`))).features;
  51  |   const feeder = (await features()).find(f => f.properties.cable_category === 'CLOSURE_FDT')!;
  52  |   const [a, b] = [(feeder.geometry.coordinates as number[][])[0], (feeder.geometry.coordinates as number[][]).at(-1)!];
  53  |   const bend = [(a[0] + b[0]) / 2, a[1] + 0.0002];
  54  |   await data(await api.post(`${base}/operations`, { data: { op: 'EDIT_CABLE_GEOM', id: feeder.properties.id, coordinates: [a, bend, b] } }));
  55  | 
  56  |   // 3. Review in the UI: submit, approve, submit the BOQ, then reopen -- the BOQ in review is withdrawn as superseded
  57  |   await loginUi(page);
  58  |   const review = page.getByRole('complementary', { name: 'Review and approval' });
  59  |   const openReview = async (navigate: () => Promise<unknown>) => {     // Review opens from the design toolbar
  60  |     const loaded = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/approvals`) && r.request().method() === 'GET' && r.ok(), { timeout: 60_000 });
  61  |     await navigate();
  62  |     await page.getByRole('toolbar', { name: 'Design tools' }).getByRole('button', { name: 'Review', exact: true }).waitFor();
  63  |     if (!(await review.isVisible())) await page.getByRole('toolbar', { name: 'Design tools' }).getByRole('button', { name: 'Review', exact: true }).click();
  64  |     await loaded;
  65  |     await expect(review).toBeVisible();
  66  |   };
  67  |   await openReview(() => page.goto(`/network?mode=design&design=${design.id}`));
  68  |   const submitBox = review.getByRole('region', { name: 'Submit the design' });
  69  |   const checked = page.waitForResponse(r => /\/designs\/[0-9a-f-]+\/validat/.test(r.url()) && r.request().method() === 'POST' && r.ok());
  70  |   await submitBox.getByRole('button', { name: 'Check the design first' }).click();      // the shared validation, in the UI
  71  |   await checked;
  72  |   const submitted = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/submit`) && r.request().method() === 'POST');
  73  |   await submitBox.getByRole('button', { name: /^Submit/ }).click({ timeout: 30_000 });
  74  |   expect((await submitted).status()).toBeLessThan(300);
  75  |   const firstDesignReq = (await data<{ requests: { id: string; subject_type: string; status: string }[] }>(await api.get(`${base}/approvals`)))
  76  |     .requests.find(r => r.subject_type === 'DESIGN_VERSION' && r.status === 'PENDING')!;
  77  |   await approve(firstDesignReq.id);
  78  |   await openReview(() => page.reload());
  79  |   const boqSubmitted = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/boq/submit`) && r.request().method() === 'POST');
  80  |   await review.getByRole('button', { name: 'Submit the BOQ' }).click();
  81  |   expect((await boqSubmitted).status()).toBeLessThan(300);
  82  |   await expect(review.getByRole('region', { name: 'BOQ revision 1 review' })).toContainText('pending', { timeout: 30_000 });
  83  |   const reopened = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/reopen`) && r.request().method() === 'POST');
  84  |   await review.getByRole('button', { name: /Reopen for changes/ }).click();
  85  |   expect((await reopened).status()).toBe(200);
  86  |   await openReview(() => page.reload());
  87  |   await expect(review.getByRole('region', { name: 'BOQ revision 1 review' })).toContainText('withdrawn', { timeout: 30_000 });
  88  |   // approved again on the new version, and its BOQ can now be submitted (it used to fail on the stale request)
  89  |   await data(await api.post(`${base}/submit`, { data: { note: `Design A ${RUN}` } }));
  90  |   const designA = (await data<{ requests: { id: string; subject_type: string; status: string }[] }>(await api.get(`${base}/approvals`)))
  91  |     .requests.find(r => r.subject_type === 'DESIGN_VERSION' && r.status === 'PENDING')!;
  92  |   await approve(designA.id);
  93  |   const boq = await data<{ id: string }>(await api.post(`${base}/boq/submit`, { data: {} }));
  94  |   await approve(boq.id);
  95  |   await openReview(() => page.reload());
  96  |   await expect(review.getByRole('region', { name: 'BOQ revision 2 review' })).toContainText('approved', { timeout: 30_000 });
  97  |   await expect(review.getByRole('region', { name: 'BOQ revision 1 review' })).toContainText('withdrawn');
  98  |   const gate = await data<{ gate: { can_deploy: boolean; baseline: { id: string; boq_number: string } } }>(await api.get(`${base}/deployment`));
  99  |   expect(gate.gate.can_deploy).toBe(true);
  100 | 
  101 |   // 4. Release exactly those approvals through the UI
  102 |   const showDeployment = async (navigate: () => Promise<unknown>) => {
> 103 |     const loaded = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/deployment`) && r.request().method() === 'GET' && r.ok(), { timeout: 60_000 });
      |                         ^ TimeoutError: page.waitForResponse: Timeout 60000ms exceeded while waiting for event "response"
  104 |     await navigate();
  105 |     await loaded;
  106 |   };
  107 |   await showDeployment(() => page.goto(`/network?mode=design&design=${design.id}&panel=deployment`));
  108 |   await page.getByRole('button', { name: 'Release construction package…' }).click();
  109 |   const release = page.getByRole('dialog', { name: 'Release construction package' });
  110 |   await expect(release).toContainText(gate.gate.baseline.boq_number);
  111 |   const deployed = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/deploy`) && r.request().method() === 'POST');
  112 |   await release.getByRole('button', { name: 'Release package' }).click();
  113 |   expect((await deployed).status()).toBe(201);
  114 |   await expect(page.getByLabel('Construction package')).toContainText(gate.gate.baseline.boq_number, { timeout: 30_000 });
  115 | 
  116 |   // Chunk 4.2: stores issue 150 m of the feeder cable to the package, in the UI
  117 |   const materialsBox = page.getByRole('region', { name: 'Materials issued and returned' });
  118 |   const recordMaterial = async (line: RegExp, movement: string, amount: string) => {
  119 |     const form = materialsBox.getByRole('form', { name: 'Record material' });
  120 |     const option = form.getByLabel('BOQ line').locator('option', { hasText: line });
  121 |     await expect(option).toHaveCount(1);                                            // the section has loaded its lines
  122 |     await form.getByLabel('BOQ line').selectOption({ label: (await option.textContent())! });
  123 |     const kind = form.getByLabel('Movement');
  124 |     if (await kind.isEnabled()) await kind.selectOption({ label: movement });
  125 |     else await expect(kind.locator('option:checked')).toHaveText(movement);          // after acceptance: returns only
  126 |     await form.getByLabel(/^Quantity/).fill(amount);
  127 |     const saved = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/deployment/materials`) && r.request().method() === 'POST');
  128 |     await form.getByRole('button', { name: 'Record' }).click();
  129 |     return (await saved).status();
  130 |   };
  131 |   expect(await recordMaterial(/Closure to FDT cable/, 'Issued from stores', '150')).toBe(201);
  132 | 
  133 |   // 5. Field: the feeder went further round; the FAT got a 1:16 splitter. Both need a variation.
  134 |   const items = (await features()).map(f => ({ kind: f.properties.kind, id: f.properties.id }));
  135 |   await data(await api.post(`${base}/deployment/progress`, { data: { items, action: 'install' } }));
  136 |   const report = (body: Record<string, unknown>) => api.post(`${base}/deployment/submissions`, { data: body }).then(r => data<{ id: string; needs_variation: boolean }>(r));
  137 |   const route = await report({ kind: 'CABLE_ROUTE', target_id: feeder.properties.id,
  138 |     payload: { geometry: { type: 'LineString', coordinates: [a, [bend[0], bend[1] + 0.0004], b] } } });
  139 |   const swap = await report({ kind: 'SUBSTITUTION', target_id: fat, payload: { capacity: 16, reason: '1:8 out of stock; 1:16 fitted' } });
  140 |   expect(route.needs_variation && swap.needs_variation).toBe(true);
  141 | 
  142 |   // 6. Both variations raised in the UI and in review at the same time (one per submission, chunk 3.7)
  143 |   await showDeployment(() => page.reload());
  144 |   const field = page.getByRole('region', { name: 'Field submissions' });
  145 |   const raiseFor = async (item: ReturnType<Page['getByRole']>, why: string) => {
  146 |     await item.getByRole('button', { name: 'Raise variation…' }).click();
  147 |     const form = item.getByRole('form', { name: 'Raise variation' });
  148 |     await form.getByLabel('Why is the change needed?').fill(why);
  149 |     const raised = page.waitForResponse(r => /\/variation$/.test(new URL(r.url()).pathname) && r.request().method() === 'POST');
  150 |     await form.getByRole('button', { name: 'Raise variation' }).click();
  151 |     expect((await raised).status()).toBe(201);
  152 |     await expect(item.getByLabel('Variation')).toContainText('is in review', { timeout: 30_000 });
  153 |   };
  154 |   const routeItem = field.getByRole('listitem', { name: /^Cable route/ });
  155 |   const swapItem = field.getByRole('listitem', { name: /^Substitution/ });
  156 |   await raiseFor(routeItem, `Detour round a culvert (${RUN})`);
  157 |   await raiseFor(swapItem, `1:16 splitter fitted (${RUN})`);
  158 |   await showDeployment(() => page.reload());
  159 |   await expect(routeItem.getByLabel('Variation')).toContainText('is in review');
  160 |   await expect(swapItem.getByLabel('Variation')).toContainText('is in review');
  161 |   const acceptance = page.getByRole('region', { name: 'As-built acceptance' });
  162 |   await expect(acceptance).toContainText('still to verify');                                      // blocked
  163 |   const refused = await api.post(`${base}/deployment/accept`, { data: {} });
  164 |   expect(refused.status()).toBe(409);
  165 |   for (const s of (await data<{ id: string; variation: { id: string } | null }[]>(await api.get(`${base}/deployment/submissions`)))) {
  166 |     await approve(s.variation!.id);
  167 |   }
  168 |   await showDeployment(() => page.reload());
  169 |   for (const item of [routeItem, swapItem]) {
  170 |     await expect(item.getByLabel('Variation')).toContainText('approved', { timeout: 30_000 });
  171 |     await item.getByRole('button', { name: 'Accept', exact: true }).click();
  172 |     await expect(item).toContainText('Accepted', { timeout: 30_000 });
  173 |   }
  174 |   // tests with complete evidence, then verification
  175 |   const progress = await data<{ quality: { kind: string; id: string; required: string[]; state: string }[] }>(await api.get(`${base}/deployment`));
  176 |   const bytes = Buffer.from(`Reference journey evidence ${RUN}`);
  177 |   for (const item of progress.quality.filter(i => i.state !== 'VERIFIED')) {
  178 |     for (const kind of item.required) {
  179 |       const t = await data<{ id: string }>(await api.post(`${base}/deployment/tests`, { data: { kind: item.kind, id: item.id, test_kind: kind, result: 'PASS' } }));
  180 |       const e = await data<{ id: string }>(await api.post(`${base}/deployment/evidence`, { data: { kind: item.kind, id: item.id, test_id: t.id,
  181 |         filename: 'evidence.txt', content_type: 'text/plain', size_bytes: bytes.length, sha256: createHash('sha256').update(bytes).digest('hex') } }));
  182 |       await data(await api.put(`${base}/deployment/evidence/${e.id}/content`, { data: bytes, headers: { 'Content-Type': 'text/plain' } }));
  183 |     }
  184 |   }
  185 |   const verified = await data<{ refused: unknown[] }>(await api.post(`${base}/deployment/progress`, {
  186 |     data: { items, action: 'verify', override_reason: `Inspector override ${RUN}` } }));                // every released item, tested or not
  187 |   expect(verified.refused).toEqual([]);
  188 | 
  189 |   // Chunk 4.3 (DC-38, DC-39): inspections and defects, in the UI; the inspector account is the second person
  190 |   const inspector = await apiClient('inspector');
  191 |   await showDeployment(() => page.reload());
  192 |   const checks = page.getByRole('region', { name: 'Inspections and defects' });
  193 |   await expect(checks).toContainText('Still needed: no FINAL inspection.');
  194 |   // a blocking defect: raised and fixed (with evidence) by the engineer, verified by the inspector
  195 |   const what = `FDT door does not lock (${RUN})`;
  196 |   await checks.getByRole('button', { name: 'Raise a defect…' }).click();
  197 |   const raiseForm = checks.getByRole('form', { name: 'Raise a defect' });
  198 |   await raiseForm.getByLabel('What is wrong?').fill(what);
  199 |   const raisedDefect = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/deployment/defects`) && r.request().method() === 'POST');
  200 |   await raiseForm.getByRole('button', { name: 'Raise defect' }).click();
  201 |   expect((await raisedDefect).status()).toBe(201);
  202 |   const defectItem = checks.getByRole('listitem', { name: `Blocking defect: ${what}` });
  203 |   await expect(defectItem).toContainText('open', { timeout: 30_000 });
```