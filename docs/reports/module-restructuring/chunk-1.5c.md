# Chunk 1.5c: Propose changing or retiring live assets

**Status: implemented and verified; complete.**

A design can now propose a **change** (name, description, capacity, attributes) or a **retirement** of an existing live asset, as well as
reusing it (1.4/1.5b). The live row stays untouched until handover. Handover then applies the change on the same row, with the same id and no copy
(DC-7, the in-place model). If the live asset changed after the proposal was made, handover refuses (409) and applies nothing. It reconciles; it never
overwrites.

## What changed

| Area | Change |
|---|---|
| `backend/alembic/versions/0113_asset_change_kinds.py` (**migration 0113**) | `design_asset_refs.change_kind` takes `REUSE`, `MODIFY` or `RETIRE`. New nullable columns: `proposed` (jsonb), `reason`, `base_updated_at`. DB checks: a MODIFY needs a `proposed` object, and a MODIFY or RETIRE needs `base_updated_at`. Downgrade drops non-REUSE rows. The columns are nullable so older version snapshots still restore |
| `design/operations.py` | `MODIFY_ASSET` (only fields that really differ are stored; 422 for unknown fields such as geom or asset_code, for bad values, for capacity below `used_capacity` and for "nothing would change"; 409 if the asset is retired. A reuse of the asset becomes the change; proposing again replaces it). `RETIRE_ASSET` (reason required; only ACTIVE or FAULTY, as the lifecycle graph allows). There is still one reference per design and asset; a conflicting kind gets 409 "withdraw that first". `RELEASE_ASSET` withdraws any kind and its label names the kind. All of these are tracked, so undo and redo restore them exactly |
| `design/validation_service.py` | `asset_change_problems()` is shared by validation, release and handover. Codes: `REUSED_ASSET_GONE` (all kinds), **`LIVE_ASSET_CHANGED`** (stale proposal), **`RETIRED_ASSET_IN_USE`** (live or this design's cables, connections or child devices), **`MODIFY_BELOW_USED`**, **`RETIRE_NOT_ALLOWED`**; all are ERROR. **Bug fixed:** validation used to return at `EMPTY_DESIGN` before these checks, so a design that only reuses, changes or retires live assets was never checked. The browser journey found this |
| `deployment/service.py` | Release and handover refuse with the shared problems (409). `promote` applies MODIFY (attributes merged) and RETIRE (to RETIRED) on the live rows in the handover transaction. If the counts don't match, it raises an error and the whole handover rolls back. The summary gains `modified` and `retired`, and an `live_assets_changed` design audit entry lists the ids, because the row trigger's entries carry no design |
| `design/boq_service.py`, `DesignDrawers.tsx` | BOQ: "OLT (existing, to be changed)" goes under *Existing, not purchased*. A new group **To be retired** holds "Pole (existing, to be retired)". Neither is ever bought |
| `design/service.py`, `router.py` | `GET /designs/{id}/asset-changes`: kind, proposed values, reason, base time, and the current live values (so the UI can show before → after) |
| Frontend | New `LiveAssetChange.tsx` in the live-asset popup in design mode: Reuse (poles), **Propose a change** (name, capacity, note), **Propose retirement** (reason), and Withdraw / Edit. Server errors are shown as worded. Types, `assetChanges()`, `useDesignAssetChanges` (refreshed after every operation, undo and redo). The popup now draws above the map overlays (`z-index: 4`), because the taller popup was hidden under the design summary strip |
| Tests | New `test_asset_change_db.py` (23 tests). New `frontend/e2e/asset-change.e2e.ts` (2 journeys, own design "REF design C (e2e)"). `reuse-manual.e2e.ts` now waits for `/asset-changes`, which the page requests instead of `/reuses`. `test_design.py` code guard also reads codes raised through `asset_change_problems` |

## Evidence

- **Migration:** upgrade → downgrade 0112 → upgrade on the disposable test DB (clean). Dev DB migrated to **0113**.
- **DB suite** `test_asset_change_db.py` (real PostGIS):
  - Proposing a change or retirement leaves the live row unchanged (name, capacity, attributes, lifecycle, updated_at).
  - The BOQ lists both, not purchased.
  - Undo and redo work; proposing again replaces the earlier proposal; a reuse becomes a change.
  - Every refusal above is tested, plus the DB CHECKs refusing incomplete rows.
  - Retiring the closure that ends the live feeder gives `RETIRED_ASSET_IN_USE` ("still carries 2"), and release is refused.
  - A live edit after the proposal gives `LIVE_ASSET_CHANGED`, and release is refused.
  - Handover with a stale proposal gives 409 and **nothing is applied**.
  - Handover proper: the OLT is renamed and its capacity set, the pole is RETIRED, same ids and no copies. The row audit records both (`update`, `lifecycle`); the design audit lists them; the design keeps its MODIFY/RETIRE records.
  - A design with nothing but a retirement is still validated (regression for the EMPTY_DESIGN bug).
- **Related suites:** reuse operation, asset reuse, manual design, versions, deployment, reference journey, design: all green.
- **Browser (dev backend):**
  - Pole: propose retirement → popup reason → API RETIRE → live pole still ACTIVE → BOQ "To be retired" → fresh load still proposed → withdraw → API empty.
  - Closure: retirement recorded, then the stored validation shows `RETIRED_ASSET_IN_USE` → withdraw → rename proposal → popup "Name: … → …" → API MODIFY → live name unchanged → fresh load → withdraw.
  - **Not run red at HEAD.** The endpoint and the controls don't exist there, so it would fail trivially.
- See *Full runs* below for CI, Vitest, lint and the full browser suite.

## Full runs

- **Backend CI** (`docker compose -p opsyn-mr-ci -f docker-compose.test.yml run --rm tests`): **1230 passed, 3 skipped, 2 xfailed, 0 failed**,
  with the lifecycle suites included. The 9 `test_missing_device_poles.py` failures recorded in 1.5b are gone; that WIP has been finished since.
- **Browser, full suite on a quiet machine: 3/3 runs, 6/6 journeys each** (smoke, BOQ existing, review stale step, reuse manual, and the two new
  ones). One earlier run failed because the search returned nothing within 5 s while the test container was running. That is the known
  load symptom from 1.5b, and the run passed again on a quiet machine.
- **Frontend:** typecheck OK. Lint: 0 errors, 543 warnings (all pre-existing; the new files are clean). Vitest: 315 passed, 1 failed (the known
  FTTx settings test from the tabs → accordion WIP).
- After the journeys, the dev fixture is unchanged (REF-POLE-EX1 and REF-CLO-01 are ACTIVE with their own names) and no MODIFY/RETIRE rows remain.

## Scope notes and carried gaps

- Geometry, type, code and lifecycle can't be changed through a proposal; moving or replacing plant means retiring the asset and adding a new one.
  Cables can't be modified or retired yet (assets only). The UI edits name and capacity; description and attributes go through the API only.
- Another open design that reuses an asset this design retires finds out after handover (its validation then reports `REUSED_ASSET_GONE`).
  Cross-design conflicts at proposal time belong to the handover reconciliation in 3.6.
- Staleness uses `net_assets.updated_at`. Any code path that changes a live asset without moving `updated_at` would escape it. No trigger
  maintains it; the known writers set it explicitly.
- 1.5d (classified compare) will read `design_asset_refs` from the version snapshots, which already carry the new columns.
