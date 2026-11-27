# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: field-collection-unconfigured.e2e.ts >> unconfigured Field collection explains setup on all six screens
- Location: e2e\field-collection-unconfigured.e2e.ts:13:1

# Error details

```
Error: expect(received).toBe(expected) // Object.is equality

Expected: 503
Received: 200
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
      - generic [ref=f1e17]: OpSyn
    - navigation "Main" [ref=f1e18]:
      - generic [ref=f1e19]:
        - generic [ref=f1e20]: Monitor
        - list "Monitor" [ref=f1e21]:
          - listitem [ref=f1e22]:
            - link "Command Center" [ref=f1e23] [cursor=pointer]:
              - /url: /dashboard
          - listitem [ref=f1e30]:
            - link "Alarms & outages" [ref=f1e31] [cursor=pointer]:
              - /url: /outage
          - listitem [ref=f1e38]:
            - link "Network map" [ref=f1e39] [cursor=pointer]:
              - /url: /network
      - generic [ref=f1e43]:
        - generic [ref=f1e44]: Operate
        - list "Operate" [ref=f1e45]:
          - listitem [ref=f1e46]:
            - link "Tasks" [ref=f1e47] [cursor=pointer]:
              - /url: /tasks
          - listitem [ref=f1e52]:
            - link "Shifts" [ref=f1e53] [cursor=pointer]:
              - /url: /shifts
          - listitem [ref=f1e59]:
            - link "Field collection" [ref=f1e60] [cursor=pointer]:
              - /url: /field-collection
          - listitem [ref=f1e65]:
            - link "Customers" [ref=f1e66] [cursor=pointer]:
              - /url: /customers
      - generic [ref=f1e72]:
        - generic [ref=f1e73]: Engineering
        - list "Engineering" [ref=f1e74]:
          - listitem [ref=f1e75]:
            - link "Infrastructure" [ref=f1e76] [cursor=pointer]:
              - /url: /infrastructure
          - listitem [ref=f1e81]:
            - link "Projects" [ref=f1e82] [cursor=pointer]:
              - /url: /projects
          - listitem [ref=f1e86]:
            - link "BOQs" [ref=f1e87] [cursor=pointer]:
              - /url: /boqs
          - listitem [ref=f1e91]:
            - link "Product catalogue" [ref=f1e92] [cursor=pointer]:
              - /url: /catalogue
      - generic [ref=f1e98]:
        - generic [ref=f1e99]: Analyze
        - list "Analyze" [ref=f1e100]:
          - listitem [ref=f1e101]:
            - link "Reports" [ref=f1e102] [cursor=pointer]:
              - /url: /reports
          - listitem [ref=f1e106]:
            - link "Activity" [ref=f1e107] [cursor=pointer]:
              - /url: /activity
          - listitem [ref=f1e111]:
            - link "Audit log" [ref=f1e112] [cursor=pointer]:
              - /url: /audit
      - generic [ref=f1e117]:
        - generic [ref=f1e118]: Admin
        - list "Admin" [ref=f1e119]:
          - listitem [ref=f1e120]:
            - link "People" [ref=f1e121] [cursor=pointer]:
              - /url: /staff
          - listitem [ref=f1e135]:
            - link "Workflows" [ref=f1e136] [cursor=pointer]:
              - /url: /org/workflows
          - listitem [ref=f1e142]:
            - link "Forms" [ref=f1e143] [cursor=pointer]:
              - /url: /form-builder
          - listitem [ref=f1e148]:
            - link "Settings" [ref=f1e149] [cursor=pointer]:
              - /url: /settings
    - button "Collapse sidebar" [expanded] [ref=f1e155] [cursor=pointer]:
      - generic [ref=f1e159]: Collapse
  - banner [ref=f1e160]:
    - button "Field collection menu" [pressed] [ref=f1e161] [cursor=pointer]
    - navigation "Breadcrumb" [ref=f1e164]:
      - list [ref=f1e165]:
        - listitem [ref=f1e166]:
          - generic [ref=f1e167]: Operate
        - listitem [ref=f1e168]:
          - text: /
          - generic [ref=f1e169]: Field collection
    - button "Search pages and commands (Ctrl K)" [ref=f1e170] [cursor=pointer]:
      - generic [ref=f1e174]: Search
      - generic [aria-hidden] [ref=f1e175]: Ctrl K
    - 'button "Theme: Light" [ref=f1e176] [cursor=pointer]'
    - button "Notifications, 1 unread" [ref=f1e183] [cursor=pointer]:
      - generic [aria-hidden] [ref=f1e187]: "1"
    - 'button "Account: e2e.engineer" [ref=f1e188] [cursor=pointer]':
      - generic [aria-hidden] [ref=f1e189]: E2
      - generic [aria-hidden] [ref=f1e190]:
        - generic [ref=f1e191]: e2e.engineer
        - generic [ref=f1e192]: Admin
  - region "Network health" [ref=f1e193]:
    - link "0 critical outages open" [ref=f1e194] [cursor=pointer]:
      - /url: /outage?severity=critical
      - generic [ref=f1e198]: "0"
      - generic [ref=f1e199]: Critical
    - link "0 high outages open" [ref=f1e200] [cursor=pointer]:
      - /url: /outage?severity=high
      - generic [ref=f1e204]: "0"
      - generic [ref=f1e205]: High
    - link "0 warning outages open" [ref=f1e206] [cursor=pointer]:
      - /url: /outage?severity=warning
      - generic [ref=f1e210]: "0"
      - generic [ref=f1e211]: Warning
    - link "0 low outages open" [ref=f1e212] [cursor=pointer]:
      - /url: /outage?severity=low
      - generic [ref=f1e216]: "0"
      - generic [ref=f1e217]: Low
    - link "0 SLA at risk" [ref=f1e219] [cursor=pointer]:
      - /url: /outage?view=sla
      - generic [ref=f1e223]: "0"
      - generic [ref=f1e224]: SLA at risk
    - link "2 On call" [ref=f1e226] [cursor=pointer]:
      - /url: /shifts
      - generic [ref=f1e231]: "2"
      - generic [ref=f1e232]: On call
    - generic [ref=f1e233]: Updated 03:57 PM
  - generic [ref=f1e235]:
    - navigation [ref=f1e237]:
      - heading "Field collection" [level=2] [ref=f1e240]
      - list [ref=f1e246]:
        - listitem [ref=f1e247]:
          - link "Assigned work" [ref=f1e248] [cursor=pointer]:
            - /url: /field-collection
        - listitem [ref=f1e252]:
          - link "Connections" [ref=f1e253] [cursor=pointer]:
            - /url: /field-collection/connections
        - listitem [ref=f1e255]:
          - link "Form publications" [ref=f1e256] [cursor=pointer]:
            - /url: /field-collection/publications
        - listitem [ref=f1e258]:
          - link "Assignments" [ref=f1e259] [cursor=pointer]:
            - /url: /field-collection/assignments
        - listitem [ref=f1e261]:
          - link "Collector setup" [ref=f1e262] [cursor=pointer]:
            - /url: /field-collection/setup
        - listitem [ref=f1e264]:
          - link "My ODK setup" [ref=f1e265] [cursor=pointer]:
            - /url: /field-collection/my-setup
    - main [ref=f1e267]:
      - generic [ref=f1e269]:
        - generic [ref=f1e270]:
          - generic [ref=f1e271]:
            - heading "Field collection" [level=1] [ref=f1e272]
            - paragraph [ref=f1e273]: Your assigned assets and the evidence received from the field.
          - button "Refresh assignments" [ref=f1e275] [cursor=pointer]
        - table [ref=f1e278]:
          - caption [ref=f1e279]: Assigned collection work
          - rowgroup [ref=f1e280]:
            - row [ref=f1e281]:
              - columnheader "Assigned asset" [ref=f1e282]
              - columnheader "Design" [ref=f1e283]
              - columnheader "Form version" [ref=f1e284]
              - columnheader "Collection" [ref=f1e285]
              - columnheader "Assignment" [ref=f1e286]
          - rowgroup [ref=f1e287]:
            - row [ref=f1e288]:
              - cell [ref=f1e289]:
                - generic [ref=f1e290]:
                  - paragraph [ref=f1e295]: No collection assignments
                  - paragraph [ref=f1e296]: Work appears here when you are assigned to capture or separately review its evidence.
```

