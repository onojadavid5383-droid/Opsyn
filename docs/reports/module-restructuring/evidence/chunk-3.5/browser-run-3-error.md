# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: asset-change.e2e.ts >> retiring an asset that still carries a cable is a validation error; a proposed change shows before and after
- Location: e2e\asset-change.e2e.ts:82:1

# Error details

```
Test timeout of 180000ms exceeded.
```

```
Error: page.waitForResponse: Test timeout of 180000ms exceeded.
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
    - generic [ref=f1e20]:
      - generic "Network equipment tools" [ref=f1e21]:
        - button "Splitters" [ref=f1e22] [cursor=pointer]
        - button "Cables" [ref=f1e30] [cursor=pointer]
        - button "Core and active equipment" [ref=f1e37] [cursor=pointer]
        - button "Distribution equipment" [ref=f1e43] [cursor=pointer]
        - button "Civil and support structures" [ref=f1e49] [cursor=pointer]
        - button "Customer premises" [ref=f1e57] [cursor=pointer]
      - navigation "Manual design tools" [ref=f1e63]:
        - button "Select" [pressed] [ref=f1e64] [cursor=pointer]
        - button "Pan" [ref=f1e69] [cursor=pointer]
        - button "Measure" [ref=f1e77] [cursor=pointer]
        - button "Move" [ref=f1e85] [cursor=pointer]
        - button "Delete" [ref=f1e93] [cursor=pointer]
        - button "Connect (feeds)" [ref=f1e99] [cursor=pointer]
        - button "Split a cable" [ref=f1e107] [cursor=pointer]
        - button "Extend a cable" [ref=f1e116] [cursor=pointer]
        - button "Redraw a cable" [ref=f1e126] [cursor=pointer]
        - button "Undo" [ref=f1e133] [cursor=pointer]
        - button "Redo" [disabled] [ref=f1e137]
  - banner [ref=f1e141]:
    - navigation "Breadcrumb" [ref=f1e142]:
      - list [ref=f1e143]:
        - listitem [ref=f1e144]:
          - generic [ref=f1e145]: Monitor
        - listitem [ref=f1e146]:
          - text: /
          - generic [ref=f1e147]: Network map
    - button "Search pages and commands (Ctrl K)" [ref=f1e148] [cursor=pointer]:
      - generic [ref=f1e152]: Search
      - generic [aria-hidden] [ref=f1e153]: Ctrl K
    - 'button "Theme: Light" [ref=f1e154] [cursor=pointer]'
    - button "Notifications, 1 unread" [ref=f1e161] [cursor=pointer]:
      - generic [aria-hidden] [ref=f1e165]: "1"
    - 'button "Account: e2e.engineer" [ref=f1e166] [cursor=pointer]':
      - generic [aria-hidden] [ref=f1e167]: E2
      - generic [aria-hidden] [ref=f1e168]:
        - generic [ref=f1e169]: e2e.engineer
        - generic [ref=f1e170]: Admin
  - toolbar "Design tools" [ref=f1e172]:
    - generic [ref=f1e173]:
      - group "Build the design" [ref=f1e174]:
        - button "Auto design" [ref=f1e175] [cursor=pointer]
        - button "Manual design" [pressed] [ref=f1e180] [cursor=pointer]
      - button "Validate" [ref=f1e190] [cursor=pointer]
      - button "Issues 3" [ref=f1e194] [cursor=pointer]:
        - text: Issues
        - generic [ref=f1e197]: "3"
      - button "BOQ" [ref=f1e198] [cursor=pointer]
      - button "Versions" [ref=f1e202] [cursor=pointer]
      - button "Review" [ref=f1e207] [cursor=pointer]
    - region "Design summary" [ref=f1e211]:
      - generic [ref=f1e212]:
        - generic "0 customers" [ref=f1e213]:
          - term [ref=f1e214]: Homepasses
          - definition [ref=f1e215]: "0"
        - generic [ref=f1e216]:
          - term [ref=f1e217]: FDT
          - definition [ref=f1e218]: "0"
        - generic [ref=f1e219]:
          - term [ref=f1e220]: FAT
          - definition [ref=f1e221]: "0"
        - generic [ref=f1e222]:
          - term [ref=f1e223]: Splitters
          - definition [ref=f1e224]: "0"
        - generic [ref=f1e225]:
          - term [ref=f1e226]: Closures
          - definition [ref=f1e227]: "0"
        - generic [ref=f1e228]:
          - term [ref=f1e229]: Cable
          - definition [ref=f1e230]: 0 km
      - generic [ref=f1e231]:
        - generic [ref=f1e232]:
          - button "0 BOQ lines" [ref=f1e233] [cursor=pointer]:
            - generic [ref=f1e234]: "0"
            - generic [ref=f1e235]: BOQ lines
          - button "0 errors" [ref=f1e236] [cursor=pointer]:
            - generic [ref=f1e237]: "0"
            - generic [ref=f1e238]: errors
          - button "0 warnings" [ref=f1e239] [cursor=pointer]:
            - generic [ref=f1e240]: "0"
            - generic [ref=f1e241]: warnings
        - generic [ref=f1e242]: Checked less than a minute ago
  - main [ref=f1e244]:
    - generic [ref=f1e245]:
      - complementary "Design" [ref=f1e246]:
        - generic [ref=f1e247]:
          - generic [ref=f1e248]:
            - link "REF lifecycle project" [ref=f1e249] [cursor=pointer]:
              - /url: /projects/0a000000-0000-4000-8000-0000000000a1
            - heading "REF design C (e2e)" [level=1] [ref=f1e252]
            - paragraph [ref=f1e253]:
              - button "Version 1" [ref=f1e254] [cursor=pointer]
              - generic [ref=f1e255]: Draft
          - button "Hide design panel" [ref=f1e257] [cursor=pointer]
        - group "Map mode" [ref=f1e261]:
          - button "Network" [ref=f1e262] [cursor=pointer]
          - button "Design" [pressed] [ref=f1e263] [cursor=pointer]
          - button "Deployment" [disabled] [ref=f1e264]
        - generic [ref=f1e265]:
          - region [ref=f1e266]:
            - generic [ref=f1e267]:
              - heading "Boundary" [level=2] [ref=f1e268]
              - generic [ref=f1e269]: Not set
            - generic [ref=f1e270]:
              - button "Draw" [ref=f1e271] [cursor=pointer]
              - button "From inputs" [disabled] [ref=f1e274]
          - region [ref=f1e279]:
            - heading "Input layers 0" [level=2] [ref=f1e281]:
              - text: Input layers
              - generic [ref=f1e282]: "0"
            - list [ref=f1e283]:
              - listitem [ref=f1e284]:
                - generic [ref=f1e285] [cursor=pointer]:
                  - generic [ref=f1e289]: Roads
                  - generic "0 features" [ref=f1e290]: "0"
                  - checkbox "Show roads on the map" [checked] [ref=f1e291]
                  - generic [ref=f1e292]:
                    - button [aria-hidden] [ref=f1e293]
                    - button "Upload roads" [ref=f1e294]:
                      - generic [ref=f1e298]: Upload
              - listitem [ref=f1e299]:
                - generic [ref=f1e300] [cursor=pointer]:
                  - generic [ref=f1e303]: Homepasses
                  - generic "0 features" [ref=f1e304]: "0"
                  - checkbox "Show homepasses on the map" [checked] [ref=f1e305]
                  - generic [ref=f1e306]:
                    - button [aria-hidden] [ref=f1e307]
                    - button "Upload homepasses" [ref=f1e308]:
                      - generic [ref=f1e312]: Upload
              - listitem [ref=f1e313]:
                - generic [ref=f1e314] [cursor=pointer]:
                  - generic [ref=f1e317]: Poles
                  - generic "0 features" [ref=f1e318]: "0"
                  - checkbox "Show poles on the map" [checked] [ref=f1e319]
                  - generic [ref=f1e320]:
                    - button [aria-hidden] [ref=f1e321]
                    - button "Upload poles" [ref=f1e322]:
                      - generic [ref=f1e326]: Upload
              - listitem [ref=f1e327]:
                - generic [ref=f1e328] [cursor=pointer]:
                  - generic [ref=f1e331]: Buildings
                  - generic "0 features" [ref=f1e332]: "0"
                  - checkbox "Show buildings on the map" [checked] [ref=f1e333]
                  - generic [ref=f1e334]:
                    - button [aria-hidden] [ref=f1e335]
                    - button "Upload buildings" [ref=f1e336]:
                      - generic [ref=f1e340]: Upload
              - listitem [ref=f1e341]:
                - generic [ref=f1e342] [cursor=pointer]:
                  - generic [ref=f1e345]: Pickup points
                  - generic "0 features" [ref=f1e346]: "0"
                  - checkbox "Show pickup points on the map" [checked] [ref=f1e347]
                  - generic [ref=f1e348]:
                    - button [aria-hidden] [ref=f1e349]
                    - button "Upload pickup points" [ref=f1e350]:
                      - generic [ref=f1e354]: Upload
              - listitem [ref=f1e355]:
                - generic [ref=f1e356] [cursor=pointer]:
                  - generic [ref=f1e359]: Existing structures
                  - generic "0 features" [ref=f1e360]: "0"
                  - checkbox "Show existing structures on the map" [checked] [ref=f1e361]
                  - generic [ref=f1e362]:
                    - button [aria-hidden] [ref=f1e363]
                    - button "Upload existing structures" [ref=f1e364]:
                      - generic [ref=f1e368]: Upload
      - generic [ref=f1e369]:
        - generic [ref=f1e371]:
          - region "Network map" [ref=f1e372]
          - group [ref=f1e373]:
            - generic "Toggle attribution" [ref=f1e374] [cursor=pointer]
            - generic [ref=f1e375]:
              - text: ©
              - link "OpenStreetMap" [ref=f1e376] [cursor=pointer]:
                - /url: https://www.openstreetmap.org/copyright
              - text: contributors
          - dialog "REF-CLO-01" [ref=f1e379]:
            - generic [ref=f1e380]:
              - generic [ref=f1e381]:
                - paragraph [ref=f1e382]: REF-CLO-01
                - paragraph [ref=f1e383]: Closure
              - button "Close" [ref=f1e384] [cursor=pointer]
            - generic [ref=f1e388]:
              - term [ref=f1e389]: Status
              - definition [ref=f1e390]:
                - generic [ref=f1e391]: In service
            - generic "This design and this asset" [ref=f1e393]:
              - form "Propose retirement" [ref=f1e394]:
                - paragraph [ref=f1e395]: The asset stays in service until this design is handed over; then it is retired.
                - generic [ref=f1e396]:
                  - generic [ref=f1e397]: Why is it to be retired?
                  - textbox "Why is it to be retired?" [ref=f1e398]: e2e
                - generic [ref=f1e399]:
                  - button "Cancel" [ref=f1e400] [cursor=pointer]
                  - button "Propose retirement" [active] [ref=f1e401] [cursor=pointer]
            - button "History" [ref=f1e403] [cursor=pointer]
        - generic [ref=f1e405]:
          - generic [ref=f1e406]: Search by
          - combobox "Search by" [ref=f1e407] [cursor=pointer]:
            - option "Code or name" [selected]
            - option "Code"
            - option "Name"
          - combobox "Find an asset" [ref=f1e409]: REF-CLO-01
      - navigation "Map tools" [ref=f1e410]:
        - generic [ref=f1e411]:
          - button "Zoom in" [ref=f1e412] [cursor=pointer]
          - button "Zoom out" [ref=f1e414] [cursor=pointer]
        - generic [ref=f1e417]:
          - button "Fit the whole network" [ref=f1e418] [cursor=pointer]
          - button "Go to my location" [ref=f1e426] [cursor=pointer]
          - button "Show capacity rings" [ref=f1e430] [cursor=pointer]
        - generic [ref=f1e435]:
          - button "Basemap" [ref=f1e436] [cursor=pointer]
          - button "Full screen" [ref=f1e439] [cursor=pointer]
      - generic "Map status" [ref=f1e445]:
        - generic [ref=f1e446]: Point at the map for coordinates
        - generic [ref=f1e447]: Zoom 17.0
        - generic "Scale bar 50 m" [ref=f1e448]: 50 m
```

