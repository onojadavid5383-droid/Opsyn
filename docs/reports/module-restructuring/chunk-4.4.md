# Chunk 4.4: Multiple packages, dependencies, partial handover

Status: complete and verified (2026-11-14). Started 2026-11-13. Migration: 0130 (follows `if_collection_0002`).
Decisions (the user's, 2026-11-13, `plan-reconciliation.md` §4a): DC-40 packages are proposed by FDT area and the
engineer can adjust them; DC-41 dependencies come from connectivity plus manual additions; DC-42 only handover waits
for upstream packages.

## Acceptance criteria (ledger)

A downstream package can't activate before its upstream is in service.

## What was built

**Migration 0130**
- `net_assets`, `net_cables`, `design_asset_refs` gain `deployment_id`: the package an item was released in (kept after
  handover: which package built this asset). Backfilled for all existing packages with the audit triggers off and
  `updated_at` untouched; validated (no row of a design under construction left without a package).
- `deployments.label`; `deployment_dependencies` (package, upstream package, origin connectivity/manual, reason; no
  self-dependency; forced RLS; composite tenant FKs).
- `uq_deployments_open` (one open package per design) dropped. An item still belongs to one package only.
- Approval requests: as-built BOQs are excluded from the one-pending-request-per-design rule and get one pending
  request per as-built revision, so two packages can have their as-built BOQs in review together.
- Downgrade refuses while a design has more than one package or more than one BOQ in review. Rehearsed down and up on
  the disposable DB. Dev DB: 0129 → `if_collection_0001` → `if_collection_0002` → 0130 (a dump was taken first:
  `/tmp/dev-before-0130.dump` in the postgres container); backfill: 1,417 assets, 3,236 cables, 42 changes, 114 packages.

**Backend**
- `deployment/packages.py` (new): what a release takes (`choose`: named items, or everything unreleased; a device
  brings what it contains), proposals (`propose`: feeder side first, then one per FDT area), dependencies
  (`derive_dependencies`, `add_dependency`, cycle refusal), `blocking`.
- Dependencies follow the feed, upstream first: a cable's package depends on its source device's package; its
  destination device's package depends on the cable's package. So an FDT area waits for the feeder side.
- `deployment/service.py`: `release_basis` (later packages are released against the first package's approved version
  and baseline); `deploy(items, label, depends_on)` in a savepoint; `open_deployment` / `_require_open` /
  `item_package` / `one_package` resolve the package; `progress(package_id)` adds `packages`, `release` and
  `waiting_for`; `advance` checks each item against its own package; `accept_asbuilt(package_id)` and
  `promote(package_id)` are per package; handover is refused while an upstream package is not in service (DC-42);
  only that package's rows, connections with both ends live, and live-asset changes are applied; the design becomes
  DEPLOYED with its last item.
- Tests, evidence, field submissions, inspections, defects, materials and quantities follow the item's or the named
  package. An as-built BOQ counts its own package's items (`boq_baseline.write`, `compute_boq(deployment_id)`); an
  as-built BOQ can still be decided after another package's acceptance moved the design's current version.
- A design with packages can't be reopened for editing.
- API: `POST /designs/{id}/deploy` takes `items`, `label`, `depends_on`; `GET …/deployment/proposals`;
  `POST …/deployment/dependencies`; `?package=` on deployment, quantities, materials, inspections, defects, progress,
  accept and promote.

**A design released in one go behaves exactly as before**: releasing with no item list releases everything, and with
one package nobody has to name it. The 142 existing deployment, acceptance, handover and approval tests pass unchanged.

**Frontend**: the release dialog offers everything not released yet or a suggested package (name it, adjust its
items); a Packages list (state, items, what each needs before handover; choose which one is shown); "More to release";
an accepted package that waits says so and offers no handover; the handover confirmation says that only this package
goes live.

## Found and fixed while building

- Accepting one package was blocked by missing tests on devices not released in any package (my filter let unreleased
  items through). Found by the new DB test before any run counted; fixed.
- **Compatibility with the merged field-collection module:** its startup preflight (`field_collection/readiness.py`)
  accepts only the revisions it lists. With 0130 as the head it would have refused to start once collection is
  switched on. After review (0130 touches nothing in `fc_inbox` or under that module's grants and policies), `'0130'`
  was added to `SUPPORTED_REVISIONS` with a note. Its 88 unit tests still pass. **Its workstream keeps its own master
  copy: this edit must be carried there or it will be lost at the next copy-over** (see
  `merge-check-field-collection.md`).

## Evidence (`evidence/chunk-4.4/`)

- DB suite `test_packages_db.py` (10): proposals; a release takes only its items and refuses cleanly; an FDT area
  depends on the feeder side, a reason is required by hand, a cycle is refused; field steps follow the item and
  package-level actions must name the package; the downstream package is accepted but not handed over before its
  upstream, and its as-built BOQ counts its own items; partial handover moves only that package, the design stays
  APPROVED, two as-built BOQs are in review together; the downstream package then goes live and traces to the OLT;
  quantities per package; releasing the rest and DEPLOYED with the last item; tenant B sees no dependencies.
- Red checks (`red-green.txt`): handover not waiting for upstream; handover moving every row of the design; no derived
  dependencies; cycles allowed; an as-built BOQ counting the whole design; a package-level action silently picking a
  package -- each fails; real code 10 passed. Migration 0130 down to `if_collection_0002` and up again.
- Existing suites on the new code: 142 passed, 1 skipped, unchanged.
- Vitest `packages-ui.test.tsx` (4). Full frontend **396 passed** (37 files); typecheck exit 0; lint 0 errors / 544
  warnings.
- Full backend CI: **1627 passed, 8 skipped, 1 xfailed**, Ruff passed (`backend-full.txt`, 11 m 05 s).
- Browser: new `packages.e2e.ts` -- two packages released in the UI from the suggestions, the downstream one accepted
  first and shown/refused as waiting, the feeder side handed over in the UI, then the area package; only those items
  live, the rest still to release, the design still open; the FAT traces to the live closure. Passed (46 s). Red: the
  "waits for" message disabled → fails at that assertion (`browser-red.txt`); source restored.
- **Full browser suite: four clean runs on the final app code -- 4, 6, 10, 11: 21 passed, 1 skipped each** (7.0-8.0
  min). Not counted (`not-counted/`):
  - runs 1-3: two specs waited for URLs ending in `/deployment/accept` and `/deployment/materials`; since 4.4 the app
    adds `?package=…`, so they never matched. **Fixed in all 35 waits of the suite**: they now match the path and
    ignore query parameters;
  - run 5: the test command did not start (exit 127, empty log);
  - runs 7 and 9: the test web server on :4173 stopped accepting connections; Windows logged a "LiveKernelEvent"
    (kernel/driver fault) at 09:22 and 09:44, in those runs (U22);
  - run 8: two sign-in requests through the test server's proxy got no response while the backend answered directly.
    The proxy target is now `127.0.0.1:8000` instead of `localhost:8000` (test setup only); runs 10 and 11 ran with it.

## Limits (see `unfixed-issues.md`)

- The merged field-collection module calls `_require_open(db, design)` without naming a package: on a design with
  several packages in construction it is refused ("say which one"). It works as before on single-package designs.
- A dependency follows the direction a cable was drawn (source to destination). A cable drawn "backwards" across two
  packages gives a dependency the other way round; an engineer sees it in the Packages list before releasing.
- The UI can't add a manual dependency yet (the API can).
