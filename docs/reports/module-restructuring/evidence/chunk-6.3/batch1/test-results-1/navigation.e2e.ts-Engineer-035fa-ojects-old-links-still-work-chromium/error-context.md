# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: navigation.e2e.ts >> Engineering holds Infrastructure and Projects; design runs open through Projects; old links still work
- Location: e2e\navigation.e2e.ts:10:1

# Error details

```
Error: expect(locator).toBeVisible() failed

Locator: getByRole('heading', { name: 'Design runs', level: 1 })
Expected: visible
Timeout: 15000ms
Error: element(s) not found

Call log:
  - Expect "toBeVisible" getByRole('heading', { name: 'Design runs', level: 1 }) with timeout 15000ms
  - waiting for getByRole('heading', { name: 'Design runs', level: 1 })

```

```yaml
- link "Skip to content":
  - /url: "#main"
- complementary "Primary":
  - link "OpSyn — Command Center":
    - /url: /dashboard
    - img "Opsyn logo mark"
    - text: OpSyn
  - navigation "Main":
    - text: Monitor
    - list "Monitor":
      - listitem:
        - link "Command Center":
          - /url: /dashboard
      - listitem:
        - link "Alarms & outages":
          - /url: /outage
      - listitem:
        - link "Network map":
          - /url: /network
    - text: Operate
    - list "Operate":
      - listitem:
        - link "Tasks":
          - /url: /tasks
      - listitem:
        - link "Shifts":
          - /url: /shifts
      - listitem:
        - link "Field collection":
          - /url: /field-collection
      - listitem:
        - link "Customers":
          - /url: /customers
    - text: Engineering
    - list "Engineering":
      - listitem:
        - link "Infrastructure":
          - /url: /infrastructure
      - listitem:
        - link "Projects":
          - /url: /projects
      - listitem:
        - link "BOQs":
          - /url: /boqs
      - listitem:
        - link "Product catalogue":
          - /url: /catalogue
    - text: Analyze
    - list "Analyze":
      - listitem:
        - link "Reports":
          - /url: /reports
      - listitem:
        - link "Activity":
          - /url: /activity
      - listitem:
        - link "Audit log":
          - /url: /audit
    - text: Admin
    - list "Admin":
      - listitem:
        - link "People":
          - /url: /staff
      - listitem:
        - link "Workflows":
          - /url: /org/workflows
      - listitem:
        - link "Forms":
          - /url: /form-builder
      - listitem:
        - link "Settings":
          - /url: /settings
  - button "Collapse sidebar" [expanded]: Collapse
- banner:
  - button "Projects menu" [pressed]
  - navigation "Breadcrumb":
    - list:
      - listitem: Engineering
      - listitem:
        - text: /
        - link "Projects":
          - /url: /projects
      - listitem: / Design runs
  - button "Search pages and commands (Ctrl K)": Search
  - 'button "Theme: Light"'
  - button "Notifications, 1 unread"
  - 'button "Account: e2e.engineer"'
- region "Network health":
  - link "0 critical outages open":
    - /url: /outage?severity=critical
    - text: 0 Critical
  - link "0 high outages open":
    - /url: /outage?severity=high
    - text: 0 High
  - link "0 warning outages open":
    - /url: /outage?severity=warning
    - text: 0 Warning
  - link "0 low outages open":
    - /url: /outage?severity=low
    - text: 0 Low
  - link "0 SLA at risk":
    - /url: /outage?view=sla
  - link "2 On call":
    - /url: /shifts
  - text: Updated 09:29 AM
- navigation "Projects":
  - heading "Projects" [level=2]
  - list:
    - listitem:
      - link "Engineering projects":
        - /url: /projects
    - listitem:
      - link "Design runs":
        - /url: /fttx-designer
- main:
  - alert:
    - heading "This page couldn't be displayed" [level=2]
    - paragraph: Something in the page failed while loading its data. The rest of OpSyn still works — use the navigation to continue, or try the page again.
    - paragraph: Unable to preload CSS for http://localhost:4173/assets/FttxDesignerListPage-eMy49c3d.css
    - button "Try again"
```

# Test source

```ts
  1  | // Chunk C.1 (classification addendum): the sidebar has an Engineering section holding Infrastructure, Projects, BOQs and the
  2  | // Product catalogue; the FTTx Designer has no entry of its own any more but is reached through Projects (its routes and
  3  | // bookmarks unchanged). Tasks stay under Operate. Real dev stack; read-only.
  4  | import { expect, test } from '@playwright/test';
  5  | import { loginUi } from './helpers';
  6  | 
  7  | // Login plus several page loads on a busy dev backend: well past Playwright's 30 s default
  8  | test.describe.configure({ timeout: 120_000 });
  9  | 
  10 | test('Engineering holds Infrastructure and Projects; design runs open through Projects; old links still work', async ({ page }) => {
  11 |   await loginUi(page);
  12 |   await page.goto('/dashboard');
  13 |   const main = page.getByRole('navigation', { name: 'Main' });
  14 | 
  15 |   const engineering = main.getByRole('list', { name: 'Engineering' });
  16 |   await expect(engineering.getByRole('link')).toHaveText([/Infrastructure/, /Projects/, /BOQs/, /Product catalogue/]);
  17 |   await expect(main.getByRole('link', { name: /FTTx Designer/ })).toHaveCount(0);
  18 |   await expect(main.getByRole('list', { name: 'Operate' }).getByRole('link', { name: /Tasks/ })).toBeVisible();
  19 | 
  20 |   // Projects, then its design runs (the former FTTx Designer), from the section menu
  21 |   await engineering.getByRole('link', { name: /Projects/ }).click();
  22 |   await expect(page).toHaveURL(/\/projects$/);
  23 |   const projectPages = page.getByRole('navigation', { name: 'Projects', exact: true });
  24 |   await projectPages.getByRole('link', { name: 'Design runs' }).click();
  25 |   await expect(page).toHaveURL(/\/fttx-designer$/);
> 26 |   await expect(page.getByRole('heading', { name: 'Design runs', level: 1 })).toBeVisible();
     |                                                                              ^ Error: expect(locator).toBeVisible() failed
  27 |   await expect(main.getByRole('link', { name: /Projects/ })).toHaveAttribute('aria-current', 'page');
  28 | 
  29 |   // A bookmarked old route resolves under Engineering › Projects
  30 |   await page.goto('/fttx-designer');
  31 |   const crumbs = page.getByRole('navigation', { name: 'Breadcrumb' });
  32 |   await expect(crumbs).toContainText('Projects');
  33 |   await expect(crumbs).toContainText('Design runs');
  34 |   await expect(page.getByRole('heading', { name: 'Design runs', level: 1 })).toBeVisible();
  35 | 
  36 |   // The other Engineering entries still open their pages
  37 |   for (const [name, url] of [[/Infrastructure/, /\/infrastructure$/], [/BOQs/, /\/boqs$/], [/Product catalogue/, /\/catalogue$/]] as const) {
  38 |     await main.getByRole('list', { name: 'Engineering' }).getByRole('link', { name }).click();
  39 |     await expect(page).toHaveURL(url);
  40 |   }
  41 | });
  42 | 
```