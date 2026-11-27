# Chunk 6.5: Scale and performance (DC-12)

**The acceptance:** measured against the agreed targets, with queue and caching decisions made only from measurements.

**DC-12 (the user, 2026-11-18):**

| # | Target |
|---|---|
| 1 | One auto-design run handles 100,000 homepasses. |
| 2 | One tenant's live network holds up to 5 million map features. |
| 3 | 95% of map tiles in under 300 ms, and a record's details panel in under 1 s, with concurrent users. |
| 4 | 10 maximum-size runs submitted together all finish within 15 minutes, queue included, while target 3 still holds. |

## Tools (`backend/scripts/perf/`, kept so the numbers can be reproduced)

- **`build_scale_db.py`:** a disposable database at scale (`opsyn_scale_gis_test`, on the test server). One tenant
  holds 5,000,000 live features over a Lagos-sized area. The build took about 10 minutes.
  - **Assets:** 1.8M poles, 600k FATs, 300k handholes, 100k manholes, 150k FDTs, 50k closures.
  - **Cables:** 800k drops, 500k box-to-box, 250k distribution, 50k feeders.
  - **Ducts:** 400k.
- **`measure_latency.py`:** against a running API on that database, as the restricted app role, 2 uvicorn workers.
  - Tiles: cold (rendered) and warm (cached), p50, p95 and p99, with 16 concurrent clients.
  - The details panel: the inspector's 8 requests for one device, in parallel.
  - The asset list page.
- **`measure_engine.py`:** the FTTx engine itself, on synthetic survey inputs of a given size: an 80 m street grid,
  buildings every 12 m with 4 premises each, and a pole every 40 m. It reports wall time and peak memory.
  100,000 homepasses means 25,000 buildings, 303 km of streets and 7,569 poles.

## Findings and decisions (tiles, panel, list): measured at 5,000,000 features

Everything below was measured on `opsyn_scale_gis_test` as the restricted app role (`opsyn_app`, forced RLS). The API
ran 2 uvicorn workers, Redis cached tiles by revision, and the machine has 8 CPUs and 8 GB shared by PostgreSQL, the
API and the measuring clients. The evidence is in `evidence/chunk-6.5/`.

### F1. Under RLS the spatial index was never used: every tile scanned the whole tenant

- **Seen in:** `latency-5M.txt` and `explain-tile-before.txt`.
- **Before:** cold street tiles took about 8 s on average, and about 35 s at p95 with 16 clients. Each tile read all
  3,000,000 assets and 1,600,000 cables.
- **Cause:** PostgreSQL won't use a non-LEAKPROOF operator as an index condition ahead of a security policy, and
  PostGIS's `&&` isn't LEAKPROOF. Every spatial filter in OpSyn was affected: tiles, bounding-box lists and searches.
- **Fix:**
  - Migration **0142** marks `geometry_overlaps(geometry, geometry)` LEAKPROOF. It compares bounding boxes only, so it
    reveals nothing about hidden rows. It needs a superuser; otherwise it raises a NOTICE (6.6 runbook step).
  - **Test:** `test_spatial_index_rls_db.py`. As the app role, a tile uses both GiST indexes and stays in its tenant.
  - **Red check:** "not LEAKPROOF" fails both tests (`red-green.txt`).

### F2. JIT compilation added seconds per tile

- **Seen in:** `explain-compare-5M.txt` and `-jit-off.txt`.
- **Cause:** with the index working, the plan's cost estimate crossed PostgreSQL's JIT thresholds (100,000 and
  500,000), and compiling took longer than running.
  - Zoom 14: 3.8–12 s with JIT, and 0.29–0.76 s without.
  - Zoom 16: about 40 ms without.
- **Fix:** the tile query runs with `SET LOCAL jit = off` (`gis/router.get_tile`).
- **Also:** an earlier attempt (the envelope inlined in WHERE) was **reverted**. With JIT off it was no better than
  the original CTE join, and a red check confirmed the RLS fix alone gives index use.

### F3. Wide zooms drew tens of thousands of unreadable points

- **Seen in:** `explain-zoom-5M.txt` and `explain-zoom-cables-5M.txt`. Single tile, JIT off.
- **Before:** at zoom 13 a tile (about 24 km²) held every pole, manhole and handhole, and took about 2.2–2.5 s.
- **Decision, for the user's review:**
  - poles, manholes and handholes from zoom **15** (was 13);
  - FATs, splitters, closures and enclosures from **14** (was 12);
  - distribution and box-to-box cables from **14** (was 12);
  - unchanged: FDTs, cabinets, feeders, pickups and core sites still give the overview.

  The layer panel reads the same registry, so it shows the new zooms. `tests/unit/test_network_gis.py` pins them.

