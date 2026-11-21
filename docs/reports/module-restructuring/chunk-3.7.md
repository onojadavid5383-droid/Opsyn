# Chunk 3.7: Reference journey end to end

Status: complete and verified. Date: 2026-11-11. Migration: 0127 (head inspected at 0126).

## Acceptance criteria (ledger)

Saved Playwright plus DB journey of review plan §15 on the reference fixture, including the negative cases.

## What was built

**DB journey** `backend/tests/integration/test_reference_scenario_db.py`: one rolled-back PostGIS transaction on the
reference fixture (`scripts/seed_fttx_reference.py`), one test per §15 step, negatives where they arise. Each refusal
runs in its own savepoint, so a refused action can neither abort the journey nor leave partial writes behind.

| §15 step | How it is proved |
|---|---|
| 1 Project, survey context, existing pole referenced | Survey inputs (roads, premises) and boundary; tenant B's pole (same code, same place) can't be referenced (404) |
| 2 Generate, manual adjustment, same validation | Engine run as the Celery task body; the live pole comes back as REUSE, not copied; the engine's dangling pickup feeder is replaced by a feeder from the LIVE closure, then rerouted by hand (`EDIT_CABLE_GEOM`); the shared validation reports 0 errors before and after |
| 3 Revision A and BOQ, independent quantities | Every cable category's approved BOQ metres equal the haversine length computed in the test (≤ 0.3 %, sphere vs geodesic); the reused pole is `purchase: false` |
| 4 Release against those approvals | The package records version A and the approved baseline; a stale BOQ or version is refused (409) |
| 5 Field route change + substitution | Feeder installed ~45 m further round (beyond max(5 m, 5 %)); FAT fitted with a 1:16 splitter; both need a variation |
| 6 Acceptance blocked | Refused while unverified, while submissions await review, while variations are in review; unauthorised user 403; evidence declared but not uploaded refuses verification ("has no complete evidence"); handover refused before acceptance |
| 7 Revision B accepted, A preserved | B frozen with parent A; A's snapshot byte-identical |
| 8 Publish once, repeat | Injected mid-publication failure leaves no live rows, no batch, package still ACCEPTED; then one batch, one event, live rows = released rows, no duplicate codes; the repeat returns the identical result; every built row is in the identity map and the REUSE maps to the live pole |
| 9 Pole identity, traceable path | The only live pole at that spot is the original id; the new FAT traces through the generated closure and the live closure to the live OLT; the substitution (capacity 16) went live; tenant B (via `opsyn_app` + RLS) sees neither the batch nor the FAT |
| 10 Baseline vs installed | The as-built child BOQ is bound to revision B; feeder baseline = designed haversine length, as-built line = installed haversine length (`installed_length` rule); every other cable line unchanged. Material issue/return is **chunk 4.2** (skipped test naming it: "where supported") |
| 11 Maintenance change, history | Two maintenance projects propose changing the same live FAT; the first publishes (MODIFY, operational id = the FAT; origin stays the construction design; both batches reference it, in order); the second is refused 409 "changed in the live network" and the FAT keeps the first change |

Negative cases from §15: stale design approval (step 3), incompatible BOQ revision (4), unauthorised acceptance (6),
cross-tenant reference (1, 9), invalid connection (2: a drop from the OLT into an FDT is refused or flagged by the shared
validation), occupied capacity (2: a proposed OLT capacity below what is used is refused, 422), conflicting concurrent
asset update (11; the committed two-connection race stays in `test_handover_batch_db.py`), incomplete attachment upload
(6), interrupted publication (8). Port-level allocation is chunk 5.4.

**Browser journey** `frontend/e2e/reference-journey.e2e.ts` on the dev stack's reference plant (REF-OLT-01 → REF-FDR-01 →
REF-CLO-01, REF-POLE-EX1): a design fed from the live closure that reuses the live pole; in the UI: check the design
(shared validation) and submit, submit the BOQ, reopen (BOQ revision 1 shows **withdrawn** after reload), approve again
(BOQ revision 2 approved), release with the baseline shown, raise **two variations in review at once**, acceptance shown
blocked ("still to verify") and refused by the API (409), accept both submissions, accept as built, publish, reload
shows the batch; the repeat returns the same result; the live pole keeps its id; the FAT traces to the live OLT; the
substitution is live. Screenshot reviewed: `frontend/e2e/.artifacts/reference-journey.png`.

## Fixed (found by the journey)

