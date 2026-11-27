# Handoff: state at 2026-11-09 (for a new chat)

## Current resumption update (2026-11-26, 6.5 and 6.6)

6.5 and 6.6 are complete. Head **0142** (`geometry_overlaps` LEAKPROOF); the dev DB is at 0142.
- **Programme chunks:** all of group 6 is done. Remaining: the user's 2026-11-21 order to carry every agent's plan
  to tested completion, then the whole-system audit.
- **Documents:** `release-runbook.md`, `risk-register.md` (18 risks; decisions to confirm),
  `integration-contracts.md`.
- **6.5:**
  - the measurement tools are in `backend/scripts/perf/`;
  - `celery-design` is a new dev service for the `design_runs` queue;
  - `FTTX_MAX_RUN_HOMEPASSES=15000`.
- **Register:**
  - open in the 6.5 work: U44 (the field-collection "unconfigured" e2e on a configured dev stack, from the IF-4B
    workstream);
  - closed: U42 (the conftest guard), U43 (an intended pole-routing change).
- **Shared host:** agree quiet windows with the other sessions before heavy runs. The "OpSyn implementation plan"
  session (field collection / as-built) runs its own opsyn-asbuilt-* stacks.

## Previous resumption update (2026-11-22, 6.4)

6.4 is complete (no migration; head 0141).
- **Contracts:** `integration-contracts.md` and `app/events/contracts.py`, tested.
- **Bus emits:** they now wait for commit (`event_bus.emit(..., db=db)` is required, and a test enforces it).
- **Pipelines:** a start notifies the first stage's department; an advance notifies once.
- **Verification:** gate 1737; browser 3/3.
- **Next:** 6.5 (scale against DC-12). The tools are drafted in the scratchpad `perf/` and go into `backend/scripts/perf/`.
- **Audit note:** `backend/contract_tests/` isn't in the gate's paths.

## Previous resumption update (2026-11-22, C.9)

C.9 is complete (migration **0141**, head; dev DB migrated).
- **Abbreviation:** a project abbreviation (optional, 2–10, unique while held, freed when all designs are DEPLOYED)
  identifies its devices: `FAT-KKO-0001`, manual and auto.
- **On-site id:** the field's `DEVICE_ID` submission replaces the proposed code once accepted, and the proposed code
  is kept as `net_assets.proposed_code`.
- **Verification:** gate 1729; browser 3/3 (29 of 30).
- **Owed to field collection:** readiness '0140' and '0141', still to be added by that session. It was offline.
- **Next:** 6.4 (integration contracts). Found while planning: in-process bus events fire **before** commit. The fix
  defers them to after commit. Then 6.5 and 6.6 (release and rollback runbook, risk list). Then the agents' plans and
  the whole-system audit.

## Previous resumption update (2026-11-22, 6.3)

6.3 is complete (no migration). Head is **0140** (Codex session: designs.selected_method); the dev DB is at 0140.
- **Rehearsal:** `tests/integration/test_migration_rehearsal_db.py`, 8 tests, in the gate. It reads the head at run
  time.
- **Fixed:**
  - U41: `scripts/seed.py` skips the legacy demo rows once they are retired.
  - The design list shows Hybrid or Manual as a plain label.
  - The `construction-package` e2e reads the package number from the Deployment header.
- **Open:**
  - U40's field-collection readiness '0140' line is approved but waits for that session.
  - "Clear" is still owed to field collection and to the cable-reroute session (both were offline at the end of 6.3).
- **Next:** C.9 (project abbreviation and device identity; plan in `chunk-C.9.md`), then 6.4, 6.5 and 6.6. Then the
  user's 2026-11-21 order: carry every agent's plan to tested completion, then a whole-system audit against all
  plans.
- **Long runs:** keep the PC awake with `keep-awake.ps1` (scratchpad). Sleep has invalidated several runs.

## Previous resumption update (2026-11-20, 6.2)

