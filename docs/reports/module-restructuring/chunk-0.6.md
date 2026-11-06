# Chunk 0.6 — Lifecycle suites self-contained and running in CI

**Status:** implemented and verified with the unmodified CI-equivalent job. Awaiting approval.
Decision applied: **DC-2, recommended default** (edit the existing suites and the test compose file), taken from "proceed" on
the 0.5 gate.

## User-visible behaviour implemented

None for end users. For the team:
- The CI test job now **executes** the network-GIS lifecycle suites. Before this chunk it skipped all 78.
- One guarded command builds their database from nothing.

## Changes

| File | Change |
|---|---|
| `backend/scripts/prepare_network_gis_test_db.py` (new) | Recreates a `*_gis_test` DB with PostGIS → `alembic upgrade 0086` → `scripts.seed` (output captured; printed only on failure) → `network_gis_seed.sql` → `alembic upgrade head`. Guarded: `ENVIRONMENT` testing/development only, DB name must end in `_gis_test`, URL required |
| `backend/tests/integration/gis_harness.py` (new) | `a_project(db, tenant)`: the suites' own fixed project, inserted idempotently inside their rolled-back transaction |
| `test_{approval,auto_design,deployment,design,manual_design,recalc,versions}_db.py` | `SELECT id FROM projects … LIMIT 1` + `scalar_one()` (PF-1) → `await a_project(db, TENANT)`; one import each |
| `test_auto_design_db.py` (5), `test_recalc_db.py` (1) | Strict xfails for PF-2. The 3 direct failures are restricted to `raises=EngineValidationError`; the 3 cascades are named as such. Chunk 0.7 removes all six |
| `docker-compose.test.yml` | `NETWORK_GIS_DB_URL` (`…/opsyn_gis_test`); command gains `python -m scripts.prepare_network_gis_test_db` after `alembic upgrade head` |
| `.github/workflows/ci.yml` | Same env var; new step "Prepare network-GIS test database" after migrations |

No application code or migrations changed.

## Acceptance criteria and evidence

| Criterion | Evidence |
|---|---|
| One guarded command builds the GIS DB from empty, with no hand-inserted rows | Ran inside the CI job: "Network-GIS test database ready". Guards refuse `opsyn_test`, `ENVIRONMENT=production` and a missing URL; the main DB is intact (140 tables) |
| Suites provision their own project (PF-1 gone) | 0 `SELECT id FROM projects` lookups remain. Every previously PF-1-failing test now passes on the fresh DB |
| CI runs them, executed not skipped, exit 0 | `docker compose -p opsyn-mr-ci -f docker-compose.test.yml run --rm tests`: ruff clean; **1127 passed, 6 skipped, 11 xfailed**, exit 0. Before (0.3): 1044 passed, 81 skipped |
| Known failures declared, not hidden | Before the markers, the same job gave exactly **6 failed** (all PF-2) with 1127 passed. The markers are strict, so they turn into failures when PF-2 is fixed |
| No regression in the main suites | 1044 earlier passes + 83 newly executed lifecycle and reference passes = 1127 |
| GitHub workflow valid | `yaml.safe_load` → jobs `backend, frontend, docker, deploy` |

Skip and xfail accounting (CI job):
- **Skipped (6):** 3 static (port list and PDF export endpoints don't exist) + 3 reference-journey steps blocked by PF-2.
- **Xfailed (11):**
  - 1 engine T-junction limitation (pre-existing);
  - 6 PF-2;
  - 4 confirmed lifecycle gaps from 0.4 (T1, H1, A.2 lineage, and the PF-2 auto-path probe).

## Problems found and fixed during the chunk

1. **`python -m alembic` doesn't exist in this Alembic version.** The script now calls the `alembic` CLI beside the interpreter.
2. **My first ad-hoc run** errored on every test because I hadn't migrated the main test DB in that one-off command. The
   real CI command migrates first and passed. Recorded so it isn't mistaken for a code issue.
3. **Line endings.** My Python edits on Windows had turned 9 LF files into CRLF in the working copy. All were restored to LF; no CRLF
   remains in any touched file. `.gitattributes` (`eol=lf`) would also have normalised them on commit.

## Pre-existing issues noted, not changed

`ruff` reports 2 E731 (lambda assignment) in `test_manual_design_db.py` lines 154 and 208. They are present at HEAD. CI lints only
`app/`, and this chunk didn't touch those lines.

## Skills used

- `verification-before-completion`: the final claim rests on the unmodified compose command. Guards were tested by attempting the
  unsafe operations. Arithmetic cross-checked against 0.3.
- `systematic-debugging`: each failure read from its message (alembic module, unmigrated main DB, `feature_permissions`)
  before changing anything.
- `opsyn-gis-lifecycle`: real PostGIS; an isolated, disposable DB.

## Commands

```text
docker compose -p opsyn-mr-ci -f docker-compose.test.yml run --rm tests        # full job, default command
docker compose -p opsyn-mr-ci -f docker-compose.test.yml run --rm -e NETWORK_GIS_DB_URL=…/opsyn_test tests python -m scripts.prepare_network_gis_test_db   # guard: refused
docker compose -p opsyn-mr-ci -f docker-compose.test.yml run --rm -e ENVIRONMENT=production tests python -m scripts.prepare_network_gis_test_db         # guard: refused
docker compose -p opsyn-mr-ci -f docker-compose.test.yml down -v
```

Evidence: `evidence/chunk-0.6/results.txt`.

## Playwright

Not applicable (no UI change).

## Limitations

- The GitHub Actions workflow was changed and parsed but **not executed on GitHub**. That needs a push, which I haven't done (no commit
  or push was requested). The compose job mirrors it.
- The local `make test` (tests inside the running dev stack) doesn't set `NETWORK_GIS_DB_URL`, so the lifecycle suites still
  skip there by design. Use `make test-ci`.

## Next dependent chunk

**0.7: auto-design engine defect (PF-2).** Reproduce in isolation, bisect `ac5ab73..14dfd23`, fix the root cause, add a regression test,
and remove the six PF-2 markers and the reference auto-path marker. Needs DC-1 (recommended: fix now).
