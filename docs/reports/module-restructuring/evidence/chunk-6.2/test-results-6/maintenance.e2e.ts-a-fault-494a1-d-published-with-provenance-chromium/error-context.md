# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: maintenance.e2e.ts >> a fault is proposed from a ticket, approved by someone else and published, with provenance
- Location: e2e\maintenance.e2e.ts:29:1

# Error details

```
Error: expect(locator).toContainText(expected) failed

Locator: getByRole('complementary', { name: 'Asset details' }).getByText('Faulty', { exact: true })
Expected substring: "Faulty"
Error: strict mode violation: getByRole('complementary', { name: 'Asset details' }).getByText('Faulty', { exact: true }) resolved to 2 elements:
    1) <span data-state="FAULTY" class="_state_1t599_546">…</span> aka locator('span').filter({ hasText: 'Faulty' })
    2) <button type="button" aria-pressed="false">Faulty</button> aka getByRole('button', { name: 'Faulty' })

Call log:
  - Expect "toContainText" getByRole('complementary', { name: 'Asset details' }).getByText('Faulty', { exact: true }) with timeout 30000ms
  - waiting for getByRole('complementary', { name: 'Asset details' }).getByText('Faulty', { exact: true })

```

# Page snapshot

```yaml
- generic [ref=f3e3]:
  - link "Skip to content" [ref=f3e4] [cursor=pointer]:
    - /url: "#main"
  - complementary "Primary" [ref=f3e5]:
    - link "OpSyn — Command Center" [ref=f3e6] [cursor=pointer]:
      - /url: /dashboard
      - img "Opsyn logo mark" [ref=f3e7]
    - group [ref=f3e17]:
      - generic "Toggle app navigation" [ref=f3e18] [cursor=pointer]
    - generic "Network equipment tools" [ref=f3e21]:
      - button "Splitters" [ref=f3e22] [cursor=pointer]
      - button "Cables" [ref=f3e30] [cursor=pointer]
      - button "Core and active equipment" [ref=f3e37] [cursor=pointer]
      - button "Distribution equipment" [ref=f3e43] [cursor=pointer]
      - button "Civil and support structures" [ref=f3e49] [cursor=pointer]
      - button "Customer premises" [ref=f3e57] [cursor=pointer]
  - banner [ref=f3e63]:
    - navigation "Breadcrumb" [ref=f3e64]:
      - list [ref=f3e65]:
        - listitem [ref=f3e66]:
          - generic [ref=f3e67]: Monitor
        - listitem [ref=f3e68]:
          - text: /
          - generic [ref=f3e69]: Network map
    - button "Search pages and commands (Ctrl K)" [ref=f3e70] [cursor=pointer]:
      - generic [ref=f3e74]: Search
      - generic [aria-hidden] [ref=f3e75]: Ctrl K
    - 'button "Theme: Light" [ref=f3e76] [cursor=pointer]'
    - button "Notifications, 1 unread" [ref=f3e83] [cursor=pointer]:
      - generic [aria-hidden] [ref=f3e87]: "1"
    - 'button "Account: e2e.engineer" [ref=f3e88] [cursor=pointer]':
      - generic [aria-hidden] [ref=f3e89]: E2
      - generic [aria-hidden] [ref=f3e90]:
        - generic [ref=f3e91]: e2e.engineer
        - generic [ref=f3e92]: Admin
  - region "Network health" [ref=f3e93]:
    - link "0 critical outages open" [ref=f3e94] [cursor=pointer]:
      - /url: /outage?severity=critical
      - generic [ref=f3e98]: "0"
      - generic [ref=f3e99]: Critical
    - link "0 high outages open" [ref=f3e100] [cursor=pointer]:
      - /url: /outage?severity=high
      - generic [ref=f3e104]: "0"
      - generic [ref=f3e105]: High
    - link "0 warning outages open" [ref=f3e106] [cursor=pointer]:
      - /url: /outage?severity=warning
      - generic [ref=f3e110]: "0"
      - generic [ref=f3e111]: Warning
    - link "0 low outages open" [ref=f3e112] [cursor=pointer]:
      - /url: /outage?severity=low
      - generic [ref=f3e116]: "0"
      - generic [ref=f3e117]: Low
    - link "0 SLA at risk" [ref=f3e119] [cursor=pointer]:
      - /url: /outage?view=sla
      - generic [ref=f3e123]: "0"
      - generic [ref=f3e124]: SLA at risk
    - link "2 On call" [ref=f3e126] [cursor=pointer]:
      - /url: /shifts
      - generic [ref=f3e131]: "2"
      - generic [ref=f3e132]: On call
    - generic [ref=f3e133]: Updated 12:15 PM
  - main [ref=f3e136]:
    - generic [ref=f3e137]:
      - generic [ref=f3e138]:
        - generic [ref=f3e140]:
          - region "Network map" [ref=f3e141]
          - group [ref=f3e142]:
            - generic "Toggle attribution" [ref=f3e143] [cursor=pointer]
            - generic [ref=f3e144]:
              - text: ©
              - link "OpenStreetMap" [ref=f3e145] [cursor=pointer]:
                - /url: https://www.openstreetmap.org/copyright
              - text: contributors
        - generic [ref=f3e147]:
          - generic [ref=f3e148]: Search by
          - combobox "Search by" [ref=f3e149] [cursor=pointer]:
            - option "Code or name" [selected]
            - option "Code"
            - option "Name"
          - combobox "Find an asset" [ref=f3e151]: FAT-0991
        - complementary "Asset details" [ref=f3e152]:
          - generic [ref=f3e153]:
            - generic [ref=f3e154]:
              - generic [ref=f3e155]:
                - term [ref=f3e156]: Code
                - definition [ref=f3e157]:
                  - heading "FAT-0991" [level=2] [ref=f3e158]
              - generic [ref=f3e159]:
                - term [ref=f3e160]: Type
                - definition [ref=f3e161]: FAT
              - generic [ref=f3e162]:
                - term [ref=f3e163]: Status
                - definition [ref=f3e164]:
                  - generic [ref=f3e165]: Faulty
              - generic [ref=f3e167]:
                - term [ref=f3e168]: Capacity
                - definition [ref=f3e169]: "8"
            - button "Close details" [ref=f3e170] [cursor=pointer]
          - tablist "Record sections" [ref=f3e174]:
            - tab "Connection" [selected] [ref=f3e175] [cursor=pointer]
            - tab "Fibre layout" [ref=f3e181] [cursor=pointer]
            - tab "Capacity measures" [ref=f3e187] [cursor=pointer]
            - tab "Maintenance" [ref=f3e191] [cursor=pointer]
            - tab "Details" [ref=f3e194] [cursor=pointer]
          - tabpanel "Connection" [ref=f3e201]:
            - generic [ref=f3e202]:
              - tablist "Connection views" [ref=f3e203]:
                - tab "Overview" [selected] [ref=f3e204] [cursor=pointer]
                - tab "Upstream" [ref=f3e205] [cursor=pointer]
                - tab "Downstream" [ref=f3e206] [cursor=pointer]
              - generic [ref=f3e207]:
                - button "Search connections" [ref=f3e209] [cursor=pointer]
                - button "Add connection" [ref=f3e213] [cursor=pointer]
            - tabpanel "Overview" [ref=f3e215]:
              - region [ref=f3e216]:
                - generic [ref=f3e217]:
                  - heading "Port and fibre mapping" [level=3] [ref=f3e218]
                  - generic [ref=f3e219]:
                    - generic [ref=f3e220]:
                      - text: Search ports
                      - searchbox "Search ports" [ref=f3e221]
                    - group "Port status" [ref=f3e222]:
                      - button "All (9)" [pressed] [ref=f3e223] [cursor=pointer]
                      - button "Occupied" [ref=f3e224] [cursor=pointer]
                      - button "Available" [ref=f3e225] [cursor=pointer]
                      - button "Reserved" [ref=f3e226] [cursor=pointer]
                      - button "Faulty" [ref=f3e227] [cursor=pointer]
                - table "Ports" [ref=f3e229]:
                  - rowgroup [ref=f3e230]:
                    - row [ref=f3e231]:
                      - columnheader "Port" [ref=f3e232]
                      - columnheader "Fibre and core colour" [ref=f3e233]
                      - columnheader "Status" [ref=f3e234]
                      - columnheader "Actions" [ref=f3e235]
                  - rowgroup "Port IN 1" [ref=f3e236]:
                    - row [ref=f3e237]:
                      - rowheader "IN 1" [ref=f3e238]
                      - cell "No fibre" [ref=f3e239]
                      - cell "Available" [ref=f3e240]
                      - cell [ref=f3e242]:
                        - button "Trace" [ref=f3e243] [cursor=pointer]
                        - button "Connect" [ref=f3e248] [cursor=pointer]
                        - button "Reservation of IN 1" [ref=f3e249] [cursor=pointer]: Free
                  - rowgroup "Port OUT 1" [ref=f3e250]:
                    - row [ref=f3e251]:
                      - rowheader "OUT 1" [ref=f3e252]
                      - cell "No fibre" [ref=f3e253]
                      - cell "Available" [ref=f3e254]
                      - cell [ref=f3e256]:
                        - button "Trace" [ref=f3e257] [cursor=pointer]
                        - button "Connect" [ref=f3e262] [cursor=pointer]
                        - button "Reservation of OUT 1" [ref=f3e263] [cursor=pointer]: Free
                  - rowgroup "Port OUT 2" [ref=f3e264]:
                    - row [ref=f3e265]:
                      - rowheader "OUT 2" [ref=f3e266]
                      - cell "No fibre" [ref=f3e267]
                      - cell "Available" [ref=f3e268]
                      - cell [ref=f3e270]:
                        - button "Trace" [ref=f3e271] [cursor=pointer]
                        - button "Connect" [ref=f3e276] [cursor=pointer]
                        - button "Reservation of OUT 2" [ref=f3e277] [cursor=pointer]: Free
                  - rowgroup "Port OUT 3" [ref=f3e278]:
                    - row [ref=f3e279]:
                      - rowheader "OUT 3" [ref=f3e280]
                      - cell "No fibre" [ref=f3e281]
                      - cell "Available" [ref=f3e282]
                      - cell [ref=f3e284]:
                        - button "Trace" [ref=f3e285] [cursor=pointer]
                        - button "Connect" [ref=f3e290] [cursor=pointer]
                        - button "Reservation of OUT 3" [ref=f3e291] [cursor=pointer]: Free
                  - rowgroup "Port OUT 4" [ref=f3e292]:
                    - row [ref=f3e293]:
                      - rowheader "OUT 4" [ref=f3e294]
                      - cell "No fibre" [ref=f3e295]
                      - cell "Available" [ref=f3e296]
                      - cell [ref=f3e298]:
                        - button "Trace" [ref=f3e299] [cursor=pointer]
                        - button "Connect" [ref=f3e304] [cursor=pointer]
                        - button "Reservation of OUT 4" [ref=f3e305] [cursor=pointer]: Free
                  - rowgroup "Port OUT 5" [ref=f3e306]:
                    - row [ref=f3e307]:
                      - rowheader "OUT 5" [ref=f3e308]
                      - cell "No fibre" [ref=f3e309]
                      - cell "Available" [ref=f3e310]
                      - cell [ref=f3e312]:
                        - button "Trace" [ref=f3e313] [cursor=pointer]
                        - button "Connect" [ref=f3e318] [cursor=pointer]
                        - button "Reservation of OUT 5" [ref=f3e319] [cursor=pointer]: Free
                  - rowgroup "Port OUT 6" [ref=f3e320]:
                    - row [ref=f3e321]:
                      - rowheader "OUT 6" [ref=f3e322]
                      - cell "No fibre" [ref=f3e323]
                      - cell "Available" [ref=f3e324]
                      - cell [ref=f3e326]:
                        - button "Trace" [ref=f3e327] [cursor=pointer]
                        - button "Connect" [ref=f3e332] [cursor=pointer]
                        - button "Reservation of OUT 6" [ref=f3e333] [cursor=pointer]: Free
                  - rowgroup "Port OUT 7" [ref=f3e334]:
                    - row [ref=f3e335]:
                      - rowheader "OUT 7" [ref=f3e336]
                      - cell "No fibre" [ref=f3e337]
                      - cell "Available" [ref=f3e338]
                      - cell [ref=f3e340]:
                        - button "Trace" [ref=f3e341] [cursor=pointer]
                        - button "Connect" [ref=f3e346] [cursor=pointer]
                        - button "Reservation of OUT 7" [ref=f3e347] [cursor=pointer]: Free
                  - rowgroup "Port OUT 8" [ref=f3e348]:
                    - row [ref=f3e349]:
                      - rowheader "OUT 8" [ref=f3e350]
                      - cell "No fibre" [ref=f3e351]
                      - cell "Available" [ref=f3e352]
                      - cell [ref=f3e354]:
                        - button "Trace" [ref=f3e355] [cursor=pointer]
                        - button "Connect" [ref=f3e360] [cursor=pointer]
                        - button "Reservation of OUT 8" [ref=f3e361] [cursor=pointer]: Free
              - paragraph [ref=f3e363]: No connections recorded.
      - navigation "Map tools" [ref=f3e364]:
        - generic [ref=f3e365]:
          - button "Zoom in" [ref=f3e366] [cursor=pointer]
          - button "Zoom out" [ref=f3e368] [cursor=pointer]
        - generic [ref=f3e371]:
          - button "Fit the whole network" [ref=f3e372] [cursor=pointer]
          - button "Go to my location" [ref=f3e380] [cursor=pointer]
          - button "Show capacity rings" [ref=f3e384] [cursor=pointer]
        - generic [ref=f3e389]:
          - button "Basemap" [ref=f3e390] [cursor=pointer]
          - button "Full screen" [ref=f3e393] [cursor=pointer]
      - generic "Map status" [ref=f3e399]:
        - generic [ref=f3e400]: Point at the map for coordinates
        - generic [ref=f3e401]: Zoom 17.0
        - generic "Scale bar 50 m" [ref=f3e402]: 50 m
```

