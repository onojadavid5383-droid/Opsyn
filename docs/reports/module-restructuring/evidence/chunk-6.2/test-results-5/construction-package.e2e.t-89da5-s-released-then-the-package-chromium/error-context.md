# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: construction-package.e2e.ts >> Release construction package shows exactly what is released, then the package
- Location: e2e\construction-package.e2e.ts:39:1

# Error details

```
Error: http://localhost:4173/api/v1/designs/45a0d928-0b8d-4f65-b7a5-59cdd67aadf0/promote?package=c213f15e-4282-4f93-90fe-27291cb83e9b: 500 {"success":false,"detail":"Internal server error."}

expect(received).toBeTruthy()

Received: false
```

# Page snapshot

```yaml
- generic [ref=f8e3]:
  - link "Skip to content" [ref=f8e4] [cursor=pointer]:
    - /url: "#main"
  - complementary "Primary" [ref=f8e5]:
    - link "OpSyn — Command Center" [ref=f8e6] [cursor=pointer]:
      - /url: /dashboard
      - img "Opsyn logo mark" [ref=f8e7]
    - group [ref=f8e17]:
      - generic "Toggle app navigation" [ref=f8e18] [cursor=pointer]
    - generic "Network equipment tools" [ref=f8e21]:
      - button "Splitters" [ref=f8e22] [cursor=pointer]
      - button "Cables" [ref=f8e30] [cursor=pointer]
      - button "Core and active equipment" [ref=f8e37] [cursor=pointer]
      - button "Distribution equipment" [ref=f8e43] [cursor=pointer]
      - button "Civil and support structures" [ref=f8e49] [cursor=pointer]
      - button "Customer premises" [ref=f8e57] [cursor=pointer]
  - banner [ref=f8e63]:
    - navigation "Breadcrumb" [ref=f8e64]:
      - list [ref=f8e65]:
        - listitem [ref=f8e66]:
          - generic [ref=f8e67]: Monitor
        - listitem [ref=f8e68]:
          - text: /
          - generic [ref=f8e69]: Network map
    - button "Search pages and commands (Ctrl K)" [ref=f8e70] [cursor=pointer]:
      - generic [ref=f8e74]: Search
      - generic [aria-hidden] [ref=f8e75]: Ctrl K
    - 'button "Theme: Light" [ref=f8e76] [cursor=pointer]'
    - button "Notifications, 1 unread" [ref=f8e83] [cursor=pointer]:
      - generic [aria-hidden] [ref=f8e87]: "1"
    - 'button "Account: e2e.engineer" [ref=f8e88] [cursor=pointer]':
      - generic [aria-hidden] [ref=f8e89]: E2
      - generic [aria-hidden] [ref=f8e90]:
        - generic [ref=f8e91]: e2e.engineer
        - generic [ref=f8e92]: Admin
  - toolbar "Design tools" [ref=f8e94]:
    - generic [ref=f8e95]:
      - group "Build the design" [ref=f8e96]:
        - button "Auto design" [disabled] [ref=f8e97]
        - button "Manual design" [disabled] [pressed] [ref=f8e102]
      - button "Validate" [ref=f8e112] [cursor=pointer]
      - button "Issues 4" [ref=f8e116] [cursor=pointer]:
        - text: Issues
        - generic [ref=f8e119]: "4"
      - button "BOQ" [ref=f8e120] [cursor=pointer]
      - button "Versions" [ref=f8e124] [cursor=pointer]
      - button "Review" [ref=f8e129] [cursor=pointer]
    - region "Design summary" [ref=f8e133]:
      - generic [ref=f8e134]:
        - generic "0 customers" [ref=f8e135]:
          - term [ref=f8e136]: Homepasses
          - definition [ref=f8e137]: "0"
        - generic [ref=f8e138]:
          - term [ref=f8e139]: FDT
          - definition [ref=f8e140]: "1"
        - generic [ref=f8e141]:
          - term [ref=f8e142]: FAT
          - definition [ref=f8e143]: "1"
        - generic [ref=f8e144]:
          - term [ref=f8e145]: Splitters
          - definition [ref=f8e146]: "0"
        - generic [ref=f8e147]:
          - term [ref=f8e148]: Closures
          - definition [ref=f8e149]: "0"
        - generic [ref=f8e150]:
          - term [ref=f8e151]: Cable
          - definition [ref=f8e152]: 66 m
      - generic [ref=f8e153]:
        - generic [ref=f8e154]:
          - button "3 BOQ lines" [ref=f8e155] [cursor=pointer]:
            - generic [ref=f8e156]: "3"
            - generic [ref=f8e157]: BOQ lines
          - button "0 errors" [ref=f8e158] [cursor=pointer]:
            - generic [ref=f8e159]: "0"
            - generic [ref=f8e160]: errors
          - button "2 warnings" [ref=f8e161] [cursor=pointer]:
            - generic [ref=f8e162]: "2"
            - generic [ref=f8e163]: warnings
        - generic [ref=f8e164]: Not checked yet
  - main [ref=f8e166]:
    - generic [ref=f8e167]:
      - complementary "Design" [ref=f8e168]:
        - generic [ref=f8e169]:
          - generic [ref=f8e170]:
            - link "E2E construction packages" [ref=f8e171] [cursor=pointer]:
              - /url: /projects/8358aafb-39c9-4021-8e2a-9aa2d2269c1e
            - heading "Release MWOSH5E5" [level=1] [ref=f8e174]
            - paragraph [ref=f8e175]:
              - button "Version 2" [ref=f8e176] [cursor=pointer]
              - generic [ref=f8e177]: Approved
          - button "Hide design panel" [ref=f8e179] [cursor=pointer]
        - group "Map mode" [ref=f8e183]:
          - button "Network" [ref=f8e184] [cursor=pointer]
          - button "Design" [pressed] [ref=f8e185] [cursor=pointer]
          - button "Deployment" [ref=f8e186] [cursor=pointer]
        - generic [ref=f8e187]:
          - region [ref=f8e188]:
            - generic [ref=f8e189]:
              - heading "Boundary" [level=2] [ref=f8e190]
              - generic [ref=f8e191]: Not set
          - region [ref=f8e192]:
            - generic [ref=f8e193]:
              - heading "Input layers 0" [level=2] [ref=f8e194]:
                - text: Input layers
                - generic [ref=f8e195]: "0"
              - button "Zoom to design" [ref=f8e196] [cursor=pointer]
            - list [ref=f8e197]:
              - listitem [ref=f8e198]:
                - generic [ref=f8e199] [cursor=pointer]:
                  - generic [ref=f8e203]: Roads
                  - generic "0 features" [ref=f8e204]: "0"
                  - checkbox "Show roads on the map" [checked] [ref=f8e205]
              - listitem [ref=f8e206]:
                - generic [ref=f8e207] [cursor=pointer]:
                  - generic [ref=f8e210]: Homepasses
                  - generic "0 features" [ref=f8e211]: "0"
                  - checkbox "Show homepasses on the map" [checked] [ref=f8e212]
              - listitem [ref=f8e213]:
                - generic [ref=f8e214] [cursor=pointer]:
                  - generic [ref=f8e217]: Poles
                  - generic "0 features" [ref=f8e218]: "0"
                  - checkbox "Show poles on the map" [checked] [ref=f8e219]
              - listitem [ref=f8e220]:
                - generic [ref=f8e221] [cursor=pointer]:
                  - generic [ref=f8e224]: Buildings
                  - generic "0 features" [ref=f8e225]: "0"
                  - checkbox "Show buildings on the map" [checked] [ref=f8e226]
              - listitem [ref=f8e227]:
                - generic [ref=f8e228] [cursor=pointer]:
                  - generic [ref=f8e231]: Pickup points
                  - generic "0 features" [ref=f8e232]: "0"
                  - checkbox "Show pickup points on the map" [checked] [ref=f8e233]
              - listitem [ref=f8e234]:
                - generic [ref=f8e235] [cursor=pointer]:
                  - generic [ref=f8e238]: Existing structures
                  - generic "0 features" [ref=f8e239]: "0"
                  - checkbox "Show existing structures on the map" [checked] [ref=f8e240]
              - listitem [ref=f8e241]:
                - generic [ref=f8e242] [cursor=pointer]:
                  - generic [ref=f8e245]: Handholes
                  - generic "0 features" [ref=f8e246]: "0"
                  - checkbox "Show handholes on the map" [checked] [ref=f8e247]
              - listitem [ref=f8e248]:
                - generic [ref=f8e249] [cursor=pointer]:
                  - generic [ref=f8e252]: Manholes
                  - generic "0 features" [ref=f8e253]: "0"
                  - checkbox "Show manholes on the map" [checked] [ref=f8e254]
            - generic [ref=f8e255]: Read only
      - generic [ref=f8e256]:
        - generic [ref=f8e258]:
          - region "Network map" [ref=f8e259]
          - group [ref=f8e260]:
            - generic "Toggle attribution" [ref=f8e261] [cursor=pointer]
            - generic [ref=f8e262]:
              - text: ©
              - link "OpenStreetMap" [ref=f8e263] [cursor=pointer]:
                - /url: https://www.openstreetmap.org/copyright
              - text: contributors
        - generic [ref=f8e265]:
          - generic [ref=f8e266]: Search by
          - combobox "Search by" [ref=f8e267] [cursor=pointer]:
            - option "Code or name" [selected]
            - option "Code"
            - option "Name"
          - combobox "Find an asset" [ref=f8e269]
        - complementary "Deployment" [ref=f8e270]:
          - generic [ref=f8e271]:
            - generic [ref=f8e272]:
              - heading "Deployment" [level=2] [ref=f8e273]
              - paragraph [ref=f8e274]: PRJ-2026-0002-PKG-0112 · As-built accepted, awaiting handover
            - button "Close deployment" [ref=f8e275] [cursor=pointer]
          - generic [ref=f8e279]:
            - region "Construction package" [ref=f8e280]:
              - generic [ref=f8e281]:
                - generic [ref=f8e282]:
                  - term [ref=f8e283]: Package
                  - definition [ref=f8e284]: PRJ-2026-0002-PKG-0112
                - generic [ref=f8e285]:
                  - term [ref=f8e286]: Design version
                  - definition [ref=f8e287]: "1"
                - generic [ref=f8e288]:
                  - term [ref=f8e289]: BOQ
                  - definition [ref=f8e290]: PRJ-2026-0002-BOQ-0206
                - generic [ref=f8e291]:
                  - term [ref=f8e292]: Fingerprint
                  - definition [ref=f8e293]:
                    - code [ref=f8e294]: f3fc8ce2ba83
            - region "Progress" [ref=f8e295]:
              - img "Not installed 0, Installed 0, Testing 0, Verified 3" [ref=f8e296]:
                - 'generic "Verified: 3" [ref=f8e297]'
              - list [ref=f8e298]:
                - listitem [ref=f8e299]:
                  - text: Not installed
                  - strong [ref=f8e301]: "0"
                - listitem [ref=f8e302]:
                  - text: Installed
                  - strong [ref=f8e304]: "0"
                - listitem [ref=f8e305]:
                  - text: Testing
                  - strong [ref=f8e307]: "0"
                - listitem [ref=f8e308]:
                  - text: Verified
                  - strong [ref=f8e310]: "3"
              - generic [ref=f8e311]:
                - generic [ref=f8e312]:
                  - term [ref=f8e313]: Installed
                  - definition [ref=f8e314]: 100%
                - generic [ref=f8e315]:
                  - term [ref=f8e316]: Verified
                  - definition [ref=f8e317]: 100%
                - generic [ref=f8e318]:
                  - term [ref=f8e319]: FATs installed
                  - definition [ref=f8e320]: 1 / 1
                - generic [ref=f8e321]:
                  - term [ref=f8e322]: Cable installed
                  - definition [ref=f8e323]:
                    - text: 66 m
                    - generic [ref=f8e324]: / 66 m
              - table "Per FDT" [ref=f8e325]:
                - rowgroup [ref=f8e326]:
                  - row [ref=f8e327]:
                    - columnheader "FDT" [ref=f8e328]
                    - columnheader "FATs installed" [ref=f8e329]
                    - columnheader "Verified" [ref=f8e330]
                - rowgroup [ref=f8e331]:
                  - row [ref=f8e332]:
                    - cell [ref=f8e333]:
                      - code [ref=f8e334]: FDT-0569
                    - cell "1 / 1" [ref=f8e335]
                    - cell "1" [ref=f8e336]
            - region "Tests and evidence" [ref=f8e337]:
              - heading "Tests and evidence" [level=3] [ref=f8e338]
              - paragraph [ref=f8e339]: An item is verified only when each required test has passed with its evidence uploaded, and by someone other than whoever installed it.
              - list [ref=f8e340]:
                - listitem "Tests for FAT-0980" [ref=f8e341]:
                  - paragraph [ref=f8e342]:
                    - strong [ref=f8e343]:
                      - code [ref=f8e344]: FAT-0980
                    - text: · needs OPTICAL_POWER
                  - paragraph [ref=f8e345]: "Ready to verify · verified by override: Sole technician (e2e MWOSH5E5)"
                  - paragraph [ref=f8e346]: OPTICAL_POWER PASS (1 evidence)
                  - group "Evidence files" [ref=f8e347]:
                    - button "Download meter.txt" [ref=f8e348] [cursor=pointer]: Download meter.txt (31 B)
                - listitem "Tests for FDT-0569" [ref=f8e349]:
                  - paragraph [ref=f8e350]:
                    - strong [ref=f8e351]:
                      - code [ref=f8e352]: FDT-0569
                    - text: · needs OPTICAL_POWER
                  - paragraph [ref=f8e353]: "Ready to verify · verified by override: Acceptance inspector override MWOSH5E5"
                  - paragraph [ref=f8e354]: OPTICAL_POWER PASS (1 evidence)
                  - group "Evidence files" [ref=f8e355]:
                    - button "Download acceptance.txt" [ref=f8e356] [cursor=pointer]: Download acceptance.txt (28 B)
                - listitem "Tests for B2B-0372" [ref=f8e357]:
                  - paragraph [ref=f8e358]:
                    - strong [ref=f8e359]:
                      - code [ref=f8e360]: B2B-0372
                    - text: · needs OTDR
                  - paragraph [ref=f8e361]: "Ready to verify · verified by override: Acceptance inspector override MWOSH5E5"
                  - paragraph [ref=f8e362]: OTDR PASS (1 evidence)
                  - group "Evidence files" [ref=f8e363]:
                    - button "Download acceptance.txt" [ref=f8e364] [cursor=pointer]: Download acceptance.txt (28 B)
            - region "Field submissions" [ref=f8e365]:
              - heading "Field submissions" [level=3] [ref=f8e366]
              - paragraph [ref=f8e367]: What the field reports changes the design only when it is accepted.
              - list [ref=f8e368]:
                - listitem "Device position FAT-0980" [ref=f8e369]:
                  - paragraph [ref=f8e370]:
                    - strong [ref=f8e371]: Device position
                    - text: ·
                    - code [ref=f8e372]: FAT-0980
                    - text: — Where it was really installed
                  - paragraph [ref=f8e373]: "Rejected: Photo shows it on the planned pole"
                  - paragraph [ref=f8e374]: Moved 11.06 m (tolerance 2 m)
                - listitem "Substitution FAT-0980" [ref=f8e375]:
                  - paragraph [ref=f8e376]:
                    - strong [ref=f8e377]: Substitution
                    - text: ·
                    - code [ref=f8e378]: FAT-0980
                    - text: "— name FAT 1:16 MWOSH5E5 (why: 1:8 out of stock)"
                  - paragraph [ref=f8e379]: Accepted
                  - paragraph [ref=f8e380]: "A change of scope: it needs an approved variation"
            - region "Inspections and defects" [ref=f8e381]:
              - heading "Inspections and defects" [level=3] [ref=f8e382]
              - paragraph [ref=f8e383]: Required inspections are complete. Whoever accepts can't be the one who recorded the inspection.
              - list "Inspections" [ref=f8e384]:
                - listitem "FINAL inspection PASS" [ref=f8e385]:
                  - paragraph [ref=f8e386]:
                    - strong [ref=f8e387]: FINAL
                    - text: · passed · E2E Inspector · 11/20/2026, 10:41:40 AM · 1 evidence
                  - group "Evidence files" [ref=f8e388]:
                    - button "Download inspection.txt" [ref=f8e389] [cursor=pointer]: Download inspection.txt (67 B)
              - heading "Defects" [level=4] [ref=f8e390]
              - paragraph [ref=f8e391]: No defects recorded.
              - list "Defects"
            - region "Quantities against the baseline" [ref=f8e392]:
              - heading "Quantities against the baseline" [level=3] [ref=f8e393]
              - paragraph [ref=f8e394]: Baseline PRJ-2026-0002-BOQ-0206 · accepted as built in PRJ-2026-0002-BOQ-0207 (submitted)
              - table "Quantities by BOQ line" [ref=f8e395]:
                - rowgroup [ref=f8e396]:
                  - row [ref=f8e397]:
                    - columnheader "Item" [ref=f8e398]
                    - columnheader "Baseline" [ref=f8e399]
                    - columnheader "Reported" [ref=f8e400]
                    - columnheader "Verified" [ref=f8e401]
                    - columnheader "Accepted" [ref=f8e402]
                    - columnheader "Difference" [ref=f8e403]
                - rowgroup [ref=f8e404]:
                  - row "BOX_TO_BOX Box to box cable, 12 fibres" [ref=f8e405]:
                    - cell [ref=f8e406]:
                      - code [ref=f8e407]: BOX_TO_BOX
                      - text: Box to box cable, 12 fibres
                    - cell "66.35 m" [ref=f8e408]
                    - cell "66.35 m" [ref=f8e409]
                    - cell "66.35 m" [ref=f8e410]
                    - cell "66.35 m" [ref=f8e411]
                    - cell "0 m" [ref=f8e412]
                  - row "FAT FAT" [ref=f8e413]:
                    - cell [ref=f8e414]:
                      - code [ref=f8e415]: FAT
                      - text: FAT
                    - cell "1" [ref=f8e416]
                    - cell "1" [ref=f8e417]
                    - cell "1" [ref=f8e418]
                    - cell "1" [ref=f8e419]
                    - cell "0" [ref=f8e420]
                  - row "FDT FDT" [ref=f8e421]:
                    - cell [ref=f8e422]:
                      - code [ref=f8e423]: FDT
                      - text: FDT
                    - cell "1" [ref=f8e424]
                    - cell "1" [ref=f8e425]
                    - cell "1" [ref=f8e426]
                    - cell "1" [ref=f8e427]
                    - cell "0" [ref=f8e428]
            - region "Materials issued and returned" [ref=f8e429]:
              - heading "Materials" [level=3] [ref=f8e430]
              - paragraph [ref=f8e431]: "Unaccounted = issued − returned − installed. Above zero: material out that nobody has accounted for."
              - table "Materials by BOQ line" [ref=f8e432]:
                - rowgroup [ref=f8e433]:
                  - row [ref=f8e434]:
                    - columnheader "Item" [ref=f8e435]
                    - columnheader "Issued" [ref=f8e436]
                    - columnheader "Returned" [ref=f8e437]
                    - columnheader "Installed" [ref=f8e438]
                    - columnheader "Unaccounted" [ref=f8e439]
                - rowgroup [ref=f8e440]:
                  - row "BOX_TO_BOX Box to box cable, 12 fibres" [ref=f8e441]:
                    - cell [ref=f8e442]:
                      - code [ref=f8e443]: BOX_TO_BOX
                      - text: Box to box cable, 12 fibres
                    - cell "0 m" [ref=f8e444]
                    - cell "0 m" [ref=f8e445]
                    - cell "66.35 m" [ref=f8e446]
                    - cell "-66.35 m" [ref=f8e447]
                  - row "FAT FAT" [ref=f8e448]:
                    - cell [ref=f8e449]:
                      - code [ref=f8e450]: FAT
                      - text: FAT
                    - cell "0" [ref=f8e451]
                    - cell "0" [ref=f8e452]
                    - cell "1" [ref=f8e453]
                    - cell "-1" [ref=f8e454]
                  - row "FDT FDT" [ref=f8e455]:
                    - cell [ref=f8e456]:
                      - code [ref=f8e457]: FDT
                      - text: FDT
                    - cell "0" [ref=f8e458]
                    - cell "0" [ref=f8e459]
                    - cell "1" [ref=f8e460]
                    - cell "-1" [ref=f8e461]
              - form "Record material" [ref=f8e462]:
                - generic [ref=f8e463]: BOQ line
                - combobox "BOQ line" [ref=f8e464]:
                  - option "Choose a line…" [disabled] [selected]
                  - option "BOX_TO_BOX Box to box cable, 12 fibres (m)"
                  - option "FAT FAT (each)"
                  - option "FDT FDT (each)"
                - generic [ref=f8e465]: Movement
                - combobox "Movement" [disabled] [ref=f8e466]:
                  - option "Returned to stores" [selected]
                - generic [ref=f8e467]: Quantity
                - textbox "Quantity" [ref=f8e468]
                - generic [ref=f8e469]: Note (optional)
                - textbox "Note (optional)" [ref=f8e470]
                - button "Record" [disabled] [ref=f8e471]
            - region "Accepted as-built" [ref=f8e472]:
              - heading "As-built accepted" [level=3] [ref=f8e473]
              - paragraph [ref=f8e474]: As-built version 2. Approved design version 1 is preserved.
              - paragraph [ref=f8e475]: "As-built BOQ PRJ-2026-0002-BOQ-0207: submitted. Its approval is managed in Review."
            - region "Promote" [ref=f8e476]:
              - heading "Hand over to the live network" [level=3] [ref=f8e477]
              - alertdialog "Confirm promotion" [ref=f8e483]:
                - paragraph [ref=f8e484]: 3 devices and cables become the network in service, and this design is closed. This can't be undone.
                - generic [ref=f8e485]:
                  - button "Promote" [ref=f8e486] [cursor=pointer]
                  - button "Cancel" [ref=f8e487] [cursor=pointer]
              - alert [ref=f8e488]: Internal server error.
      - navigation "Map tools" [ref=f8e489]:
        - generic [ref=f8e490]:
          - button "Zoom in" [ref=f8e491] [cursor=pointer]
          - button "Zoom out" [ref=f8e493] [cursor=pointer]
        - generic [ref=f8e496]:
          - button "Fit the whole network" [ref=f8e497] [cursor=pointer]
          - button "Go to my location" [ref=f8e505] [cursor=pointer]
          - button "Show capacity rings" [ref=f8e509] [cursor=pointer]
        - generic [ref=f8e514]:
          - button "Basemap" [ref=f8e515] [cursor=pointer]
          - button "Full screen" [ref=f8e518] [cursor=pointer]
      - generic "Map status" [ref=f8e524]:
        - generic [ref=f8e525]: Point at the map for coordinates
        - generic [ref=f8e526]: Zoom 17.0
        - generic "Scale bar 50 m" [ref=f8e527]: 50 m
```

