# Chunk 1.5b — Manual reuse of a live pole in the editor

**Status: implemented and verified; complete.**

## What changed

| Area | Change |
|---|---|
| `backend/app/modules/design/operations.py` | Operations `REUSE_ASSET` (MANUAL reference to a live pole; refuses duplicate 409, retired 409, not a pole 422, other tenant or a design row 404) and `RELEASE_ASSET`. `design_asset_refs` added to the operation Tracker, so undo/redo restore references exactly |
| `backend/app/modules/design/service.py`, `router.py` | `GET /designs/{id}/reuses` |
| `frontend/shared-types/index.ts`, `src/api/design.api.ts`, `design/designQueries.ts` | Op kinds, `DesignReuse`, `reuses()`, `useDesignReuses`; `afterEdit` refreshes reuses (operations, undo, redo) |
| `NetworkLayers.tsx`, `NetworkMapPage.tsx`, `FeaturePopup.tsx` | Search picks are tagged `source: 'live'`. In an editable design, a live pole's popup offers **Reuse in this design** / **Stop reusing**, with a plain explanation and server errors shown as worded |
| Tests | New `backend/tests/integration/test_reuse_operation_db.py`; new `frontend/e2e/reuse-manual.e2e.ts` (own design, "REF design M (e2e)") |

**Entry point:** in design mode the live network is deliberately not clickable (clicks belong to the design's features), so a live pole is chosen
with the map's **Find an asset** search, which only returns live assets. A map click on live poles in design mode is a possible follow-up.

## Evidence

- **Backend:** reuse-operation, manual-design (undo/redo), deployment and versions suites: 30 passed.
- **Browser journey (real dev backend):** search → Reuse (200) → popup "Stop reusing" → API lists the pole → BOQ "Existing, not purchased" →
  fresh load still "Stop reusing" → Stop → API empty. **Red** with the frontend at HEAD (the control doesn't exist).
- **Full browser suite on a quiet machine: 3/3 runs, 4/4 journeys.** Earlier failures happened only while the 7-minute backend CI job ran on the same
  machine: the search returned nothing within 5 s, and logins were slow.
- **Frontend:** typecheck OK; lint 0 errors (542 warnings, unchanged); Vitest 315 passed, 1 failed (FTTx settings test; your
  in-progress tabs → accordion change).
- **Backend CI:** 1192 passed, **9 failed, all in `tests/unit/test_missing_device_poles.py`**. That's your in-progress engine work (missing device
  poles; `QgsGeometry.fromPolygonXY` missing), not this chunk. `fat_generation.py`, the one shared engine file, contains only this programme's
  changes.

## Notes

The search result is chosen with the keyboard (Enter) in the journey; a mouse click on the option didn't register reliably under the map overlays.
