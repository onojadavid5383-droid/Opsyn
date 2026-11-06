# Chunk 0.3 — Baseline test run

**Status:** complete. Measurement only; no fixes. Awaiting approval.

## User-visible behaviour implemented

None, by design. This chunk establishes the pre-change test baseline and a reproducible way to run the lifecycle
DB suites in isolation.

## Acceptance criteria and results

| Criterion | Result |
|---|---|
| Backend CI job in a throwaway project | **Pass.** ruff clean; `alembic upgrade head` applies 92 revisions; **1044 passed, 81 skipped, 1 xfailed**, exit 0 (4 min 52 s) |
| Lifecycle `*_db.py` suites on an isolated migrated DB | Ran: **32 passed, 18 failed, 28 errors** as seeded (run 2); **72 passed, 6 failed** with one project row added (diagnostic run 3) |
| Frontend typecheck, Vitest, lint, Playwright | typecheck exit 0; Vitest **310/310** (20 files); lint **0 errors**, 542 warnings; Playwright **1/1** |
| Failures classified as pre-existing with root cause; no fixes | See below. `git status` shows no code changes; backend identical to HEAD `14dfd23` |
| Dev DB untouched | All test commands target compose-internal `test-db` containers. Dev `designs`, `net_assets`, `projects`, `approval_requests` = 0, and `alembic_version` = 0109, before and after. (Dev `fttx_design_runs` changed 10 → 5 between chunks through your own app use; a draft was created at 14:34. Not test activity.) |

## Skip and xfail attribution (CI job)

- 78 skips: every lifecycle `*_db.py` test, because `NETWORK_GIS_DB_URL` is unset in CI.
- 3 skips: static markers for endpoints that don't exist (`test_s44.py:380` port list; `test_sprint4.py:237,255` PDF export).
- 1 xfail: `unit/test_topology_t_junction.py`, a documented engine limitation (no T-junction splitting).
- `test_app_role_isolation.py` **does** run in CI (`OPSYN_TEST_APP_DATABASE_URL` is set).

## Pre-existing failures and root causes

