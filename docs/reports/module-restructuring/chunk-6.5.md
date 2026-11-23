# Chunk 6.5: Scale and performance (DC-12) — IN PROGRESS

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

## Findings so far

### F1. Cold street tiles took seconds at 5M (target 3 missed): the spatial index was never used under RLS

- **The first measurement** (`latency-5M.txt`): cold street-zoom tiles took about **8 s** on average and about **35 s**
  at p95 with 16 clients. The run outlived the 15-minute access token, so most later answers were 401; the measurer
  is being fixed to log in again and to count only served responses.
- **The query plan** (`explain-tile-before.txt`): every tile read the whole tenant. That's 3,000,000 assets through
  the tenant/type index, then 1,600,000 cables by sequential scan, filtering by geometry afterwards: about 3 s for a
  zoom-16 tile.
- **Two causes:**
  - **The tile's bounding box came from a joined CTE,** which the planner can't estimate. It expected 2.2M rows.
    **Fixed** in `gis/tiles.py`: each table's filter is now the envelope expression itself. The estimate became 329
    rows (`explain-tile-after.txt`), but it was still a sequential scan.
  - **Row-level security.** As the superuser (RLS bypassed), the same condition uses the GiST index: 747 rows in
    about 7 ms with literals, and 1–2 ms as a prepared statement. As the app role (`opsyn_app`, forced RLS since
    0107), PostgreSQL won't use a non-LEAKPROOF operator as an index condition ahead of the tenant policy. PostGIS's
    `&&` isn't LEAKPROOF. So **every spatial filter in OpSyn** (tiles, bounding-box lists, searches) scans the whole
    tenant. It goes unnoticed at today's data sizes and dominates at the agreed scale.
    - **Fix written: migration 0142.** It marks `geometry_overlaps(geometry, geometry)` LEAKPROOF. It compares
      bounding boxes only and reveals nothing about hidden rows, and its only error is mixed SRIDs, which OpSyn never
      has. This is the documented PostGIS remedy.
    - It needs a superuser. A non-superuser migration leaves a NOTICE, and the runbook (6.6) will carry the DBA step.
    - **Test written:** `test_spatial_index_rls_db.py`. As the app role, with RLS on, a tile must use both GiST
      indexes and still see only its tenant.
    - **Not yet run:** paused, below.

## Paused (2026-11-22)

The user asked every session to stop anything that could interfere while the field-collection workstream runs its
live test against the user's ODK Central server (the test DB server has crashed under load twice this week). Until
it ends: no gates, red checks, rebuilds or scale measurements. The scale database sits idle.

## Still to do

1. Run the RLS test, the gate, and the red checks: 0142 reverted, the CTE join back.
2. Re-measure tiles, panel and list at 5M (`latency-5M-after.txt`).
3. Run the engine growth curve: 10k, 25k, 50k, 100k homepasses (time and memory).
4. Run concurrent runs as far as this machine allows (8 CPUs, 8 GB for Docker), with tile latency during them.
5. Decide the queue and caching from those numbers: a dedicated Celery queue and worker count, and whether the tile
   cache needs changing. State what target 4 needs, if this machine can't show it.
6. Three browser runs.
