# Handoff: state at 2026-11-06 (for a new chat)

Read this first, then `implementation-ledger.md`.

## Programme (GIS lifecycle restructuring)

- Plan: `docs/plans/Module_Restructuring_Implementation_Prompt.md` (authority: `docs/plans/Module_Restructuring_Review_Plan.md`).
- **Complete and verified:** chunks 0.1–0.8, 1.0, 1.1, 1.1a, 1.2, 1.3, 1.4, 1.5a, 1.5b, 1.5c, 1.5d, 1.6, 1.7, 2.1, 2.2, 2.3, 2.4 (reports; Group 1 complete `chunk-<n>.md` in this folder).
- **BOQ restructure (2026-11-06):** the user reviewed an external BOQ manager (an idea source only) and decided DC-16…DC-26
  (`plan-reconciliation.md` §4a): master/child BOQ chain, every BOQ approved, numbering `PROJ-n-MBOQ-0001` / `PROJ-n-BOQ-000k`, catalogue
  of products and templates (templates linked to feature types, unneeded items removed), as-built child at current prices, length-class hook
  (empty), no tax, PDF with tenant branding. Group 2 rewritten in the ledger (2.3–2.8).
- **Open (ask at 2.6):** price basis for a design-adjustment child BOQ. Assumed current prices, like the as-built child, unless the user says otherwise.
- **Next:** 2.5 (BOQ Manager screens: list, detail tabs, load template / remove item / add item, line-to-map; Playwright).
- A parallel Claude session works in a separate worktree (`OpSyn-V1.1-gapfix`, branch `fix/gap-remediation`, audit gaps outside
  design/approval/network). It was told migration ids 0110+ are taken here and to ask first. It warns before heavy runs (docker pytest,
  npm ci, full Vitest); ask it to hold during Playwright runs (its heavy runs made the dev API take 14–30 s and broke journeys).
  Its address changes on restart: use `ListAgents` (name "Codebase audit against implementation plan").
- The user authorised continuous execution ("proceed to next chunks"); still stop for decisions only the user can make.
- **Nothing is committed.** Commit/push only when the user asks.
- Alembic head: **0118** (priced BOQ: loaded templates, reasoned adjustments, frozen rates). Dev DB is migrated to 0118. Allowances are zero until configured
  (user decision 2026-11-06).
- **Host load:** a Windows `dllhost.exe` (COM surrogate `{DFB65C4C-…}`, running since 2026-11-05) uses about 1.4 cores. With the Vite polling
  container (about 42%) the host sits near 90% CPU during browser runs, and the review journey times out occasionally. Reported to the user.
- Lifecycle suites use the separate `opsyn_gis_test` DB (`NETWORK_GIS_DB_URL`); a red check by downgrade must target it
  (`DATABASE_URL=$NETWORK_GIS_DB_URL alembic downgrade …`).

## Constraints (from the prompt)

- Local, reversible work and testing are authorised. Production deployment, destructive data changes and external messages need explicit
  authorisation. Isolated test data; never expose credentials.
- Preserve unrelated user changes; never reuse migration ids; don't build parallel replacements for working capabilities.
- E2E account `e2e.engineer@opsyn.ng` (Development Tenant). Password only in gitignored `backend/.e2e-credentials.json`
  (`OPSYN_E2E_PASSWORD` overrides). Never print it.

## How to test

- Backend CI (from the repo root): `docker compose -p opsyn-mr-ci -f docker-compose.test.yml run --rm tests`
  (in Git Bash prefix `MSYS_NO_PATHCONV=1` and use the relative `-f` path).
  Last result: **1333 passed, 3 skipped, 2 xfailed, 0 failed** (2026-11-06, after 2.4).
- Frontend: typecheck, lint, Vitest (315 passed, 1 failed: `auto-design.test.tsx › FTTx settings … controlled form`, caused by the user's
  in-progress tabs → accordion change in `FttxConfigFields.tsx`; left untouched).
- Browser: `frontend/e2e/*.e2e.ts` with `npx playwright test` against the dev stack (frontend :5173, API :8000; containers
  `opsyn-v11-main-*`), `workers: 1`. After 2.4: 3/3 runs, 8/8 journeys. The user is reworking the design toolbar (summary strip inside it); toolbar locators use `exact: true`. Live-asset picks go through `helpers.ts` `openLivePopup()` (15 s first-match wait: Vite dev page-load burst).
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