1. **Reopening a design left its BOQ request stuck (pre-existing, chunk 1.2/2.x).** `approval.reopen()` moved the design to a
   new version but left a pending BOQ request for the old one. That request can never be decided (stale version), yet it
   held the design's one-pending-BOQ slot: the next approved version's BOQ submission failed on
   `uq_approval_requests_pending` with a raw 500, and only the original submitter could withdraw it. Now reopening
   withdraws those requests as superseded (same statuses, baseline status and audit as a withdrawal, with the reason);
   the stale-version check in `decide()` stays as a guard. `test_approval_concurrency_db.py` updated: it asserted the
   old behaviour (request left PENDING); it now asserts WITHDRAWN plus a successful resubmission. Red on the old code
   (`reopen-withdraw-red.txt`), green after (`reopen-withdraw-green.txt`, 10 passed).
2. **A package could have only one variation in review (chunk 3.3, migration 0123).** 0093's index allowed one pending
   approval request per (design, subject type); variations (one per field submission) shared it, so a crew reporting two
   out-of-tolerance changes got a 500 on the second. **Migration 0127** keeps one pending request per design for
   DESIGN_VERSION and BOQ, and makes VARIATION one pending per submission (what `raise_variation` already checks). New
   test in `test_variations_db.py`: red at 0126 (`variation-pending-red.txt`), green at 0127.

## Evidence (`evidence/chunk-3.7/`)

- Migration 0127 on the disposable test DB: upgrade, the suites green (18 passed: variations, approvals), downgrade to
  0126, upgrade again; both partial indexes present (`migration-0127.txt`). The downgrade guard (refuses while a design
  has more than one variation pending) is not exercised by a test. Dev DB upgraded to 0127.
- DB journey: **14 passed, 1 skipped** (`scenario-green.txt`, Ruff clean). Red checks on a copy of the code inside the
  container (the shared tree untouched) (`scenario-red.txt`): without the reopen fix, step 3 fails; at 0126, step 6 fails.
- Browser journey: **1 passed** (2.4 min). Red: dev DB at 0126, the second "Raise variation" returns 500 and the journey
  fails there (`browser-red.txt`); dev restored to 0127.
- Full backend CI: **1496 passed, 4 skipped, 1 xfailed**, Ruff passed (`backend-full.txt`, 7 m 40 s). A first attempt
  was interrupted at 81 % when the Docker Desktop VM crashed (host had 1.0 of 15.7 GB free) — not counted
  (`backend-full-interrupted.txt`).
- Frontend source unchanged in 3.7 (e2e only): Vitest 372, typecheck and lint as at the end of 3.6.
- Full browser suite (now 20 specs) — **three clean runs on the final code: runs 6, 7, 8: 19 passed, 1 skipped each**
  (`fttx-consistency` skips without `FTTX_E2E_INPUTS`; 20.5, 14.6, 14.9 min). Not counted:
  - runs 1–3: void. After the Docker Desktop restart the Windows → container port forwarding was dead (every request
    ECONNRESET while the containers were healthy inside). Fixed by recreating only the backend and frontend containers
    (`docker compose up -d --force-recreate --no-deps backend frontend`); no `wsl --shutdown` needed, data untouched.
  - run 4: `asset-change` (retire proposal: the popup's "retires this asset" line not shown within the test timeout);
    run 5: `task-scope` (an external task not listed within 15 s). Both runs took 18–20 min (usual 9–13) on a host with
    1–2 GB RAM free; each spec passed in the other runs and in runs 6–8. Run 4's traces were overwritten before they could
    be read, so its cause is not proven; a conflict with this chunk's journey (which publishes a reuse of the same live
    pole every run) is ruled out by asset-change passing after it in runs 5–8.

## Observed, not fixed (outside scope)

- **FTTx engine auto-noding never runs:** `engine/auto_node.py` calls `QgsGeometry.clone()`, which the
  `geometry_compat` shim doesn't provide; every run logs `ERROR [AUTO-NODE]: ... has no attribute 'clone'` and falls
  back to the un-noded roads. Fixing it changes every auto design's routing, so it is reported for the FTTx work.
- The auto design isn't linked to the live plant: the engine places its own closure fed from a pickup stub (only live
  poles are offered to it as existing structures). The journey links it by hand (the step-2 adjustment).
- `progress.quality` lists only items with required tests; a client verifying "everything" must use the item list.

## Skills and constraints

Project GIS lifecycle skill, PostgreSQL guidance (partial unique indexes, migration rehearsal on the disposable DB),
systematic debugging (both defects traced to root cause before fixing), verification. No agents. No commit or push.
The peer session held heavy work during browser runs.
