# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: project-workspace.e2e.ts >> an engineering project opens on Design and exposes its map, BOQ chain, deployment and as-built
- Location: e2e\project-workspace.e2e.ts:16:1

# Error details

```
Error: expect(locator).toHaveText(expected) failed

Locator: getByRole('tablist', { name: 'Project workspace' }).getByRole('tab')
Timeout: 15000ms
- Expected  - 8
+ Received  + 1

- Array [
-   "Design",
-   "BOQ",
-   "Deployment",
-   "As-built",
-   "Timeline",
-   "Stage comments",
- ]
+ Array []

Call log:
  - Expect "toHaveText" getByRole('tablist', { name: 'Project workspace' }).getByRole('tab') with timeout 15000ms
  - waiting for getByRole('tablist', { name: 'Project workspace' }).getByRole('tab')
    31 × locator resolved to 0 elements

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
    - button "Projects menu" [pressed] [ref=f1e161] [cursor=pointer]
    - navigation "Breadcrumb" [ref=f1e164]:
      - list [ref=f1e165]:
        - listitem [ref=f1e166]:
          - generic [ref=f1e167]: Engineering
        - listitem [ref=f1e168]:
          - text: /
          - link "Projects" [ref=f1e169] [cursor=pointer]:
            - /url: /projects
        - listitem [ref=f1e170]:
          - text: /
          - generic [ref=f1e171]: Details
    - button "Search pages and commands (Ctrl K)" [ref=f1e172] [cursor=pointer]:
      - generic [ref=f1e176]: Search
      - generic [aria-hidden] [ref=f1e177]: Ctrl K
    - 'button "Theme: Light" [ref=f1e178] [cursor=pointer]'
    - button "Notifications, 1 unread" [ref=f1e185] [cursor=pointer]:
      - generic [aria-hidden] [ref=f1e189]: "1"
    - 'button "Account: e2e.engineer" [ref=f1e190] [cursor=pointer]':
      - generic [aria-hidden] [ref=f1e191]: E2
      - generic [aria-hidden] [ref=f1e192]:
        - generic [ref=f1e193]: e2e.engineer
        - generic [ref=f1e194]: Admin
  - region "Network health" [ref=f1e195]:
    - link "0 critical outages open" [ref=f1e196] [cursor=pointer]:
      - /url: /outage?severity=critical
      - generic [ref=f1e200]: "0"
      - generic [ref=f1e201]: Critical
    - link "0 high outages open" [ref=f1e202] [cursor=pointer]:
      - /url: /outage?severity=high
      - generic [ref=f1e206]: "0"
      - generic [ref=f1e207]: High
    - link "0 warning outages open" [ref=f1e208] [cursor=pointer]:
      - /url: /outage?severity=warning
      - generic [ref=f1e212]: "0"
      - generic [ref=f1e213]: Warning
    - link "0 low outages open" [ref=f1e214] [cursor=pointer]:
      - /url: /outage?severity=low
      - generic [ref=f1e218]: "0"
      - generic [ref=f1e219]: Low
    - link "0 SLA at risk" [ref=f1e221] [cursor=pointer]:
      - /url: /outage?view=sla
      - generic [ref=f1e225]: "0"
      - generic [ref=f1e226]: SLA at risk
    - link "2 On call" [ref=f1e228] [cursor=pointer]:
      - /url: /shifts
      - generic [ref=f1e233]: "2"
      - generic [ref=f1e234]: On call
    - generic [ref=f1e235]: Updated 03:16 PM
  - generic [ref=f1e237]:
    - navigation [ref=f1e239]:
      - heading "Projects" [level=2] [ref=f1e242]
      - list [ref=f1e247]:
        - listitem [ref=f1e248]:
          - link "Engineering projects" [ref=f1e249] [cursor=pointer]:
            - /url: /projects
        - listitem [ref=f1e253]:
          - link "Design runs" [ref=f1e254] [cursor=pointer]:
            - /url: /fttx-designer
    - main [ref=f1e256]:
      - generic [ref=f1e257]: Loading project…
```

# Test source

