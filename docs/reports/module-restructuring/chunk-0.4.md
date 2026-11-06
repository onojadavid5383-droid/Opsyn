# Chunk 0.4 — Deterministic FTTx reference fixture

**Status:** implemented and verified on an isolated PostGIS database. Awaiting approval.

## User-visible behaviour implemented

No product behaviour changed. Developers and later chunks get:
- `python -m scripts.seed_fttx_reference`, a guarded (development/testing only), idempotent seeder for the reference network;
- two saved behavioural suites that prove the fixture and probe how far today's lifecycle carries it.

## What the fixture contains (`backend/scripts/seed_fttx_reference.py`)

| Tenant | Record | Via |
|---|---|---|
| A (dev tenant `…0001` from `scripts/seed.py`) | Project "REF lifecycle project" (fixed id) | SQL (no project service fits) |
| A | Design "REF design A": 9 survey roads (3×3 grid of ~110 m blocks + feeder road), 96 premises / 120 customers, boundary from inputs | `design.service` |
| A | Live OLT `REF-OLT-01` + PON-1..4 (PON-1 in use) | `network.service.create_asset`; ports by SQL (no port service exists) |
| A | Live closure `REF-CLO-01`, existing pole `REF-POLE-EX1` | `create_asset` |
| A | Live feeder `REF-FDR-01` OLT→closure, 24 fibres, 3 vertices (309.74 m) + the derived FEED connection | `cable_service.create_cable` (derives the connection) |
| B "REF tenant B" (fixed id) | Live pole with the **same code** at the same position | tenant row by SQL; pole via `create_asset` |

The area is centred on lng 3.42, lat 6.44, clear of every other suite's area. `new_design()` is shared, so probes can create
more designs with the same survey inputs.

## Acceptance criteria and evidence

| Criterion | Evidence |
|---|---|
| Deterministic builder through app services where they exist | Above. SQL is used only for the tenant B row, the project and ports, each documented in the module header |
| Two tenants, required infrastructure, survey inputs | `test_builds_the_reference_network` ✓ |
| Idempotent | In-transaction: `test_a_second_build_changes_nothing` ✓ (same IDs and counts). **Committed:** two `main()` runs give an identical state hash `a12aa09f672e` |
| Independent quantities | `test_feeder_length_matches_an_independent_geodesic` ✓: `length_m` (PostGIS trigger) equals a geographiclib WGS84 sum within 0.006 m |
| Explicit connectivity and trace | `test_the_feeder_is_an_explicit_connection_traced_to_the_olt` ✓; the nearby pole has 0 connections (proximity ≠ connection) |
| Journey probe recording what existing steps can drive | `test_reference_journey_db.py`: 4 passed, 3 skipped (blocked), 3 xfailed. See below |
| Gaps encoded as strict xfails that fail for exactly their reason | Confirmed with `--runxfail` (evidence file) |
| Isolated DB only; dev untouched | All runs are in compose project `opsyn-mr-gis` (torn down). Dev after the chunk: REF assets 0, designs 0, tenants 3 |

## Journey probe results (what today's code does with the fixture)

| Step (review plan §15) | Result |
|---|---|
| Survey context → automatic design | **Blocked: PF-2.** The engine raises `B2B_ROUTING_FAILED` on this grid too (36.43 m from road, limit 25 m). The reported road index varied 7 or 8 between runs, so road numbering may not be deterministic, which is relevant to PF-2 |
| Existing pole offered and reused; BOQ excludes it; identity kept after promotion (D6) | Written; **SKIPPED as blocked by PF-2**. D6 is still unproven behaviourally |
| Manual design referencing live plant | ✓ FDT and FAT plus a cable from the **live** closure validate with 0 errors; the closure is referenced, not copied |
| Design A and BOQ approved → release → install/verify → promote | ✓ (contained splitters advanced through the same field service) |
| Logical traceability across existing and new plant | ✓ New FAT → closure → feeder → existing OLT |
| Design A preserved beside the as-built version | ✓ |
| Repeat publication returns the prior result (H1) | ✗ strict xfail: `409 This design is not being deployed` |
| Promoted rows keep their own lineage (A.2) | ✗ strict xfail: FDT and FAT share `lineage_id` = design id |
| DB refuses a cross-tenant reference (T1) | ✗ strict xfail: as `opsyn_app` in tenant A, a `net_connections` row pointing at tenant B's pole is **accepted** |
| Service refuses a cross-tenant reference | ✓ `DRAW_CABLE` to tenant B's pole → 404 |
| App role sees only its tenant's plant | ✓ |