# Test source

```ts
  1  | import { expect, test } from '@playwright/test';
  2  | import { loginUi } from './helpers';
  3  | 
  4  | const screens = [
  5  |   { link: 'Assigned work', heading: 'Field collection', endpoint: 'work-items', retry: 'Try again' },
  6  |   { link: 'Connections', heading: 'Collection connections', endpoint: 'connections', retry: 'Try again' },
  7  |   { link: 'Form publications', heading: 'Collection form publications', endpoint: 'publications', retry: 'Try again' },
  8  |   { link: 'Assignments', heading: 'Collection assignments', endpoint: 'issued-assignments', retry: 'Refresh access' },
  9  |   { link: 'Collector setup', heading: 'Collector setup', endpoint: 'issuance-options/designs', retry: 'Refresh access' },
  10 |   { link: 'My ODK setup', heading: 'My ODK setup', endpoint: 'me/collector-identities', retry: 'Try again' },
  11 | ];
  12 | 
  13 | test('unconfigured Field collection explains setup on all six screens', async ({ page }) => {
  14 |   test.setTimeout(90_000);
  15 |   await loginUi(page);
  16 |   for (const { link, heading, endpoint, retry } of screens) {
  17 |     await test.step(link, async () => {
  18 |       const response = () => page.waitForResponse(r =>
  19 |         new URL(r.url()).pathname.endsWith('/field-collection/' + endpoint) && r.request().method() === 'GET');
  20 |       const initial = response();
  21 |       if (link === 'Assigned work') await page.goto('/field-collection');
  22 |       else await page.getByRole('link', { name: link, exact: true }).first().click();
> 23 |       expect((await initial).status()).toBe(503);
     |                                        ^ Error: expect(received).toBe(expected) // Object.is equality
  24 |       await expect(page.getByRole('heading', { name: heading, exact: true, level: 1 })).toBeVisible();
  25 |       await expect(page.getByText('Field collection is unavailable. Ask your administrator to configure the integration.', { exact: true })).toBeVisible();
  26 |       await expect(page.getByText('Not Found', { exact: true })).toHaveCount(0);
  27 |       await expect(page.getByText('Connection administration requires permission from your administrator.')).toHaveCount(0);
  28 | 
  29 |       const retried = response();
  30 |       await page.getByRole('button', { name: retry, exact: true }).click();
  31 |       expect((await retried).status()).toBe(503);
  32 |     });
  33 |   }
  34 | });
  35 | 
  36 | 
```