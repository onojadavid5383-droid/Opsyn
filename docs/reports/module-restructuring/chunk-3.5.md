# Chunk 3.5: As-built acceptance and child BOQ

Status: implemented and verified; complete, with the carried limitations below.
Date: 2026-11-09. Migration: existing 0125 (already applied on dev before resumption).

## Acceptance criteria

- Only `asbuilt.accept` holders accept a construction package.
- Unverified items, pending field submissions/variations, or missing/failed required tests/evidence block acceptance.
- Acceptance preserves approved revision A byte-for-byte, freezes revision B, and closes field work.
- An as-built child BOQ references the package and revision B, uses installed quantities and current rates, and needs approval.
- Handover requires acceptance and the accepted revision; atomic/idempotent handover remains chunk 3.6.
- The deployment panel supports review/accept/reload; the project's As-built tab lists revisions and child BOQs.

## Implemented

Resumed the existing backend endpoint, service, migration and integration tests. Added typed acceptance API, acceptance
review and accepted state in the deployment drawer, and replaced the project As-built placeholder with persisted data.
Field mutations and acceptance share a design-row lock. Handover rejects a current revision different from accepted B.

Files completed or extended in this resumption:
- Backend: `app/modules/deployment/service.py`, `app/modules/approval/service.py`,
  `app/modules/design/boq_lines.py`, `boq_pricing.py`, `boq_service.py`.
- Frontend: `shared-types/index.ts`, `src/api/design.api.ts`,
  `src/features/network-map/design/DeploymentDrawer.tsx`, `src/features/projects/ProjectWorkspace.tsx`,
  `src/pages/projects/ProjectDetailPage.tsx`.
- Tests: `backend/tests/integration/test_asbuilt_acceptance_db.py`, `backend/tests/unit/test_boq_pricing.py`,
  `frontend/src/__tests__/project-workspace.test.tsx`, `frontend/e2e/construction-package.e2e.ts`,
  `frontend/e2e/project-workspace.e2e.ts`, `frontend/e2e/asset-change.e2e.ts`.
- Existing migration `backend/alembic/versions/0125_asbuilt_acceptance.py` and acceptance route were retained, not recreated.

## Fixed

- Reproduced as-built product pricing using 88.47 m designed length instead of 94.49 m installed length. Installed mode now
  flows through BOQ computation, pricing and frozen baseline; actual lengths do not acquire design allowances a second time.
- Added a regression showing a later failed optical-power test did not block acceptance of an already VERIFIED item.
  It failed before the fix (DID NOT RAISE), then passed after acceptance rechecked current tests/evidence.
- Corrected the browser fixture to verify remaining items only; verifying an already VERIFIED item is rightly refused.
- Existing shared test helpers already accept as-built; duplicate acceptance calls added during resumption were removed.
- Reopening checked only IN_PROGRESS packages. ACCEPTED packages reached a downstream illegal-lifecycle error instead of
  the package guard. The guard now covers both states and locks the design before checking; ordinary reopening remains valid.
- Full browser run 3 reproduced the historical popup-click flake in `asset-change.e2e.ts`: the button took focus,
  but no operation response followed and the filled form stayed open. This is outside the acceptance flow.
  The existing `settled()` wait now also runs after opening/filling expanded change forms, before submitting them.
  Actual click, operation POST and persisted-state assertions remain; no retry or timeout increase was added.
  Failure context: `evidence/chunk-3.5/browser-run-3-error.md`; trace/screenshot preserved privately under
  `frontend/e2e/.artifacts/chunk-3.5-run3-asset-change/` (gitignored, contains browser session data).

## Decisions and skills

The user confirmed DC-33, DC-34 and DC-35 defaults in this session; reconciliation records this confirmation.
Read project skills: opsyn-gis-lifecycle, supabase-postgres-best-practices (RLS reference), frontend-design,
webapp-testing, systematic-debugging and verification-before-completion. Applied existing OpSyn styles and saved TypeScript
Playwright conventions. No external skills installed or agents delegated.

## Verification

Full backend gate: `docker compose -p opsyn-mr-ci -f docker-compose.test.yml run --rm tests`.
Browser gate: `cd frontend; npx.cmd playwright test`, three sequential full runs, one worker and no retries.
Frontend gates: `npm.cmd run typecheck`, `npm.cmd run lint`, `npm.cmd test`, `npm.cmd run build`.