# Test source

```ts
  1  | // Chunk 5.5 (DC-44..46): a maintenance work item (a ticket) changes live plant only through a controlled change set,
  2  | // approved by someone else and published like a handover, keeping provenance -- in the browser.
  3  | //   - a live FAT and a ticket are made by API; a direct status edit of the FAT is refused (DC-45)
  4  | //   - the engineer proposes a fault on the FAT in the UI, from the ticket (a new change set), and submits it; their
  5  | //     own approval is refused and said in words (DC-46)
  6  | //   - the inspector account approves (API); the engineer publishes in the UI
  7  | //   - after a reload the FAT is faulty, and its timeline says "Changed by maintenance ticket …", approved by whom
  8  | // The complete rules run against PostGIS in backend/tests/integration/test_change_sets_db.py.
  9  | import { expect, test, type APIRequestContext, type Page } from '@playwright/test';
  10 | import { API, apiClient, loginUi } from './helpers';
  11 | 
  12 | test.describe.configure({ timeout: 240_000 });
  13 | const RUN = Date.now().toString(36).toUpperCase();
  14 | 
  15 | async function data<T>(res: Awaited<ReturnType<APIRequestContext['get']>>): Promise<T> {
  16 |   expect(res.ok(), `${res.url()}: ${res.status()} ${await res.text()}`).toBeTruthy();
  17 |   return (await res.json()).data as T;
  18 | }
  19 | 
  20 | async function openFromSearch(page: Page, code: string) {
  21 |   await page.getByRole('combobox', { name: 'Find an asset' }).fill(code);
  22 |   await page.getByRole('listbox', { name: 'Matching assets' }).getByRole('option', { name: new RegExp(code) }).click();
  23 |   await page.getByRole('button', { name: 'Show details' }).click();
  24 |   const details = page.getByRole('complementary', { name: 'Asset details' });
  25 |   await expect(details.getByRole('heading', { name: code })).toBeVisible({ timeout: 30_000 });
  26 |   return details;
  27 | }
  28 | 
  29 | test('a fault is proposed from a ticket, approved by someone else and published, with provenance', async ({ page }) => {
  30 |   const api = await apiClient();
  31 |   const inspector = await apiClient('inspector');
  32 |   const fat = await data<{ id: string; asset_code: string }>(await api.post(`${API}/network/assets`, { data: {
  33 |     asset_type: 'FAT', lifecycle_status: 'ACTIVE', capacity: 8, name: `Maintenance E2E ${RUN}`,
  34 |     geometry: { type: 'Point', coordinates: [3.4232 + (parseInt(RUN.slice(-3), 36) % 50) * 0.00002, 6.4441] } } }));
  35 |   const task = await data<{ id: string; ticket_number: string }>(await api.post(`${API}/tasks`, { data: { title: `Fault on ${fat.asset_code} ${RUN}` } }));
  36 | 
  37 |   // ── DC-45: the plant itself isn't edited directly
  38 |   const direct = await api.patch(`${API}/network/assets/${fat.id}`, { data: { lifecycle_status: 'FAULTY' } });
  39 |   expect(direct.status()).toBe(409);
  40 |   expect((await direct.json()).detail).toContain('maintenance change set on a ticket');
  41 | 
  42 |   // ── Propose the fault in the UI, from the ticket; submit; the author's own approval is refused
  43 |   await loginUi(page);
  44 |   await page.goto('/network');
  45 |   let details = await openFromSearch(page, fat.asset_code);
  46 |   await details.getByRole('tab', { name: 'Maintenance' }).click();
  47 |   const maint = details.getByRole('region', { name: 'Maintenance' });
  48 |   await maint.getByRole('button', { name: 'Propose a change' }).click();
  49 |   const form = details.getByRole('form', { name: 'Propose a change' });
  50 |   await form.getByLabel('Ticket number').fill(task.ticket_number);
  51 |   await form.getByLabel('Title').fill(`Water ingress ${RUN}`);
  52 |   await expect(form.getByLabel('Change', { exact: true })).toHaveValue('0');                       // "Faulty (a fault)" first for a live FAT
  53 |   await form.getByLabel('Reason').fill('Water in the box after the storm');
  54 |   await form.getByRole('button', { name: 'Add to the change set' }).click();
  55 |   const setLink = maint.getByRole('button', { name: `${task.ticket_number}: Water ingress ${RUN}` });
  56 |   await expect(setLink).toBeVisible({ timeout: 30_000 });
  57 |   await setLink.click();
  58 |   const view = details.getByRole('region', { name: `Change set Water ingress ${RUN}` });
  59 |   await expect(view.getByRole('list', { name: 'Changes in this set' })).toContainText(`${fat.asset_code}: faulty — Water in the box after the storm`);
  60 |   await view.getByRole('button', { name: 'Submit for approval' }).click();
  61 |   await expect(view).toContainText('Waiting for approval', { timeout: 30_000 });
  62 |   await view.getByRole('button', { name: 'Approve' }).click();
  63 |   await expect(view.getByRole('alert')).toContainText('someone else has to approve or reject it');
  64 | 
  65 |   // ── Someone else approves (API); the engineer publishes in the UI
  66 |   const sets = await data<{ id: string; title: string }[]>(await api.get(`${API}/network/change-sets`, { params: { record_id: fat.id } }));
  67 |   const setId = sets.find(x => x.title === `Water ingress ${RUN}`)!.id;
  68 |   await data(await inspector.post(`${API}/network/change-sets/${setId}/decide`, { data: { decision: 'APPROVE', note: 'Photos checked' } }));
  69 |   await page.reload();
  70 |   details = await openFromSearch(page, fat.asset_code);
  71 |   await details.getByRole('tab', { name: 'Maintenance' }).click();
  72 |   await details.getByRole('region', { name: 'Maintenance' }).getByRole('button', { name: `${task.ticket_number}: Water ingress ${RUN}` }).click();
  73 |   const approved = details.getByRole('region', { name: `Change set Water ingress ${RUN}` });
  74 |   await expect(approved).toContainText('Approved, not published');
  75 |   const published = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/network/change-sets/${setId}/publish`));
  76 |   await approved.getByRole('button', { name: 'Publish to the live network' }).click();
  77 |   expect((await published).status()).toBe(200);
  78 |   await expect(approved).toContainText('Published', { timeout: 30_000 });
  79 | 
  80 |   // ── After a reload: faulty, and the timeline names the ticket and who approved
  81 |   await page.reload();
  82 |   details = await openFromSearch(page, fat.asset_code);
> 83 |   await expect(details.getByText('Faulty', { exact: true })).toContainText('Faulty', { timeout: 30_000 });
     |                                                              ^ Error: expect(locator).toContainText(expected) failed
  84 |   await details.getByRole('tab', { name: 'Details', exact: true }).click();
  85 |   await details.getByRole('tab', { name: 'Timeline' }).click();
  86 |   const life = details.getByRole('list', { name: 'Life of this record, oldest first' });
  87 |   const step = life.getByRole('listitem').filter({ hasText: `Changed by maintenance ticket ${task.ticket_number}` });
  88 |   await expect(step).toContainText('status FAULTY');
  89 |   await expect(step).toContainText('Water in the box after the storm');
  90 |   await expect(step).toContainText('approved by');
  91 |   await step.scrollIntoViewIfNeeded();
  92 |   await page.screenshot({ path: 'e2e/.artifacts/maintenance.png' });
  93 | });
  94 | 
```