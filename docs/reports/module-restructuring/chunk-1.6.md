# Chunk 1.6: Shared validation proven across auto, manual and import

**Status: verified; complete.** Test-only chunk. No product code changed, because the paths already share one validation service.

## What was proven

The same small network, with the same two defects, was written through each of the three ways a design gets its features. The test then
compared **each path's own stored findings**: every path validates as its last step, and the test re-runs nothing.

| Path | Entry point |
|---|---|
| AUTO | `auto_design.apply_output(..., method="AUTO")`, which the engine task runs with a finished run |
| IMPORT | `auto_design.import_run(...)`: a completed FTTx designer run brought into a design |
| MANUAL | `operations.apply_operation`: ADD_ASSET ×3, DRAW_CABLE box-to-box and drop, as the editor does |

Network: FDT-1 → FAT-1 (box-to-box), plus FAT-2 on its own.

The two defects:

- **Defect 1:** drop DROP-1 from FAT-1, about 398 m due north. The default limit is 150 m.
- **Defect 2:** FAT-2, which nothing feeds.

Results (`backend/tests/integration/test_validation_paths_db.py`, 7 tests):

- **Every path** reports exactly two defect findings, written here from the rules rather than read from the code:
  - `ERROR DROP_TOO_LONG` on DROP-1, rule `max_box_to_customer_distance`, message "Drop DROP-1 is 398 m; the limit is 150 m.".
    The length matches an independent WGS84 meridian-arc computation to within 0.5 m.
  - `ERROR FAT_NOT_FED` on FAT-2.
- The defect findings are **identical across the three paths**: severity, code, rule, feature (by code), message and metadata.
- **All ERRORs are identical** across the paths, so no path adds or misses an error.
- **Warnings:** auto and import are identical in every finding. Manual differs by exactly one: `WARNING HAND_DRAWN_ROUTE` on B2B-1, because the
  editor drew that cable straight by hand (`MANUAL_GEOMETRY`), while the engine's cable counts as routed. That difference is intended and is pinned.
- **The test catches divergence (mutation check):** when the auto path was made to skip its own validation, 4 of the 7 tests failed. The file was
  restored afterwards and checked to hold no mutant marker.

## Evidence

- `test_validation_paths_db.py`: 7 passed (real PostGIS, reference fixture tenant, rolled back).
- Backend CI: **1242 passed**, 3 skipped, 2 xfailed, 0 failed.
- No frontend or browser change in this chunk; the acceptance criterion is backend behaviour.

## Notes

- First attempt: the test's reference length used a spherical earth and was 2.2 m (0.55%) longer than PostGIS geography. That was the test's
  error, not the product's: geography uses the WGS84 ellipsoid. It now uses the ellipsoid's meridional radius.
- **Out of scope, observed:** entry-path *refusals* differ in kind, not in validation. The engine adapter **skips** a zero-length cable with a
  warning; the manual editor **refuses** bad input with 422. Neither reaches the shared validation. The review plan's "validate geometry at every
  entry path" (field capture included) is for 3.2 and 6.1 to check.
