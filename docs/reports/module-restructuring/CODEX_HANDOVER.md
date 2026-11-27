# Handover to Codex: GIS lifecycle restructuring

## Current resumption update (2026-11-26, 6.4–6.6)

Group 6 is complete. Head 0142.
- **New:**
  - `app/events/contracts.py`;
  - `backend/scripts/perf/`;
  - `alembic/versions/0142_spatial_index_under_rls.py`;
  - `tests/integration/test_spatial_index_rls_db.py`, `test_integration_contracts*.py`;
  - `release-runbook.md`, `risk-register.md`, `integration-contracts.md`.
- **Changed:**
  - `events/bus.py` (emit after commit, `db=` required);
  - `gis/router.py` (JIT off);
  - `network/asset_types.py` (zoom limits);
  - the engine's `crs.py` and `cable_routing.py` (caches);
  - `celery_app.py` (`task_routes`), `docker-compose*.yml` (`celery-design`), `config.py`
    (`FTTX_MAX_RUN_HOMEPASSES`), `auto_design.py` (the guard);
  - `tests/conftest.py` (the U42 guard).
- **Next:** the agents' plans to tested completion, then the whole-system audit.

## Previous resumption update (2026-11-22, C.9)

C.9 is complete (0141).
- **New:**
  - `app/modules/projects/abbreviation.py`;
  - `app/modules/design/device_codes.py`;
  - `tests/integration/test_project_abbreviation_db.py`;
  - `frontend/e2e/project-abbreviation.e2e.ts`;
  - `src/__tests__/project-abbreviation.test.tsx`.
- **Changed:**
  - `network/codes.next_codes(tag=)`;
  - the three `code = ...` lines in `design/operations.py`;
  - `auto_design.queue_generate`;
  - `deployment/submissions.py` (DEVICE_ID), `deployment/service._publish` (release);
  - the projects routes in `all_modules.py`;
  - `ProjectsPage`, `ProjectDetailPage`, `DeploymentDrawer` (Device id on site), `AssetInspector` (Project reference).
- **Next:** 6.4.

## Previous resumption update (2026-11-22, 6.3)

6.3 is complete:
- **New:** `tests/integration/test_migration_rehearsal_db.py` (8 tests, on a scratch DB `opsyn_rehearse_gis_test`).
- **Changed:**
  - `scripts/seed.py` (U41);
  - `frontend/.../design/ProjectDesigns.tsx` (method label);
  - the e2e tests `design-runs` and `construction-package`.
- **Head:** 0140 (not this programme). This programme's next migration chains after the actual `alembic heads`.
- **Test image:** build it with `docker buildx build -f ../infrastructure/docker/Dockerfile.backend
  --build-arg REQUIREMENTS=requirements-dev.txt -t opsyn-mr-ci-tests:latest --load .`, from `backend/`.
- **Next:** C.9, then 6.4–6.6, then the agent plans, then the whole-system audit.

## Previous resumption update (2026-11-20, 6.2)

6.2 is complete: migration **0138_retire_legacy_infrastructure**, followed by the virtual cabinet workstream's 0139
(head; dev DB at 0139).
- **New backend:**
  - `infrastructure/retirement.py` (`retired(what)` gives 410);
  - `network/live_metrics.py` (`node_counts`, `device_utilisation`, snapshot SQL);
  - `GET /network/utilisation`;
  - `tests/integration/test_legacy_retirement_db.py`.
- **Changed backend:**
  - infrastructure and settings routers: writes give 410, and record routes look the record up first (404);
  - dashboard, all_modules reports, metric_snapshots;
  - celery_app: the beat jobs are removed, and the tasks are no-ops.
- **Frontend:**
  - the infrastructure page and settings are read-only, with notes;
  - the dashboard KPI and "Device capacity" chart;
  - the reports page;
  - `networkApi.liveUtilisation`;
  - `e2e/legacy-retirement.e2e.ts`.
- **Fixes outside 6.2:**
  - `set_port_patch` looks the record up first (U36);
  - the search is above the inspector, and no duplicate popup is shown under it (U37);
  - the maintenance e2e reads the status badge.
- **Next:** 6.3. The head becomes `if_collection_0004` once field collection's approved copy lands, so chain after
  it, and rebuild the test image (segno).

## Previous resumption update (2026-11-19, C.7)

