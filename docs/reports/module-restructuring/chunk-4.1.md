# Chunk 4.1: Reported, verified and accepted progress quantities

Status: complete and verified. Date: 2026-11-11. Migration: none (computed from existing records).

## Acceptance criteria (ledger)

Per-line quantity states reconcile to the baseline. Review plan §8: track estimated, approved, …, verified installed and
accepted final quantities separately; §9: compute progress from defined quantities and distinguish reported, verified and
accepted progress; quantity differences per line ("a single variance percentage is insufficient").

## What was built

`backend/app/modules/deployment/quantities.py` `reconcile()` and `GET /designs/{id}/deployment/quantities`
(`network.view`). For every line of the package's **released** baseline (chunk 3.1 binds it), from the line's sources
(`boq_item_sources`: feature, lineage, contribution, chunk 2.1):

- **baseline**: the released line quantity (never moves);
- **reported**: contributions of sources in INSTALLED, VERIFIED or (after handover) ACTIVE;
- **verified**: contributions of sources in VERIFIED or ACTIVE;
- **accepted**: once the package is accepted as built, the as-built child BOQ's quantity for the same line key, with the
  signed **difference** to the baseline; lines that exist only as built (added scope) appear as added.

Field measurement: in a contribution that contains a cable's designed route (`route_length`, `mapping:engineering_m`,
`length_class:bulk`), the cable's installed length replaces the route where the field captured one -- the substitution the
as-built BOQ makes -- so reported/verified and accepted reconcile. Allowances keep their released quantity.
A reused live asset (`reference` lines) is **existing**, not construction progress. A line's quantity that no feature
accounts for (manual lines) is returned as **unattributed** ("not measured in the field"), never guessed. Totals are
given per group and unit for engineering lines (priced lines restate the same quantities in products).

Frontend: typed contract (`QuantityLine`, `DeploymentQuantities`), `designApi.deploymentQuantities`,
`useDeploymentQuantities` (refreshed by every deployment action), and a "Quantities against the baseline" table in the
Deployment drawer (Baseline / Reported / Verified / Accepted / Difference per line; existing plant and unmeasured
quantities said in words; accepted blank until the as-built is accepted).

## Also corrected: the independent length reference in the tests

The first run compared stored lengths with a spherical haversine and failed by 0.55 %: near the equator a
north-south metre on the sphere is ~0.56 % longer than on the WGS84 ellipsoid that `::geography` measures. The 3.7
journey had passed only because its lines run in mixed directions (its "≤ 0.3 %" comment was wrong). New
`tests/integration/geodesy.py`: Vincenty's inverse formula on WGS84, computed without PostGIS; both suites now compare
within half a centimetre (lengths are stored `numeric(12,2)`; a category total allows half a centimetre per cable).

## Evidence (`evidence/chunk-4.1/`)

- DB suite `test_progress_quantities_db.py` (independent values: WGS84 geodesic lengths computed in the test, counts by
  hand, the as-built BOQ row read directly): nothing before release; all lines 0 reported/verified after release; the
  reused pole existing; the manual permit (2) unattributed; installing one device reports it but doesn't verify it; an
  accepted field route reports the installed length in the engineering AND the priced product line; verifying moves it
  to verified; accepted = the as-built BOQ row with the signed difference; after handover the numbers hold and totals
  add up from the lines. **5 passed**; with the 3.7 journey on the new geodesy: **19 passed, 1 skipped**.
- Red checks on a copy of the code in the container (`red-green.txt`): installed length ignored → fails; installed counted
  as verified → fails; accepted not read from the as-built BOQ → fails; real code 5 passed.
- Vitest: new `deployment-quantities.test.tsx` (3). Full frontend: **375 passed** (33 files), typecheck and build exit 0,
  lint 0 errors / 544 warnings.
- Browser: `reference-journey.e2e.ts` extended: after acceptance and a reload the table shows the lengthened feeder's
  positive difference, devices 1/1/1 with 0 difference, the reused pole "existing, not built", and the as-built BOQ
  number; **1 passed** (4.1 min). Red: the table hidden → fails at the feeder row (`browser-red.txt`); source restored.

- Full backend CI: **1501 passed, 4 skipped, 1 xfailed**, Ruff passed (`backend-full.txt`, 8 m 46 s).
- Full browser suite: **three clean runs: 19 passed, 1 skipped each** (`browser-run-1..3.txt`; 19.9, 16.4, 15.2 min).

## Notes

- No migration: everything is derived from the baseline lineage (2.1), lifecycle states and installed lengths (3.x).
- Weighted milestones (§9 "or weighted milestones") are not modelled; progress is by defined quantities only.
- Material issued/returned quantities are 4.2.
- New unfixed item U12 (bulk-priced cable spare: baseline keeps it, as-built drops it) is in `unfixed-issues.md`.
