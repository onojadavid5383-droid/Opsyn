# OpSyn release and rollback runbook (GIS lifecycle restructuring)

Chunk 6.6. **This runbook prepares a release; it does not authorise one.** Deploying to production is a separate
action that the owner approves at the time.

**Covers:** migrations 0110–0142 and field collection's `if_collection_0001`–`0004` in one chain. Head at writing:
**0142**. Check it again with `alembic heads` on the release commit: other workstreams add migrations to the same
chain (0136, 0137, 0139, 0140).

## 1. Before the release window

1. **Freeze the commit.** Record its hash and `alembic heads`; there must be exactly one head.
2. **Pass the gates on that exact commit:**
   - **Backend:** `docker compose -p <ci> -f docker-compose.test.yml run --rm tests`. Every test must pass. Clear the
     test Redis first (U28).
   - **Migration rehearsal:** included in the gate (`test_migration_rehearsal_db.py`). It runs 0109 → head → 0109 →
     head with realistic data, the refusals and recovery, and a fresh-install seed.
   - **Frontend:** `npm run lint`, `tsc --noEmit`, `npx vitest run`.
   - **Browser:** three clean full runs of `npx playwright test` against a production build. Keep the machine awake;
     sleep has invalidated runs.
3. **Field collection:**
   - `field_collection/readiness.py` `SUPPORTED_REVISIONS` must contain **the head** and every revision since its
     last release.
   - Run its `install_roles` and readiness check on a copy of production (its runbook:
     `docs/reports/infrastructure-implementation/`).
4. **Measure at the target size, on the target hardware** (DC-12; `backend/scripts/perf/`):
   - `build_scale_db.py` (5M features) and `measure_latency.py` at the expected concurrency.
   - **Targets:** tiles p95 < 300 ms, panel < 1 s.
   - **Size the API workers and `celery-design` from these.** This development machine (8 CPUs, 8 GB) can't show
     concurrent capacity; see 6.5, F4.
5. **Back up production and prove the backup restores:** a full `pg_dump -Fc` plus the attachment storage. Restore
   both into a scratch instance and run `alembic current` there. Keep the dump until the release is accepted.

## 2. Configuration that changed in this programme

| Setting | Where | Default | Why |
|---|---|---|---|
| `celery-design` service | `docker-compose.prod.yml` | — | Auto-design runs on their own queue `design_runs` (6.5) |
| `OPSYN_DESIGN_WORKERS` | env | 2 | Concurrent runs: one core each. 10 maximum-size runs together need about 10 (6.5, F7) |
| `FTTX_MAX_RUN_HOMEPASSES` | env | 15000 | A larger area is refused with "split the area" (6.5, F5). Raise only after measuring |
| Superuser for `migrate` | `SYSTEM_DATABASE_URL` | the `opsyn` superuser | 0142 marks `geometry_overlaps` LEAKPROOF (6.5, F1) |
| Tile min zooms | code (`network/asset_types.py`) | civil 15, FAT-tier 14, B2B and distribution 14 | Wide-zoom tile cost (6.5, F3) |

## 3. The release

1. **Announce maintenance and stop writers:** `backend`, `celery`, `celery-design`, `celery-beat`. Leave `postgres`
   and `redis` up.
2. **Back up again:** the final `pg_dump -Fc`, just before migrating. Record its file name and checksum.
3. **Migrate:** `docker compose -f docker-compose.prod.yml run --rm migrate`. The command is `alembic upgrade head`,
   and the whole run is **one transaction** (6.3: an interrupted upgrade leaves the starting revision).
   - **Expect** `alembic current` = the recorded head.
   - **If 0142 printed** "left as it is: LEAKPROOF needs a superuser", a DBA must run this as a superuser, or map
     queries will scan whole tenants (6.5, F1):

     ```sql
     ALTER FUNCTION geometry_overlaps(geometry, geometry) LEAKPROOF;
     ```
   - **Check:**

     ```sql
     SELECT proleakproof FROM pg_proc WHERE oid = 'geometry_overlaps(geometry,geometry)'::regprocedure;
     ```

     It must be true.
4. **Field collection:** run its role installation (`install_roles`) as its runbook says, then its readiness check.
   It must answer ok.
5. **Start:** `backend`, `celery`, `celery-design`, `celery-beat`, `web`. Wait for every health check to pass:
   `celery-design` answers `inspect ping -d design@<host>`.
6. **Smoke test** with a test account:
   - log in;
   - the network map at street zoom (tiles appear);
   - open a device's details;
   - open a project's designs (the method label shows);
   - create a throwaway project with an abbreviation, then delete it;
   - queue an auto run on a small test design and see it complete (the design worker took it);
   - a legacy register shows "retired" (6.2).
7. **Watch for an hour:**
   - API 5xx;
   - `handover_outbox` rows with `delivered_at IS NULL AND attempts > 3`;
   - the Celery queue lengths (`design_runs`, `celery`).

## 4. Rollback

**Prefer roll-forward (a fix release) when data has been written since the release.** The downgrades refuse to lose
data on purpose. 14 of them refuse when their new records exist:
- 0127, 0130–0137, 0139 and 0141;
- field collection's 0001, 0003 and 0004, which also need the online preflight.

**Within the window, before users write:**
1. Stop the writers.
2. **Downgrade:** `alembic downgrade <the previous release's head>`.
   - It's one transaction. A refusal leaves everything at head, unchanged (6.3), and names what would be lost.
   - **When it is refused, or when data exists: restore** the step 3.2 dump into a fresh database and point the
     services at it. Everything written since then is lost, so announce that.
3. **Deploy the previous image tag** (`OPSYN_TAG`). Start the services, then run the smoke test.

**Partial rollbacks:**

| Change | How to undo it |
|---|---|
| 0142 (LEAKPROOF) | `alembic downgrade 0141` (marks it NOT LEAKPROOF; no data) |
| JIT and zoom limits | Previous image only |
| `celery-design` | If it misbehaves, remove the route by deploying the previous image. The shared worker then takes runs again; slower, but correct |

## 5. After the release

- **Record** the deployed commit, head and backup file in the release log.
- **Re-measure** on production (section 1.4) at the first quiet hour. File what misses the DC-12 targets against
  the risk list (`risk-register.md`).
