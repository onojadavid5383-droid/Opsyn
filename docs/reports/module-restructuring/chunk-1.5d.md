# Chunk 1.5d: Classified revision compare (add / modify / reuse / remove)

**Status: implemented and verified; complete.** No migration.

Comparing two versions of a design now classifies **every** difference as one of four kinds. This covers the design's own features and what the
design does with existing live assets (the `design_asset_refs` rows from 1.4 and 1.5c):

| Kind | The design's own features | Live assets (design_asset_refs) |
|---|---|---|
| **add** | a feature new in the later version | — |
| **modify** | moved and/or fields changed (one item, e.g. "moved 33 m; capacity") | MODIFY proposed or revised ("change name") |
| **reuse** | — | REUSE ("used as it is") |
| **remove** | a feature gone in the later version | RETIRE ("retire: <reason>") |

A live-asset proposal present in the earlier version and gone in the later one is listed apart as **withdrawn**. It is not a change to the
network. A proposal re-made differently is marked "(revised)", or "(was reuse)" when its kind changed.

## What changed

| Area | Change |
|---|---|
| `design/versions.py` | `_payload()`: a version's assets, cables **and references**, from the frozen snapshot or, for the current version, from the working set (snapshots already carry `design_asset_refs`). Pure `compare_refs()` (proposed, revised, withdrawn) and `classify()`. `compare()` now also returns `live` and `classified: {items, counts, withdrawn}`. The existing `added/removed/moved/changed` keep their meaning (the design's own features), so the map overlay is unchanged |
| `router.py` | Endpoint doc |
| `shared-types` | `DesignChangeClass`, `DesignClassifiedItem`, `DesignCompare.classified` |
| `ViewCard.tsx` (+ CSS) | The compare card shows "Changes by kind" (N added · N modified · N reused · N removed), then a group per kind. Live assets are marked "existing" with their detail, and there is a Withdrawn group. A design item whose position is known stays a button that moves the map to it |
| Tests | `tests/unit/test_versions.py` (+3: refs diff, all four classes, including a move plus a change merged into one item, and withdrawal). New `test_classified_compare_db.py` (2: a saved version vs the working set; two frozen snapshots, with withdrawn and revised). `versions.test.tsx` (+1 ViewCard). New `frontend/e2e/compare-classified.e2e.ts` |
| E2E harness | `helpers.ts` `openLivePopup()` replaces the three copies of the search-and-pick code in the specs. It allows 15 s (not 5 s) for the first match; see the notes |

## Evidence

- **DB** (real PostGIS): the saved baseline compared with the current working set gives exactly
  `add FAT · modify FDT (moved) · modify REF-OLT-01 (live) · reuse REF-POLE-EX1 (live) · remove FAT · remove REF-MH-CMP (live, "retire: collapsed")`,
  counts `{add 1, modify 2, reuse 1, remove 2}`. Frozen against frozen gives the same live classes. A later version lists the withdrawn reuse and
  the re-proposed retirement as "retire: flooded (revised)".
- **Browser (dev backend):**
  1. Baseline saved through the API.
  2. Then a FAT added, a FAT deleted and the live closure proposed for a rename, all through the API.
  3. The live pole reused **in the UI** (map search → popup).
  4. Versions drawer → *Compare with current*: "1 added, 1 modified, 1 reused, 1 removed". The pole sits under **Reused** ("REF-POLE-EX1 existing · used as it is") and the closure under Modified.
  5. **After a reload** the compare shows the same.
  6. The design is cleaned up after the run.
- **Backend CI:** **1235 passed**, 3 skipped, 2 xfailed, 0 failed.
- **Frontend:** typecheck OK. Lint 0 errors (542 warnings, pre-existing). Vitest 316 passed, 1 failed (the known FTTx settings test from the
  tabs → accordion work in progress).
- **Full browser suite, after the shared helper: 3/3 runs, 7/7 journeys each** (smoke, BOQ existing, review stale step, reuse manual, the two
  asset-change journeys, classified compare). Before the helper, 2 of 3 runs each had a "Searching…" timeout (see the notes).
- After the runs, the dev fixture is unchanged: the REF OLT, closure and pole are ACTIVE with their own names. The only reference left is the
  auto design's engine reuse in "REF design A" (from 1.4).

## Environment incident (no code involved)

Midway through the chunk, `localhost:8000` and `localhost:5173` stopped answering from Windows. The containers were healthy inside, and the
services answered on 172.26.0.1. Cause: WSL's `wslrelay` loopback forwarder was stuck. Restarting the containers didn't help. **With the user's
approval** I ran `wsl --shutdown`, then `docker compose up -d`. The frontend's port mapping then returned empty replies until the container was
recreated (`docker compose up -d --force-recreate --no-deps frontend`). The dev DB came back intact at 0113.

## Notes

- **Search latency in the journeys:** the "Searching…" timeouts seen intermittently since 1.5b were measured this time.
  - The endpoint takes about 30 ms.
  - In the failing trace, every request of the first page load took 4–5 s (BOQ, validation, summary, search). In Vite dev mode one origin serves hundreds of module requests plus tiles and API calls, and the browser's per-host connection limit queues them.
  - This is a dev-server effect. The harness now waits 15 s for the first match.
  - Whether the production build shows any of this should be measured in 6.5 (scale and performance).
- Live assets in the compare have no map position in the payload (their geometry isn't in the design snapshot), so their items are text, not
  go-to buttons.
- Not run red at HEAD: the "Changes by kind" list and the `classified` field don't exist there.
