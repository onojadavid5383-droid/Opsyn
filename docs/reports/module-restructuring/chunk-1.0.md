# Chunk 1.0 — Tenant-safe references (migration 0110)

**Status: implemented and verified; awaiting approval.** One pre-existing intermittent test failure (PF-4) was found and recorded,
not caused by this chunk.

## User-visible behaviour

None for normal use. The database now **refuses** any lifecycle row that references another tenant's data, which used to be
accepted (capability matrix T1). Same-tenant behaviour, including `ON DELETE`, is unchanged.

## Migration `0110_tenant_safe_references.py`

- Allocated from the real graph (head `0109`, `0110` free).
- **38 domain references** across 18 tables, to 11 referenced tables, become `(tenant_id, column) → table(tenant_id, id)`, backed by
  `UNIQUE (tenant_id, id)` on each referenced table. Same constraint names. Each `ON DELETE` is kept; `SET NULL` becomes
  `SET NULL (column)` (Postgres 16 everywhere), so `tenant_id` is never nulled. Added `NOT VALID`, then `VALIDATE` (lighter lock).
- **Pre-check:** existing cross-tenant references abort the migration with constraint and row counts, never guessed fixes.
- **Downgrade** restores the original single-column keys and actions and drops the unique constraints.
- **Out of scope, recorded:** 24 actor references to `users` (attribution; platform actors may legitimately span tenants), and the
  polymorphic `approval_requests.subject_id` (no FK).

## Acceptance criteria and evidence

| Criterion | Evidence |
|---|---|
| Cross-tenant reference refused by the database | `test_tenant_safe_references_db.py`: 7 reference kinds (network connection, cable endpoint, containment, design membership, approval, design→project, BOQ→project) × {`opsyn_app`, owner}, plus BOQ→product. Each asserts a **foreign-key violation of the named constraint**. T1 strict xfail removed from `test_reference_fixture_db.py`; it passes |
| Same-tenant and ON DELETE unchanged | Positive control passes; deleting a cable endpoint nulls only `source_asset_id` (tenant kept); a port cascades with its asset |
| All 38 keys tenant-scoped and validated | Catalogue test reads the migration's `REFERENCES` (via `ast`, no import) and checks all 38 are 2-column, `tenant_id`-first and validated |
| Fails loudly on bad data | Planted cross-tenant row → `RuntimeError … net_connections_dest_asset_id_fkey: 1 row(s)`; revision stays 0109; row untouched |
| Upgrade → downgrade → upgrade | Rehearsed on the seeded GIS DB. The new tests are **red at 0109** (17 failed) and **green at 0110** |
| Full CI green | Fresh run: **1161 passed, 3 skipped, 5 xfailed, exit 0** |

## PF-4: pre-existing intermittent failure (not caused by this chunk)

`test_design_db.py::test_boq_and_validation_on_a_working_set` failed in one of two full runs. Repeated in isolation, it fails 2/6 at
0110, 1/6 with 0110 downgraded away, and 1/8 with the engine at HEAD, so it's independent of 0110 and of chunk 0.7.

Hypothesis (evidence-backed, not yet proven causally): `engine_bridge.py:108` loads inputs `ORDER BY layer_key, created_at, id`.
Inputs saved in one transaction share `created_at`, so road order follows random UUIDs, road ids vary per run (seen: 2, 5, 7, 8),
and the engine's street attribution tie-breaks differently. This likely also explains the run-to-run variation seen in 0.7 and 0.8.
Proposed as its own small chunk (deterministic input order), since the fix touches input storage.

## Files changed

- `backend/alembic/versions/0110_tenant_safe_references.py` (new)
- `backend/tests/integration/test_tenant_safe_references_db.py` (new, 18 tests)
- `backend/tests/integration/test_reference_fixture_db.py` (T1 marker removed)
- Reports: this file, `evidence/chunk-1.0/results.txt`, ledger, matrix

## Limitations

- **ORM models still declare single-column keys.** Every database built by migrations (dev, CI, prod) has the composite keys. A
  database built *only* from `Base.metadata.create_all` wouldn't, and none is in use. Aligning the models is noted for 6.x.
- **Locks:** `ADD CONSTRAINT UNIQUE` takes a table lock while the index builds. That's fine at current volumes; to be checked against real
  volumes in the release runbook (6.6).

## Skills used

- `supabase-postgres-best-practices`: FK-index and constraint guidance (unique target per referenced table; `NOT VALID` then `VALIDATE`).
- `opsyn-gis-lifecycle`: tenancy via the restricted role; additive migration with rehearsal.
- `systematic-debugging`: the regression was isolated by repetition against 0109 and the HEAD engine before any conclusion.
- `verification-before-completion`: red at 0109 / green at 0110; a bad-data refusal proven; two full CI runs reported as they came.

## Next dependent chunk

**1.1: lifecycle state machine consistent** (reject and withdraw use legal transitions). Or, if you prefer, first a small **PF-4 fix
chunk** (deterministic input ordering), which would also make the engine reproducible across runs.