# Test source

```ts
  1   | // Chunks 3.1 (DC-9), 3.2 and 3.3: releasing a construction package, reviewing what the field submits, and a variation. In a design's Deployment panel, "Release construction package…"
  2   | // shows exactly what is released -- the design and version, the approved BOQ, the device/cable count and the BOQ's
  3   | // fingerprint -- and "Release package" makes the package {project}-PKG-000k, which the panel then shows with that BOQ.
  4   | // Real dev stack. Each run releases one small approved design in a dedicated engineering project ("E2E construction
  5   | // packages", found or created once): released designs can't be deleted, so they are kept there, apart from REF data.
  6   | import { expect, test, type APIRequestContext } from '@playwright/test';
  7   | import type { PromoteResult } from '../shared-types';
  8   | import { createHash } from 'node:crypto';
  9   | import { API, apiClient, loginUi, passFinalInspection } from './helpers';
  10  | 
  11  | test.describe.configure({ timeout: 240_000 });
  12  | const PROJECT = 'E2E construction packages';
  13  | const RUN = Date.now().toString(36).toUpperCase();
  14  | 
  15  | async function data<T>(res: Awaited<ReturnType<APIRequestContext['get']>>): Promise<T> {
> 16  |   expect(res.ok(), `${res.url()}: ${res.status()} ${await res.text()}`).toBeTruthy();
      |                                                                         ^ Error: http://localhost:4173/api/v1/designs/45a0d928-0b8d-4f65-b7a5-59cdd67aadf0/promote?package=c213f15e-4282-4f93-90fe-27291cb83e9b: 500 {"success":false,"detail":"Internal server error."}
  17  |   return (await res.json()).data as T;
  18  | }
  19  | 
  20  | async function releasableDesign(api: APIRequestContext): Promise<{ id: string; name: string; projectId: string }> {
  21  |   const projects = await data<{ items: { id: string; name: string }[] }>(await api.get(`${API}/projects`, { params: { category: 'engineering' } }));
  22  |   const projectId = projects.items.find(p => p.name === PROJECT)?.id
  23  |     ?? (await data<{ id: string }>(await api.post(`${API}/projects`, { data: { name: PROJECT, project_type: 'infrastructure' } }))).id;
  24  |   const name = `Release ${RUN}`;
  25  |   const design = await data<{ id: string }>(await api.post(`${API}/projects/${projectId}/designs`, { data: { name } }));
  26  |   const op = (b: Record<string, unknown>) => api.post(`${API}/designs/${design.id}/operations`, { data: b })
  27  |     .then(r => data<{ operation: { asset_id: string } }>(r));
  28  |   const at = (dy: number) => ({ lng: 3.4265, lat: 6.4475 + dy });
  29  |   const fdt = (await op({ op: 'ADD_ASSET', asset_type: 'FDT', ...at(0) })).operation.asset_id;
  30  |   const fat = (await op({ op: 'ADD_ASSET', asset_type: 'FAT', ...at(0.0006) })).operation.asset_id;
  31  |   await op({ op: 'DRAW_CABLE', cable_category: 'BOX_TO_BOX', route: 'straight', fiber_count: 12, from: { asset_id: fdt }, to: { asset_id: fat } });
  32  |   for (const path of ['submit', 'boq/submit']) {
  33  |     const r = await data<{ id: string }>(await api.post(`${API}/designs/${design.id}/${path}`, { data: {} }));
  34  |     for (let i = 0; i < 2; i++) await data(await api.post(`${API}/approvals/${r.id}/decide`, { data: { decision: 'APPROVE' } }));
  35  |   }
  36  |   return { id: design.id, name, projectId };
  37  | }
  38  | 
  39  | test('Release construction package shows exactly what is released, then the package', async ({ page }) => {
  40  |   const api = await apiClient();
  41  |   const design = await releasableDesign(api);
  42  |   const before = await data<{ gate: { can_deploy: boolean; baseline: { boq_number: string; content_hash: string; version_no: number } }; items: number }>(
  43  |     await api.get(`${API}/designs/${design.id}/deployment`));
  44  |   expect(before.gate.can_deploy).toBe(true);
  45  |   const released = before.gate.baseline;
  46  | 
  47  |   await loginUi(page);
  48  |   // A page load fires several design requests at once; on a loaded dev stack the deployment read can queue behind
  49  |   // them for more than the 15 s expect timeout. Wait for that read itself before asserting what the drawer shows.
  50  |   const showDeployment = async (navigate: () => Promise<unknown>) => {
  51  |     const loaded = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/deployment`)
  52  |       && r.request().method() === 'GET' && r.ok(), { timeout: 60_000 });
  53  |     await navigate();
  54  |     await loaded;
  55  |   };
  56  |   const deploymentUrl = `/network?mode=design&design=${design.id}&panel=deployment`;
  57  |   await showDeployment(() => page.goto(deploymentUrl));
  58  |   await page.getByRole('button', { name: 'Release construction package…' }).click();
  59  |   const dialog = page.getByRole('dialog', { name: 'Release construction package' });
  60  |   await expect(dialog).toContainText(`${design.name}, version ${released.version_no}`);
  61  |   await expect(dialog).toContainText(released.boq_number);
  62  |   await expect(dialog).toContainText(released.content_hash.slice(0, 12));
  63  |   await expect(dialog).toContainText(`Devices and cables${before.items}`);
  64  | 
  65  |   await dialog.getByLabel('Note for the field (optional)').fill(`e2e ${RUN}`);
  66  |   const done = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/deploy`) && r.request().method() === 'POST');
  67  |   await dialog.getByRole('button', { name: 'Release package' }).click();
  68  |   expect((await done).status()).toBe(201);
  69  | 
  70  |   const pkg = page.getByLabel('Construction package');
  71  |   await expect(pkg).toContainText(/-PKG-\d{4}/, { timeout: 30_000 });
  72  |   await expect(pkg).toContainText(released.boq_number);
  73  |   const after = await data<{ deployment: { package_number: string; boq_number: string; boq_content_hash: string } }>(
  74  |     await api.get(`${API}/designs/${design.id}/deployment`));
  75  |   expect(after.deployment.boq_number).toBe(released.boq_number);
  76  |   expect(after.deployment.boq_content_hash).toBe(released.content_hash);
  77  |   await expect(pkg).toContainText(after.deployment.package_number);
  78  | 
  79  |   // Chunk 3.2: what the field reports is a submission; nothing changes on the design until it is reviewed
  80  |   type Feature = { geometry: { coordinates: number[] }; properties: { kind: string; id: string; asset_type?: string; name?: string; asset_code?: string } };
  81  |   const features = async () => (await data<{ features: Feature[] }>(await api.get(`${API}/designs/${design.id}/features`))).features;
  82  |   const all = await features();
  83  |   await data(await api.post(`${API}/designs/${design.id}/deployment/progress`, {
  84  |     data: { items: all.map(f => ({ kind: f.properties.kind, id: f.properties.id })), action: 'install' } }));
  85  |   const fat = all.find(f => f.properties.asset_type === 'FAT')!;
  86  |   const sub = (body: Record<string, unknown>) => api.post(`${API}/designs/${design.id}/deployment/submissions`, { data: body })
  87  |     .then(r => data<{ id: string; status: string }>(r));
  88  |   await sub({ kind: 'SUBSTITUTION', target_id: fat.properties.id, payload: { name: `FAT 1:16 ${RUN}`, reason: '1:8 out of stock' } });
  89  |   const [lng, lat] = fat.geometry.coordinates;
  90  |   await sub({ kind: 'ASSET_POSITION', target_id: fat.properties.id, client_op_id: `pos-${RUN}`,
  91  |               payload: { geometry: { type: 'Point', coordinates: [lng + 0.0001, lat] } } });
  92  |   const again = await sub({ kind: 'ASSET_POSITION', target_id: fat.properties.id, client_op_id: `pos-${RUN}`,       // a retried upload
  93  |                             payload: { geometry: { type: 'Point', coordinates: [lng + 0.0001, lat] } } });
  94  |   const fatNow = () => features().then(fs => fs.find(f => f.properties.id === fat.properties.id)!);
  95  |   expect((await fatNow()).properties.name).not.toBe(`FAT 1:16 ${RUN}`);                            // not applied yet
  96  | 
  97  |   await showDeployment(() => page.reload());
  98  |   const review = page.getByRole('region', { name: 'Field submissions' });
  99  |   await expect(review).toContainText('2 to review', { timeout: 30_000 });
  100 |   const substitution = review.getByRole('listitem', { name: /^Substitution/ });
  101 |   // Chunk 3.3: a substitution is a scope change -- it needs an approved variation before it can be accepted
  102 |   await expect(substitution.getByLabel('Variation')).toContainText('Outside tolerance');
  103 |   await expect(substitution.getByRole('button', { name: 'Accept' })).toBeDisabled();
  104 |   await substitution.getByRole('button', { name: 'Raise variation…' }).click();
  105 |   const raise = substitution.getByRole('form', { name: 'Raise variation' });
  106 |   await raise.getByLabel('Why is the change needed?').fill('1:8 unavailable for six weeks');
  107 |   await raise.getByLabel('Cost impact (optional)').fill('4500');
  108 |   await raise.getByLabel('Schedule impact in days (optional)').fill('0');
  109 |   const raised = page.waitForResponse(r => /\/variation$/.test(new URL(r.url()).pathname) && r.request().method() === 'POST');
  110 |   await raise.getByRole('button', { name: 'Raise variation' }).click();
  111 |   expect((await raised).status()).toBe(201);
  112 |   await expect(substitution.getByLabel('Variation')).toContainText('Variation 1 is in review', { timeout: 30_000 });
  113 |   const variationId = (await data<{ id: string; variation: { id: string } | null }[]>(
  114 |     await api.get(`${API}/designs/${design.id}/deployment/submissions`))).find(s => s.variation)!.variation!.id;
  115 |   for (let i = 0; i < 2; i++) await data(await api.post(`${API}/approvals/${variationId}/decide`, { data: { decision: 'APPROVE' } }));
  116 |   await showDeployment(() => page.reload());
```