C.7 is complete; head is **0135**.
- New: `app/modules/design/import_keywords.py`.
- Changed: `inputs.py` (KeywordRule, classify, handhole/manhole layers), the upload route (rule_for, resolve_existing),
  `/design-import-keywords` routes, auto_design (chambers left to manual design), snap.
- Frontend: `pages/catalogue/ImportKeywordsTab.tsx`.
- Next: 6.2 (DC-3: retire). DC-12's targets are in plan-reconciliation.md.

## Previous resumption update (2026-11-18, 6.1)

6.1 is complete (no migration; head 0134). New: `app/dependencies/tenant_guard.py` (`owned(task_id="tasks", project_id="projects")`,
router-level on tasks, activity and projects); tenant filters on ticket lists (`tasks/router.py`) and on the audit log
list (`AuditService.query(..., tenant_id=)`, now required). Sweeps: `test_tenant_sweep_db.py`, `test_tenant_sweep_api.py`
(they cover new tables and routes automatically; a new table without `tenant_id` must be added to the reviewed list).
Gate 1683; browser 3/3 (25). Unfixed: U30. Next: C.7.

## Previous resumption update (2026-11-16, 5.5)

Chunk 5.5 is complete (migration **0134**, head; dev DB migrated): live plant (position, status, capacity, type,
retirement) changes only through a maintenance change set opened from a Tasks ticket, approved by someone other than
its author and published in one transaction with provenance on each record (DC-44..46); direct plant edits are refused,
records stay direct. Retired plant no longer feeds derived connections (a gap since 1.5c, fixed). Gate 1676 passed;
three clean browser runs (25 tests). New unfixed: U29 (one stalled handover click after a Docker restart).
Group 5 is complete. Next chunk: 6.1 (tenant boundary sweep), then C.7 -- DC-32 decided 2026-11-16: import keywords
are per tenant, configured in the frontend like the product catalogue (plan-reconciliation). Waiting on the user: 6.2 (DC-3),
6.5 (DC-12).
The field-collection worktree needs '0131'..'0134' in readiness.SUPPORTED_REVISIONS.

## Previous resumption update (2026-11-16)

Chunk 5.4 is complete (migration **0133**, head; dev DB migrated): capacity measures (design / installed / reserved /
allocated / observed, each with its source), reservations with owner and expiry, allocations, one active claim per
port/fibre enforced by the database, observations. Gate 1669 passed; three clean browser runs (24 tests).
DC-44..46 decided for 5.5 (ticket; records direct, plant via change set; one other approver). Next: 5.5.
The field-collection worktree needs '0131'..'0133' in readiness.SUPPORTED_REVISIONS.

## Previous resumption update (2026-11-15, 5.3)

Chunk 5.3 is complete (migration **0132**, head; dev DB migrated): ports (made from type/capacity, only for devices
without ports), fibre terminations and splices recorded on live plant, and Trace from any port -- OLT port → splices →
splitter → FAT ports, and back up. Gate 1662 passed; three clean browser runs (23 tests).
Next chunk: 5.4 (capacity measures and reservations). Waiting on the user: C.7 (DC-32), 6.2 (DC-3), 6.5 (DC-12).
The field-collection worktree needs '0131' and '0132' in readiness.SUPPORTED_REVISIONS.

## Previous resumption update (2026-11-15, later)

Chunk 5.2 is complete (migration **0131**, head; dev DB migrated): ducts are their own records (DC-43), drawn in a
design and built/handed over like cables; cables run through ducts in order, boxes are mounted on poles, housing is
checked -- all recorded explicitly, never inferred. Live plant can be recorded from the details panel. Gate 1654
passed; three clean browser runs (22 tests). New unfixed: U28 (export rate limit persists in the test Redis).
Next chunk: 5.3 (fibre and port path tracing). Waiting on the user: C.7 (DC-32), 6.2 (DC-3), 6.5 (DC-12).
Remember U27: the field-collection workstream edits this checkout; build the browser suite with plain `vite build`.

## Previous resumption update (2026-11-15)

