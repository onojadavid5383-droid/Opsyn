# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: containment.e2e.ts >> a duct, the cable in it and a box on its pole are recorded explicitly and can be changed on live plant
- Location: e2e\containment.e2e.ts:34:1

# Error details

```
Test timeout of 420000ms exceeded.
```

```
Error: locator.click: Test timeout of 420000ms exceeded.
Call log:
  - waiting for getByRole('listbox', { name: 'Matching assets' }).getByRole('option', { name: /MH-0049/ })
    - locator resolved to <li id=":rt:-0" role="option" aria-selected="true" class="_result_ffio4_452">…</li>
  - attempting click action
    2 × waiting for element to be visible, enabled and stable
      - element is visible, enabled and stable
      - scrolling into view if needed
      - done scrolling
      - <button role="tab" type="button" tabindex="-1" aria-selected="false" id=":rv:-tab-connections" aria-controls=":rv:-pane-connections">…</button> from <aside aria-label="Asset details" class="_inspector_ffio4_596">…</aside> subtree intercepts pointer events
    - retrying click action
    - waiting 20ms
    2 × waiting for element to be visible, enabled and stable
      - element is visible, enabled and stable
      - scrolling into view if needed
      - done scrolling
      - <button role="tab" type="button" tabindex="-1" aria-selected="false" id=":rv:-tab-connections" aria-controls=":rv:-pane-connections">…</button> from <aside aria-label="Asset details" class="_inspector_ffio4_596">…</aside> subtree intercepts pointer events
    - retrying click action
      - waiting 100ms
    754 × waiting for element to be visible, enabled and stable
        - element is visible, enabled and stable
        - scrolling into view if needed
        - done scrolling
        - <button role="tab" type="button" tabindex="-1" aria-selected="false" id=":rv:-tab-connections" aria-controls=":rv:-pane-connections">…</button> from <aside aria-label="Asset details" class="_inspector_ffio4_596">…</aside> subtree intercepts pointer events
      - retrying click action
        - waiting 500ms
    - waiting for element to be visible, enabled and stable

```

# Page snapshot

