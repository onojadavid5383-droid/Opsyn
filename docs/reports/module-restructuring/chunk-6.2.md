# Chunk 6.2: Retire the legacy infrastructure records

DC-3, as the user decided it:
- **2026-11-18:** retire the legacy records, recording provenance and inventing no project history.
- **2026-11-19:** 6.2 retires only. The virtual cabinet plan (section 5) builds capacity thresholds and alerts on the
  live network, so they are built once, there.

The live network (`net_assets`, `net_cables`, `net_ports`) is the one record of the network. These legacy registers
are now read-only history:
- `infrastructure_sites`, `infrastructure_nodes` and `infrastructure_routes`;
- `infra_ports` and `infra_subscribers`;
- the legacy monitoring configs and alert rules.

The legacy cabinet, OLT and splitter-box tables are not part of this chunk. They stay mirrored sources (DC-3), and their
bulk upload still mirrors into the live network.

## What the user sees

- **Infrastructure page:**
  - The Sites, Nodes and Routes tabs read "(retired)".
  - Each shows a note: the register is retired and read-only, the live network is the one record, and what's listed is
    kept as history.
  - The note has an "Open the live network" button.
  - The "Add site", "Add node" and "Add route" buttons are gone, and so is "Remove" on routes.
- **Infrastructure settings:** Monitoring configs, Alert rules and Port inventory are read-only history, with a note
  saying why. There are no add, edit, delete or "Sync Ports Now" actions.
- **Dashboard:**
  - **Node availability** counts live network devices.
  - **Port utilisation** is allocated serving ports out of all serving ports on live devices.
  - The **Device capacity** chart replaces Site capacity and lists the most-used live devices by asset code.
- **Reports:**
  - **Infrastructure:** lists live devices by port utilisation. Legacy capacity alerts are shown as retired history.
  - **Metrics:** the "Active POPs and sites" and "Active live devices" figures count the live network.

## Rules

- **Writes are refused twice:**
  - **By the server (`infrastructure/retirement.py`):** every legacy write route answers **410 Gone**, with code
    `LEGACY_RETIRED` and where to record it instead.
    - Routes: create, change and delete for sites, nodes, routes and ports; `sync-ports`; and create, change and delete
      for monitoring configs and alert rules.
    - A route that names a record looks it up for the caller's organisation first. An unknown id, or another
      organisation's, stays **404**, so the tenant sweep still holds.
    - Reads stay.
  - **By the database (migration 0138):** a trigger refuses INSERT, UPDATE and DELETE on the seven tables, whoever
    connects, including the owner. It also refuses INSERT on `infra_capacity_alerts`.
    - An open legacy alert can still be resolved.
    - Referential actions still go through, because they run at trigger depth > 1. Deleting an organisation removes its
      legacy rows, and deleting a user clears `created_by`.
- **Provenance (`infra_legacy_provenance`, forced RLS):** one row per legacy record.
  - A site or node whose name is exactly the asset code of **one** live asset of the same organisation is recorded as
    `code`, with that asset.
  - No match is recorded as `none`; several matches as `ambiguous`.
  - A design copy, a deleted asset and another organisation's asset never match.
  - Routes, ports, subscribers, configs and rules have no identifier to match, so they are `none`.
  - Nothing is guessed, and no live record is created or changed.
- **Jobs:** the beat entries `infrastructure.sync_smartolt_ports` and `infrastructure.check_capacity` are removed. A
  stray call to either task does nothing.
- **Live figures (`network/live_metrics.py`):**
  - **A node** is a live device: a core or distribution type, not a place (POP, site, room or rack). Poles, chambers
    and customer equipment are not nodes.
  - **Live** means no design, not deleted, and ACTIVE, FAULTY or VERIFIED.
  - **Available** means ACTIVE or VERIFIED.
  - **Port utilisation** is allocated serving ports out of serving ports, using the 5.4 measures. Splitter inputs and
    uplinks don't count.
  - All figures are per organisation.
  - The hourly snapshots use the same definitions, and earlier snapshot rows are kept as recorded.
- **New route:** `GET /network/utilisation` (`network.view`) returns live devices by port utilisation. The legacy
  `/infrastructure/utilisation` still feeds the legacy map, as history.

## Migration 0138

- **Version chain:** follows 0137, written by the virtual cabinet workstream (0136 and 0137, applied to dev before this
  chunk).
- **Field collection:**
  - Its `if_collection_0004` is re-chained after 0138 in its worktree.
  - Its readiness list now includes 0136, 0137 and 0138 (U35, closed).
- **Contents:** the provenance table with its tenant policy, the provenance rows, and the guard function and triggers.
- **Downgrade:** drops the guard and the provenance record. The legacy rows themselves are never touched.
- **Dev database:** migrated to 0138. On dev the legacy registers were empty, so no provenance rows were recorded.
- **After this chunk:** the cabinet workstream's `0139_connection_allocation` follows 0138, so it is now the head. It was applied to dev on 2026-11-20. The next migration of this programme is **0140**.