Chunk 5.1 is complete: a live asset's or cable's details show its Timeline (designed, released, installed, tested,
defects, field changes, verified, accepted, put in service, later maintenance handovers and direct edits, each with who
and when) -- `GET /network/{assets|cables}/{id}/timeline`. Gate 1634 passed; three clean browser runs.
DC-43 decided (ducts are their own records). Next chunk: 5.2 (containment and support), migration 0131.
Watch out: the field-collection workstream edits THIS checkout (U27) -- its in-progress files can break `tsc` and its
backend saves reload the dev backend under a browser run. Waiting on the user: C.7 (DC-32), 6.2 (DC-3), 6.5 (DC-12).

## Previous resumption update (2026-11-14, later)

Chunk 4.5 is complete: DC-8 decided (offline capture is the field-collection workstream's, via ODK); the bridge now
uses each work item's own package (U24 fixed here -- carry `deployment_bridge.py`, `delivery.py`, `discovery.py`,
`intake.py` and `readiness.py` changes to that worktree, see `merge-check-field-collection.md`). Backend CI 1631 passed.
Next chunk: 5.1 (asset history from construction to maintenance, UI). Waiting on the user: C.7 (DC-32 keywords),
6.2 (DC-3), 6.5 (DC-12 targets).

## Previous resumption update (2026-11-14)

Chunk 4.4 (several construction packages per design, migration 0130, DC-40/41/42) is complete and verified. See
`chunk-4.4.md`. Alembic head **0130** (after `if_collection_0002`); dev DB migrated (a dump was taken first:
`/tmp/dev-before-0130.dump` in the postgres container).
- A release names its items (or takes everything not yet released); suggestions: feeder side, then one per FDT area.
- Dependencies follow the feed (upstream first) plus manual ones with a reason; cycles refused.
- Only handover waits for upstream packages (DC-42). Package-level calls take `?package=<id>`; a design with one
  package never needs it.
- **Field-collection workstream:** `field_collection/readiness.py` now lists `'0130'` in this checkout -- carry it to
  that worktree (`merge-check-field-collection.md`). Its bridge doesn't name a package (U24).
- Browser waits now match the request path (query parameters ignored). The test server proxies to `127.0.0.1:8000`.
- Backend CI 1627 passed, 8 skipped, 1 xfailed; Vitest 396; browser 4 clean runs (21 passed, 1 skipped).
Unfixed register U1-U25. Next chunk: 4.5 (offline and queued field capture) -- only if DC-8 requires it: ask the user.
Then 5.1. C.7 still waits for DC-32 keywords.

## Previous resumption update (2026-11-13)

Chunk 4.3 (defects and inspections, migration 0129, DC-38/39) is complete and verified. See `chunk-4.3.md`.
Also done with it: evidence download for the project's assigned department and people (U14); the map popup stays inside
the map; catalogue audit rows in true order.

**The browser suite no longer uses the Vite dev server.** `npx playwright test` builds the current source and serves it
with `vite preview` on :4173 (`frontend/playwright.config.ts`); set `OPSYN_E2E_BASE_URL` to use another address. The
dev backend trusts that origin (`docker-compose.yml`, `ALLOWED_ORIGINS_STR`). A full run takes about 7 minutes.
Two browser accounts are needed: `e2e.engineer` and `e2e.inspector` (`backend/scripts/create_e2e_user.py`; passwords
only in gitignored `backend/.e2e-credentials.json` and `backend/.e2e-inspector-credentials.json`). The engineer's
password was rotated on 2026-11-12 after it was printed from a trace: **mask typed values when reading traces**.
The machine goes into standby after 5 idle minutes: hold a keep-awake (`SetThreadExecutionState`) during long runs.

**The infrastructure field-collection work was merged into this checkout** (uncommitted; module
`backend/app/modules/field_collection/`, shared edits to `main.py`, `config.py`, `events/bus.py`, `alembic/env.py`,
`alembic.ini`). Checked in `merge-check-field-collection.md`: no error found. **Alembic head is now
`if_collection_0002`** (after 0129): the next migration of this programme follows it. Dev DB is still at 0129.

Backend CI 1617 passed, 8 skipped, 1 xfailed; Vitest 387; browser 3 clean runs (20 passed, 1 skipped).
Unfixed register U1-U23 (`unfixed-issues.md`). Next chunk: 4.4 (multiple packages, dependencies, partial handover);
it needs the user's decisions on how a design is split into packages and how dependencies are set.
C.7 still waits for DC-32 keywords.

## Previous resumption update (2026-11-11, night)