## Exact verification commands and results

The isolated DB comes from `docker compose -p opsyn-mr-gis -f docker-compose.test.yml`: `up -d --wait test-db test-redis`,
then `run --rm tests sh -c "alembic upgrade head && python -m scripts.seed"`.

| Command (in `opsyn-mr-gis`) | Result |
|---|---|
| `run --rm -e NETWORK_GIS_DB_URL=… tests pytest tests/integration/test_reference_fixture_db.py tests/integration/test_reference_journey_db.py -rfEsxX` | **11 passed, 3 skipped, 4 xfailed** |
| same with `--runxfail` | 4 failed, each with its stated reason |
| `run --rm tests python -m scripts.seed_fttx_reference` ×2, plus a state query | identical hash and counts `4·1·4·1·1·105·2` |
| both modules again on the pre-committed fixture | 11 passed, 3 skipped, 4 xfailed |
| same modules without `NETWORK_GIS_DB_URL` (CI mode) | 18 skipped |
| `ruff check` on the 3 new files | All checks passed |

Evidence: `evidence/chunk-0.4/results.txt`.

Failures introduced and fixed during the chunk, all on the test or script side:
- a wrong geodesic sanity bound: the span is 0.0028°, not 0.003°;
- the test read the raw `Customers` key, but the parser normalises it to `customers`;
- the dependent xfails initially passed for the wrong reason; they now skip as blocked, and the xfails are narrowed with `raises=`;
- the standalone seeder lacked full ORM mapper registration.

## Files changed

- `backend/scripts/seed_fttx_reference.py` (new)
- `backend/tests/integration/test_reference_fixture_db.py` (new, 8 tests)
- `backend/tests/integration/test_reference_journey_db.py` (new, 10 tests)
- `docs/reports/module-restructuring/{chunk-0.4.md, capability-matrix.md §F, implementation-ledger.md, evidence/chunk-0.4/}`

No existing application code, existing tests or migrations changed. Existing suites were not edited (not authorised).

## Skills used

- `opsyn-gis-lifecycle`: fixture scope, independent quantities, explicit connectivity, isolated PostGIS.
- `supabase-postgres-best-practices`, security/RLS: the app-role probe via `SET LOCAL ROLE` in a savepoint.
- `systematic-debugging`: each failure traced to its cause before changing anything; changes were test- or script-side only.
- `verification-before-completion`: `--runxfail` to prove each xfail's reason; committed idempotency instead of assuming it.

## Limitations

- D6 (existing-pole reuse) is still not demonstrated; PF-2 blocks the auto path that creates reuse.
- The fixture's "proposed equipment" is created by the probes (manual operations), not stored in the fixture. That's intentional:
  the fixture is the existing network plus survey, and proposals belong to designs.
- The seeder has not been run against the dev database; that's a separate step for frontend chunks, with your agreement.
- The fixture relies on `scripts/seed.py` for tenant A, its users and permissions, as the existing suites do.

## Next dependent chunk

0.5: reconcile the historical plans against the matrix and record the open decisions (including PF-2 handling, the PF-1 harness
fix, wiring the lifecycle suites into CI, and the authoritative inventory family). Then replace the provisional Group 1–6
rows with evidence-based chunks.
