# Chunk 2.2: Lengths and allowances

**Status: implemented and verified; complete.** Migration **0116**.

**Decision (user, 2026-11-06):** allowances are **zero until configured**. The mechanism exists, but no design gets allowance values by default,
so BOQ quantities don't change until someone sets them for a design.

## What changed

**Three lengths, kept apart by the database.** Until now `net_cables.length_m` was the only length. As-built capture replaces `geom`, so after
capture `length_m` silently became the installed length and the designed route was lost.

| Length | Where | Meaning |
|---|---|---|
| route | `net_cables.route_length_m` (new) | geodesic length of the designed route: `design_geom` once released, else `geom`. The BOQ's `route_length` line |
| engineering | BOQ: route + allowance lines; `compute_boq().cable_lengths[].engineering_m` | route + each allowance, applied once |
| installed | `net_cables.installed_length_m` (new) | geodesic length of `asbuilt_geom`, NULL until captured. Reported, never a BOQ quantity |
| (current) | `net_cables.length_m` (unchanged) | the current geometry; validation keeps using it |

The existing length trigger maintains all three (now also on `design_geom` / `asbuilt_geom` changes). Existing rows were backfilled with the row
audit muted.

**Allowances.** These are the design's `boq_allowances` (new `designs` column, `{}` = none), set with `GET/PUT /designs/{id}/boq-allowances`
(`design.edit`, editable designs only, validated and audited). Each one becomes **its own BOQ line** (origin `allowance`, its own rule) listing the
cables it applies to and how much each contributes:

| Rule | Applies | Once per |
|---|---|---|
| `slack_per_end:{TYPE}` | a non-drop cable's end at a device of TYPE (design or live device) | cable end |
| `drop_service_loop` | each drop (drops get no end slack: the loop is theirs) | drop |
| `aerial_sag` | an AERIAL cable: % of its **route** length, never of another allowance | cable |

Allowance values are recorded in version snapshots, so a **baseline counts with its own version's allowances**. The baseline also stores
the values it used (`project_boq.rule_params`), and `RULE_VERSION` is now `boq-quantities/2`. A decided baseline keeps its recorded rule version: an
unchanged regeneration doesn't touch it.

Files: `0116_cable_lengths_and_allowances.py`, `boq_lines.py` (allowance parsing and lines, `cable_lengths`, loaders return `Rows`),
`boq_service.py` (`compute_boq` adds `cable_lengths` and `allowances`), `boq_baseline.py`, `versions.py` (snapshot and restore of allowances),
`service.py` and `router.py` (endpoints), ORM `Design.boq_allowances` and `NetCable.route_length_m` / `installed_length_m`.

## Evidence

- `test_cable_lengths_allowances_db.py` (11, real PostGIS). Every cable in the fixture runs **due north–south**, so its length is a WGS84 **meridian arc**,
  computed independently in the test:
  - Route lengths match within the database's 1 cm rounding.
  - Default: no allowance lines; engineering = route.
  - Six invalid settings are refused with 422.
  - With FDT 15 m, FAT 10 m, drop loop 5 m and sag 2 %, the hand count gives FDT slack 15, FAT slack 30 (3 FAT ends), drop loop 5, and sag lines that are exactly 2 % of the route per cable type.
  - Engineering = route + allowances, exactly.
  - Computing again gives the same.
  - The submitted baseline has the allowance lines (FAT slack sources: B2B-1 10, B2B-2 20) and records the values used.
  - **Installed:** after release, B2B-2 is captured as built with a 30 m detour north and back. `installed_length_m` equals the independent meridian
    sum, the route stays as designed, `length_m` follows the current geometry, the BOQ route line is unchanged, the installed
    total is reported (1 of 2 pieces), and the approved baseline regenerates to the same hash.
- `tests/unit/test_boq_lines.py` (+2):
  - Hand case: two FAT ends on one cable → 20, a live closure end via `end_types`, no sag on an underground cable, drop loop and sag 2.5 % → 0.83 (half-up), no end slack on a drop, the route line untouched.
  - Zero values give no lines.
- **Migration:** downgrade 0115 → upgrade 0116 on the lifecycle DB, clean. Dev DB migrated to **0116** (and Celery restarted: it loads the same models).
- See *Full runs* below.

## Full runs

- **Backend CI:** 1282 passed, 0 failed, **2 errors**, both in the 2.1 backfill rehearsal. That rehearsal created its "0114-era" data with
  today's code on a 0114 schema, and today's code reads the new 0116 columns. **Fixed in the test:** the data (payload-only BOQ requests, no
  baseline) is now made at head, then the DB goes back to 0114, which keeps the requests and drops the baseline structures, and up again.
  The proof is the same, and it no longer breaks on later migrations. Rerun: **2 passed**. Total: **1284 passed, 0 failed**. Lint: `All checks passed!`.
- **Browser:**
  - **First three runs:** 7/7, 5/7 and 6/7. The failing runs showed every API call taking 14–30 s, some aborted after 30 s, around 12:42.
    The parallel Claude session (separate worktree) confirmed heavy work at those times: `npm ci` 12:42:52–12:44:15, a full Vitest run and two
    docker pytest runs.
  - **Rerun with the peer holding its heavy work, and a load log every 60 s:** **3/3 runs, 7/7 journeys** (12:50–13:06), with no other workload
    in the log.
  - The two sessions now coordinate: each warns the other before heavy runs.

## Notes

- No UI yet for setting allowances or showing the three lengths. The API and `compute_boq` fields are ready for the BOQ workspace (2.5).
- Not modelled, and not asked for: elevation and vertical runs (riser) allowances. Add them as further `boq_allowances` rules if needed. The
  pattern is one line per rule, applied once.
- Validation (`DROP_TOO_LONG`, `B2B_TOO_LONG`) still judges the current geometry's `length_m`, as the engine does. Whether limits should judge the
  engineering length is an engineering decision for later.