## Not in this chunk

- **Capacity thresholds and alerts on the live network:** virtual cabinet plan, section 5.
- **Dropping the legacy tables and their code:** 6.6, retire the old code paths.

## Evidence (`evidence/chunk-6.2/`)

- **Backend:**
  - **New `test_legacy_retirement_db.py` (5 tests):**
    - every write refused by the database, with alert resolution still allowed;
    - referential actions still go through (a user's deletion, an organisation's deletion);
    - provenance: an exact match recorded; near misses not matched (design copy, other organisation, no match);
      idempotent;
    - live figures: devices counted and places, chambers, planned and deleted assets left out; allocated, not reserved,
      ports counted; per organisation; snapshot SQL agrees;
    - the retired tasks do nothing and aren't scheduled.
  - **`test_s44.py` and `test_sprint3.py`:** the legacy create, update, delete, sync and monitoring tests now expect 410
    (or 404 for an unknown record). The infrastructure report carries `devices`.
- **Red checks (`red-green.txt`):** each of these is caught:
  - the guard letting every write through;
  - the guard without the depth rule (referential actions refused);
  - provenance ignoring the organisation;
  - provenance ignoring design copies;
  - live figures counting planned assets;
  - reservations counted as used;
  - a legacy create route restored;
  - a monitoring create restored.

  The design-copy mutation was missed at first: the referential test recorded provenance before the near miss existed.
  The near misses are now made in the fixture, and the rerun catches it.
- **Frontend:**
  - Changed: the infrastructure page, the infrastructure settings page, the dashboard (KPI and Device capacity chart),
    the reports page, and `networkApi.liveUtilisation`.
  - `dashboard.test.tsx` updated, plus one new test.
  - Vitest **471 passed**; ESLint **0 errors** (528 warnings, down from 544); tsc clean.
- **Browser:** new `legacy-retirement.e2e.ts`:
  - the retired tabs and their note, with no add actions, and the way back to the live network;
  - the server's 410s (and 404 for an unknown record); reads still work;
  - the read-only settings;
  - the dashboard's port utilisation and device count agree with the API.
- **Backend gate (CI command):**
  - **6.2:** 1707 passed, 8 skipped, 1 xfailed (`gate-full.txt`). The first run's 1 failure was U36
    (`gate-full-run1-u36.txt`).
  - **Rerun with 0139 and the cabinet code in:** **1708 passed**, 8 skipped, 1 xfailed, 0 failed
    (`gate-full-with-0139.txt`).
- **Browser, full suite:** runs 7, 8 and 9 are clean: **28 passed, 1 skipped** each. Each was on a fresh build, with no
  backend reload and no 500 during the run. The suite is 29 tests, including the virtual cabinet workstream's new
  `connection-allocation.e2e.ts` and `capacity.e2e.ts`.
  - **Runs 1–3 (first batch):** 25 passed, 1 skipped and 2 failed each: `containment` and `fibre-paths`. The cause
    was U37, below. The logs are in `before-u37/`.
  - **After the U37 fix:** runs 1 and 2 were clean (27 passed).
    - **Run 3:** invalid. The cabinet workstream's edits reloaded the dev backend six times during it.
    - **Run 4:** invalid, with 12 reloads.
    - **Run 5:** the cabinet code needed migration 0139, which the dev database didn't have yet, so the backend
      answered 500 (U38).
    - **Run 6:** 0139 was applied (user, 2026-11-20). One failure, a test locator, fixed below.
- **Found and fixed during this chunk (outside 6.2's own code):**
  - **U36:** `PUT /network/ports/{port_id}/patch` (virtual cabinet) answered 422 before looking up the port. It now
    looks the port up for the caller's tenant first. The gate's tenant sweep found it; it is green in `green-u36.txt`.
  - **U37:** the uncommitted redesign that centred the asset inspector put the search results and the map popup
    under it.
    - The search now sits above the inspector (`z-index: 5`).
    - No popup is shown for the asset the open inspector already shows.
    - The `containment` and `fibre-paths` search helper clicks "Show details" only when no inspector is open.
    - Evidence: `u37-targeted/`.
  - **U38:** the dev database was behind the cabinet's code.
    - 0139 was applied to dev on the user's instruction, and the Celery containers were restarted.
    - Field-collection readiness was given '0139' by that session, with the user's go-ahead.
  - **`maintenance.e2e.ts`:** the cabinet's new "Port status" filter has a "Faulty" button, so the test now reads the
    asset's status badge (`[data-state="FAULTY"]`).
- **Frontend after the fixes:** Vitest 472 passed (51 files); ESLint 0 errors (528 warnings); tsc clean.