Chunk 4.2 (material issue and return reconciliation, migration 0128, DC-36/37) is complete and verified. See `chunk-4.2.md`.
Dev and test DBs at 0128. Backend CI 1507 passed; Vitest 379; browser 3 clean runs.
Decided for 4.3 (user): DC-38 (a FINAL inspection, PASS, complete evidence, by someone other than the acceptor; tenant may
require more kinds) and DC-39 (blocking defect: fix recorded with evidence, verified by someone other than the fixer, or
waived by an approver with a reason). Next chunk: 4.3 (defects and inspections, migration 0129). Unfixed register U1–U13.
Host: a Playwright worker crashed once (0xC0000409) under memory pressure; such a run is not counted.

## Previous resumption update (2026-11-11, evening)

Chunk 4.1 (reported, verified and accepted progress quantities) is complete and verified. See `chunk-4.1.md`.
`GET /designs/{id}/deployment/quantities` + "Quantities against the baseline" table in the Deployment drawer; no migration.
Tests now measure lengths with WGS84 Vincenty (`tests/integration/geodesy.py`), within half a centimetre.
Backend CI 1501 passed, 4 skipped, 1 xfailed; Vitest 375; browser 3 clean runs (19 passed, 1 skipped).
Unfixed-issues register: U1–U12 (`unfixed-issues.md`). Next chunk: 4.2 (material issue and return reconciliation);
U12 (bulk spare treatment) belongs with it and needs the user's decision. C.7 still waits for DC-32 keywords.

## Previous resumption update (2026-11-11, later)

Chunk 3.7 (reference journey end to end) is complete and verified. See `chunk-3.7.md`.
DB journey `test_reference_scenario_db.py` (14 passed, 1 skipped = 4.2) and browser `reference-journey.e2e.ts`.
Migration 0127 (one pending variation per field submission); dev and test DBs at 0127.
Fixed: `approval.reopen()` now withdraws the superseded pending BOQ request (it blocked resubmission with a 500);
a package can have several variations in review (0127). Backend CI 1496 passed, 4 skipped, 1 xfailed.
Browser: runs 6–8 clean (19 passed, 1 skipped). Docker Desktop crashed once under memory pressure (host 1–2 GB free);
after its restart the published ports were dead until backend/frontend were recreated (`docker compose up -d
--force-recreate --no-deps backend frontend`).
Reported, not fixed: the FTTx engine's auto-noding throws on every run (`QgsGeometry.clone` missing in geometry_compat).
Next chunk: 4.1 (reported, verified and accepted progress quantities). C.7 still waits for DC-32 keywords.
Unfixed errors are kept in `unfixed-issues.md` (U1–U11 so far); add new ones after every chunk and list them all when the programme ends (user, 2026-11-11).

## Previous resumption update (2026-11-11)

Chunk 3.6 (atomic, idempotent handover, migration 0126) is complete and verified. See `chunk-3.6.md`.
Final browser runs 7–9: 18 passed, 1 skipped each. Backend CI 1481 passed, 3 skipped, 1 xfailed (H1 xfail removed).
Frontend: Vitest 372, typecheck pass, lint 0 errors / 544 warnings. Dev is at 0126.
Fixed along the way: the Deployment drawer said "Not released" while loading; a pre-existing crash of the project details page
(`/projects/{id}/timeline` returns a page; the client read it as a list).
Next chunk: 3.7 (reference journey end to end, review plan §15). C.7 still waits for DC-32 keywords.
If Docker Desktop is stopped (seen 2026-11-11), start it; the `opsyn-v11-main-*` containers come back on their own.
A browser run that spans host sleep (run 1, 19.8 h) is not valid evidence.

## Previous resumption update (2026-11-09)

Chunk 3.5 is complete and verified. Read `chunk-3.5.md` before resuming.
Three clean full browser runs (1, 2, 4): 18 passed, 1 skipped each; run 3's popup-submit timeout and stability-wait fix are recorded.
The existing patch is applied, and dev is already at 0125. Backend final CI: 1474 passed, 3 skipped, 2 xfailed.
Frontend: 368 passed, typecheck/build pass; lint has 0 errors and 544 warnings. Informational mypy fails (927 errors).
The user confirmed DC-33/34/35 defaults. Next: 3.6; C.7 still waits for DC-32 keywords.
The older update below is retained as historical context; its "patch not yet applied", "before 2.7" and 0124-head statements are superseded.