- Initial acceptance suite: 5 passed, 1 failed (installed product quantity), before the pricing fix.
- Acceptance + pricing: 19 passed after that fix.
- New latest-test regression: 2 passed, 1 failed before the acceptance quality fix.
- `docker compose -p opsyn-mr-ci -f docker-compose.test.yml run --rm tests sh -c "DATABASE_URL=postgresql+asyncpg://opsyn:opsyn_test@test-db:5432/opsyn_gis_test alembic downgrade 0124 && DATABASE_URL=postgresql+asyncpg://opsyn:opsyn_test@test-db:5432/opsyn_gis_test alembic upgrade head && pytest tests/integration/test_asbuilt_acceptance_db.py tests/integration/test_deployment_db.py tests/integration/test_asset_change_db.py tests/integration/test_asset_reuse_db.py tests/unit/test_boq_pricing.py -q --tb=short"`: downgrade/upgrade successful; **52 passed**.
- `npm.cmd test`: **368 passed**; after the workspace update, focused `project-workspace.test.tsx`: **3 passed**.
- `npm.cmd run typecheck`: passed after project workspace changes.
- `npm.cmd run lint`: exit 0, **0 errors, 544 warnings** (existing warnings; not warning-free).
- `npm.cmd run build`: passed; existing bundle-size/config/dynamic-import warnings remain.
- First focused browser run: failed on verifying an already VERIFIED item; fixture corrected, then passed.
- An initial full backend run was stopped after further acceptance changes made it superseded; no full-pass claim from it.
- Full backend after pricing/quality changes: **1474 passed, 3 skipped, 2 xfailed** (`evidence/chunk-3.5/backend-full.txt`).
  Final rerun after the explicit reopen guard: **1474 passed, 3 skipped, 2 xfailed**, 0 failures, Ruff passed
  (`backend-final.txt`, 513.44 seconds).
- Stricter reopen red check: **1 failed, 4 passed**, expected package refusal differed from downstream lifecycle error;
  after fix, acceptance + approval suites: **14 passed** (`reopen-red.txt`, `reopen-green.txt`).
- Workspace red check: replacing the accepted-version display with "Revision missing" caused **1 failed, 2 passed**;
  source restored and **3 passed** (`frontend-red.txt`).
- Browser red check: disabling the acceptance review action caused the saved journey to fail finding the acceptance dialog;
  restored in `finally` (`browser-red.txt`). Before this mutation, the complete acceptance journey passed in 1.7 minutes.
- Final frontend unit run: **368 passed** (`frontend-unit.txt`).
- Full browser runs 1 and 2: **18 passed, 1 skipped** each, in 12.4 and 11.3 minutes (`browser-run-1.txt`, `browser-run-2.txt`).
- Run 3 finished **17 passed, 1 skipped, 1 failed** in 14.6 minutes: the popup submit timeout described above.
  Run 4 passed **18 passed, 1 skipped** in 13.4 minutes after the expanded-form stability wait (`browser-run-4.txt`).
  This gives three clean full runs: **1, 2 and 4**, matching the handover gate. The one skip is the FTTx upload journey,
  which requires external `FTTX_E2E_INPUTS`; the acceptance journey ran and passed in every full run.
- Final frontend lint: exit 0, **0 errors, 544 warnings** (`frontend-lint.txt`).
- Informational CI command `mypy app/ --ignore-missing-imports --no-error-summary` reports repository-wide typing errors
  (exit 1, **927 errors** in `backend-mypy.txt`). It is not a clean typing result; the existing CI policy is `continue-on-error: true`.

## Remaining

Next: **3.6**, atomic and idempotent handover (H1 expected failure remains until then).
Blocking defects/inspection records are planned in 4.3; they are not implemented by this chunk. Evidence preview/download and
tenant policy configuration screens remain gaps from 3.4. No commit, push or deployment performed.

Screenshot visually reviewed: `frontend/e2e/.artifacts/asbuilt-accepted.png` (accepted B, preserved A, child BOQ and handover action).
CI policy remains unchanged: mypy is informational and not clean; no coverage floor or hosted Playwright job was added here.
