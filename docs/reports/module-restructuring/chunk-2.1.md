# Chunk 2.1: Revision-bound BOQ baseline with feature lineage (DC-5)

**Status: implemented and verified; complete.** Migration **0115**.

Submitting a BOQ now writes a **relational baseline** instead of only a JSON payload. The baseline is bound to the approval request and to the exact
**frozen design version** it counts. Each line has a Decimal quantity, a unit, an origin, a measurement rule, and the features it counts
(many-to-many, by row id and lineage id). As DC-5 decided, the unused 0099 tables (`project_boq`, `boq_items`) are altered and reused; no parallel
tables were added.

## What changed

| Area | Change |
|---|---|
| `alembic/versions/0115_boq_baseline_lineage.py` | `project_boq`: `design_version_id` (FK to the version; a design can't be hard-deleted from under a baseline, while tenant deletion still cascades), `approval_request_id` (FK, **unique**), `revision`, `rule_version`, `content_hash`, `origin` (`submitted` \| `backfill`), and status `withdrawn`. `boq_items`: `line_key` (**unique per baseline**), `group_name`, `origin` (`derived` \| `allowance` \| `manual`), `rule`, `purchase`, `pieces`, `fiber_count`; quantity stays `numeric(15,3)`. **New `boq_item_sources`**: line ↔ feature (`asset` \| `cable` \| `live_asset`), feature id, lineage id and its contribution, with a composite tenant FK and RLS in the 0107 shape. **Backfill** of every existing BOQ request from its payload, **verified inside the migration**: line count and quantity total per request must match, or the upgrade fails |
| `design/boq_lines.py` (new) | **One** set of BOQ rules (`RULE_VERSION = boq-quantities/1`): a pure `aggregate()` from feature rows to lines with lineage, using exact Decimal (cable metres = the sum of `length_m`, `numeric(12,2)`). It is fed either by the working set (the drawer and review payload) or by a frozen snapshot (the baseline), so what reviewers see and what is recorded can't drift apart. Deterministic line keys; `content_hash` |
| `design/boq_service.py` | `quantities()` now uses that aggregator. Its output shape is unchanged, so the drawer, recalc deltas and the payload are unaffected |
| `design/boq_baseline.py` (new) | `write()` builds the lines **from the request's frozen version snapshot** (immutable since 0114) and upserts by line key, removing stale lines and sources. It refuses (409) to change a decided baseline whose content would differ, or to regenerate a backfilled one (no lineage). `set_status()`; `baseline()` read |
| `approval/service.py`, `router.py` | `submit_boq` writes the baseline, and the audit records its id, hash and rule version. Approve, reject and withdraw mirror the status (approved also records who and when). `GET /approvals/{id}/baseline` |

## Evidence

- `test_boq_baseline_db.py` (8 tests):
  - The baseline is bound to the request and to its frozen version.
  - Its lines are **exactly what the reviewers were shown** (the request payload).
  - FDT/FAT sources are the design rows with their lineage ids. Cable metres equal the exact Decimal sum of the counted cables' `length_m`, each cable contributing its own length. The reused and changed live assets are sources of kind `live_asset`, not bought. Quantities are `numeric`.
  - **Regenerating is idempotent**: the same ids, lines, sources and hash, and no new rows.
  - Status follows the request (approved records `approved_by` and `approved_at`; rejected; withdrawn). A decided baseline that would change is refused.
  - **Version-bound:** after reopening and adding a FAT, the approved baseline regenerates to the same hash and still counts 2 FATs.
  - Cross-tenant source refused by the composite FK; RLS hides other tenants' sources from `opsyn_app`.
- `test_boq_backfill_migration_db.py` (2 tests, a real rehearsal, about 77 s):
  - A scratch `…_gis_test` DB is built to head, taken back to **0114**, and given two BOQ requests exactly as 0114 code wrote them (payload only; one rejected, one approved).
  - `alembic upgrade 0115` backfills both: status mapped, bound to the version, every line equal to its payload line (item, code, group, unit, purchase, exact quantity), origin derived, rule `backfill:payload`, no sources.
  - Downgrade then upgrade backfills the same again.
- `tests/unit/test_boq_lines.py` (4 tests):
  - 0.10 m + 0.20 m = **0.30** exactly.
  - Shuffled input gives the same keys and hash.
  - A changed feature changes the hash.
  - The drawer shape is unchanged.
- Approval, approval concurrency, asset reuse, asset change, reference journey and deployment suites stay green with the baseline written on every BOQ submission (60 passed alongside the baseline suite).
- **Bug caught by the tests before use:** `set_status` used one parameter as both varchar and text, which asyncpg refused. Fixed with an explicit cast.
- **Lint:** an unused import left by the refactor would have failed CI's `ruff check app/`. Removed; `All checks passed!`.
- Dev DB migrated to **0115**. Dev data had 0 BOQ approval requests, so the dev backfill was a no-op; the rehearsal above is the proof.
- See *Full runs* below for CI and the browser suite.

## Full runs

- **Backend CI:** **1271 passed**, 3 skipped, 2 xfailed, 0 failed, including the backfill rehearsal (the job now takes about 7.5 min, up from about
  4.5, mostly the rehearsal's database build).
- **Browser:** **3/3 runs, 7/7 journeys**. The BOQ drawer journeys read `quantities()` through the new aggregator, and the review journey submits
  and approves. No UI files were edited during the runs.
- **Frontend:** no app code changed in this chunk.

## Notes and carried gaps

- No allowances yet: the cable rule is route length only (`route_length`). Slack and loops come as separate `allowance` lines in 2.2.
- No catalogue mapping or rates (`product_id`, `unit_cost` unused): 2.3. No manual overrides (`origin manual`): 2.4. UI to drill from a line to its
  features: 2.5 (the read endpoint is ready).
- Sources carry feature ids without FKs on purpose: a baseline is a record and must outlive later edits of the working set. The lineage id
  survives promotion (1.3), so a line can still be traced to the live asset after handover.
- Backfilled baselines have no lineage (the old payload never kept any) and are never regenerated.
- The engine's per-street table stays in the request payload only. It is a presentation of the engine's own BOQ, not baseline lines.
