# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: reference-journey.e2e.ts >> reference journey: live plant reused, reviewed, released, changed in the field, accepted and published once
- Location: e2e\reference-journey.e2e.ts:31:1

# Error details

```
Error: http://localhost:4173/api/v1/designs/2bea813c-e3ff-4b15-9946-b40ea5612feb/promote?package=f64b10be-a806-469b-bb0a-8d13c67e13f5: 500 {"success":false,"detail":"Internal server error."}

expect(received).toBeTruthy()

Received: false
```

# Page snapshot

```yaml
- generic [ref=f13e3]:
  - link "Skip to content" [ref=f13e4] [cursor=pointer]:
    - /url: "#main"
  - complementary "Primary" [ref=f13e5]:
    - link "OpSyn — Command Center" [ref=f13e6] [cursor=pointer]:
      - /url: /dashboard
      - img "Opsyn logo mark" [ref=f13e7]
    - group [ref=f13e17]:
      - generic "Toggle app navigation" [ref=f13e18] [cursor=pointer]
    - generic "Network equipment tools" [ref=f13e21]:
      - button "Splitters" [ref=f13e22] [cursor=pointer]
      - button "Cables" [ref=f13e30] [cursor=pointer]
      - button "Core and active equipment" [ref=f13e37] [cursor=pointer]
      - button "Distribution equipment" [ref=f13e43] [cursor=pointer]
      - button "Civil and support structures" [ref=f13e49] [cursor=pointer]
      - button "Customer premises" [ref=f13e57] [cursor=pointer]
  - banner [ref=f13e63]:
    - navigation "Breadcrumb" [ref=f13e64]:
      - list [ref=f13e65]:
        - listitem [ref=f13e66]:
          - generic [ref=f13e67]: Monitor
        - listitem [ref=f13e68]:
          - text: /
          - generic [ref=f13e69]: Network map
    - button "Search pages and commands (Ctrl K)" [ref=f13e70] [cursor=pointer]:
      - generic [ref=f13e74]: Search
      - generic [aria-hidden] [ref=f13e75]: Ctrl K
    - 'button "Theme: Light" [ref=f13e76] [cursor=pointer]'
    - button "Notifications, 1 unread" [ref=f13e83] [cursor=pointer]:
      - generic [aria-hidden] [ref=f13e87]: "1"
    - 'button "Account: e2e.engineer" [ref=f13e88] [cursor=pointer]':
      - generic [aria-hidden] [ref=f13e89]: E2
      - generic [aria-hidden] [ref=f13e90]:
        - generic [ref=f13e91]: e2e.engineer
        - generic [ref=f13e92]: Admin
  - toolbar "Design tools" [ref=f13e94]:
    - generic [ref=f13e95]:
      - group "Build the design" [ref=f13e96]:
        - button "Auto design" [disabled] [ref=f13e97]
        - button "Manual design" [disabled] [pressed] [ref=f13e102]
      - button "Validate" [ref=f13e112] [cursor=pointer]
      - button "Issues 4" [ref=f13e116] [cursor=pointer]:
        - text: Issues
        - generic [ref=f13e119]: "4"
      - button "BOQ" [ref=f13e120] [cursor=pointer]
      - button "Versions" [ref=f13e124] [cursor=pointer]
      - button "Review" [ref=f13e129] [cursor=pointer]
    - region "Design summary" [ref=f13e133]:
      - generic [ref=f13e134]:
        - generic "0 customers" [ref=f13e135]:
          - term [ref=f13e136]: Homepasses
          - definition [ref=f13e137]: "0"
        - generic [ref=f13e138]:
          - term [ref=f13e139]: FDT
          - definition [ref=f13e140]: "1"
        - generic [ref=f13e141]:
          - term [ref=f13e142]: FAT
          - definition [ref=f13e143]: "1"
        - generic [ref=f13e144]:
          - term [ref=f13e145]: Splitters
          - definition [ref=f13e146]: "0"
        - generic [ref=f13e147]:
          - term [ref=f13e148]: Closures
          - definition [ref=f13e149]: "0"
        - generic [ref=f13e150]:
          - term [ref=f13e151]: Cable
          - definition [ref=f13e152]: 216 m
      - generic [ref=f13e153]:
        - generic [ref=f13e154]:
          - button "5 BOQ lines" [ref=f13e155] [cursor=pointer]:
            - generic [ref=f13e156]: "5"
            - generic [ref=f13e157]: BOQ lines
          - button "0 errors" [ref=f13e158] [cursor=pointer]:
            - generic [ref=f13e159]: "0"
            - generic [ref=f13e160]: errors
          - button "2 warnings" [ref=f13e161] [cursor=pointer]:
            - generic [ref=f13e162]: "2"
            - generic [ref=f13e163]: warnings
        - generic [ref=f13e164]: Not checked yet
  - main [ref=f13e166]:
    - generic [ref=f13e167]:
      - complementary "Design" [ref=f13e168]:
        - generic [ref=f13e169]:
          - generic [ref=f13e170]:
            - link "E2E reference journey" [ref=f13e171] [cursor=pointer]:
              - /url: /projects/0a6d2362-23be-40ba-96b6-ba8bb57ee9fe
            - heading "Reference MWOSM5AO" [level=1] [ref=f13e174]
            - paragraph [ref=f13e175]:
              - button "Version 3" [ref=f13e176] [cursor=pointer]
              - generic [ref=f13e177]: Approved
          - button "Hide design panel" [ref=f13e179] [cursor=pointer]
        - group "Map mode" [ref=f13e183]:
          - button "Network" [ref=f13e184] [cursor=pointer]
          - button "Design" [pressed] [ref=f13e185] [cursor=pointer]
          - button "Deployment" [ref=f13e186] [cursor=pointer]
        - generic [ref=f13e187]:
          - region [ref=f13e188]:
            - generic [ref=f13e189]:
              - heading "Boundary" [level=2] [ref=f13e190]
              - generic [ref=f13e191]: Not set
          - region [ref=f13e192]:
            - generic [ref=f13e193]:
              - heading "Input layers 0" [level=2] [ref=f13e194]:
                - text: Input layers
                - generic [ref=f13e195]: "0"
              - button "Zoom to design" [ref=f13e196] [cursor=pointer]
            - list [ref=f13e197]:
              - listitem [ref=f13e198]:
                - generic [ref=f13e199] [cursor=pointer]:
                  - generic [ref=f13e203]: Roads
                  - generic "0 features" [ref=f13e204]: "0"
                  - checkbox "Show roads on the map" [checked] [ref=f13e205]
              - listitem [ref=f13e206]:
                - generic [ref=f13e207] [cursor=pointer]:
                  - generic [ref=f13e210]: Homepasses
                  - generic "0 features" [ref=f13e211]: "0"
                  - checkbox "Show homepasses on the map" [checked] [ref=f13e212]
              - listitem [ref=f13e213]:
                - generic [ref=f13e214] [cursor=pointer]:
                  - generic [ref=f13e217]: Poles
                  - generic "0 features" [ref=f13e218]: "0"
                  - checkbox "Show poles on the map" [checked] [ref=f13e219]
              - listitem [ref=f13e220]:
                - generic [ref=f13e221] [cursor=pointer]:
                  - generic [ref=f13e224]: Buildings
                  - generic "0 features" [ref=f13e225]: "0"
                  - checkbox "Show buildings on the map" [checked] [ref=f13e226]
              - listitem [ref=f13e227]:
                - generic [ref=f13e228] [cursor=pointer]:
                  - generic [ref=f13e231]: Pickup points
                  - generic "0 features" [ref=f13e232]: "0"
                  - checkbox "Show pickup points on the map" [checked] [ref=f13e233]
              - listitem [ref=f13e234]:
                - generic [ref=f13e235] [cursor=pointer]:
                  - generic [ref=f13e238]: Existing structures
                  - generic "0 features" [ref=f13e239]: "0"
                  - checkbox "Show existing structures on the map" [checked] [ref=f13e240]
              - listitem [ref=f13e241]:
                - generic [ref=f13e242] [cursor=pointer]:
                  - generic [ref=f13e245]: Handholes
                  - generic "0 features" [ref=f13e246]: "0"
                  - checkbox "Show handholes on the map" [checked] [ref=f13e247]
              - listitem [ref=f13e248]:
                - generic [ref=f13e249] [cursor=pointer]:
                  - generic [ref=f13e252]: Manholes
                  - generic "0 features" [ref=f13e253]: "0"
                  - checkbox "Show manholes on the map" [checked] [ref=f13e254]
            - generic [ref=f13e255]: Read only
      - generic [ref=f13e256]:
        - generic [ref=f13e258]:
          - region "Network map" [ref=f13e259]
          - group [ref=f13e260]:
            - generic "Toggle attribution" [ref=f13e261] [cursor=pointer]
            - generic [ref=f13e262]:
              - text: ©
              - link "OpenStreetMap" [ref=f13e263] [cursor=pointer]:
                - /url: https://www.openstreetmap.org/copyright
              - text: contributors
        - generic [ref=f13e265]:
          - generic [ref=f13e266]: Search by
          - combobox "Search by" [ref=f13e267] [cursor=pointer]:
            - option "Code or name" [selected]
            - option "Code"
            - option "Name"
          - combobox "Find an asset" [ref=f13e269]
        - complementary "Deployment" [ref=f13e270]:
          - generic [ref=f13e271]:
            - generic [ref=f13e272]:
              - heading "Deployment" [level=2] [ref=f13e273]
              - paragraph [ref=f13e274]: PRJ-2026-0003-PKG-0088 · As-built accepted, awaiting handover
            - button "Close deployment" [ref=f13e275] [cursor=pointer]
          - generic [ref=f13e279]:
            - region "Construction package" [ref=f13e280]:
              - generic [ref=f13e281]:
                - generic [ref=f13e282]:
                  - term [ref=f13e283]: Package
                  - definition [ref=f13e284]: PRJ-2026-0003-PKG-0088
                - generic [ref=f13e285]:
                  - term [ref=f13e286]: Design version
                  - definition [ref=f13e287]: "2"
                - generic [ref=f13e288]:
                  - term [ref=f13e289]: BOQ
                  - definition [ref=f13e290]: PRJ-2026-0003-BOQ-0251
                - generic [ref=f13e291]:
                  - term [ref=f13e292]: Fingerprint
                  - definition [ref=f13e293]:
                    - code [ref=f13e294]: 4a92dcda3df5
            - region "Progress" [ref=f13e295]:
              - img "Not installed 0, Installed 0, Testing 0, Verified 4" [ref=f13e296]:
                - 'generic "Verified: 4" [ref=f13e297]'
              - list [ref=f13e298]:
                - listitem [ref=f13e299]:
                  - text: Not installed
                  - strong [ref=f13e301]: "0"
                - listitem [ref=f13e302]:
                  - text: Installed
                  - strong [ref=f13e304]: "0"
                - listitem [ref=f13e305]:
                  - text: Testing
                  - strong [ref=f13e307]: "0"
                - listitem [ref=f13e308]:
                  - text: Verified
                  - strong [ref=f13e310]: "4"
              - generic [ref=f13e311]:
                - generic [ref=f13e312]:
                  - term [ref=f13e313]: Installed
                  - definition [ref=f13e314]: 100%
                - generic [ref=f13e315]:
                  - term [ref=f13e316]: Verified
                  - definition [ref=f13e317]: 100%
                - generic [ref=f13e318]:
                  - term [ref=f13e319]: FATs installed
                  - definition [ref=f13e320]: 1 / 1
                - generic [ref=f13e321]:
                  - term [ref=f13e322]: Cable installed
                  - definition [ref=f13e323]:
                    - text: 216 m
                    - generic [ref=f13e324]: / 216 m
              - table "Per FDT" [ref=f13e325]:
                - rowgroup [ref=f13e326]:
                  - row [ref=f13e327]:
                    - columnheader "FDT" [ref=f13e328]
                    - columnheader "FATs installed" [ref=f13e329]
                    - columnheader "Verified" [ref=f13e330]
                - rowgroup [ref=f13e331]:
                  - row [ref=f13e332]:
                    - cell [ref=f13e333]:
                      - code [ref=f13e334]: FDT-0573
                    - cell "1 / 1" [ref=f13e335]
                    - cell "1" [ref=f13e336]
            - region "Tests and evidence" [ref=f13e337]:
              - heading "Tests and evidence" [level=3] [ref=f13e338]
              - paragraph [ref=f13e339]: An item is verified only when each required test has passed with its evidence uploaded, and by someone other than whoever installed it.
              - list [ref=f13e340]:
                - listitem "Tests for FAT-0984" [ref=f13e341]:
                  - paragraph [ref=f13e342]:
                    - strong [ref=f13e343]:
                      - code [ref=f13e344]: FAT-0984
                    - text: · needs OPTICAL_POWER
                  - paragraph [ref=f13e345]: "Ready to verify · verified by override: Inspector override MWOSM5AO"
                  - paragraph [ref=f13e346]: OPTICAL_POWER PASS (1 evidence)
                  - group "Evidence files" [ref=f13e347]:
                    - button "Download evidence.txt" [ref=f13e348] [cursor=pointer]: Download evidence.txt (35 B)
                - listitem "Tests for FDT-0573" [ref=f13e349]:
                  - paragraph [ref=f13e350]:
                    - strong [ref=f13e351]:
                      - code [ref=f13e352]: FDT-0573
                    - text: · needs OPTICAL_POWER
                  - paragraph [ref=f13e353]: "Ready to verify · verified by override: Inspector override MWOSM5AO"
                  - paragraph [ref=f13e354]: OPTICAL_POWER PASS (1 evidence)
                  - group "Evidence files" [ref=f13e355]:
                    - button "Download evidence.txt" [ref=f13e356] [cursor=pointer]: Download evidence.txt (35 B)
                - listitem "Tests for B2B-0376" [ref=f13e357]:
                  - paragraph [ref=f13e358]:
                    - strong [ref=f13e359]:
                      - code [ref=f13e360]: B2B-0376
                    - text: · needs OTDR
                  - paragraph [ref=f13e361]: "Ready to verify · verified by override: Inspector override MWOSM5AO"
                  - paragraph [ref=f13e362]: OTDR PASS (1 evidence)
                  - group "Evidence files" [ref=f13e363]:
                    - button "Download evidence.txt" [ref=f13e364] [cursor=pointer]: Download evidence.txt (35 B)
            - region "Field submissions" [ref=f13e365]:
              - heading "Field submissions" [level=3] [ref=f13e366]
              - paragraph [ref=f13e367]: What the field reports changes the design only when it is accepted.
              - list [ref=f13e368]:
                - listitem "Substitution FAT-0984" [ref=f13e369]:
                  - paragraph [ref=f13e370]:
                    - strong [ref=f13e371]: Substitution
                    - text: ·
                    - code [ref=f13e372]: FAT-0984
                    - text: "— capacity 16 (why: 1:8 out of stock; 1:16 fitted)"
                  - paragraph [ref=f13e373]: Accepted
                  - paragraph [ref=f13e374]: "A change of scope: it needs an approved variation"
                - listitem "Cable route CFD-0256" [ref=f13e375]:
                  - paragraph [ref=f13e376]:
                    - strong [ref=f13e377]: Cable route
                    - text: ·
                    - code [ref=f13e378]: CFD-0256
                    - text: — Where the cable really runs
                  - paragraph [ref=f13e379]: Accepted
                  - paragraph [ref=f13e380]: Length changed by 54.6 m (tolerance 5 m)
            - region "Inspections and defects" [ref=f13e381]:
              - heading "Inspections and defects" [level=3] [ref=f13e382]
              - paragraph [ref=f13e383]: Required inspections are complete. Whoever accepts can't be the one who recorded the inspection.
              - list "Inspections" [ref=f13e384]:
                - listitem "FINAL inspection PASS" [ref=f13e385]:
                  - paragraph [ref=f13e386]:
                    - strong [ref=f13e387]: FINAL
                    - text: · passed · E2E Inspector · 11/20/2026, 10:46:17 AM · 1 evidence
                  - group "Evidence files" [ref=f13e388]:
                    - button "Download inspection.txt" [ref=f13e389] [cursor=pointer]: Download inspection.txt (67 B)
                - listitem "FINAL inspection PASS" [ref=f13e390]:
                  - paragraph [ref=f13e391]:
                    - strong [ref=f13e392]: FINAL
                    - text: · passed · E2E Engineer · 11/20/2026, 10:46:11 AM · 1 evidence
                  - group "Evidence files" [ref=f13e393]:
                    - button "Download final.txt" [ref=f13e394] [cursor=pointer]: Download final.txt (14 B)
              - heading "Defects" [level=4] [ref=f13e395]
              - list "Defects" [ref=f13e396]:
                - 'listitem "Blocking defect: FDT door does not lock (MWOSM5AO)" [ref=f13e397]':
                  - paragraph [ref=f13e398]:
                    - strong [ref=f13e399]: Blocking
                    - text: — FDT door does not lock (MWOSM5AO)
                  - paragraph [ref=f13e400]: "fix verified · raised by E2E Engineer · fix: Hinge and lock replaced (E2E Engineer, 1 evidence) · verified by E2E Inspector"
                  - group "Evidence files" [ref=f13e401]:
                    - button "Download door.txt" [ref=f13e402] [cursor=pointer]: Download door.txt (19 B)
            - region "Quantities against the baseline" [ref=f13e403]:
              - heading "Quantities against the baseline" [level=3] [ref=f13e404]
              - paragraph [ref=f13e405]: Baseline PRJ-2026-0003-BOQ-0251 · accepted as built in PRJ-2026-0003-BOQ-0252 (submitted)
              - table "Quantities by BOQ line" [ref=f13e406]:
                - rowgroup [ref=f13e407]:
                  - row [ref=f13e408]:
                    - columnheader "Item" [ref=f13e409]
                    - columnheader "Baseline" [ref=f13e410]
                    - columnheader "Reported" [ref=f13e411]
                    - columnheader "Verified" [ref=f13e412]
                    - columnheader "Accepted" [ref=f13e413]
                    - columnheader "Difference" [ref=f13e414]
                - rowgroup [ref=f13e415]:
                  - row "BOX_TO_BOX Box to box cable, 12 fibres" [ref=f13e416]:
                    - cell [ref=f13e417]:
                      - code [ref=f13e418]: BOX_TO_BOX
                      - text: Box to box cable, 12 fibres
                    - cell "88.5 m" [ref=f13e419]
                    - cell "88.5 m" [ref=f13e420]
                    - cell "88.5 m" [ref=f13e421]
                    - cell "88.5 m" [ref=f13e422]
                    - cell "0 m" [ref=f13e423]
                  - row "CLOSURE_FDT Closure to FDT cable, 24 fibres" [ref=f13e424]:
                    - cell [ref=f13e425]:
                      - code [ref=f13e426]: CLOSURE_FDT
                      - text: Closure to FDT cable, 24 fibres
                    - cell "73.14 m" [ref=f13e427]
                    - cell "127.74 m" [ref=f13e428]
                    - cell "127.74 m" [ref=f13e429]
                    - cell "127.74 m" [ref=f13e430]
                    - cell "+54.6 m" [ref=f13e431]
                  - row "FAT FAT" [ref=f13e432]:
                    - cell [ref=f13e433]:
                      - code [ref=f13e434]: FAT
                      - text: FAT
                    - cell "1" [ref=f13e435]
                    - cell "1" [ref=f13e436]
                    - cell "1" [ref=f13e437]
                    - cell "1" [ref=f13e438]
                    - cell "0" [ref=f13e439]
                  - row "FDT FDT" [ref=f13e440]:
                    - cell [ref=f13e441]:
                      - code [ref=f13e442]: FDT
                      - text: FDT
                    - cell "1" [ref=f13e443]
                    - cell "1" [ref=f13e444]
                    - cell "1" [ref=f13e445]
                    - cell "1" [ref=f13e446]
                    - cell "0" [ref=f13e447]
                  - row "POLE Pole (reused from the network)" [ref=f13e448]:
                    - cell [ref=f13e449]:
                      - code [ref=f13e450]: POLE
                      - text: Pole (reused from the network)
                    - cell "1" [ref=f13e451]
                    - cell "existing, not built" [ref=f13e452]
            - region "Materials issued and returned" [ref=f13e453]:
              - heading "Materials" [level=3] [ref=f13e454]
              - paragraph [ref=f13e455]: "Unaccounted = issued − returned − installed. Above zero: material out that nobody has accounted for."
              - table "Materials by BOQ line" [ref=f13e456]:
                - rowgroup [ref=f13e457]:
                  - row [ref=f13e458]:
                    - columnheader "Item" [ref=f13e459]
                    - columnheader "Issued" [ref=f13e460]
                    - columnheader "Returned" [ref=f13e461]
                    - columnheader "Installed" [ref=f13e462]
                    - columnheader "Unaccounted" [ref=f13e463]
                - rowgroup [ref=f13e464]:
                  - row "BOX_TO_BOX Box to box cable, 12 fibres" [ref=f13e465]:
                    - cell [ref=f13e466]:
                      - code [ref=f13e467]: BOX_TO_BOX
                      - text: Box to box cable, 12 fibres
                    - cell "0 m" [ref=f13e468]
                    - cell "0 m" [ref=f13e469]
                    - cell "88.5 m" [ref=f13e470]
                    - cell "-88.5 m" [ref=f13e471]
                  - row "CLOSURE_FDT Closure to FDT cable, 24 fibres" [ref=f13e472]:
                    - cell [ref=f13e473]:
                      - code [ref=f13e474]: CLOSURE_FDT
                      - text: Closure to FDT cable, 24 fibres
                    - cell "150 m" [ref=f13e475]
                    - cell "20 m" [ref=f13e476]
                    - cell "127.74 m" [ref=f13e477]
                    - cell "2.26 m" [ref=f13e478]
                  - row "FAT FAT" [ref=f13e479]:
                    - cell [ref=f13e480]:
                      - code [ref=f13e481]: FAT
                      - text: FAT
                    - cell "0" [ref=f13e482]
                    - cell "0" [ref=f13e483]
                    - cell "1" [ref=f13e484]
                    - cell "-1" [ref=f13e485]
                  - row "FDT FDT" [ref=f13e486]:
                    - cell [ref=f13e487]:
                      - code [ref=f13e488]: FDT
                      - text: FDT
                    - cell "0" [ref=f13e489]
                    - cell "0" [ref=f13e490]
                    - cell "1" [ref=f13e491]
                    - cell "-1" [ref=f13e492]
              - form "Record material" [ref=f13e493]:
                - generic [ref=f13e494]: BOQ line
                - combobox "BOQ line" [ref=f13e495]:
                  - option "Choose a line…" [disabled] [selected]
                  - option "BOX_TO_BOX Box to box cable, 12 fibres (m)"
                  - option "CLOSURE_FDT Closure to FDT cable, 24 fibres (m)"
                  - option "FAT FAT (each)"
                  - option "FDT FDT (each)"
                - generic [ref=f13e496]: Movement
                - combobox "Movement" [disabled] [ref=f13e497]:
                  - option "Returned to stores" [selected]
                - generic [ref=f13e498]: Quantity
                - textbox "Quantity" [ref=f13e499]
                - generic [ref=f13e500]: Note (optional)
                - textbox "Note (optional)" [ref=f13e501]
                - button "Record" [disabled] [ref=f13e502]
            - region "Design against as-built" [ref=f13e503]:
              - heading "Design against as-built" [level=3] [ref=f13e504]
              - table [ref=f13e505]:
                - rowgroup [ref=f13e506]:
                  - row [ref=f13e507]:
                    - columnheader "Item" [ref=f13e508]
                    - columnheader "Designed" [ref=f13e509]
                    - columnheader "As built" [ref=f13e510]
                    - columnheader "Difference" [ref=f13e511]
                - rowgroup [ref=f13e512]:
                  - row [ref=f13e513]:
                    - cell [ref=f13e514]:
                      - code [ref=f13e515]: CFD-0256
                    - cell "73 m" [ref=f13e516]
                    - cell "128 m" [ref=f13e517]
                    - cell "+54.6 m (+74.7%)" [ref=f13e518]
            - region "Accepted as-built" [ref=f13e519]:
              - heading "As-built accepted" [level=3] [ref=f13e520]
              - paragraph [ref=f13e521]: As-built version 3. Approved design version 2 is preserved.
              - paragraph [ref=f13e522]: "As-built BOQ PRJ-2026-0003-BOQ-0252: submitted. Its approval is managed in Review."
            - region "Promote" [ref=f13e523]:
              - heading "Hand over to the live network" [level=3] [ref=f13e524]
              - alertdialog "Confirm promotion" [ref=f13e530]:
                - paragraph [ref=f13e531]: 4 devices and cables become the network in service, and this design is closed. This can't be undone.
                - generic [ref=f13e532]:
                  - button "Promote" [ref=f13e533] [cursor=pointer]
                  - button "Cancel" [ref=f13e534] [cursor=pointer]
              - alert [ref=f13e535]: Internal server error.
      - navigation "Map tools" [ref=f13e536]:
        - generic [ref=f13e537]:
          - button "Zoom in" [ref=f13e538] [cursor=pointer]
          - button "Zoom out" [ref=f13e540] [cursor=pointer]
        - generic [ref=f13e543]:
          - button "Fit the whole network" [ref=f13e544] [cursor=pointer]
          - button "Go to my location" [ref=f13e552] [cursor=pointer]
          - button "Show capacity rings" [ref=f13e556] [cursor=pointer]
        - generic [ref=f13e561]:
          - button "Basemap" [ref=f13e562] [cursor=pointer]
          - button "Full screen" [ref=f13e565] [cursor=pointer]
      - generic "Map status" [ref=f13e571]:
        - generic [ref=f13e572]: Point at the map for coordinates
        - generic [ref=f13e573]: Zoom 17.0
        - generic "Scale bar 50 m" [ref=f13e574]: 50 m
```

# Test source

```ts
  1   | // Chunk 3.7: the review plan's reference scenario (§15) as one browser journey on the reference fixture's live plant
  2   | // (scripts/seed_fttx_reference.py: REF-OLT-01 → feeder REF-FDR-01 → closure REF-CLO-01, and the pole REF-POLE-EX1).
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
> 20  |   expect(res.ok(), `${res.url()}: ${res.status()} ${await res.text()}`).toBeTruthy();
      |                                                                         ^ Error: http://localhost:4173/api/v1/designs/2bea813c-e3ff-4b15-9946-b40ea5612feb/promote?package=f64b10be-a806-469b-bb0a-8d13c67e13f5: 500 {"success":false,"detail":"Internal server error."}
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
  103 |     const loaded = page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/designs/${design.id}/deployment`) && r.request().method() === 'GET' && r.ok(), { timeout: 60_000 });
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
```