From: Claude Code, at the user's request. Kept current after every chunk. Last update: 2026-11-08 (3.4 complete; next 3.5).
Reply to `CODEX_REVIEW_NOTE.md`: the classification note was read and acted on. The addendum is planned in `chunk-C.0.md`, DC-4 is reconciled,
and the user decided DC-28…DC-32.

## Read first, in this order

1. `HANDOFF.md` (this folder): state, constraints, how to test, the other sessions, host quirks.
2. `implementation-ledger.md`: every chunk, its status, evidence and remaining gaps. **Work strictly chunk by chunk.**
3. `plan-reconciliation.md`: decisions DC-1…DC-32 (§4a holds the BOQ and classification decisions).
4. `docs/plans/Module_Restructuring_Review_Plan.md` (authority), `…_Classification_Addendum.md`, `…_Implementation_Prompt.md`.
5. The newest chunk reports: `chunk-C.0.md`, `chunk-C.1.md`, `chunk-C.2.md`.

## Where things stand

- **Done and verified:** 0.1–2.8, 3.1–3.4, C.0–C.6 and C.8. Backend CI 1461; browser suite 18/18 ×3.
- **Next: 3.5 (as-built acceptance):** migration `0125_asbuilt_acceptance.py` and the code patch (scratchpad `patch_35.py`, not yet applied when this was written) add `accept_asbuilt()` (blocked by unverified items, pending submissions, pending variations), freeze revision B, raise the as-built child BOQ (installed lengths, today's prices, `as_built_deployment_id`), and make `promote()` require ACCEPTED. If `chunk-3.5.md` is missing, re-derive from this. Open with the user: DC-33/34/35. C.7 waits for the user's keyword list (DC-32).
- **Next:**
  - C.3–C.8 come **before 2.7**:
    - C.3: Engineering › Projects by DC-28;
    - C.4: the project workspace tabs;
    - C.5: the FTTx Designer folded into project Design;
    - C.6: hybrid recalculation proof;
    - C.7: imports. It waits for the user's keyword list (DC-32);
    - C.8: acceptance journeys.
  - Then 2.7 (BOQ PDF), 2.8, and Group 3+.
- **Open with the user:**
  - **Q2:** the meaning of External tasks. Keep the code meaning until answered.
  - **C.7:** the keywords that mark an imported structure as new or existing.
- **Git:**
  - `main` is at `3bcafba` (the FTTx session's commit, fast-forwarded by the user).
  - Everything from this programme after `0d2bbd2` is **uncommitted** in the working tree.
  - **Commit or push only when the user asks.** Never include another session's paths in a commit.
- **Alembic head: 0124** (tests, evidence, duties). Allocate the next id from `alembic heads`. Never reuse an id.

## Working rules that matter

- **Work rhythm:**
  - one chunk at a time;
  - a report `chunk-<n>.md`, then update the ledger row, `HANDOFF.md` and this note.
  - The user authorised continuous execution: still stop for decisions only the user can make.
  - **After every chunk, post the user a summary with two parts, *Implemented* and *Fixed*, before starting the next chunk.**
    Fixed covers the user's own in-progress errors and pre-existing defects found during runs.
- **Evidence:**
  - real PostGIS for DB behaviour;
  - a saved Playwright spec for UI chunks;
  - a **red check** for each new test (break the code, see it fail, restore);
  - full runs: backend CI, Vitest, typecheck, lint, browser ×3.
- **Credentials:**
  - The e2e password is only in gitignored `backend/.e2e-credentials.json`. **Never print it.**
  - Never use `DEBUG=pw:api` around logins: it logs typed passwords, and the password had to be rotated once.
- **Shared tree:**
  - The user edits the same tree at the same time, and has asked that their errors be fixed along with ours.
  - Other sessions may run. Before browser runs, ask them to hold backend saves, celery restarts and heavy runs, and tell them when you're done.
- **Dev stack:**
  - docker compose `opsyn-v11-main-*`: web :5173, API :8000. Restart celery after engine edits.
  - Under load one API call can take 2–4 s. The suite's expect timeout is 15 s, and specs wait for operation responses before checking the
    screen.
- **Do not build parallel replacements for working capabilities. No bulk data reclassification** (DC-4 as amended).
