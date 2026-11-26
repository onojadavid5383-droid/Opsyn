# Field Collection & As-Built — End-to-End Checklist (Phase 11)

Run against the SlimTech Fibre ODK Central (project 1, agreed Nov 25, 2026) with ODK Collect on one phone, once for the **CSV** list and once for the **Entities** list. Use a test design and name everything `E2E-…` so it can be removed afterwards.

Before starting: the Central tunnel in `.env.collection.local/operator.json` (`origin`, `allowed_origins`) must point at a live URL, the backend must run the `feat/field-asbuilt` branch with migration 0143, and the test collector needs an active ODK App User (Collector setup page).

## 1. Set up

1. Release a small test design as a package: one FDT, a wing of 1:9 → 1:9 → 1:8, one extra FAT on a second wing, one pole.
2. Check: every box has a street (deployment drawer → Field capture page shows no "street without a name", or only expected ones).
3. Assign the package to a test team (or the test collector). Check: the collector's **My field packages** lists it.
4. Publish the capture form with the list source under test. Check: Central shows the form at the reported version, with `streets.csv` (and `items.csv` for CSV, or the `opsyn_items_…` dataset for Entities); the collector has access to it.
5. Publish again without changes. Check: "Unchanged", same version on Central.

## 2. Capture in ODK Collect

On the phone, get blank forms, open the package's form:

| # | Street → action → item | Answers | Expect in Opsyn after "Read new ODK submissions" |
| --- | --- | --- | --- |
| a | FDT | Installed yes, field ID, GPS at the FDT | INSTALLED, distance under 7 m |
| b | First 1:9 | Installed yes, GPS 3 m away | INSTALLED |
| c | The 1:8 | Installed yes, GPS 20+ m further out | ADJUSTED |
| d | Second-wing FAT | Installed **no** | NOT_INSTALLED, form ends after "Installed?"; flag "cables … not installed" |
| e | Add new item | Type FAT, field ID, GPS between the second 1:9 and the moved 1:8, linked box = second 1:9 | ADDED |
| f | Pole | Not captured yet | — |

Checks in Collect: the item list is filtered by street; a borrowed item shows "from <street>"; "Installed? no" skips the rest; the field ID refuses spaces; an already-captured item asks for a recapture reason (Entities: after a sync, a teammate's phone shows it captured).

## 3. Review

1. Open **Review captures** for the package. Check every row's status and flags match the table.
2. Accept a–e (as another person than the collector). Move one point on the map with a reason; check the status is worked out again and the original point stays.
3. Capture the pole from a second phone/collector in another team; check the conflict is listed, pick one, the other is rejected.
4. Approve a reroute on (b).

## 4. Approval and BOQ

1. Install, test and verify the built items as today; record the final inspection by someone else.
2. **Submit as-built design** → approve. Check: the new 1:9 sits between the second 1:9 and the 1:8 with two new cables, the old cable retired; the 1:8 is at its captured point and its cable follows; (b)'s cables rerouted; the second-wing FAT left out; package accepted; points locked.
3. As-built BOQ panel: proposed / as-built / difference; the not-installed FAT and the added 1:9 named.
4. Approve the BOQ. Revoke it with a reason, submit it again. Revoke the design: its BOQ is revoked too, the package is back in review; approve again.

## 5. Reassignment

1. End the team's assignment with a reason. Check: in-app notice and email to each member; Central access still open.
2. Send a capture captured before the reassignment and one after (phone clock forward). Check: both flagged "submitted after reassignment", the second also "captured after reassignment".
3. After 48 hours (or by setting `grace_until` in a test database): the sweep marks it expired, the collectors are told; a new submission is refused; **POST /field-collection/grace/close** removes Central access (check the App User no longer sees the form).

## 6. Progress

Team lead opens **Field progress**: the package's captured / proposed per street matches the review page.

## 7. Clean up

Delete the `E2E-…` forms and the `opsyn_items_…` dataset on Central; remove the test design in Opsyn.
