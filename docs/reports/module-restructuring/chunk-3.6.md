# Chunk 3.6: Atomic, idempotent handover batch

Status: complete and verified (2026-11-11). Started 2026-11-09. Migration: 0126 (head inspected at 0125 before allocation).

## Acceptance criteria

- Permission-checked retry/concurrent publication returns one persisted result, without duplicate network rows or events.
- A failure after row mutation rolls back the entire publication, even if a caller catches the exception.
- Competing projects changing the same live asset produce one publication and one 409 reconciliation refusal.
- Persist the accepted package/revision, actor/time and proposed-to-operational identity map.
- Durable events are invisible before commit; worker delivery retries failed notifications without duplicating them.
- Tenant RLS and composite tenant foreign keys protect batches and events.
- Saved browser journey publishes accepted B, reloads its batch and verifies the same operational asset IDs and retry result.

## Implementation

`0126_handover_batches.py`: batch per package, result/identity map, tenant-safe package/design/version references;
transactional outbox with retry metadata, forced RLS and indexes. Legacy PROMOTED records are not backfilled with invented history.

`deployment/service.py`: savepoint, tenant publication advisory lock, design refresh/lock, sorted live target locks,
permission check, compare-and-set updates, persisted result/id map and event. `validation_service.py` checks timestamp
identity rather than assuming clocks only advance. Historical promotion retries return their existing summary without inventing a batch.

`deployment/outbox.py`, `tasks/handover_events.py`, `core/celery_app.py`: post-commit transactional in-app notification
delivery, SKIP LOCKED, bounded batches, delayed retry and per-event rollback. The existing fire-and-forget bus is not used
as a durable acknowledgement. External consumer contracts remain group 6.4; consumers must dedupe by batch_id.

Typed frontend batch/result contracts and batch display in the Deployment drawer; extended `construction-package.e2e.ts`.

## Evidence so far

- Initial failure injection/retry checks against the old implementation: **2 failed, 5 passed**. The injected topology
  failure left a proposed FAT ACTIVE with no design_id; a repeated publication returned 409.
- First focused checks after implementation and an asyncpg advisory-text parameter correction: **36 passed**.
- Committed concurrency/visibility/RLS checks: **4 passed** after correcting fixture cleanup of circular package/BOQ links.
- Test fixture proposed names are unique per design, making repeats safe after interrupted cleanup.
- Red checks are opt-in pytest mutations (`scripts/handover_red_checks.py`), guarded to ENVIRONMENT=testing and
  `opsyn_gis_test` only. An initial plugin import failure was not valid evidence; rerun uses `python -m pytest`.