```yaml
- generic [ref=f1e3]:
  - link "Skip to content" [ref=f1e4] [cursor=pointer]:
    - /url: "#main"
  - complementary "Primary" [ref=f1e5]:
    - link "OpSyn — Command Center" [ref=f1e6] [cursor=pointer]:
      - /url: /dashboard
      - img "Opsyn logo mark" [ref=f1e7]
    - group [ref=f1e17]:
      - generic "Toggle app navigation" [ref=f1e18] [cursor=pointer]
    - generic "Network equipment tools" [ref=f1e21]:
      - button "Splitters" [ref=f1e22] [cursor=pointer]
      - button "Cables" [ref=f1e30] [cursor=pointer]
      - button "Core and active equipment" [ref=f1e37] [cursor=pointer]
      - button "Distribution equipment" [ref=f1e43] [cursor=pointer]
      - button "Civil and support structures" [ref=f1e49] [cursor=pointer]
      - button "Customer premises" [ref=f1e57] [cursor=pointer]
  - banner [ref=f1e63]:
    - navigation "Breadcrumb" [ref=f1e64]:
      - list [ref=f1e65]:
        - listitem [ref=f1e66]:
          - generic [ref=f1e67]: Monitor
        - listitem [ref=f1e68]:
          - text: /
          - generic [ref=f1e69]: Network map
    - button "Search pages and commands (Ctrl K)" [ref=f1e70] [cursor=pointer]:
      - generic [ref=f1e74]: Search
      - generic [aria-hidden] [ref=f1e75]: Ctrl K
    - 'button "Theme: Light" [ref=f1e76] [cursor=pointer]'
    - button "Notifications, 1 unread" [ref=f1e83] [cursor=pointer]:
      - generic [aria-hidden] [ref=f1e87]: "1"
    - 'button "Account: e2e.engineer" [ref=f1e88] [cursor=pointer]':
      - generic [aria-hidden] [ref=f1e89]: E2
      - generic [aria-hidden] [ref=f1e90]:
        - generic [ref=f1e91]: e2e.engineer
        - generic [ref=f1e92]: Admin
  - region "Network health" [ref=f1e93]:
    - link "0 critical outages open" [ref=f1e94] [cursor=pointer]:
      - /url: /outage?severity=critical
      - generic [ref=f1e98]: "0"
      - generic [ref=f1e99]: Critical
    - link "0 high outages open" [ref=f1e100] [cursor=pointer]:
      - /url: /outage?severity=high
      - generic [ref=f1e104]: "0"
      - generic [ref=f1e105]: High
    - link "0 warning outages open" [ref=f1e106] [cursor=pointer]:
      - /url: /outage?severity=warning
      - generic [ref=f1e110]: "0"
      - generic [ref=f1e111]: Warning
    - link "0 low outages open" [ref=f1e112] [cursor=pointer]:
      - /url: /outage?severity=low
      - generic [ref=f1e116]: "0"
      - generic [ref=f1e117]: Low
    - link "0 SLA at risk" [ref=f1e119] [cursor=pointer]:
      - /url: /outage?view=sla
      - generic [ref=f1e123]: "0"
      - generic [ref=f1e124]: SLA at risk
    - link "2 On call" [ref=f1e126] [cursor=pointer]:
      - /url: /shifts
      - generic [ref=f1e131]: "2"
      - generic [ref=f1e132]: On call
    - generic [ref=f1e133]: Updated 03:46 PM
  - main [ref=f1e136]:
    - generic [ref=f1e137]:
      - generic [ref=f1e138]:
        - generic [ref=f1e140]:
          - region "Network map" [ref=f1e141]
          - group [ref=f1e142]:
            - generic "Toggle attribution" [ref=f1e143] [cursor=pointer]
            - generic [ref=f1e144]:
              - text: ©
              - link "OpenStreetMap" [ref=f1e145] [cursor=pointer]:
                - /url: https://www.openstreetmap.org/copyright
              - text: contributors
        - generic [ref=f1e146]:
          - generic [ref=f1e147]:
            - generic [ref=f1e148]: Search by
            - combobox "Search by" [ref=f1e149] [cursor=pointer]:
              - option "Code or name" [selected]
              - option "Code"
              - option "Name"
            - combobox "Find an asset" [expanded] [active] [ref=f1e151]: MH-0049
          - listbox "Matching assets" [ref=f1e152]:
            - option "MH-0049 Manhole In service" [selected] [ref=f1e153] [cursor=pointer]:
              - generic [ref=f1e154]:
                - text: MH-0049
                - generic [ref=f1e155]: Manhole
              - generic [ref=f1e156]: In service
            - option "MH-0004 Manhole In service" [ref=f1e157] [cursor=pointer]:
              - generic [ref=f1e158]:
                - text: MH-0004
                - generic [ref=f1e159]: Manhole
              - generic [ref=f1e160]: In service
            - option "MH-0040 Manhole In service" [ref=f1e161] [cursor=pointer]:
              - generic [ref=f1e162]:
                - text: MH-0040
                - generic [ref=f1e163]: Manhole
              - generic [ref=f1e164]: In service
            - option "MH-0041 Manhole In service" [ref=f1e165] [cursor=pointer]:
              - generic [ref=f1e166]:
                - text: MH-0041
                - generic [ref=f1e167]: Manhole
              - generic [ref=f1e168]: In service
            - option "MH-0042 Manhole In service" [ref=f1e169] [cursor=pointer]:
              - generic [ref=f1e170]:
                - text: MH-0042
                - generic [ref=f1e171]: Manhole
              - generic [ref=f1e172]: In service
            - option "MH-0043 Manhole In service" [ref=f1e173] [cursor=pointer]:
              - generic [ref=f1e174]:
                - text: MH-0043
                - generic [ref=f1e175]: Manhole
              - generic [ref=f1e176]: In service
            - option "MH-0044 Manhole In service" [ref=f1e177] [cursor=pointer]:
              - generic [ref=f1e178]:
                - text: MH-0044
                - generic [ref=f1e179]: Manhole
              - generic [ref=f1e180]: In service
            - option "MH-0045 Manhole In service" [ref=f1e181] [cursor=pointer]:
              - generic [ref=f1e182]:
                - text: MH-0045
                - generic [ref=f1e183]: Manhole
              - generic [ref=f1e184]: In service
            - option "MH-0046 Manhole In service" [ref=f1e185] [cursor=pointer]:
              - generic [ref=f1e186]:
                - text: MH-0046
                - generic [ref=f1e187]: Manhole
              - generic [ref=f1e188]: In service
            - option "MH-0047 Manhole In service" [ref=f1e189] [cursor=pointer]:
              - generic [ref=f1e190]:
                - text: MH-0047
                - generic [ref=f1e191]: Manhole
              - generic [ref=f1e192]: In service
            - option "MH-0048 Manhole In service" [ref=f1e193] [cursor=pointer]:
              - generic [ref=f1e194]:
                - text: MH-0048
                - generic [ref=f1e195]: Manhole
              - generic [ref=f1e196]: In service
            - option "MH-0003 Manhole In service" [ref=f1e197] [cursor=pointer]:
              - generic [ref=f1e198]:
                - text: MH-0003
                - generic [ref=f1e199]: Manhole
              - generic [ref=f1e200]: In service
        - complementary "Asset details" [ref=f1e201]:
          - generic [ref=f1e202]:
            - generic [ref=f1e203]:
              - generic [ref=f1e204]:
                - term [ref=f1e205]: Code
                - definition [ref=f1e206]:
                  - heading "POLE-0025" [level=2] [ref=f1e207]
              - generic [ref=f1e208]:
                - term [ref=f1e209]: Type
                - definition [ref=f1e210]: Pole
              - generic [ref=f1e211]:
                - term [ref=f1e212]: Status
                - definition [ref=f1e213]:
                  - generic [ref=f1e214]: In service
              - generic [ref=f1e216]:
                - term [ref=f1e217]: Capacity
                - definition [ref=f1e218]: Not recorded
            - button "Close details" [ref=f1e219] [cursor=pointer]
          - tablist "Record sections" [ref=f1e223]:
            - tab "Connection" [ref=f1e224] [cursor=pointer]
            - tab "Upstream" [ref=f1e230] [cursor=pointer]
            - tab "Downstream" [ref=f1e233] [cursor=pointer]
            - tab "Fibre layout" [ref=f1e236] [cursor=pointer]
            - tab "Details" [selected] [ref=f1e242] [cursor=pointer]
            - tab "Maintenance" [ref=f1e248] [cursor=pointer]
            - tab "Timeline" [ref=f1e251] [cursor=pointer]
          - generic [ref=f1e256]:
            - button "Trace to OLT" [ref=f1e257] [cursor=pointer]
            - button "Trace what it feeds" [ref=f1e262] [cursor=pointer]
          - tabpanel "Details" [ref=f1e268]:
            - region [ref=f1e269]:
              - heading "Location" [level=3] [ref=f1e270]
              - generic [ref=f1e271]:
                - term [ref=f1e272]: Latitude
                - definition [ref=f1e273]: "6.442550"
                - term [ref=f1e274]: Longitude
                - definition [ref=f1e275]: "3.421800"
              - button "Zoom to asset" [ref=f1e277] [cursor=pointer]
            - region [ref=f1e280]:
              - heading "Support" [level=3] [ref=f1e282]
              - generic [ref=f1e283]:
                - term [ref=f1e284]: Carries
                - definition [ref=f1e285]:
                  - button "FAT-0907" [ref=f1e287] [cursor=pointer]
            - region [ref=f1e288]:
              - generic [ref=f1e289]:
                - heading "Details" [level=3] [ref=f1e290]
                - button "Edit details" [ref=f1e291] [cursor=pointer]
              - paragraph [ref=f1e295]: No details recorded yet.
      - navigation "Map tools" [ref=f1e296]:
        - generic [ref=f1e297]:
          - button "Zoom in" [ref=f1e298] [cursor=pointer]
          - button "Zoom out" [ref=f1e300] [cursor=pointer]
        - generic [ref=f1e303]:
          - button "Fit the whole network" [ref=f1e304] [cursor=pointer]
          - button "Go to my location" [ref=f1e312] [cursor=pointer]
          - button "Show capacity rings" [ref=f1e316] [cursor=pointer]
        - generic [ref=f1e321]:
          - button "Basemap" [ref=f1e322] [cursor=pointer]
          - button "Full screen" [ref=f1e325] [cursor=pointer]
      - generic "Map status" [ref=f1e331]:
        - generic [ref=f1e332]: Point at the map for coordinates
        - generic [ref=f1e333]: Zoom 17.0
        - generic "Scale bar 50 m" [ref=f1e334]: 50 m
```

