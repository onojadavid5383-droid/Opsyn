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

```
Error: locator.click: Test ended.
Call log:
  - waiting for getByRole('listbox', { name: 'Matching assets' }).getByRole('option', { name: /FAT-1084/ })

```

# Page snapshot

```yaml
- generic [ref=f15e3]:
  - link "Skip to content" [ref=f15e4] [cursor=pointer]:
    - /url: "#main"
  - complementary "Primary" [ref=f15e5]:
    - link "OpSyn — Command Center" [ref=f15e6] [cursor=pointer]:
      - /url: /dashboard
      - img "Opsyn logo mark" [ref=f15e7]
    - group [ref=f15e17]:
      - generic "Toggle app navigation" [ref=f15e18] [cursor=pointer]
    - generic "Network equipment tools" [ref=f15e21]:
      - button "Splitters" [ref=f15e22] [cursor=pointer]
      - button "Cables" [ref=f15e30] [cursor=pointer]
      - button "Core and active equipment" [ref=f15e37] [cursor=pointer]
      - button "Distribution equipment" [ref=f15e43] [cursor=pointer]
      - button "Civil and support structures" [ref=f15e49] [cursor=pointer]
      - button "Customer premises" [ref=f15e57] [cursor=pointer]
  - banner [ref=f15e63]:
    - navigation "Breadcrumb" [ref=f15e64]:
      - list [ref=f15e65]:
        - listitem [ref=f15e66]:
          - generic [ref=f15e67]: Monitor
        - listitem [ref=f15e68]:
          - text: /
          - generic [ref=f15e69]: Network map
    - button "Search pages and commands (Ctrl K)" [ref=f15e70] [cursor=pointer]:
      - generic [ref=f15e74]: Search
      - generic [aria-hidden] [ref=f15e75]: Ctrl K
    - 'button "Theme: Light" [ref=f15e76] [cursor=pointer]'
    - button "Notifications, 1 unread" [ref=f15e83] [cursor=pointer]:
      - generic [aria-hidden] [ref=f15e87]: "1"
    - 'button "Account: e2e.engineer" [ref=f15e88] [cursor=pointer]':
      - generic [aria-hidden] [ref=f15e89]: E2
      - generic [aria-hidden] [ref=f15e90]:
        - generic [ref=f15e91]: e2e.engineer
        - generic [ref=f15e92]: Admin
  - region "Network health" [ref=f15e93]:
    - link "0 critical outages open" [ref=f15e94] [cursor=pointer]:
      - /url: /outage?severity=critical
      - generic [ref=f15e98]: "0"
      - generic [ref=f15e99]: Critical
    - link "0 high outages open" [ref=f15e100] [cursor=pointer]:
      - /url: /outage?severity=high
      - generic [ref=f15e104]: "0"
      - generic [ref=f15e105]: High
    - link "0 warning outages open" [ref=f15e106] [cursor=pointer]:
      - /url: /outage?severity=warning
      - generic [ref=f15e110]: "0"
      - generic [ref=f15e111]: Warning
    - link "0 low outages open" [ref=f15e112] [cursor=pointer]:
      - /url: /outage?severity=low
      - generic [ref=f15e116]: "0"
      - generic [ref=f15e117]: Low
    - link "0 SLA at risk" [ref=f15e119] [cursor=pointer]:
      - /url: /outage?view=sla
      - generic [ref=f15e123]: "0"
      - generic [ref=f15e124]: SLA at risk
    - link "2 On call" [ref=f15e126] [cursor=pointer]:
      - /url: /shifts
      - generic [ref=f15e131]: "2"
      - generic [ref=f15e132]: On call
    - status [ref=f15e133]: Live updates paused · last 02:03 PM
  - main [ref=f15e136]:
    - generic [ref=f15e137]:
      - generic [ref=f15e138]:
        - generic [ref=f15e140]:
          - region "Network map" [ref=f15e141]
          - group [ref=f15e142]:
            - generic "Toggle attribution" [ref=f15e143] [cursor=pointer]
            - generic [ref=f15e144]:
              - text: ©
              - link "OpenStreetMap" [ref=f15e145] [cursor=pointer]:
                - /url: https://www.openstreetmap.org/copyright
              - text: contributors
        - generic [ref=f15e146]:
          - generic [ref=f15e147]:
            - generic [ref=f15e148]: Search by
            - combobox "Search by" [ref=f15e149] [cursor=pointer]:
              - option "Code or name" [selected]
              - option "Code"
              - option "Name"
            - combobox "Find an asset" [expanded] [active] [ref=f15e151]: FAT-1084
          - listbox "Matching assets" [ref=f15e152]: Search is unavailable right now. Try again in a moment.
      - navigation "Map tools" [ref=f15e153]:
        - generic [ref=f15e154]:
          - button "Zoom in" [ref=f15e155] [cursor=pointer]
          - button "Zoom out" [ref=f15e157] [cursor=pointer]
        - generic [ref=f15e160]:
          - button "Fit the whole network" [ref=f15e161] [cursor=pointer]
          - button "Go to my location" [ref=f15e169] [cursor=pointer]
          - button "Show capacity rings" [ref=f15e173] [cursor=pointer]
        - generic [ref=f15e178]:
          - button "Basemap" [ref=f15e179] [cursor=pointer]
          - button "Full screen" [ref=f15e182] [cursor=pointer]
      - generic "Map status" [ref=f15e188]:
        - generic [ref=f15e189]: Point at the map for coordinates
        - generic [ref=f15e190]: Zoom 13.7
        - generic "Scale bar 500 m" [ref=f15e191]: 500 m
```