```ts
  1  | // Chunk C.4 (classification addendum): an engineering project's workspace. It opens on Design; it has Design, BOQ,
  2  | // Deployment and As-built tabs (plus Timeline and Stage comments); old "?tab=designs" links still land on Design.
  3  | // From Design, a design opens in its workflow or on its BOQ. BOQ lists the project's
  4  | // chain; Deployment lists each design's construction state; As-built says honestly that it isn't available yet.
  5  | // Real dev stack, read-only (reference project and its designs).
  6  | import { expect, test } from '@playwright/test';
  7  | import { API, REF_PROJECT, REF_DESIGN_NAME, apiClient, loginUi } from './helpers';
  8  | 
  9  | // Map visits on a busy dev backend can exceed Playwright's 30 s default.
  10 | test.describe.configure({ timeout: 180_000 });
  11 | 
  12 | /** Leave a map visit only once the design has loaded: abandoned design requests keep the dev backend busy */
  13 | const designLoaded = (page: import('@playwright/test').Page, id: string) =>
  14 |   page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${id}/features`) && r.ok(), { timeout: 60_000 });
  15 | 
  16 | test('an engineering project opens on Design and exposes its map, BOQ chain, deployment and as-built', async ({ page }) => {
  17 |   const api = await apiClient();
  18 |   const designs = (await (await api.get(`${API}/projects/${REF_PROJECT}/designs`)).json()).data as { id: string; name: string }[];
  19 |   const refDesign = designs.find(d => d.name === REF_DESIGN_NAME)!;
  20 |   expect(refDesign, 'reference design').toBeTruthy();
  21 |   const boqs = (await (await api.get(`${API}/boqs`, { params: { project_id: REF_PROJECT } })).json()).data as { boq_number: string }[];
  22 |   await api.dispose();
  23 | 
  24 |   await loginUi(page);
  25 |   await page.goto(`/projects/${REF_PROJECT}`);
  26 |   const tabs = page.getByRole('tablist', { name: 'Project workspace' });
> 27 |   await expect(tabs.getByRole('tab')).toHaveText(['Design', 'BOQ', 'Deployment', 'As-built', 'Timeline', 'Stage comments']);
     |                                       ^ Error: expect(locator).toHaveText(expected) failed
  28 |   await expect(tabs.getByRole('tab', { name: 'Design' })).toHaveAttribute('aria-selected', 'true');
  29 |   await expect(page.getByRole('heading', { name: 'Network designs' })).toBeVisible();
  30 | 
  31 |   // BOQ: the project's chain (master first)
  32 |   await tabs.getByRole('tab', { name: 'BOQ' }).click();
  33 |   await expect(page).toHaveURL(/tab=boq/);
  34 |   const chain = page.getByRole('table', { name: 'Project BOQs' });
  35 |   if (boqs.length) {
  36 |     await expect(chain.getByRole('row')).toHaveCount(boqs.length + 1);
  37 |     await expect(chain.getByRole('row').nth(1)).toContainText(/-MBOQ-\d{4}/);
  38 |     await expect(chain.getByRole('row').nth(1)).toContainText('Master');
  39 |   } else {
  40 |     await expect(page.getByText('No BOQ has been submitted for this project yet.')).toBeVisible();
  41 |   }
  42 | 
  43 |   // Deployment: one row per design
  44 |   await tabs.getByRole('tab', { name: 'Deployment' }).click();
  45 |   const dep = page.getByRole('table', { name: 'Deployment by design' });
  46 |   await expect(dep.getByRole('row')).toHaveCount(designs.length + 1);
  47 |   await expect(dep.getByRole('row', { name: new RegExp(REF_DESIGN_NAME) })).toBeVisible();
  48 | 
  49 |   // As-built: honest about not being available yet
  50 |   await tabs.getByRole('tab', { name: 'As-built' }).click();
  51 |   await expect(page.getByText('Accepted as-built revisions and their child BOQs.', { exact: false })).toBeVisible();
  52 | 
  53 |   // Timeline stays reachable (and doesn't bounce back to Design)
  54 |   await tabs.getByRole('tab', { name: 'Timeline' }).click();
  55 |   await expect(tabs.getByRole('tab', { name: 'Timeline' })).toHaveAttribute('aria-selected', 'true');
  56 | 
  57 |   // An old bookmark (?tab=designs) lands on Design
  58 |   await page.goto(`/projects/${REF_PROJECT}?tab=designs`);
  59 |   await expect(page.getByRole('tablist', { name: 'Project workspace' }).getByRole('tab', { name: 'Design' })).toHaveAttribute('aria-selected', 'true');
  60 | 
  61 |   const loaded = designLoaded(page, refDesign.id);
  62 |   await page.getByRole('link', { name: `Open design: ${REF_DESIGN_NAME}` }).click();
  63 |   await expect(page).toHaveURL(new RegExp(`/network\\?mode=design&design=${refDesign.id}`));
  64 |   await expect(page.getByRole('toolbar', { name: 'Design tools' })).toBeVisible({ timeout: 30_000 });
  65 |   await loaded;
  66 | 
  67 |   // BOQ link: the design's own bill of quantities
  68 |   await page.goto(`/projects/${REF_PROJECT}`);
  69 |   await page.getByRole('link', { name: `BOQ: ${REF_DESIGN_NAME}` }).click();
  70 |   await expect(page.getByRole('complementary', { name: 'Bill of quantities' })).toBeVisible({ timeout: 30_000 });
  71 | });
  72 | 
```