6.2 is complete (migration **0138**; dev DB at **0139**, see below).
- **What it does:** the legacy registers are read-only history (DC-3, retire only).
  - Covered: infrastructure_sites, infrastructure_nodes and infrastructure_routes; infra_ports; infra_subscribers;
    the monitoring configs; the alert rules.
  - The API answers 410 `LEGACY_RETIRED`; an unknown or foreign id stays 404.
  - A database trigger refuses writes, except referential actions and resolving a legacy alert.
  - Provenance is recorded in `infra_legacy_provenance`.
  - The SmartOLT sync and capacity beat jobs are removed.
  - The dashboard, reports and hourly snapshots count the live network (`network/live_metrics.py`,
    `GET /network/utilisation`).
  - Live capacity alerts are left to the virtual cabinet plan, section 5.
- **Other workstreams in this checkout:**
  - **Virtual cabinet:** owns 0136, 0137 and **0139_connection_allocation** (head at 2026-11-20), plus
    connection_work.py, the centred asset inspector and the port status filter.
  - **0139 on dev:** applied on 2026-11-20, on the user's instruction. Field-collection readiness includes '0139'.
  - **Field collection's IF-4B.26C copy:** approved by the user and waiting on this session's "clear" (not yet
    delivered: the peer was unreachable).
    - Its `if_collection_0004` follows 0139 and becomes the head, so **this programme's next migration chains after
      if_collection_0004**.
    - It adds segno, so **rebuild the test image** before the next gate.
- **Fixed here:**
  - U36: the patch route now looks the record up first.
  - U37: the search and popup went under the centred inspector.
  - U38: the dev DB was behind 0139.
  - `maintenance.e2e.ts`: now reads the status badge.
- **Verification:** gate 1707, then 1708 with 0139 and the cabinet code. Browser runs 7–9 clean (28 passed,
  1 skipped, 29 tests).
- **Next:** 6.3 (upgrade, backfill and downgrade rehearsal of all new migrations on a disposable DB), then 6.4, 6.5
  and 6.6.

## Previous resumption update (2026-11-19, C.7)