# Test source

```ts
  225 |   await showDeployment(() => page.reload());
  226 |   await expect(checks.getByRole('listitem', { name: 'FINAL inspection PASS' }).first()).toContainText('1 evidence', { timeout: 30_000 });
  227 |   await expect(checks.getByRole('listitem', { name: `Blocking defect: ${what}` })).toContainText('fix verified');
  228 | 
  229 |   // U14: evidence is downloadable by the project's assigned people (here an administrator): the file the browser saves
  230 |   // is byte for byte what was uploaded; over HTTP it is an attachment, and never served without a login
  231 |   const finalItem = checks.getByRole('listitem', { name: 'FINAL inspection PASS' }).first();
  232 |   const saved = page.waitForEvent('download');
  233 |   await finalItem.getByRole('button', { name: 'Download final.txt' }).click();
  234 |   const file = await saved;
  235 |   expect(file.suggestedFilename()).toBe('final.txt');
  236 |   const { readFileSync } = await import('node:fs');
  237 |   expect(readFileSync(await file.path(), 'utf-8')).toBe(`final ${RUN}`);
  238 |   const fixFile = (await data<{ inspections: { defects: { id: string; files: { id: string; filename: string }[] }[] } }>(
  239 |     await api.get(`${base}/deployment`))).inspections.defects.find(x => x.id === defectId)!.files[0];
  240 |   const got = await api.get(`${base}/deployment/evidence/${fixFile.id}/content`);
  241 |   expect(got.status()).toBe(200);
  242 |   expect(got.headers()['content-disposition']).toContain("attachment; filename*=UTF-8''door.txt");
  243 |   expect(got.headers()['x-content-type-options']).toBe('nosniff');
  244 |   expect((await got.body()).toString()).toBe(`door fixed ${RUN}`);
  245 |   const { request: anonymous } = await import('@playwright/test');
  246 |   const nobody = await anonymous.newContext();
  247 |   expect((await nobody.get(`${base}/deployment/evidence/${fixFile.id}/content`)).status()).toBe(401);
  248 |   await nobody.dispose();
  249 |   const ownInspection = await api.post(`${base}/deployment/accept`, { data: {} });
  250 |   expect(ownInspection.status()).toBe(409);
  251 |   expect(await ownInspection.text()).toContain('recorded by the person accepting');
  252 |   await passFinalInspection(inspector, design.id);
  253 | 
  254 |   // 7. Accept revision B in the UI
  255 |   await showDeployment(() => page.reload());
  256 |   await page.getByRole('button', { name: 'Review as-built acceptance…' }).click();
  257 |   const accepted = page.waitForResponse(r => new URL(r.url()).pathname.endsWith('/deployment/accept') && r.request().method() === 'POST');
  258 |   await page.getByRole('dialog', { name: 'Accept as-built' }).getByRole('button', { name: 'Accept as-built', exact: true }).click();
  259 |   expect((await accepted).status()).toBe(200);
  260 |   await showDeployment(() => page.reload());
  261 |   await expect(page.getByRole('region', { name: 'Accepted as-built' })).toContainText('is preserved', { timeout: 30_000 });
  262 | 
  263 |   // Chunk 4.1: per baseline line, reported / verified / accepted as built, read back after the reload
  264 |   type QLine = { line_key: string; item: string; code: string | null; existing: boolean; baseline: string; reported: string | null;
  265 |                  verified: string | null; accepted: string | null; difference: string | null };
  266 |   const q = await data<{ lines: QLine[]; as_built: { boq_number: string } | null }>(await api.get(`${base}/deployment/quantities`));
  267 |   expect(q.as_built).not.toBeNull();
  268 |   const feederLine = q.lines.find(l => l.line_key.startsWith('cable|CLOSURE_FDT|'))!;
  269 |   expect(Number(feederLine.accepted)).toBeGreaterThan(Number(feederLine.baseline));                // installed further round
  270 |   expect(feederLine.verified).toBe(feederLine.accepted);
  271 |   const table = page.getByRole('table', { name: 'Quantities by BOQ line' });
  272 |   const rowOf = (l: QLine) => table.getByRole('row', { name: `${l.code ? `${l.code} ` : ''}${l.item}`, exact: true });
  273 |   await expect(rowOf(feederLine)).toContainText(`+${Number(feederLine.difference).toLocaleString('en-GB', { maximumFractionDigits: 2 })} m`);
  274 |   for (const key of ['asset|FDT', 'asset|FAT']) {
  275 |     const l = q.lines.find(x => x.line_key === key)!;
  276 |     expect([l.reported, l.verified, l.accepted, l.difference]).toEqual(['1.000', '1.000', '1.000', '0.000']);
  277 |   }
  278 |   await expect(rowOf(q.lines.find(l => l.existing)!)).toContainText('existing, not built');
  279 |   await expect(page.getByRole('region', { name: 'Quantities against the baseline' })).toContainText(q.as_built!.boq_number);
  280 | 
  281 |   // Chunk 4.2: after acceptance only returns; more than is out is refused; then the reconciliation after a reload
  282 |   expect(await recordMaterial(/Closure to FDT cable/, 'Returned to stores', '1000')).toBe(409);
  283 |   await expect(materialsBox.getByRole('alert')).toContainText('is issued and not returned');
  284 |   expect(await recordMaterial(/Closure to FDT cable/, 'Returned to stores', '20')).toBe(201);
  285 |   await showDeployment(() => page.reload());
  286 |   const m = (await data<{ lines: (QLine & { materials: { issued: string; returned: string; installed: string; unaccounted: string } | null })[] }>(
  287 |     await api.get(`${base}/deployment/quantities`))).lines.find(l => l.line_key.startsWith('cable|CLOSURE_FDT|'))!.materials!;
  288 |   expect([m.issued, m.returned]).toEqual(['150.000', '20.000']);
  289 |   expect(Number(m.unaccounted)).toBeCloseTo(150 - 20 - Number(m.installed), 3);
  290 |   const matRow = materialsBox.getByRole('table', { name: 'Materials by BOQ line' })
  291 |     .getByRole('row', { name: `${feederLine.code ? `${feederLine.code} ` : ''}${feederLine.item}`, exact: true });
  292 |   await expect(matRow).toContainText('150 m');
  293 |   await expect(matRow).toContainText('20 m');
  294 | 
  295 |   // 8. Publish in the UI; the repeat returns the same batch
  296 |   await page.getByRole('button', { name: 'Promote to the live network…' }).click();
  297 |   const publication = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/promote`) && r.request().method() === 'POST');
  298 |   await page.getByRole('alertdialog', { name: 'Confirm promotion' }).getByRole('button', { name: 'Promote', exact: true }).click();
  299 |   const published = await data<PromoteResult>(await publication);
  300 |   const batch = published.handover!;
  301 |   await expect(page.getByLabel('Handover batch')).toContainText(batch.id, { timeout: 30_000 });
  302 |   expect(await data<PromoteResult>(await api.post(`${base}/promote`))).toEqual(published);
  303 |   await showDeployment(() => page.reload());
  304 |   await expect(page.getByLabel('Handover batch')).toContainText(batch.id, { timeout: 30_000 });
  305 | 
  306 |   // 9. The live pole keeps its identity; the new FAT traces through the live closure to the live OLT
  307 |   expect(await live(api, 'REF-POLE-EX1')).toBe(pole);
  308 |   expect(batch.id_map.filter(m => m.change_kind === 'REUSE').map(m => m.operational_id)).toEqual([pole]);
  309 |   const trace = await data<{ reached_root: boolean; root: { id: string } | null; path_ids: string[] }>(
  310 |     await api.get(`${API}/network/assets/${fat}/trace`, { params: { direction: 'upstream' } }));
  311 |   expect(trace.reached_root && trace.root?.id).toBe(olt);
  312 |   expect(trace.path_ids).toContain(closure);
  313 |   const liveFat = await data<{ capacity: number | null; lifecycle_status: string }>(await api.get(`${API}/network/assets/${fat}`));
  314 |   expect([liveFat.capacity, liveFat.lifecycle_status]).toEqual([16, 'ACTIVE']);                 // the substitution went live
  315 |   await page.getByLabel('Handover batch').scrollIntoViewIfNeeded();
  316 |   await page.screenshot({ path: 'e2e/.artifacts/reference-journey.png', fullPage: true });
  317 | 
  318 |   // 10. Chunk 5.1: the live FAT's details read its life -- the design, the package, acceptance, the handover -- with
  319 |   // who and when, found from the live map's search, and the same after a reload
  320 |   const fatCode = (await data<{ asset_code: string }>(await api.get(`${API}/network/assets/${fat}`))).asset_code;
  321 |   const openLiveFat = async () => {
  322 |     const search = page.getByRole('combobox', { name: 'Find an asset' });
  323 |     await search.fill(fatCode);
  324 |     const timeline = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/network/assets/${fat}/timeline`) && r.ok(), { timeout: 60_000 });
> 325 |     await page.getByRole('listbox', { name: 'Matching assets' }).getByRole('option', { name: new RegExp(fatCode) }).click();
      |                                                                                                                     ^ Error: locator.click: Test ended.
  326 |     await page.getByRole('button', { name: 'Show details' }).click();                      // the map popup, then details
  327 |     await timeline;
  328 |     const details = page.getByRole('complementary', { name: 'Asset details' });
  329 |     await details.getByRole('tab', { name: 'Details', exact: true }).click();
  330 |     await details.getByRole('tab', { name: 'Timeline' }).click();
  331 |     return details.getByRole('list', { name: 'Life of this record, oldest first' });
  332 |   };
  333 |   const steps = [`Designed in ${name}`, `Released in package ${batch.package_number}`, 'Installed',
  334 |     `Accepted as built with ${batch.package_number}`, `Put in service by handover of ${batch.package_number}`];
  335 |   for (const navigate of [() => page.goto('/network'), () => page.reload()]) {
  336 |     await navigate();
  337 |     const life = await openLiveFat();
  338 |     const titles = await life.locator('li strong').allTextContents();
  339 |     expect(titles.filter(t => steps.includes(t))).toEqual(steps);                                // all there, in order
  340 |     await expect(life.getByRole('listitem').filter({ hasText: `Put in service by handover of ${batch.package_number}` }))
  341 |       .not.toContainText('Unknown person');
  342 |   }
  343 |   await page.getByRole('complementary', { name: 'Asset details' }).getByRole('heading', { name: 'Timeline' }).scrollIntoViewIfNeeded();
  344 |   await page.screenshot({ path: 'e2e/.artifacts/asset-timeline.png' });
  345 | });
  346 | 
```