- Typecheck passed before final result type addition; final frontend gates pending.
- Dev upgraded to 0126. Local Celery worker/beat restarted to load the consumer. Browser journey pending.
- Valid mutation evidence (one failed test each): `red-retries.txt` (duplicate package batch constraint),
  `red-stale.txt` (both projects published), `red-visibility.txt` (event visible before caller commit),
  `red-rls.txt` (tenant B saw tenant A's batch). Plugin import/helper errors were corrected and excluded from these claims.
- `focused-green.txt`: migration downgrade 0126 -> 0125 and upgrade -> 0126 succeeded; Ruff app/changed tests passed;
  **49 passed** across batch, acceptance, deployment, asset-change/reuse and worker registration suites.
- Focused real browser journey: **1 passed** in 2.6 minutes, including publication, retry, reload and live asset IDs.
- Browser red check: hiding the accessible batch label made the saved journey fail at that label assertion in 2.5 minutes;
  source restored automatically (`browser-red.txt`; private trace/screenshot in `frontend/e2e/.artifacts/chunk-3.6-browser-red/`).
- Final frontend gates: typecheck, lint and build exit 0; **368 Vitest tests passed**. Lint retains **544 warnings, 0 errors**.
- Informational mypy: **927 errors**, same count as 3.5 (`backend-mypy-final.txt`). Two introduced typing issues were
  corrected (consumer uses a tenant-checked Design model; publication timestamp explicitly annotated).
- Actual worker container: task registration and SQLAlchemy mapper configuration passed without the web startup path.
- Full backend CI: **1481 passed, 3 skipped, 1 xfailed**, 0 failures; Ruff passed (`backend-full.txt`, 507.36 seconds).
  H1's strict expected-failure marker is removed; the reference journey's repeat now passes normally.
- Final consumer/concurrency check after the typing/tenant lookup correction: **4 passed** (`worker-final.txt`).
- Screenshot visually reviewed: `frontend/e2e/.artifacts/handover-batch.png` (in-service summary, accepted B, batch ID and identity-map count).

## Skills and constraints

Applied the already-read project GIS lifecycle, PostgreSQL (consistent lock ordering and tenant RLS), verification,
debugging, frontend and browser guidance. Existing stack, shared services and UI styles retained. No agents delegated.
No commit, push or production action. Real PostGIS and committed connections are used for concurrency and event visibility.

## Browser repetitions and fixes (2026-11-10/11)

- Run 1 (`browser-run-1.txt`, 2026-11-10): 17 passed, 1 failed, 1 skipped, but it took 19.8 h. The host slept mid-run and the
  asset-change live-asset search timed out in that window. Not counted.
- Run 2: 18 passed, 1 skipped (clean). Run 3: `construction-package` failed. After a reload the Deployment drawer still showed a
  loading skeleton with **"Not released"** at 15 s. The trace showed the page's `/deployment` GET queued behind six parallel design
  reads (4–8 s each on the loaded dev backend); the same endpoint answers in 25–90 ms when called alone.
  - **Fixed (product):** `DeploymentDrawer.tsx` said "Not released" while loading, which is false for a released or accepted package.
    It now says "Loading…". New `deployment-drawer.test.tsx`: red without the fix (`drawer-loading-red.txt`), green with it.
  - **Fixed (spec):** `construction-package.e2e.ts` now waits for the `/deployment` response after every reload or navigation,
    the suite's rule (no retry, no timeout increase).
- Runs 4 and 5: clean. Run 6: `project-collections` failed on a **pre-existing crash** (since the backup commit): the project
  details page went to the error boundary with `rawEntries.filter is not a function`. `GET /projects/{id}/timeline` (the activity
  router) returns a page `{items, total, page, size, total_pages}`; `timelineApi.getForProject` returned that object as a list.
  It looked intermittent only because the spec usually clicked away within ~200 ms of the feed arriving.
  - **Fixed:** `timeline.api.ts` `getForProject` reads `items`. New `project-timeline.test.tsx` (real `ActivityTimeline`, mocked
    HTTP client with the backend's shape): the exact browser error before the fix (`project-timeline-red.txt`), green after.
  - `project-collections.e2e.ts` now waits for the project feed and asserts the page still renders before going back: green
    (`project-collections-green.txt`) and red with the fix reverted (`project-collections-red.txt`); source restored.
  - Not fixed (outside scope): project feed items lack `actor_label`/`is_system` (the avatar shows "?", no name), and
    outage/onboarding timeline endpoints don't exist (the component shows its error state).
- **Final three full runs on the final code (7, 8, 9): 18 passed, 1 skipped each** (`fttx-consistency` skips without
  `FTTX_E2E_INPUTS`). The project-collections assertion was added after these runs; it has the focused green/red runs above.
- Final frontend: **Vitest 372 passed** (32 files; 4 new tests), typecheck exit 0, lint **0 errors, 544 warnings**
  (`frontend-unit-final.txt`, `frontend-lint-final.txt`). Backend unchanged since the full CI above (1481 passed).

## Remaining

None for 3.6. Next dependent chunk: 3.7 (reference journey end to end). Broader package dependencies, defects, integration contracts and
scale remain their scheduled later chunks; the worker currently consumes handover events for in-app notifications.
