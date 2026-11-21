# Chunk 4.2: Material issue and return reconciliation

Status: complete and verified. Date: 2026-11-11. Migration: 0128 (head inspected at 0127).
Decisions: DC-36 (records kept in OpSyn), DC-37 (bulk spare is material to return; resolves U12) — both the user's,
2026-11-11, recorded in `plan-reconciliation.md` §4a.

## Acceptance criteria (ledger)

Issued − returned − installed variance is reported per line.

## What was built

**Migration 0128** `material_movements`: one record per issue or return, against a construction package
(composite tenant FK to `deployments`) and a line of its released baseline (composite tenant FK to `boq_items`);
`kind` ISSUE/RETURN, positive exact quantity `numeric(15,3)`, unit, note, recorder, time; optional `client_op_id`
unique per tenant (retry-safe); forced RLS (0107 shape); indexes for the package and the line. New table only, no
backfill (there is no earlier record to carry over). Downgrade/upgrade rehearsed on the disposable DB.

**`deployment/materials.py`** `record()` / `listing()`, `POST|GET /designs/{id}/deployment/materials`
(`deployment.update` / `network.view`):
- only a purchased line of the package's released baseline; never reused live plant (standing, not issued);
- quantities > 0, at most 3 decimals, whole numbers for items counted each;
- ISSUE only while the package is in construction; RETURN also after acceptance or handover;
- a return can't exceed what is issued and not yet returned (the baseline line row is locked first);
- a retried submission with the same operation id returns the first record; an id reused for another package is refused;
- every movement is audited on the design; records are never edited (a correction is a new movement).

**Reconciliation** (`deployment/quantities.py`): every purchased, non-existing line now carries
`materials = {issued, returned, installed, unaccounted}`, with installed = the line's reported quantity and
**unaccounted = issued − returned − installed** (positive: material out that nobody has accounted for).
**DC-37**: for bulk-priced cable (`length_class:bulk`) the installed quantity is installed metres only (the field's length,
else the designed route) -- the minimum spare in the baseline is issued, not installed; the as-built BOQ already counts
installed metres only, so accepted = verified and the spare shows as the difference to the baseline and, until it is
returned, as unaccounted material.

**Frontend**: typed contracts (`QuantityLine.materials`, `MaterialMovement`), `designApi.recordMaterial`, and a
"Materials" section in the Deployment drawer: per-line Issued / Returned / Installed / Unaccounted, and a "Record
material" form (BOQ line, movement, quantity, note). After acceptance only "Returned to stores" is offered. One
submission keeps one operation id until it succeeds, so a retried click can't record twice.

## Fixed during the chunk

- **The material form defaulted silently to the first BOQ line.** Found by the browser journey: when the chosen line
  wasn't applied (the spec read the options before the section had loaded), 150 m of feeder cable was recorded against
  the box-to-box line, with a 201. A person skipping the picker would do the same. Now the picker starts on "Choose a
  line…" and Record stays disabled until a line is chosen. Vitest "nothing is recorded until a line is chosen": red with
  the old default (`frontend-red-default-line.txt`), green now. The spec now waits for the option before choosing it.
- U12 (bulk spare) resolved by DC-37 (see above).

## Evidence (`evidence/chunk-4.2/`)

- DB suite `test_material_movements_db.py` (6): bulk baseline = WGS84 geodesic route + 20 m spare (computed in the test);
  issue/retry/refusals (each, 0, not a number, reused pole, unknown line); over-return refused (409); installed =
  route only (DC-37) and unaccounted = 110 − installed; after acceptance accepted = verified, difference = −spare, issue
  refused, a return leaves exactly the 5 m lost as unaccounted; movement listing; tenant B sees nothing (opsyn_app + RLS)
  and a cross-tenant line reference is refused by the composite FK. With the 4.1 suite: **11 passed**.
- Red checks on a container copy (`red-green.txt`): no over-return check; retry not deduplicated; issue allowed after
  acceptance; bulk spare counted as installed -- each fails; real code 11 passed. Migration 0128 down to 0127 and up.
- Vitest: `deployment-quantities.test.tsx` now 7 (table, retry keeps its op id, returns only after acceptance, the
  chosen line is used, nothing recorded without a line). Full frontend **379 passed**; typecheck, build exit 0; lint
  0 errors / 544 warnings.
- Browser: `reference-journey.e2e.ts` issues 150 m of the feeder cable in the UI after release; after acceptance a
  1000 m return is refused on screen, a 20 m return is recorded, and after a reload the API and the table show
  150 issued / 20 returned / unaccounted = 150 − 20 − installed; **1 passed** (2.8 min). Red: the Materials section
  hidden → fails at the line picker (`browser-red.txt`); source restored. The journey's test limit is now 420 s (the
  whole §15 journey takes ~5 min on this host).

- Full backend CI: **1507 passed, 4 skipped, 1 xfailed**, Ruff passed (`backend-full.txt`, 8 m 07 s).
- Full browser suite: **three clean runs (1, 3, 4): 19 passed, 1 skipped each**. Run 2 not counted: the Playwright
  worker process crashed (Windows 0xC0000409, stack-buffer-overrun abort in Node) during the reference journey with no
  assertion failing; host had ~2 GB RAM free (`browser-run-2.txt`).

## Notes

- The row lock that stops two simultaneous returns from both passing the check isn't exercised by a test (it needs a
  committed two-connection test like 3.6's).
- An import or API from an external stores system can write the same records later (DC-36).