| Zoom | Before | After |
|---|---|---|
| 13 | 2.1–2.5 s | **0.12–0.15 s** |
| 14 | 0.53–0.68 s | 0.30–0.39 s |
| 12 | 4.0–9.7 s | 0.52–0.75 s |

### F4. The targets hold for one user; under concurrency this machine runs out of capacity

- **Seen in:** `latency-5M-concurrency.txt` and `latency-5M-after.txt`.

| Measure (5M features) | 1 client | 4 clients | 16 clients | DC-12 |
|---|---|---|---|---|
| Street tiles, cold, p95 | **235 ms** | 494 ms | 3.9 s | < 300 ms |
| Street tiles, cached, p95 | **71 ms** | 73 ms | 351 ms | < 300 ms |
| Wide tiles (12–14), cold, p95 | 825 ms | 1.06 s | 3.5 s | < 300 ms |
| Details panel (8 requests), p95 | **470 ms** | 957 ms | 1.46 s | < 1 s |
| Asset list page (FATs, first page) | 548 ms | 363 ms | 2.9 s | — |

- **Even a cached tile, a Redis hit, costs about 40 ms per request,** for authentication and permission lookups. At
  16 clients, 2 workers queue requests.
- **The query fixes make the targets reachable,** and on this box they're met for one user. Holding them with
  concurrent users is a matter of **capacity**: enough API workers on their own cores, and PostgreSQL on its own host.
  This 8 CPU / 8 GB machine, shared with the clients, can't show that.

**Decisions:**
- **Keep the revision-keyed tile cache.**
- **No tile pre-warming for now.** Any network change moves the revision, so pre-warming every wide-zoom tile on each
  change would cost more than it saves at today's edit rate. Revisit if wide-zoom cold misses show up in production.
- **Size production by measurement:** run `scripts/perf/measure_latency.py` on the target hardware at the expected
  concurrency before go-live (6.6 runbook).
- **For later (6.6 risk list):**
  - the per-request authentication and permission overhead (about 40 ms) is the next lever;
  - the asset list's page total over 600,000 rows.

## Findings and decisions (auto-design runs): targets 1 and 4

### F5. The engine's time grows about with n³: 100,000 homepasses in one run isn't feasible today

- **Measured** (`engine-growth.txt`, `engine-fingerprint-*.txt`). Synthetic survey inputs: an 80 m street grid, 4
  premises per building, a pole every 40 m, aerial, 100% coverage.

| Homepasses | Engine time (before) | Engine time (after F6) | Peak memory |
|---|---|---|---|
| 2,000 | 61 s | 45.5 s | about 125 MB |
| 5,000 | 183 s | 134 s | — |
| 10,000 | 500 s | about 6 min (est.) | 259 MB |
| 25,000+ | 55 min and more, 2.3 GB and rising | — | — |

- **The larger runs took Docker down.** The first growth run, which went on to 25k, 50k and 100k, reached 2.3 GB,
  and then the Docker engine crashed on this 8 GB host ("unexpected EOF"; the test server exited with code 255).
- **Extrapolated**, 100,000 homepasses would take days.
- **Why** (`engine-profile-5k.txt`, cProfile):
  - Of 429 s, the wing-repair phase takes 288 s. It calls `_network_distance` 3.8 million times (291 s cumulative).
  - Each distance snaps both points to graph vertices (`_vertex_for`, 7.5 million calls).
  - Underneath, `distance_points` makes 12.9 million calls, each asking pyproj whether the CRS is geographic (41 s),
    and there are 31.7 million `round()` calls (55 s) for cache keys.
  - The repair loop's call counts grow superlinearly with the number of FATs. That is an algorithm property.
- **Decisions:**
  - **A size guard (to review):** `FTTX_MAX_RUN_HOMEPASSES`, default **15,000** (estimated about 20 min). A larger
    area is refused before anything is queued, with "split the area into smaller designs". The alternative was a
    worker held for days, or exhausted memory. Raise it only after measuring on the target hardware. Tested in
    `test_auto_design_db.py`, red-checked.
  - **The engine algorithm, the superlinear repair loop,** goes on the 6.6 risk list with this profile. Meeting target
    1 needs that work, in the FTTx engine's own plans.

### F6. Two safe engine speed-ups: output identical, 25–27% faster