| # | Affected | Root cause (evidence) | Classification |
|---|---|---|---|
| PF-1 | 36 errors and failures plus 10 cascading `KeyError`s (run 2) across design, auto, manual, versions, recalc, approval and deployment suites | The suites call `SELECT id FROM projects WHERE tenant_id = … LIMIT 1` with `.scalar_one()`, and the documented seed procedure (`seed.py` + `network_gis_seed.sql` + migrate) creates **no project**. The suites assume a cloned dev DB (`createdb -T opsyn`, per the seed file header). Adding one project row clears all 46 (run 3) | Test-harness data dependency. Not a product defect |
| PF-2 | `auto_design::the_run_becomes_a_new_auto_version`, `import_a_standalone_run`, `recalc::moving_an_engine_fat_recalculates_its_cables` (direct); `the_generated_design_reads_back`, `regenerate_needs_confirmation…`, `a_design_in_review_refuses_the_output` (cascade: no run output, or a run left "running") | The FTTx engine raises `ValidationError [B2B_ROUTING_FAILED]` at `engine/pipeline.py:963`: "FAT-02A-03 → FAT-02A-04, device is 36.43 m from assigned road 5; maximum is 25.00 m" (`MAX_DEVICE_ROAD_ANCHOR_DISTANCE = 25.0`, `engine/config.py:41`). The engine changed in the three most recent commits (`ac5ab73`, `fe5b1d4`, `14dfd23`, 3–4 Nov) | **Product defect or regression in auto design** for this geometry. That the latest engine commits introduced it is a hypothesis, unverified: no bisect was run (that's a fix investigation) |
| PF-3 | (my harness, run 1: 78 errors) | My scratch `DATABASE_URL` database lacked the PostGIS extension, so `create_all` failed on `geometry`. Corrected by pointing both URLs at the migrated DB, as CI does | Harness setup error, not a repository failure |

Warnings recorded but not triaged: 1431 pytest warnings (mostly Pydantic v2 deprecations), and 542 ESLint warnings
(508 `no-explicit-any`, 12 `exhaustive-deps`, 2 `only-export-components`; ~20 in other formats).

## Reproducible lifecycle-suite procedure (isolated)

PowerShell-friendly. Every step runs inside throwaway compose project `opsyn-mr-gis`; tmpfs DB.

```text
docker compose -p opsyn-mr-gis -f docker-compose.test.yml up -d --wait test-db test-redis
docker compose -p opsyn-mr-gis -f docker-compose.test.yml run --rm tests sh -c "alembic upgrade 0086 && python -m scripts.seed"
Get-Content backend/tests/integration/network_gis_seed.sql | docker compose -p opsyn-mr-gis -f docker-compose.test.yml exec -T test-db psql -U opsyn -d opsyn_test -v ON_ERROR_STOP=1 -v t=00000000-0000-0000-0000-000000000001 -f -
docker compose -p opsyn-mr-gis -f docker-compose.test.yml run --rm tests alembic upgrade head
# PF-1 workaround (diagnostic only): one project in tenant …0001
docker compose -p opsyn-mr-gis -f docker-compose.test.yml exec -T test-db psql -U opsyn -d opsyn_test -c "INSERT INTO projects (id, tenant_id, name, project_type, pipeline_status, auto_generated, updated_at) VALUES ('90000000-0000-0000-0000-000000000001','00000000-0000-0000-0000-000000000001','MR baseline fixture project','internal','not_started',false,now())"
docker compose -p opsyn-mr-gis -f docker-compose.test.yml run --rm -e NETWORK_GIS_DB_URL=postgresql+asyncpg://opsyn:<test-db password from docker-compose.test.yml>@test-db:5432/opsyn_test tests pytest tests/integration/test_network_gis_db.py tests/integration/test_network_topology_db.py tests/integration/test_network_catalogue_db.py tests/integration/test_design_db.py tests/integration/test_auto_design_db.py tests/integration/test_manual_design_db.py tests/integration/test_recalc_db.py tests/integration/test_versions_db.py tests/integration/test_approval_db.py tests/integration/test_deployment_db.py -q -p no:cacheprovider -rfEs
docker compose -p opsyn-mr-gis -f docker-compose.test.yml down -v
```

Backend CI: `docker compose -p opsyn-mr-ci -f docker-compose.test.yml run --rm tests`, then `… down -v`.
Frontend: `cd frontend; npm run typecheck; npx vitest run; npm run lint; npx playwright test` (dev stack running).

## Evidence

`evidence/chunk-0.3/`: `backend-ci-summary.txt`, `lifecycle-run{1,2,3}-summary.txt`, `frontend-summary.txt`. These are trimmed
extracts with no credentials (scanned). Full logs stayed in the session scratchpad and are not committed.

## Files changed

- `docs/reports/module-restructuring/chunk-0.3.md` (new)
- `docs/reports/module-restructuring/evidence/chunk-0.3/*` (new)
- `docs/reports/module-restructuring/capability-matrix.md` (§E execution results)
- `docs/reports/module-restructuring/implementation-ledger.md` (status)

No application code, tests, migrations or dev data changed.

## Skills used

- `verification-before-completion`: every count above is quoted from command output; skip attribution was re-run with `-rs`
  rather than inferred.
- `systematic-debugging`, phase 1 only: root cause traced from the traceback (`pipeline.py:963`, `scalar_one`); one
  diagnostic variable changed per run; no fix attempted.
- `opsyn-gis-lifecycle`: real PostGIS required; isolated DB; never dev.

## Playwright

`frontend/e2e/smoke.e2e.ts` passes 1/1 against the dev stack. No lifecycle browser journeys exist yet.

## Consequences for later chunks

1. **0.4 fixture** must create its own project, and should give the lifecycle suites a self-contained project
   (removing PF-1's dev-clone dependency). Changing test harness files is in scope for 0.4 only if you approve it.
2. **PF-2 blocks "automatic design"** in the reference scenario for this geometry. I recommend a dedicated defect chunk
   (reproduce in isolation, bisect `ac5ab73..14dfd23`, then fix) before Group 1 relies on auto design. This is a decision for you,
   to be recorded in 0.5.
3. **CI gap:** the lifecycle suites never run in CI. Wiring them into `docker-compose.test.yml` should follow once PF-1 is
   fixed (proposal for 0.5).

## Next dependent chunk

0.4: deterministic FTTx reference fixture (two tenants; existing pole, OLT and port, closure, FDT/FAT/splitter, routes with
independently computed geodesic lengths, premises). It must be idempotent, and it records which existing journey steps the fixture
can already drive, including a first behavioural probe of the D6 existing-pole reuse finding.