# Test source

```ts
  1   | // Chunk 5.2 (DC-43): containment and support are recorded, never inferred -- in the browser, on plant in service.
  2   | // A design (API, as the other journeys enter bulk data) has two manholes, a duct between them, a pole, and an FDT fed
  3   | // from the live closure REF-CLO-01 feeding a FAT; the FDT-FAT cable runs in the duct's sub-duct 1 and the FAT is mounted
  4   | // on the pole. It is released, built, accepted and handed over. Then, in the UI on the live map:
  5   | //   - the FAT's details say what it is mounted on; the pole's say what it carries
  6   | //   - a manhole lists the duct that ends at it; the duct lists the cable in it; the cable lists its duct, in order
  7   | //   - the cable is recorded in sub-duct 2 instead, and the FAT unmounted then mounted again, read back after a reload,
  8   | //     and the cable's timeline shows the change with who made it
  9   | // The complete rules run against PostGIS in backend/tests/integration/test_containment_db.py and
  10  | // test_containment_lifecycle_db.py.
  11  | import { expect, test, type APIRequestContext, type Page } from '@playwright/test';
  12  | import { createHash } from 'node:crypto';
  13  | import type { DeploymentProgress } from '../shared-types';
  14  | import { API, apiClient, loginUi, passFinalInspection } from './helpers';
  15  | 
  16  | test.describe.configure({ timeout: 420_000 });
  17  | const PROJECT = 'E2E containment';
  18  | const RUN = Date.now().toString(36).toUpperCase();
  19  | 
  20  | async function data<T>(res: Awaited<ReturnType<APIRequestContext['get']>>): Promise<T> {
  21  |   expect(res.ok(), `${res.url()}: ${res.status()} ${await res.text()}`).toBeTruthy();
  22  |   return (await res.json()).data as T;
  23  | }
  24  | 
  25  | async function openFromSearch(page: Page, code: string) {
  26  |   await page.getByRole('combobox', { name: 'Find an asset' }).fill(code);
> 27  |   await page.getByRole('listbox', { name: 'Matching assets' }).getByRole('option', { name: new RegExp(code) }).click();
      |                                                                                                                ^ Error: locator.click: Test timeout of 420000ms exceeded.
  28  |   await page.getByRole('button', { name: 'Show details' }).click();
  29  |   const details = page.getByRole('complementary', { name: 'Asset details' });
  30  |   await expect(details.getByRole('heading', { name: code })).toBeVisible({ timeout: 30_000 });
  31  |   return details;
  32  | }
  33  | 
  34  | test('a duct, the cable in it and a box on its pole are recorded explicitly and can be changed on live plant', async ({ page }) => {
  35  |   const api = await apiClient();
  36  |   const inspector = await apiClient('inspector');
  37  |   const hits = await data<{ id: string; asset_code: string }[]>(await api.get(`${API}/network/search`, { params: { q: 'REF-CLO-01', field: 'code' } }));
  38  |   const closure = hits.find(h => h.asset_code === 'REF-CLO-01')!.id;
  39  |   const projects = await data<{ items: { id: string; name: string }[] }>(await api.get(`${API}/projects`, { params: { category: 'engineering' } }));
  40  |   const projectId = projects.items.find(p => p.name === PROJECT)?.id
  41  |     ?? (await data<{ id: string }>(await api.post(`${API}/projects`, { data: { name: PROJECT, project_type: 'infrastructure' } }))).id;
  42  |   const design = await data<{ id: string }>(await api.post(`${API}/projects/${projectId}/designs`, { data: { name: `Containment ${RUN}` } }));
  43  |   const base = `${API}/designs/${design.id}`;
  44  |   type Op = { operation: { asset_id: string; asset_code: string; duct_id: string; cable_id: string } };
  45  |   const op = (b: Record<string, unknown>) => api.post(`${base}/operations`, { data: b }).then(r => data<Op>(r)).then(r => r.operation);
  46  |   const [x, y] = [3.4206, 6.44255];
  47  |   const mh1 = await op({ op: 'ADD_ASSET', asset_type: 'MANHOLE', lng: x, lat: y });
  48  |   const mh2 = await op({ op: 'ADD_ASSET', asset_type: 'MANHOLE', lng: x + 0.0008, lat: y });
  49  |   const pole = await op({ op: 'ADD_ASSET', asset_type: 'POLE', lng: x + 0.0012, lat: y });
  50  |   const fdt = await op({ op: 'ADD_ASSET', asset_type: 'FDT', lng: x - 0.0002, lat: y + 0.0001 });
  51  |   const fat = await op({ op: 'ADD_ASSET', asset_type: 'FAT', lng: x + 0.0012, lat: y });
  52  |   const duct = await op({ op: 'ADD_DUCT', route: 'straight', size_mm: 110, subduct_count: 2, from: { asset_id: mh1.asset_id }, to: { asset_id: mh2.asset_id } });
  53  |   await op({ op: 'DRAW_CABLE', cable_category: 'CLOSURE_FDT', route: 'straight', fiber_count: 24, from: { asset_id: closure }, to: { asset_id: fdt.asset_id } });
  54  |   const cable = await op({ op: 'DRAW_CABLE', cable_category: 'BOX_TO_BOX', route: 'straight', fiber_count: 12, from: { asset_id: fdt.asset_id }, to: { asset_id: fat.asset_id } });
  55  |   await op({ op: 'ROUTE_IN_DUCTS', cable_id: cable.cable_id, ducts: [{ duct_id: duct.duct_id, subduct: 1 }] });
  56  |   await op({ op: 'MOUNT', asset_id: fat.asset_id, host_id: pole.asset_id });
  57  |   const approve = async (id: string) => { for (let i = 0; i < 2; i++) await data(await api.post(`${API}/approvals/${id}/decide`, { data: { decision: 'APPROVE' } })); };
  58  |   for (const path of ['submit', 'boq/submit']) await approve((await data<{ id: string }>(await api.post(`${base}/${path}`, { data: {} }))).id);
  59  | 
  60  |   // ── Release, build, accept, hand over (API)
  61  |   await data(await api.post(`${base}/deploy`, { data: {} }));
  62  |   const progress = () => api.get(`${base}/deployment`).then(r => data<DeploymentProgress>(r));
  63  |   const pkg = (await progress()).deployment!.id;
  64  |   const features = (await data<{ features: { properties: { kind: string; id: string } }[] }>(await api.get(`${base}/features`))).features;
  65  |   const all = features.map(f => ({ kind: f.properties.kind, id: f.properties.id }));
  66  |   expect(all.filter(i => i.kind === 'duct')).toEqual([{ kind: 'duct', id: duct.duct_id }]);
  67  |   await data(await api.post(`${base}/deployment/progress`, { data: { items: all, action: 'install' }, params: { package: pkg } }));
  68  |   const bytes = Buffer.from(`containment evidence ${RUN}`);
  69  |   for (const item of (await progress()).quality!) {
  70  |     for (const kind of item.required) {
  71  |       const t = await data<{ id: string }>(await api.post(`${base}/deployment/tests`, { data: { kind: item.kind, id: item.id, test_kind: kind, result: 'PASS' } }));
  72  |       const e = await data<{ id: string }>(await api.post(`${base}/deployment/evidence`, { data: { kind: item.kind, id: item.id, test_id: t.id,
  73  |         filename: 'evidence.txt', content_type: 'text/plain', size_bytes: bytes.length, sha256: createHash('sha256').update(bytes).digest('hex') } }));
  74  |       await data(await api.put(`${base}/deployment/evidence/${e.id}/content`, { data: bytes, headers: { 'Content-Type': 'text/plain' } }));
  75  |     }
  76  |   }
  77  |   await data(await api.post(`${base}/deployment/progress`, { data: { items: all, action: 'verify', override_reason: `Inspector override ${RUN}` }, params: { package: pkg } }));
  78  |   expect((await progress()).not_verified).toBe(0);
  79  |   await passFinalInspection(inspector, design.id, 'FINAL', pkg);
  80  |   await data(await api.post(`${base}/deployment/accept`, { data: {}, params: { package: pkg } }));
  81  |   const handed = await data<{ promoted: { ducts: number } }>(await api.post(`${base}/promote`, { params: { package: pkg } }));
  82  |   expect(handed.promoted.ducts).toBe(1);
  83  | 
  84  |   // ── On the live map: what it is mounted on, what the pole carries
  85  |   await loginUi(page);
  86  |   await page.goto('/network');
  87  |   let details = await openFromSearch(page, fat.asset_code);
  88  |   await details.getByRole('tab', { name: 'Details' }).click();
  89  |   const support = details.getByRole('region', { name: 'Support' });
  90  |   await support.getByRole('button', { name: pole.asset_code }).click();
  91  |   details = page.getByRole('complementary', { name: 'Asset details' });
  92  |   await expect(details.getByRole('heading', { name: pole.asset_code })).toBeVisible({ timeout: 30_000 });
  93  |   await details.getByRole('tab', { name: 'Details' }).click();
  94  |   await expect(details.getByRole('region', { name: 'Support' }).getByRole('button', { name: fat.asset_code })).toBeVisible();
  95  | 
  96  |   // ── A manhole → its duct → the cable in it → the cable's ducts, in order
  97  |   const followToCable = async () => {
  98  |     const mh = await openFromSearch(page, mh1.asset_code);
  99  |     await mh.getByRole('tab', { name: 'Details' }).click();
  100 |     await mh.getByRole('region', { name: 'Support' }).getByRole('button', { name: duct.asset_code }).click();
  101 |     const d = page.getByRole('complementary', { name: 'Duct details' });
  102 |     await expect(d.getByRole('heading', { name: duct.asset_code })).toBeVisible({ timeout: 30_000 });
  103 |     await expect(d).toContainText('110 mm');
  104 |     await d.getByRole('list', { name: 'Cables in this duct' }).getByRole('button', { name: cable.asset_code }).click();
  105 |     const c = page.getByRole('complementary', { name: 'Cable details' });
  106 |     await expect(c.getByRole('heading', { name: cable.asset_code })).toBeVisible({ timeout: 30_000 });
  107 |     await c.getByRole('tab', { name: 'Route' }).click();
  108 |     return c;
  109 |   };
  110 |   let c = await followToCable();
  111 |   await expect(c.getByRole('list', { name: 'Ducts it runs through, in order' })).toHaveText(`${duct.asset_code} · sub-duct 1 of 2 · 110 mm`);
  112 | 
  113 |   // ── Recorded on the live cable: sub-duct 2 instead, read back after a reload, in its timeline with who did it
  114 |   await c.getByRole('button', { name: 'Change ducts' }).click();
  115 |   await c.getByLabel('Sub-duct', { exact: true }).fill('2');
  116 |   const saved = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/network/cables/${cable.cable_id}/ducts`) && r.request().method() === 'PUT');
  117 |   await c.getByRole('button', { name: 'Save ducts' }).click();
  118 |   expect((await saved).status()).toBe(200);
  119 |   await expect(c.getByRole('list', { name: 'Ducts it runs through, in order' })).toContainText('sub-duct 2 of 2');
  120 |   await page.reload();
  121 |   c = await followToCable();
  122 |   await expect(c.getByRole('list', { name: 'Ducts it runs through, in order' })).toContainText('sub-duct 2 of 2');
  123 |   await c.getByRole('tab', { name: 'Timeline' }).click();
  124 |   const edit = c.getByRole('list', { name: 'Life of this record, oldest first' }).getByRole('listitem').filter({ hasText: 'Edited' });
  125 |   await expect(edit).toContainText('ducts');
  126 |   await expect(edit).not.toContainText('Unknown person');
  127 | 
```