# Test source

```ts
  1   | // Chunk 1.5c: an engineer proposes retiring, or changing, an existing live asset from the map (search, then the popup).
  2   | // The proposal is stored with the design; the live asset is untouched until handover; the BOQ lists a retirement as
  3   | // "To be retired", not bought; validation refuses retiring an asset that still carries a cable. Each proposal survives
  4   | // a fresh load and can be withdrawn. Real dev backend + reference fixture, on a dedicated design ("REF design C (e2e)").
  5   | import { expect, test, type APIRequestContext, type Page } from '@playwright/test';
  6   | import { API, REF_PROJECT, apiClient, loginUi, openLivePopup } from './helpers';
  7   | 
  8   | test.describe.configure({ mode: 'serial', timeout: 180_000 });
  9   | const DESIGN = 'REF design C (e2e)';
  10  | const POLE = 'REF-POLE-EX1';
  11  | const CLOSURE = 'REF-CLO-01';
  12  | 
  13  | interface Change { asset_id: string; asset_code: string; change_kind: string; proposed: Record<string, unknown> | null;
  14  |                    reason: string | null }
  15  | 
  16  | async function changeDesign(api: APIRequestContext): Promise<string> {
  17  |   const list = (await (await api.get(`${API}/projects/${REF_PROJECT}/designs`)).json()).data as { id: string; name: string }[];
  18  |   const found = list.find(d => d.name === DESIGN);
  19  |   if (found) return found.id;
  20  |   const created = await api.post(`${API}/projects/${REF_PROJECT}/designs`, { data: { name: DESIGN } });
  21  |   expect(created.status(), await created.text()).toBe(201);
  22  |   return (await created.json()).data.id;
  23  | }
  24  | 
  25  | async function changes(api: APIRequestContext, id: string): Promise<Change[]> {
  26  |   const res = await api.get(`${API}/designs/${id}/asset-changes`);
  27  |   expect(res.status(), await res.text()).toBe(200);
  28  |   return (await res.json()).data as Change[];
  29  | }
  30  | 
  31  | async function clear(api: APIRequestContext, id: string) {
  32  |   for (const c of await changes(api, id)) {
  33  |     await api.post(`${API}/designs/${id}/operations`, { data: { op: 'RELEASE_ASSET', asset_id: c.asset_id } });
  34  |   }
  35  |   expect(await changes(api, id)).toEqual([]);
  36  | }
  37  | 
  38  | async function liveAsset(api: APIRequestContext, id: string) {
  39  |   return (await (await api.get(`${API}/network/assets/${id}`)).json()).data as { name: string | null; lifecycle_status: string };
  40  | }
  41  | 
  42  | function operation(page: Page, designId: string) {
> 43  |   return page.waitForResponse(r => r.url().endsWith(`/designs/${designId}/operations`) && r.request().method() === 'POST');
      |               ^ Error: page.waitForResponse: Test timeout of 180000ms exceeded.
  44  | }
  45  | 
  46  | test('an engineer proposes retiring a live pole; it stays live, the BOQ lists it, and the proposal persists and can be withdrawn',
  47  |   async ({ page }) => {
  48  |     const api = await apiClient();
  49  |     const designId = await changeDesign(api);
  50  |     await clear(api, designId);
  51  | 
  52  |     await loginUi(page);
  53  |     let popup = await openLivePopup(page, designId, POLE);
  54  |     await popup.getByRole('button', { name: 'Propose retirement' }).click();
  55  |     const form = popup.getByRole('form', { name: 'Propose retirement' });
  56  |     await form.getByLabel('Why is it to be retired?').fill('Leaning; replaced by the new route (e2e)');
  57  |     const done = operation(page, designId);
  58  |     await form.getByRole('button', { name: 'Propose retirement' }).click();
  59  |     expect((await done).status()).toBe(200);
  60  |     await expect(popup.getByText('This design retires this asset at handover. Nothing is bought for it.')).toBeVisible();
  61  |     await expect(popup.getByText('Reason: Leaning; replaced by the new route (e2e)')).toBeVisible();
  62  | 
  63  |     const [c] = await changes(api, designId);                                                   // persisted
  64  |     expect([c.asset_code, c.change_kind, c.reason]).toEqual([POLE, 'RETIRE', 'Leaning; replaced by the new route (e2e)']);
  65  |     expect((await liveAsset(api, c.asset_id)).lifecycle_status).toBe('ACTIVE');                 // not before handover
  66  | 
  67  |     await page.getByRole('toolbar', { name: 'Design tools' }).getByRole('button', { name: 'BOQ', exact: true }).click();
  68  |     const retiring = page.getByRole('complementary', { name: 'Bill of quantities' }).getByRole('region', { name: 'To be retired' });
  69  |     await expect(retiring.getByRole('row', { name: /Pole \(existing, to be retired\)/ })).toBeVisible();
  70  | 
  71  |     popup = await openLivePopup(page, designId, POLE);                                               // fresh load
  72  |     const withdraw = popup.getByRole('button', { name: 'Withdraw retirement' });
  73  |     await expect(withdraw).toBeVisible();
  74  |     const released = operation(page, designId);                      // wait for the server, then for the popup
  75  |     await withdraw.click();
  76  |     expect((await released).status()).toBe(200);
  77  |     await expect(popup.getByRole('button', { name: 'Propose retirement' })).toBeVisible();
  78  |     await expect.poll(() => changes(api, designId)).toEqual([]);
  79  |     await api.dispose();
  80  |   });
  81  | 
  82  | test('retiring an asset that still carries a cable is a validation error; a proposed change shows before and after',
  83  |   async ({ page }) => {
  84  |     const api = await apiClient();
  85  |     const designId = await changeDesign(api);
  86  |     await clear(api, designId);
  87  |     await loginUi(page);
  88  | 
  89  |     // The closure ends the live feeder: retiring it is refused by validation (the proposal itself is recorded)
  90  |     let popup = await openLivePopup(page, designId, CLOSURE);
  91  |     await popup.getByRole('button', { name: 'Propose retirement' }).click();
  92  |     await popup.getByLabel('Why is it to be retired?').fill('e2e');
  93  |     let done = operation(page, designId);
  94  |     await popup.getByRole('form', { name: 'Propose retirement' }).getByRole('button', { name: 'Propose retirement' }).click();
  95  |     expect((await done).status()).toBe(200);
  96  |     await expect(popup.getByRole('button', { name: 'Withdraw retirement' })).toBeVisible();
  97  |     const stored = (await (await api.get(`${API}/designs/${designId}/validation`)).json()).data;
  98  |     const issue = (stored.issues as { code: string; message: string }[]).find(i => i.code === 'RETIRED_ASSET_IN_USE');
  99  |     expect(issue?.message).toContain(`${CLOSURE} is to be retired but still carries`);
  100 |     let released = operation(page, designId);
  101 |     await popup.getByRole('button', { name: 'Withdraw retirement' }).click();
  102 |     expect((await released).status()).toBe(200);
  103 |     await expect.poll(() => changes(api, designId)).toEqual([]);
  104 | 
  105 |     // A proposed rename: the live closure keeps its name; the popup reads before -> after, also after a reload
  106 |     popup = await openLivePopup(page, designId, CLOSURE);
  107 |     await popup.getByRole('button', { name: 'Propose a change' }).click();
  108 |     const form = popup.getByRole('form', { name: 'Propose a change' });
  109 |     await form.getByLabel('Name').fill('Ref closure (renamed, e2e)');
  110 |     await form.getByLabel('Note (optional)').fill('survey name');
  111 |     done = operation(page, designId);
  112 |     await form.getByRole('button', { name: 'Propose change' }).click();
  113 |     expect((await done).status()).toBe(200);
  114 |     const list = popup.getByRole('list', { name: 'Proposed changes' });
  115 |     await expect(list.getByText(/Name: .* → Ref closure \(renamed, e2e\)/)).toBeVisible();
  116 | 
  117 |     const [c] = await changes(api, designId);
  118 |     expect([c.change_kind, c.proposed, c.reason]).toEqual(['MODIFY', { name: 'Ref closure (renamed, e2e)' }, 'survey name']);
  119 |     expect((await liveAsset(api, c.asset_id)).name).not.toBe('Ref closure (renamed, e2e)');
  120 | 
  121 |     popup = await openLivePopup(page, designId, CLOSURE);
  122 |     await expect(popup.getByRole('list', { name: 'Proposed changes' }).getByText(/→ Ref closure \(renamed, e2e\)/)).toBeVisible();
  123 |     released = operation(page, designId);
  124 |     await popup.getByRole('button', { name: 'Withdraw change' }).click();
  125 |     expect((await released).status()).toBe(200);
  126 |     await expect(popup.getByRole('button', { name: 'Propose a change' })).toBeVisible();
  127 |     await expect.poll(() => changes(api, designId)).toEqual([]);
  128 |     await api.dispose();
  129 |   });
  130 | 
```