# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: packages.e2e.ts >> a design is released, accepted and handed over package by package, upstream first
- Location: e2e\packages.e2e.ts:22:1

# Error details

```
Test timeout of 420000ms exceeded.
```

```
Error: page.waitForResponse: Test timeout of 420000ms exceeded.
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
  - toolbar "Design tools" [ref=f1e94]:
    - generic [ref=f1e95]:
      - group "Build the design" [ref=f1e96]:
        - button "Auto design" [disabled] [ref=f1e97]
        - button "Manual design" [disabled] [pressed] [ref=f1e102]
      - button "Validate" [ref=f1e112] [cursor=pointer]
      - button "Issues 6" [ref=f1e116] [cursor=pointer]:
        - text: Issues
        - generic [ref=f1e119]: "6"
      - button "BOQ" [ref=f1e120] [cursor=pointer]
      - button "Versions" [ref=f1e124] [cursor=pointer]
      - button "Review" [ref=f1e129] [cursor=pointer]
    - region "Design summary" [ref=f1e133]:
      - generic [ref=f1e134]:
        - generic "0 customers" [ref=f1e135]:
          - term [ref=f1e136]: Homepasses
          - definition [ref=f1e137]: "0"
        - generic [ref=f1e138]:
          - term [ref=f1e139]: FDT
          - definition [ref=f1e140]: "2"
        - generic [ref=f1e141]:
          - term [ref=f1e142]: FAT
          - definition [ref=f1e143]: "2"
        - generic [ref=f1e144]:
          - term [ref=f1e145]: Splitters
          - definition [ref=f1e146]: "0"
        - generic [ref=f1e147]:
          - term [ref=f1e148]: Closures
          - definition [ref=f1e149]: "0"
        - generic [ref=f1e150]:
          - term [ref=f1e151]: Cable
          - definition [ref=f1e152]: 388 m
      - generic [ref=f1e153]:
        - generic [ref=f1e154]:
          - button "4 BOQ lines" [ref=f1e155] [cursor=pointer]:
            - generic [ref=f1e156]: "4"
            - generic [ref=f1e157]: BOQ lines
          - button "0 errors" [ref=f1e158] [cursor=pointer]:
            - generic [ref=f1e159]: "0"
            - generic [ref=f1e160]: errors
          - button "4 warnings" [ref=f1e161] [cursor=pointer]:
            - generic [ref=f1e162]: "4"
            - generic [ref=f1e163]: warnings
        - generic [ref=f1e164]: Checked 2 minutes ago
  - main [ref=f1e166]:
    - generic [ref=f1e167]:
      - complementary "Design" [ref=f1e168]:
        - generic [ref=f1e169]:
          - generic [ref=f1e170]:
            - link "E2E packages" [ref=f1e171] [cursor=pointer]:
              - /url: /projects/eb41aa99-087f-4654-85fe-378ab033d2fa
            - heading "Packages MWORUZT1" [level=1] [ref=f1e174]
            - paragraph [ref=f1e175]:
              - button "Version 1" [ref=f1e176] [cursor=pointer]
              - generic [ref=f1e177]: Approved
          - button "Hide design panel" [ref=f1e179] [cursor=pointer]
        - group "Map mode" [ref=f1e183]:
          - button "Network" [ref=f1e184] [cursor=pointer]
          - button "Design" [pressed] [ref=f1e185] [cursor=pointer]
          - button "Deployment" [ref=f1e186] [cursor=pointer]
        - generic [ref=f1e187]:
          - region [ref=f1e188]:
            - generic [ref=f1e189]:
              - heading "Boundary" [level=2] [ref=f1e190]
              - generic [ref=f1e191]: Not set
          - region [ref=f1e192]:
            - generic [ref=f1e193]:
              - heading "Input layers 0" [level=2] [ref=f1e194]:
                - text: Input layers
                - generic [ref=f1e195]: "0"
              - button "Zoom to design" [ref=f1e196] [cursor=pointer]
            - list [ref=f1e197]:
              - listitem [ref=f1e198]:
                - generic [ref=f1e199] [cursor=pointer]:
                  - generic [ref=f1e203]: Roads
                  - generic "0 features" [ref=f1e204]: "0"
                  - checkbox "Show roads on the map" [checked] [ref=f1e205]
              - listitem [ref=f1e206]:
                - generic [ref=f1e207] [cursor=pointer]:
                  - generic [ref=f1e210]: Homepasses
                  - generic "0 features" [ref=f1e211]: "0"
                  - checkbox "Show homepasses on the map" [checked] [ref=f1e212]
              - listitem [ref=f1e213]:
                - generic [ref=f1e214] [cursor=pointer]:
                  - generic [ref=f1e217]: Poles
                  - generic "0 features" [ref=f1e218]: "0"
                  - checkbox "Show poles on the map" [checked] [ref=f1e219]
              - listitem [ref=f1e220]:
                - generic [ref=f1e221] [cursor=pointer]:
                  - generic [ref=f1e224]: Buildings
                  - generic "0 features" [ref=f1e225]: "0"
                  - checkbox "Show buildings on the map" [checked] [ref=f1e226]
              - listitem [ref=f1e227]:
                - generic [ref=f1e228] [cursor=pointer]:
                  - generic [ref=f1e231]: Pickup points
                  - generic "0 features" [ref=f1e232]: "0"
                  - checkbox "Show pickup points on the map" [checked] [ref=f1e233]
              - listitem [ref=f1e234]:
                - generic [ref=f1e235] [cursor=pointer]:
                  - generic [ref=f1e238]: Existing structures
                  - generic "0 features" [ref=f1e239]: "0"
                  - checkbox "Show existing structures on the map" [checked] [ref=f1e240]
              - listitem [ref=f1e241]:
                - generic [ref=f1e242] [cursor=pointer]:
                  - generic [ref=f1e245]: Handholes
                  - generic "0 features" [ref=f1e246]: "0"
                  - checkbox "Show handholes on the map" [checked] [ref=f1e247]
              - listitem [ref=f1e248]:
                - generic [ref=f1e249] [cursor=pointer]:
                  - generic [ref=f1e252]: Manholes
                  - generic "0 features" [ref=f1e253]: "0"
                  - checkbox "Show manholes on the map" [checked] [ref=f1e254]
            - generic [ref=f1e255]: Read only
      - generic [ref=f1e256]:
        - generic [ref=f1e258]:
          - region "Network map" [ref=f1e259]
          - group [ref=f1e260]:
            - generic "Toggle attribution" [ref=f1e261] [cursor=pointer]
            - generic [ref=f1e262]:
              - text: ©
              - link "OpenStreetMap" [ref=f1e263] [cursor=pointer]:
                - /url: https://www.openstreetmap.org/copyright
              - text: contributors
        - generic [ref=f1e265]:
          - generic [ref=f1e266]: Search by
          - combobox "Search by" [ref=f1e267] [cursor=pointer]:
            - option "Code or name" [selected]
            - option "Code"
            - option "Name"
          - combobox "Find an asset" [ref=f1e269]
        - complementary "Deployment" [ref=f1e270]:
          - generic [ref=f1e271]:
            - generic [ref=f1e272]:
              - heading "Deployment" [level=2] [ref=f1e273]
              - paragraph [ref=f1e274]: PRJ-2026-0004-PKG-0083 · In construction since 11/20/2026
            - button "Close deployment" [ref=f1e275] [cursor=pointer]
          - generic [ref=f1e279]:
            - region "More to release" [ref=f1e280]:
              - paragraph [ref=f1e281]: 6 devices and cables of this design are not released yet.
              - dialog "Release construction package" [ref=f1e282]:
                - heading "Release construction package" [level=3] [ref=f1e283]
                - group "What goes into this package" [ref=f1e284]:
                  - generic [ref=f1e286]:
                    - radio "Everything not released yet (6 devices and cables)" [ref=f1e287]
                    - text: Everything not released yet (6 devices and cables)
                  - generic [ref=f1e288]:
                    - radio "FDT-0565 area — 2 devices, 1 cable" [checked] [ref=f1e289]
                    - text: FDT-0565 area — 2 devices, 1 cable
                  - generic [ref=f1e290]:
                    - radio "FDT-0566 area — 2 devices, 1 cable" [ref=f1e291]
                    - text: FDT-0566 area — 2 devices, 1 cable
                  - generic [ref=f1e292]: Package name
                  - textbox "Package name" [ref=f1e293]: FDT-0565 area
                  - group [ref=f1e294]:
                    - generic "Adjust its items (3 of 3)" [ref=f1e295] [cursor=pointer]
                - generic [ref=f1e296]:
                  - generic [ref=f1e297]:
                    - term [ref=f1e298]: Design
                    - definition [ref=f1e299]: Packages MWORUZT1, version 1
                  - generic [ref=f1e300]:
                    - term [ref=f1e301]: BOQ
                    - definition [ref=f1e302]: PRJ-2026-0004-BOQ-0127
                  - generic [ref=f1e303]:
                    - term [ref=f1e304]: Devices and cables
                    - definition [ref=f1e305]: "3"
                  - generic [ref=f1e306]:
                    - term [ref=f1e307]: Fingerprint
                    - definition [ref=f1e308]:
                      - code [ref=f1e309]: 4530ad863608
                - generic [ref=f1e310]: Note for the field (optional)
                - textbox "Note for the field (optional)" [ref=f1e311]
                - generic [ref=f1e312]:
                  - button "Release package" [ref=f1e313] [cursor=pointer]
                  - button "Cancel" [ref=f1e319] [cursor=pointer]
                - alert [ref=f1e320]: timeout of 30000ms exceeded
            - region "Construction package" [ref=f1e321]:
              - generic [ref=f1e322]:
                - generic [ref=f1e323]:
                  - term [ref=f1e324]: Package
                  - definition [ref=f1e325]: PRJ-2026-0004-PKG-0083
                - generic [ref=f1e326]:
                  - term [ref=f1e327]: Design version
                  - definition [ref=f1e328]: "1"
                - generic [ref=f1e329]:
                  - term [ref=f1e330]: BOQ
                  - definition [ref=f1e331]: PRJ-2026-0004-BOQ-0127
                - generic [ref=f1e332]:
                  - term [ref=f1e333]: Fingerprint
                  - definition [ref=f1e334]:
                    - code [ref=f1e335]: 4530ad863608
            - region "Progress" [ref=f1e336]:
              - img "Not installed 2, Installed 0, Testing 0, Verified 0" [ref=f1e337]:
                - 'generic "Not installed: 2" [ref=f1e338]'
              - list [ref=f1e339]:
                - listitem [ref=f1e340]:
                  - text: Not installed
                  - strong [ref=f1e342]: "2"
                - listitem [ref=f1e343]:
                  - text: Installed
                  - strong [ref=f1e345]: "0"
                - listitem [ref=f1e346]:
                  - text: Testing
                  - strong [ref=f1e348]: "0"
                - listitem [ref=f1e349]:
                  - text: Verified
                  - strong [ref=f1e351]: "0"
              - generic [ref=f1e352]:
                - generic [ref=f1e353]:
                  - term [ref=f1e354]: Installed
                  - definition [ref=f1e355]: 0%
                - generic [ref=f1e356]:
                  - term [ref=f1e357]: Verified
                  - definition [ref=f1e358]: 0%
                - generic [ref=f1e359]:
                  - term [ref=f1e360]: FATs installed
                  - definition [ref=f1e361]: 0 / 0
                - generic [ref=f1e362]:
                  - term [ref=f1e363]: Cable installed
                  - definition [ref=f1e364]:
                    - text: 0 m
                    - generic [ref=f1e365]: / 278 m
            - region "Field updates" [ref=f1e366]:
              - heading "Field updates 0 chosen" [level=3] [ref=f1e367]:
                - text: Field updates
                - generic [ref=f1e373]: 0 chosen
              - radiogroup "Show" [ref=f1e374]:
                - radio "All 8" [checked] [ref=f1e375] [cursor=pointer]
                - radio "Not installed 2" [ref=f1e376] [cursor=pointer]
                - radio "Installed 0" [ref=f1e377] [cursor=pointer]
                - radio "Testing 0" [ref=f1e378] [cursor=pointer]
                - radio "Verified 0" [ref=f1e379] [cursor=pointer]
              - table [ref=f1e381]:
                - rowgroup [ref=f1e382]:
                  - row [ref=f1e383]:
                    - columnheader [ref=f1e384]:
                      - checkbox "Choose all shown" [ref=f1e385]
                    - columnheader "Code" [ref=f1e386]
                    - columnheader "State" [ref=f1e387]
                    - columnheader "As-built" [ref=f1e388]
                - rowgroup [ref=f1e390]:
                  - row [ref=f1e391]:
                    - cell [ref=f1e392]:
                      - checkbox "Choose FAT-0974" [ref=f1e393]
                    - cell "FAT-0974 fat" [ref=f1e394]:
                      - code [ref=f1e395]: FAT-0974
                      - generic [ref=f1e396]: fat
                    - cell "approved" [ref=f1e397]
                    - cell [ref=f1e399]:
                      - button "As-built" [ref=f1e400] [cursor=pointer]
                  - row [ref=f1e404]:
                    - cell [ref=f1e405]:
                      - checkbox "Choose FAT-0975" [ref=f1e406]
                    - cell "FAT-0975 fat" [ref=f1e407]:
                      - code [ref=f1e408]: FAT-0975
                      - generic [ref=f1e409]: fat
                    - cell "approved" [ref=f1e410]
                    - cell [ref=f1e412]:
                      - button "As-built" [ref=f1e413] [cursor=pointer]
                  - row [ref=f1e417]:
                    - cell [ref=f1e418]:
                      - checkbox "Choose FDT-0565" [ref=f1e419]
                    - cell "FDT-0565 fdt" [ref=f1e420]:
                      - code [ref=f1e421]: FDT-0565
                      - generic [ref=f1e422]: fdt
                    - cell "approved" [ref=f1e423]
                    - cell [ref=f1e425]:
                      - button "As-built" [ref=f1e426] [cursor=pointer]
                  - row [ref=f1e430]:
                    - cell [ref=f1e431]:
                      - checkbox "Choose FDT-0566" [ref=f1e432]
                    - cell "FDT-0566 fdt" [ref=f1e433]:
                      - code [ref=f1e434]: FDT-0566
                      - generic [ref=f1e435]: fdt
                    - cell "approved" [ref=f1e436]
                    - cell [ref=f1e438]:
                      - button "As-built" [ref=f1e439] [cursor=pointer]
                  - row [ref=f1e443]:
                    - cell [ref=f1e444]:
                      - checkbox "Choose B2B-0369" [ref=f1e445]
                    - cell "B2B-0369 box to box" [ref=f1e446]:
                      - code [ref=f1e447]: B2B-0369
                      - generic [ref=f1e448]: box to box
                    - cell "approved" [ref=f1e449]
                    - cell [ref=f1e451]:
                      - button "As-built" [ref=f1e452] [cursor=pointer]
                  - row [ref=f1e457]:
                    - cell [ref=f1e458]:
                      - checkbox "Choose B2B-0370" [ref=f1e459]
                    - cell "B2B-0370 box to box" [ref=f1e460]:
                      - code [ref=f1e461]: B2B-0370
                      - generic [ref=f1e462]: box to box
                    - cell "approved" [ref=f1e463]
                    - cell [ref=f1e465]:
                      - button "As-built" [ref=f1e466] [cursor=pointer]
                  - row [ref=f1e471]:
                    - cell [ref=f1e472]:
                      - checkbox "Choose CFD-0250" [ref=f1e473]
                    - cell "CFD-0250 closure fdt" [ref=f1e474]:
                      - code [ref=f1e475]: CFD-0250
                      - generic [ref=f1e476]: closure fdt
                    - cell "Not installed" [ref=f1e477]
                    - cell [ref=f1e479]
                  - row [ref=f1e480]:
                    - cell [ref=f1e481]:
                      - checkbox "Choose CFD-0251" [ref=f1e482]
                    - cell "CFD-0251 closure fdt" [ref=f1e483]:
                      - code [ref=f1e484]: CFD-0251
                      - generic [ref=f1e485]: closure fdt
                    - cell "Not installed" [ref=f1e486]
                    - cell [ref=f1e488]
              - generic [ref=f1e489]:
                - generic [ref=f1e490]: Mark as
                - button "Installed" [disabled] [ref=f1e491]
                - button "Testing" [disabled] [ref=f1e492]
                - button "Verified" [disabled] [ref=f1e493]
                - button "Failed test…" [disabled] [ref=f1e494]
                - generic [ref=f1e495]: Verify override reason (administrators verifying their own installation)
                - textbox "Verify override reason (administrators verifying their own installation)" [ref=f1e496]
            - region "Inspections and defects" [ref=f1e497]:
              - heading "Inspections and defects" [level=3] [ref=f1e498]
              - paragraph [ref=f1e499]: "Still needed: no FINAL inspection. Whoever accepts can't be the one who recorded the inspection."
              - form "Record an inspection" [ref=f1e500]:
                - generic [ref=f1e501]: Inspection
                - combobox "Inspection" [ref=f1e502]:
                  - option "FINAL" [selected]
                - generic [ref=f1e503]: Result
                - combobox "Result" [ref=f1e504]:
                  - option "Pass" [selected]
                  - option "Fail"
                - generic [ref=f1e505]: Note (optional)
                - textbox "Note (optional)" [ref=f1e506]
                - generic [ref=f1e507]: Evidence (photo or report)
                - button "Evidence (photo or report)" [ref=f1e508]
                - button "Record inspection" [ref=f1e509] [cursor=pointer]
              - heading "Defects" [level=4] [ref=f1e510]
              - paragraph [ref=f1e511]: No defects recorded.
              - list "Defects"
              - button "Raise a defect…" [ref=f1e512] [cursor=pointer]
            - region "Quantities against the baseline" [ref=f1e513]:
              - heading "Quantities against the baseline" [level=3] [ref=f1e514]
              - paragraph [ref=f1e515]: Baseline PRJ-2026-0004-BOQ-0127 · accepted quantities appear when the as-built is accepted
              - table "Quantities by BOQ line" [ref=f1e516]:
                - rowgroup [ref=f1e517]:
                  - row [ref=f1e518]:
                    - columnheader "Item" [ref=f1e519]
                    - columnheader "Baseline" [ref=f1e520]
                    - columnheader "Reported" [ref=f1e521]
                    - columnheader "Verified" [ref=f1e522]
                    - columnheader "Accepted" [ref=f1e523]
                    - columnheader "Difference" [ref=f1e524]
                - rowgroup [ref=f1e525]:
                  - row "CLOSURE_FDT Closure to FDT cable, 24 fibres" [ref=f1e526]:
                    - cell [ref=f1e527]:
                      - code [ref=f1e528]: CLOSURE_FDT
                      - text: Closure to FDT cable, 24 fibres
                    - cell "277.46 m" [ref=f1e529]
                    - cell "0 m" [ref=f1e530]
                    - cell "0 m" [ref=f1e531]
                    - cell "—" [ref=f1e532]
                    - cell "—" [ref=f1e533]
            - region "Materials issued and returned" [ref=f1e534]:
              - heading "Materials" [level=3] [ref=f1e535]
              - paragraph [ref=f1e536]: "Unaccounted = issued − returned − installed. Above zero: material out that nobody has accounted for."
              - table "Materials by BOQ line" [ref=f1e537]:
                - rowgroup [ref=f1e538]:
                  - row [ref=f1e539]:
                    - columnheader "Item" [ref=f1e540]
                    - columnheader "Issued" [ref=f1e541]
                    - columnheader "Returned" [ref=f1e542]
                    - columnheader "Installed" [ref=f1e543]
                    - columnheader "Unaccounted" [ref=f1e544]
                - rowgroup [ref=f1e545]:
                  - row "CLOSURE_FDT Closure to FDT cable, 24 fibres" [ref=f1e546]:
                    - cell [ref=f1e547]:
                      - code [ref=f1e548]: CLOSURE_FDT
                      - text: Closure to FDT cable, 24 fibres
                    - cell "0 m" [ref=f1e549]
                    - cell "0 m" [ref=f1e550]
                    - cell "0 m" [ref=f1e551]
                    - cell "0 m" [ref=f1e552]
              - form "Record material" [ref=f1e553]:
                - generic [ref=f1e554]: BOQ line
                - combobox "BOQ line" [ref=f1e555]:
                  - option "Choose a line…" [disabled] [selected]
                  - option "CLOSURE_FDT Closure to FDT cable, 24 fibres (m)"
                - generic [ref=f1e556]: Movement
                - combobox "Movement" [ref=f1e557]:
                  - option "Issued from stores" [selected]
                  - option "Returned to stores"
                - generic [ref=f1e558]: Quantity
                - textbox "Quantity" [ref=f1e559]
                - generic [ref=f1e560]: Note (optional)
                - textbox "Note (optional)" [ref=f1e561]
                - button "Record" [disabled] [ref=f1e562]
            - region "As-built acceptance" [ref=f1e563]:
              - heading "Accept the as-built" [level=3] [ref=f1e564]
              - paragraph [ref=f1e565]: 2 still to verify. All items must be verified and all field submissions and variations reviewed.
      - navigation "Map tools" [ref=f1e566]:
        - generic [ref=f1e567]:
          - button "Zoom in" [ref=f1e568] [cursor=pointer]
          - button "Zoom out" [ref=f1e570] [cursor=pointer]
        - generic [ref=f1e573]:
          - button "Fit the whole network" [ref=f1e574] [cursor=pointer]
          - button "Go to my location" [ref=f1e582] [cursor=pointer]
          - button "Show capacity rings" [ref=f1e586] [cursor=pointer]
        - generic [ref=f1e591]:
          - button "Basemap" [ref=f1e592] [cursor=pointer]
          - button "Full screen" [ref=f1e595] [cursor=pointer]
      - generic "Map status" [ref=f1e601]:
        - generic [ref=f1e602]: Point at the map for coordinates
        - generic [ref=f1e603]: Zoom 17.0
        - generic "Scale bar 50 m" [ref=f1e604]: 50 m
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
  18  |   expect(res.ok(), `${res.url()}: ${res.status()} ${await res.text()}`).toBeTruthy();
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
> 59  |     const done = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/deploy`) && r.request().method() === 'POST');
      |                       ^ Error: page.waitForResponse: Test timeout of 420000ms exceeded.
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
  119 |     await list.getByRole('button', { name: pkg.package_number }).click();
  120 |     await handover.getByRole('button', { name: 'Promote to the live network…' }).click({ timeout: 30_000 });
  121 |     const confirm = page.getByRole('alertdialog', { name: 'Confirm promotion' });
  122 |     await expect(confirm).toContainText(`Only ${pkg.package_number} goes live; the rest of the design carries on`);
  123 |     const published = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/promote`) && r.request().method() === 'POST');
  124 |     await confirm.getByRole('button', { name: 'Promote', exact: true }).click();
  125 |     return data<PromoteResult>(await published);
  126 |   };
  127 |   const first = await promoteInUi(feeder);
  128 |   expect(first.handover!.id_map.filter(m => m.kind === 'cable')).toHaveLength(2);
  129 |   expect(first.design_status).toBe('APPROVED');                                    // the design is not finished
  130 |   const second = await promoteInUi(areaPkg);
  131 |   expect(second.handover!.id_map.filter(m => m.kind === 'asset').map(m => m.operational_id).sort()).toEqual([area[0].fdt, area[0].fat].sort());
  132 | 
  133 |   // ── Persisted: only those two packages are live; the second FDT area is untouched and still to release
  134 |   await show(() => page.reload());
  135 |   await expect(list.getByRole('listitem', { name: `Package ${feeder.package_number}` })).toContainText('in service', { timeout: 30_000 });
  136 |   await expect(list.getByRole('listitem', { name: `Package ${areaPkg.package_number}` })).toContainText('in service');
  137 |   await expect(page.getByRole('region', { name: 'More to release' })).toContainText('3 devices and cables of this design are not released yet.');
  138 |   const live = async (id: string) => (await api.get(`${API}/network/assets/${id}`)).status();
  139 |   expect([await live(area[0].fdt), await live(area[0].fat)]).toEqual([200, 200]);
  140 |   const after = await progress();
  141 |   expect(after.packages!.map(x => x.status)).toEqual(['PROMOTED', 'PROMOTED']);
  142 |   expect(after.release).toMatchObject({ can_release: true, unreleased: 3 });
  143 |   expect((await data<{ status: string }>(await api.get(base))).status).toBe('APPROVED');
  144 |   const trace = await data<{ reached_root: boolean; path_ids: string[] }>(await api.get(`${API}/network/assets/${area[0].fat}/trace`, { params: { direction: 'upstream' } }));
  145 |   expect(trace.reached_root).toBe(true);
  146 |   expect(trace.path_ids).toContain(closure);
  147 |   await page.screenshot({ path: 'e2e/.artifacts/packages.png', fullPage: true });
  148 | });
  149 | 
```