C.7 is complete (migration **0135**, head, after the field-collection's if_collection_0003; dev DB migrated).
- **What it adds:** each organisation's import keywords for poles, handholes and manholes, set in the product
  catalogue's new "Import keywords" tab (catalogue.manage). There are none for homepasses (user, 2026-11-18).
  Handholes and manholes are new design input layers.
- **Import rules:** an import under a setting is all or nothing. Every feature must say new or existing; an existing
  one must carry the code of a live asset of that type in the tenant. An existing pole is reused through
  `live_asset_code`.
- **U33 closed:** the tenant sweep now sends valid bodies and query parameters (`_body`, `_params`), and a record
  route must answer 403/404.
- **Verification:** gate 1691 passed; browser runs 3–5 clean (26 tests).
- **New unfixed:** U34 (Playwright worker crash).
- **DC-3 and DC-12 decided:** retire the legacy infrastructure_* tables; the 6.5 targets are in plan-reconciliation.
- **Next:** 6.2 (retire legacy infrastructure_*), then 6.3, 6.4, 6.5, 6.6.
- **New migrations (0136+):** add them to field_collection/readiness.py SUPPORTED_REVISIONS only, and tell the
  field-collection session before writing into main's backend while browser runs are live (U27).

## Previous resumption update (2026-11-18, 6.1)

Chunk 6.1 is complete (no migration; head still **0134**). The sweep runs over every tenant table (140: RLS forced, with
a tenant policy) and every route: 131 routes by record id and 101 list routes, called as another tenant's admin.
Real leaks found and fixed:
- tickets and projects readable and changeable across tenants (new `app/dependencies/tenant_guard.py` on the tasks,
  activity and projects routers);
- ticket lists and the audit log list without a tenant filter.
Gate 1683 passed; three clean browser runs (25). New unfixed: U30 (a field-collection Vitest file times out under
full-suite load). Next: C.7 (per-tenant import keyword settings + handhole/manhole layers), then 6.3, 6.4, 6.6.
DC-3 (retire) and DC-12 (targets) decided 2026-11-18: nothing waits on the user. The field-collection session copied IF-4B.25A/25B/26 into
main (U30, U31 closed); alembic head is now **if_collection_0003** (after 0134), so 0135 chains to it. Gate after the copy: 1683 passed
(`evidence/fc-copy-26/`). Dev DB still at 0134.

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

Chunk 3.5 is complete and verified. See `chunk-3.5.md` for exact evidence and limitations.
Three clean full browser runs (1, 2, 4): 18 passed, 1 skipped each. Run 3's historical popup-submit flake is recorded;
the asset-change spec now waits for expanded forms to settle before clicking (no retry/timeout increase).
Backend final CI: 1474 passed, 3 skipped, 2 xfailed; frontend: 368 passed; typecheck/build pass; lint 0 errors, 544 warnings.
Informational mypy fails with 927 repository-wide errors (existing CI remains non-blocking).
Dev was already at migration 0125; downgrade/upgrade rehearsed only on the disposable test DB.
The user confirmed DC-33 tolerances, DC-34 required tests and DC-35 database evidence storage (10 MB).
Next chunk: 3.6 (atomic, idempotent handover). C.7 still waits for DC-32 keywords.
The historical details below contain superseded scheduling references to "before 2.7" and migration 0124; use this update and the ledger.

Read this first, then `implementation-ledger.md`.

## Programme (GIS lifecycle restructuring)

- Plan: `docs/plans/Module_Restructuring_Implementation_Prompt.md` (authority: `docs/plans/Module_Restructuring_Review_Plan.md`).
- **Complete and verified:** chunks 0.1–0.8, 1.0, 1.1, 1.1a, 1.2, 1.3, 1.4, 1.5a, 1.5b, 1.5c, 1.5d, 1.6, 1.7, 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 2.8, 3.1–3.4, C.0–C.6, C.8 (reports; Group 1 complete `chunk-<n>.md` in this folder).
- **BOQ restructure (2026-11-06):** the user reviewed an external BOQ manager (an idea source only) and decided DC-16…DC-26
  (`plan-reconciliation.md` §4a): master/child BOQ chain, every BOQ approved, numbering `PROJ-n-MBOQ-0001` / `PROJ-n-BOQ-000k`, catalogue
  of products and templates (templates linked to feature types, unneeded items removed), as-built child at current prices, length-class hook
  (empty), no tax, PDF with tenant branding. Group 2 rewritten in the ledger (2.3–2.8).
- **Classification addendum (2026-11-07):** `docs/plans/Module_Restructuring_Classification_Addendum.md` restores Tasks
  (Internal/External) and Engineering (Infrastructure, Projects). Assessment and plan: `chunk-C.0.md`. The user then decided DC-28…DC-31:
  - **DC-28:** engineering projects are types infrastructure/cable_upgrade/olt_installation **or own a design** (computed, no migration).
  - **DC-29:** BOQs and Product catalogue are their own Engineering entries.
  - **DC-30:** the FTTx Designer becomes part of Projects: Auto (hybrid, engine then manual adjustment with recalculation) and Manual (place
    step by step; import homepasses, poles, handholes/manholes; underground routes later); every design has its BOQ link.
  - **DC-31:** `/fttx-designer*` routes kept; unlinked runs are attached per run.
- **Next:** **C.7** waits for the user's keyword list (DC-32). Meanwhile the next chunk is **3.5** (as-built acceptance: revision B + as-built child BOQ; migration 0125 drafted), then 3.6+. Open with the user: confirm DC-33 tolerances, DC-34 required tests, DC-35 evidence storage., all **before 2.7**. Open with the user:
  - **Q2:** the meaning of External tasks (code meaning kept meanwhile);
  - **C.7 (DC-32):** keywords will decide new vs existing for imported structures; waiting for the user's keyword list.
- **The 2.5 intermittent popup defect is fixed** (2.6): layout shift under the pointer, plus test waits for slow refetches. The suite's expect
  timeout is now 15 s. Browser ×3 green (9/9).
- A parallel Claude session works in a separate worktree (`OpSyn-V1.1-gapfix`, branch `fix/gap-remediation`, audit gaps outside
  design/approval/network). It was told migration ids 0110+ are taken here and to ask first. It warns before heavy runs (docker pytest,
  npm ci, full Vitest); ask it to hold during Playwright runs (its heavy runs made the dev API take 14–30 s and broke journeys).
  Its address changes on restart: use `ListAgents` (name "Codebase audit against implementation plan").
- The user authorised continuous execution ("proceed to next chunks"); still stop for decisions only the user can make.
- **Committed by the user:** `0d2bbd2` (2026-11-06 17:27, "redesign of manual design frontend, build of the BOQ…") contains this
  programme's work up to 2.5 together with the user's own changes. Later work is uncommitted again. Commit/push only when the user asks.
- **The user works in the same tree at the same time** (manual-design redesign: `ManualToolbar`, `EquipmentTools`, `toolColors`,
  `DesignLayers` styling, `design/inputs.py` 2D geometry, `service.py` feature fields). On 2026-11-07 they asked that their errors be fixed
  together with this programme's. Fixed so far: a missing `}` in `service.py` (the backend was down for about 4.5 h), a typecheck cast in
  `DesignLayers.tsx`, and edit feedback hidden inside closed tool menus in `ManualToolbar` (failed edits showed no error).
- Alembic head: **0124** (tests/evidence/duties; 0123 variations; 0122 field submissions; 0121 construction package; 0120 = the user's `products.product_class`). Dev DB is migrated to 0124. reportlab is in the images (2.7). Allowances are zero until configured
  (user decision 2026-11-06).
- **Host load:** a Windows `dllhost.exe` (COM surrogate `{DFB65C4C-…}`, running since 2026-11-05) uses about 1.4 cores. With the Vite polling
  container (about 42%) the host sits near 90% CPU during browser runs, and the review journey times out occasionally. Reported to the user.
- Lifecycle suites use the separate `opsyn_gis_test` DB (`NETWORK_GIS_DB_URL`); a red check by downgrade must target it
  (`DATABASE_URL=$NETWORK_GIS_DB_URL alembic downgrade …`).

- **e2e password rotated 2026-11-07** (after the `DEBUG=pw:api` exposure): new value only in `backend/.e2e-credentials.json`; old one refused (401).

## Constraints (from the prompt)

- Local, reversible work and testing are authorised. Production deployment, destructive data changes and external messages need explicit
  authorisation. Isolated test data; never expose credentials.
- Preserve unrelated user changes; never reuse migration ids; don't build parallel replacements for working capabilities.
- E2E account `e2e.engineer@opsyn.ng` (Development Tenant). Password only in gitignored `backend/.e2e-credentials.json`
  (`OPSYN_E2E_PASSWORD` overrides). Never print it.

## How to test

- Backend CI (from the repo root): `docker compose -p opsyn-mr-ci -f docker-compose.test.yml run --rm tests`
  (in Git Bash prefix `MSYS_NO_PATHCONV=1` and use the relative `-f` path).
  Last result: **1340 passed, 3 skipped, 2 xfailed, 0 failed** (2026-11-07, after 2.5). Vitest 323/323.
- Frontend: typecheck, lint, Vitest (315 passed, 1 failed: `auto-design.test.tsx › FTTx settings … controlled form`, caused by the user's
  in-progress tabs → accordion change in `FttxConfigFields.tsx`; left untouched).
- Browser: `frontend/e2e/*.e2e.ts` with `npx playwright test` against the dev stack (frontend :5173, API :8000; containers
  `opsyn-v11-main-*`), `workers: 1`. After 2.5: 9 journeys; 2 of 3 runs 9/9 (see the open defect). The user is reworking the design toolbar (summary strip inside it); toolbar locators use `exact: true`. Live-asset picks go through `helpers.ts` `openLivePopup()` (15 s first-match wait: Vite dev page-load burst).
- If `localhost:8000/5173` hang from Windows while containers are healthy: WSL's `wslrelay` loopback is stuck. Fix used 2026-11-06 (with the
  user's OK): `wsl --shutdown`, `docker compose up -d`, then `docker compose up -d --force-recreate --no-deps frontend`.
- Restart Celery (`docker restart opsyn-v11-main-celery-1`) after engine edits.

## FTTx engine fix (done 2026-11-05, at the user's request)

The run `e8ae95c2…` failed with `[B2B_ROUTING_FAILED] 65 hops` ("support poles are disconnected", "end anchor 9.39 m from support pole").
The user had started a fix (device `support_geometry`, `propose_missing_device_poles`, a stricter junction rule). Completed:

- `engine/pole_routing.py`: junctions are now taken from road geometry (`_road_junctions`: shared endpoints, T-junctions, crossings), the same
  way the road router nodes the network. Each pole searches outward through junctions and short pole-less links within
  `max_junction_span_m`. Turns of 40° or more need a pole within 12 m. Gap connectors with any negative road id are honoured (previously
  only `-1`).
- `engine/structures.py` `propose_poles_at_cable_turns(..., max_span_m=)`: proposes poles along a planned route that runs more than
  `pole_max_spacing_m` without a support, only on a street (within 12 m of a centre-line). `pipeline.py` passes `pole_max_spacing_m`.
- Result on the real run: completes (24 FDTs, 359 FATs, pole graph in 1 component, 0 isolated poles, about 4.5 min).
- Tests: new `backend/tests/unit/test_pole_graph_road_junctions.py` (8; 4 are red on the old code). The user's `test_missing_device_poles.py`
  and `test_pole_junction_routing.py` pass.

- **FTTx design-consistency fix (another Claude session, 2026-11-07, uncommitted in this tree):** `fttx_designer/router.py`, new
  `homepass_field.py`, engine `cable_routing.py` / `pole_routing.py` / `structures.py`, `FttxRunPreview.tsx`, new `fttxCustomerCounts.ts`,
  `FttxDesignerWizardPage.tsx`, `AutoDesignDrawer.tsx`, `fttxSettings.ts`, new `OpticalSettingsRecovery.tsx`, new tests, and
  `e2e/fttx-consistency.e2e.ts` (skips unless `FTTX_E2E_INPUTS` is set). Its backend CI: 1383 passed. Plan: `docs/plans/FTTx_Design_Consistency_Fix_Prompt.md`.

## Carried gaps

- **From the gap-fix session (branch `fix/gap-remediation`, not merged), to do after that merge, both in files this programme owns:**
  1. CI coverage ratchet in `.github/workflows/ci.yml` (and `docker-compose.test.yml` for parity): add to the pytest line
     `--cov=app/modules/tasks --cov=app/modules/customers --cov=app/modules/notifications --cov=app/core --cov-report=term --cov-fail-under=55`
     (their measured total is 56%; the plan's 80% service-layer target is not met). Needs `pytest-cov` from their requirements.
  2. `app/modules/network/upload.py`: call `app.modules.infrastructure.xlsx_safety.check_xlsx_archive(data)` before
     `openpyxl.load_workbook` and raise `FileError(errs[0])` on errors (zip-bomb guard; 10 MB like the infrastructure endpoints). The module
     exists only on their branch. Their branch adds no migrations; requirements gain only defusedxml, pytest-cov and coverage.

- ORM models still use single-column FKs (the DB has composite tenant FKs from 0110).
- Engine input load order is random-UUID based, so results are non-deterministic (Group 6).
- H1 xfail (idempotent handover) is planned for 3.6.
