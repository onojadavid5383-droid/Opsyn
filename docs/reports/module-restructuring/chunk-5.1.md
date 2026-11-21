# Chunk 5.1: Asset history from construction to maintenance (UI)

Status: complete and verified. Date: 2026-11-15. Migration: none.

## What the user sees

A live asset's (or cable's) details panel on the network map has a **Timeline** section, above the raw History. It
reads the record's life oldest first, each step with who and when:

| Step | Read from |
|---|---|
| Designed in *design* · *project* | the record's origin design (`origin_design_id`, or `design_id` before it is live) and its `create` audit row |
| Released in package *PKG* | the package it was released in (`deployment_id` → `deployments.started_at/by`) |
| Installed | `installed_at/by` |
| *Optical power* test passed / failed (with the evidence count) | `field_tests` on it |
| Blocking / minor defect raised, fixed, fix verified, waived | `field_defects` on it |
| Position / route corrected, substituted, connection changed in the field (reported by whom) | accepted `field_submissions` on it |
| Verified (with the override reason, if any) | `verified_at/by`, `verify_override_reason` |
| Accepted as built with *PKG* | the package's `accepted_at/by` |
| Put in service by handover of *PKG* | the handover batch whose `id_map` put it in service (ADD) |
| Changed / reused / retired by handover of *PKG* · from *maintenance design* | later handover batches from other designs (MODIFY / REUSE / RETIRE) |
| Edited / status changed / moved / removed (fields changed) | direct edits on the live record (`network_audit_log`, no design) |

Nothing new is stored: it is read from the records the lifecycle already keeps. Endpoint:
`GET /network/{assets|cables}/{id}/timeline` (`network.view`); tenant-scoped -- another tenant's id, an unknown id
and a malformed id are all 404.

## Two rules worth knowing

- **Order:** by lifecycle phase first (designed → released → installed → tests, defects and field changes → verified
  → accepted → in service and after), then by time. A step can't precede the one it depends on whatever the clocks
  say: some steps are stamped with the transaction's time (`now()`), others with the clock (`clock_timestamp()`), and
  within one transaction those disagree. In service onwards is by time.
- **Handover vs. edit:** a maintenance handover changes the live record through the same audit trigger as a manual
  edit (no design on the row). Those rows are written in the handover's own savepoint, which also writes its
  `promoted` summary, and rows of one (sub)transaction share `xmin` -- so a trigger row sharing its `xmin` with a
  `promoted` row is the handover's (shown as "Changed by handover of …"), not an edit.

## Fixed along the way

- Found on the dev stack in the browser run (not by the first DB test): the actor-name lookup used unqualified outer
  columns, and `created_by` bound to `staff_profiles.created_by` inside the subquery → "more than one row returned"
  (500) on a tenant whose profiles were recorded by their own users. Every outer column is now qualified, and the DB
  test sets up such profiles.

## Evidence (`evidence/chunk-5.1/`)

- New `test_asset_timeline_db.py` (3): a FAT built through release, tests, a blocking defect (fixed with evidence,
  verified by the inspector), a field correction, verification, acceptance and handover; then a maintenance design
  changes it and a later handover publishes that; then a direct edit. Asserts the steps in lifecycle order with their
  titles, that every step names a person (and the fix's verifier is not its fixer, DC-39), and 404 for tenant B /
  unknown / malformed ids.
- Red checks (`red-green.txt`): unqualified name columns → 3 failed ("more than one row returned"); no `xmin` rule →
  the maintenance change shows as an edit before its handover; time-only ordering → "installed, verified" before
  "designed". Green: 3 passed.
- Frontend: `LifeTimeline.tsx` (section + list), `useTimeline` (invalidated by edits to the asset/cable),
  `networkApi.timeline`, `NetTimeline` types. New `asset-timeline.test.tsx` (3). Vitest 423 passed; ESLint 0 errors
  (544 warnings, unchanged); tsc clean (`frontend.txt`).
- Browser: the reference journey's step 10 opens the published FAT from the live map search ("Show details"), reads
  designed → released → installed → accepted → put in service in order with names, then the same after a reload
  (`asset-timeline.png`).
- Backend gate (`pytest tests/unit tests/integration tests/e2e`, the CI command): **1634 passed, 8 skipped,
  1 xfailed**, 0 failed (`backend-full.txt`). Running the whole `tests/` tree instead also collects 10 legacy tests
  outside the gate that fail on their own (U26).
- Browser, full suite, three clean runs: run 1 **21 passed, 1 skipped** (7.9 min); run 2 **21 passed, 1 skipped**
  (9.2 min); run 3 **21 passed, 1 skipped** (6.8 min** (`browser-run-*.log`).
  - Runs 2 and 3 first could not start: the field-collection workstream, editing this same checkout, had an
    in-progress test file that fails `tsc`, which `npm run build` runs first (U27). They were repeated on a fresh
    `vite build` of the same source with the same environment (only the type check skipped), served by `vite preview`.
    A first repeat failed at sign-in because Git Bash rewrote `VITE_API_BASE_URL=/api/v1` into a Windows path; the
    run script now stops that and refuses a bundle containing one. One run 3 attempt spanned a sleep of the machine
    overnight and was discarded (`browser-run-3-aborted-by-sleep.log`).