- **What:**
  - `CRS.isGeographic()` caches its answer against its pyproj object.
  - `DistanceOracle._vertex_for()` memoises exact vertex matches against the graph and lookup objects it was built
    for. It holds the objects themselves, so a rebuilt graph starts a fresh memo.
- **Output identical:** full output fingerprints, every layer, are identical before and after at 2k and 5k, and for 4
  concurrent runs.
- **Time:** 61 s → 45.5 s, and 183 s → 134 s. The curve's shape is unchanged.

### F7. Runs scale with cores, and had been blocking every other task

- **4 concurrent 2k runs** (`engine-concurrent-4x2k.txt`): each took 64 s, against 45.5 s alone, so they shared memory
  bandwidth. That's 2.9 times the serial throughput, with identical outputs. **The engine is single-threaded:** one
  run per core.
- **In dev, all background tasks used one solo-pool worker.** A design run held up handover-event delivery, snapshots
  and everything else for its whole length.
- **Decision (queue): design runs have their own queue and workers.**
  - `task_routes` sends `fttx_designer.run_design` to the `design_runs` queue.
  - In dev, the new `celery-design` worker serves it, and the shared worker keeps everything else.
  - In production, `celery-design` runs `--concurrency=${OPSYN_DESIGN_WORKERS:-2}` with `--max-tasks-per-child=1`,
    which returns the engine's memory after each run.
  - Tested (the route) and red-checked.
- **Target 4** (10 maximum-size runs together within 15 min, with the map still responsive): at today's feasible size
  (10,000 homepasses, about 6 min alone and about 8.5 min sharing), 10 runs need **about 10 cores given to
  `celery-design`, apart from the API and the database**, with about 300 MB each. **At 100,000 homepasses it isn't
  reachable until F5's algorithm work is done.**

## Changed in this chunk

- **Migration 0142:** `geometry_overlaps` is LEAKPROOF, which needs a superuser; otherwise it raises a NOTICE.
- **`gis/router.get_tile`:** `SET LOCAL jit = off`. The **`gis/tiles.py`** query is unchanged; only its comment is
  new.
- **`network/asset_types.py`:** the wide-zoom limits (F3); `tests/unit/test_network_gis.py` pins them.
- **Engine, output identical (F6):**
  - `fttx_designer/engine/geometry_compat/crs.py`: `isGeographic` cached;
  - `cable_routing.DistanceOracle._vertex_for`: an exact-match memo.
- **`core/celery_app.py`:** `task_routes` sends design runs to `design_runs`. **`docker-compose.yml` and
  `docker-compose.prod.yml`:** the `celery-design` service.
- **`core/config.py`:** `FTTX_MAX_RUN_HOMEPASSES`. **`design/auto_design.py`:** `run_homepasses` and the guard in
  `queue_generate`.
- **`tests/conftest.py`:** the U42 guard, refusing `create_all` on an unmigrated database.
- **New:**
  - `scripts/perf/` (`build_scale_db.py`, `measure_latency.py`, `measure_engine.py`);
  - `tests/integration/test_spatial_index_rls_db.py`;
  - a test in `tests/integration/test_auto_design_db.py`.
- **Found in this chunk, not this programme's change:**
  - **U43:** an intended pole-routing change. Its integration test was updated to match.
  - **U44:** the field-collection "unconfigured" e2e on a configured dev stack. Open, for that session.

## Evidence (`evidence/chunk-6.5/`)

- **Red checks (`red-green.txt`), each caught:**
  - `&&` not LEAKPROOF: 2 failed;
  - no size guard: 2 failed;
  - runs on the shared queue: 1 failed.
  - **Not caught, and reported as such:** the bounding box from the joined CTE. Once LEAKPROOF, it uses the index
    too; F2 explains why that change was reverted.
- **Backend gate (CI command):**
  - **1763 passed, 1 failed, 8 skipped, 1 xfailed** (`gate-full.txt`). The failure is U43, now resolved.
  - **The rerun on the final code: 1764 passed**, 8 skipped, 1 xfailed, 0 failed (`gate-full-final.txt`).
- **Browser, full suite (31 tests):** three runs in a quiet window, **29 passed, 1 skipped** each, with no reload and
  no 500. The one failure in each run is `field-collection-unconfigured` (U44): it expects an unconfigured
  field-collection backend, the dev backend is configured since the live ODK test, and it isn't this programme's
  test. The runs made while two other stacks shared the 8-CPU host are kept in `contended/`; their timeouts and a
  socket hang-up came from the host contention.

## History

The chunk was paused on 2026-11-22 for the field-collection live ODK test, at the user's request, and resumed on
2026-11-25.
