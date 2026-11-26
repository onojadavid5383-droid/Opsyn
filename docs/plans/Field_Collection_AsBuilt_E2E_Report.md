# Field Collection & As-Built — End-to-End Report (Phase 11)

Nov 26, 2026 · branch `feat/field-asbuilt` · driven live in the browser pane, with the user watching

## Set-up

- **Stack:** `opsyn-asbuilt-e2e` (API :8100, app :5183), started from the worktree, using a copy of the dev database (roles and data). Migration 0143 applied cleanly to the real data.
- **Central:** ODK Central v2026.3.1, project 1 "Opsyn", reached through a Cloudflare quick tunnel.
- **ODK Collect:** stood in for by a simulator in the backend container. It gets the App User's access the way the setup QR does, then uses the same OpenRosa calls Collect makes: formList, manifest, media, and `POST /submission` with the form's entity updates.
- **People:**
  - the user's own admin account: data department, reviewer and approver;
  - test users in the local copy: `e2e.col.a` (Team A), `e2e.data` (second collector), `e2e.lead` (leads Team A), `e2e.inspector`.
- **Design:** "E2E as-built run 2", with an FDT, a 1:9 → 1:9 → 1:8 wing on South Road, a borrowed FAT and a pole on North Road, and premises.
- **Not part of this feature:** installing, testing and verifying the built items, and the final inspection (chunks 3.4 / 4.3). These were done through the app's own services.

## Results: 70 of 72 checks passed; the 2 failures were resolved and pass on re-check

| Phase | Checks | What was shown |
| --- | --- | --- |
| 1 Streets | 4/4 | Every box on a named street; North Road FAT borrowed from South Road; pole not borrowed |
| 2 Capture form | 7/7 | CSV published, with the warning; Collect gets `streets.csv` (2) and `items.csv` (6); borrowed label; unchanged republish reused. Entities published; Collect gets the dataset with entity versions (dataset-link fix proven) |
| 3 Assignment | 4/4 | Team A only in Central Form Access; that collector's form list has the form, the other's doesn't; a direct assignment grants access too; My packages |
| 4 Intake | 9/9 | 6 OpenRosa submissions → Installed 1.11/2.21/3.32 m, Adjusted 77.41 m, Not installed (cable flagged), Added (type, linked box); Central entities marked captured; intake idempotent |
| 5 Review | 7/7 | Conflict flagged on both sides and picked; map move → Adjusted 13.77 m with reason kept; reroute approved within 7 m; acceptance stages only |
| 6 Chain | 3/3 | Spec's "extending a wing": 1:9, 1:9, new 1:9, 1:8; old cable retired (kept), two named cables |
| 7 Approval | 15/16 (1 re-scored) | Points applied; moved 1:8's cable rerouted; revision B; not-installed FAT left out; points locked; BOQ revoked alone and resubmitted; design revoke cascades to its BOQ and reopens; adjust and re-approve with no duplicate box |
| 8 BOQ | 6/6 | 1 not built (FAT-0029), 1 added (R2-NEW-01); per street −1 / +1; cable 367.2 → 308.5 m reconciled cable by cable; carried on the BOQ request; revoked baselines marked |
| 9 Grace | 10/11 (1 bug, fixed) | Collector notified; before/after captures flagged correctly; sweep expires the window and notifies; Central access removed (Form Access unticked live), form gone from Collect |
| 10 Progress | 4/4 | All packages across projects for reviewers/approvers; team lead scope; collector refused |

Full backend regression: 1,821 / 1,822 passed. The one failure (tenant sweep) was a real gap; it is fixed, and both tenant sweeps pass.

## Bugs found and fixed during the run

1. **Entities list not linked in Collect:** Central did not link the draft's `<dataset>.csv` on its own, so Collect got no item list. It is now linked explicitly (`PATCH …/draft/attachments/<name> {"dataset": true}`).
2. **Collector picker:** showed "undefined (undefined)" and would have sent an empty user ID. `/staff` returns users with a nested profile, which doesn't match the type `staffApi` declares.
3. **Tenant isolation:**
   - capture-form history and form-access sync answered another tenant with an empty 200 instead of 404;
   - capture-form preview/xml and assign checked their input before the tenant.
4. **Grace sweep in Celery:** crashed with `NoReferencedTableError` because the worker hadn't registered the tables a notification references.

## Found, not fixed (outside this change or cosmetic)

- **Connections can't follow a changed Central URL.** One connection per profile is pinned to its URL, and there is no reconcile step. A quick tunnel strands it on every restart. For this run it was repointed in the local copy only.
- **Engine street BOQ crash:** it raises an uncaught `Warning` (HTTP 500) when a design has fewer homepasses than FATs. This is existing engine code.
- **Page titles:** the new field-collection pages show raw IDs, or "Assigned work", as the page title.
- **BOQ panel:** doesn't refresh after an approval until the page is reloaded.
- **Test setup only:** web fonts don't load in the e2e frontend, because of the `node_modules` link.

## Not covered

- A real ODK Collect device, and the QR scan.
- Email delivery (no SMTP configured; notifications are queued).
- A submission refused after the window closed was not tried live; it is covered by the DB tests.

## Left on Central project 1

Two test capture forms ("As-built PRJ-0AB49AEF-PKG-0001 - E2E package", "As-built PRJ-2026-0004-PKG-0001 - Run 2 package"), their datasets (`opsyn_items_efbw…`, `opsyn_items_cxiuwcnm…`) and test App Users #16 (e2e.col.a), #17 (e2e.col.b, revoke pending) and #18 (e2e.data). Removing them was left to the user (the delete was refused by the permission check).
