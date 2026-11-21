# Chunk 5.5: Maintenance and fault changes with provenance

Status: complete and verified. Date: 2026-11-16. Migration: **0134** (`0134_maintenance_change_sets.py`).
Decisions (the user, 2026-11-15): **DC-44** a maintenance work item is a ticket in Tasks; **DC-45** records stay
direct, the plant itself changes only through a change set; **DC-46** one approval by someone other than the author.

The plan's acceptance: *a maintenance work item changes a live asset only through a controlled change set published
like a handover, keeping provenance.*

## What the user sees (live details panel)

- **Status** is shown, no longer changed here; the capacity is shown read-only in "Edit details" ("Changed through a
  maintenance change set"). Names, descriptions, attributes, "in use", relations, fibres, claims and observations stay
  directly editable.
- **Maintenance** section (devices and cables): the change sets that touch this record, each opened in place --
  status (draft, waiting for approval, approved, published, rejected, withdrawn), ticket, author, approver, its
  changes with their reasons, and a warning on any item whose record changed since it was proposed ("publishing will
  be refused"). Actions by state: **Submit for approval**, **Approve** / **Reject…** (with a reason), **Publish to the
  live network**, **Withdraw**, remove a change from a draft.
- **Propose a change**: add to an open draft, or open a new change set from a ticket number with a title; the change
  -- *Faulty (a fault)* / *Repaired* (by the current status), *New capacity*, *Replace with another type*, *Move*
  (devices: latitude / longitude), *Retire* -- and a reason.
- After publishing, the record's **Timeline** shows "Changed by maintenance ticket TSK-2026-0004 · status FAULTY;
  Water in the box after the storm; approved by E2E Inspector"; the capacity measures (5.4) source a published
  capacity as "Changed by maintenance ticket …".

## Rules (network/change_sets.py)

- DC-45: a direct edit of a live device's position, status or capacity, or a cable's route, status or fibre count,
  is refused with where to do it instead; deleting live plant is refused ("retire it through a maintenance change set").
  Sending the unchanged value is not a change (no refusal, and a re-sent cable line no longer marks it hand-drawn).
- A change set is opened from an open ticket (by its number, any case, or id) with a title. Items: MOVE (a Point for a
  device, a LineString for a cable), STATUS (FAULTY or ACTIVE along the lifecycle graph), CAPACITY, TYPE (a known
  type / category, optionally a new capacity), RETIRE; a reason each; one per record and kind; none on retired plant.
  Items change only while a draft.
- DC-46: the author can't approve or reject (service, and a database CHECK); a rejection needs a reason; only an
  approved set is published.
- Publishing is one transaction: every item's record is locked and must be unchanged since proposed (`updated_at`)
  and the change still legal -- otherwise nothing is applied and the refusal names each item. Each change writes one
  audit entry (action "maintenance") with before / after and provenance (ticket, change set, title, reason, author,
  approver); the row trigger is off for those updates so it appears once. Derived connections are re-synced.
- Retired plant (by a change set or a handover) feeds nothing: the derived-connection rules and the dead-endpoint sweep
  treat RETIRED like deleted.

## Migration 0134

`net_change_sets` (ticket via composite FK; status; who / when for each step; `result` of a publish; CHECK approver ≠
author) and `net_change_items` (device XOR cable; kind; proposed; reason; base `updated_at`; one per set, record and
kind). `tasks` gains UNIQUE (tenant_id, id) for the tenant-safe reference. Forced RLS. Downgrade refuses while any
change set exists. Added to the field-collection readiness list.

## Fixed along the way

- **Retired plant kept feeding** its derived connections (since 1.5c's retirement by handover too): the cable rule
  checked only deletion. Found writing this chunk's tests; fixed in both guards, each red-checked.
- A re-sent, unchanged cable line marked the cable "drawn by hand"; found by the updated catalogue test.

## Not in this chunk

- Moving a cable's route from the UI (the API takes a new line; drawing it on the map is a later step).
- A list of change sets waiting for approval across the network (approvers find them on the record or through the
  API `?status=SUBMITTED`); notifications to approvers.
- Re-pointing a cable's ends and creating new live plant (uploads) are not in DC-45's list and stay as they were.

## Evidence (`evidence/chunk-5.5/`)

- New `test_change_sets_db.py` (7): direct plant edits refused, records still direct; drafting from a ticket with item
  validation; review (author refused, rejection needs a reason, frozen after submit); publishing all items with one
  provenance entry each and the timeline; a record changed since proposed refuses the whole set (nothing applied);
  retiring ends the feed; listing and tenant isolation. Updated for DC-45: `test_capacity_db.py` (capacity via a change
  set), `test_network_topology_db.py` (retire instead of delete), `test_network_catalogue_db.py` (direct route / status
  refused, unchanged line accepted).
- Red checks (`red-green.txt`): the author approving; publishing despite a change since proposed; direct plant edits
  allowed; the trigger recording each change a second time; retired plant feeding (both guards). Each fails; green 7.
- Frontend: `MaintenanceSections.tsx`; status and capacity no longer edited directly; types, API, queries; new
  `maintenance.test.tsx` (3); `network-map.test.tsx` updated. Vitest 453 passed; ESLint 0 errors (544 warnings,
  unchanged); tsc clean (`frontend.txt`).
- Browser: new `maintenance.e2e.ts` -- a direct status edit refused; a fault proposed from a ticket in the UI and
  submitted; the author's approval refused in words; approved by the inspector account; published in the UI; after a
  reload the FAT is faulty and its timeline names the ticket and the approver (`maintenance.png`).
- Backend gate (CI command): **1676 passed, 8 skipped, 1 xfailed**, 0 failed (`backend-full.txt`; test Redis cleared).
- Browser, full suite (now 25 tests): runs 2, 3 and 4 **25 passed, 1 skipped** (9.2, 9.8, 8.8 min). Run 1 -- the first
  after Docker Desktop had to be restarted (it had stopped overnight) -- had the reference journey wait 7 minutes for a
  handover request the browser never sent (U29; the backend logged the journey's earlier requests and no error).
  Not counted; run 4 replaces it. The run script now keeps each run's failure artifacts (`browser-run-1..4.log`).
- Dev database migrated to 0134.
