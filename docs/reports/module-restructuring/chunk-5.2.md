# Chunk 5.2: Containment and support relations

Status: complete and verified. Date: 2026-11-15. Migration: **0131** (`0131_containment.py`).
Decision **DC-43** (the user, 2026-11-14): ducts are their own records.

The plan's acceptance: *cable-in-duct, box-on-pole and equipment-at-site are explicit; proximity never infers them.*

## What the user sees

**In a design (editor tool rail)** -- three new tools; each records a relation only from the user's clicks:
- **Draw a duct**: click the start structure, then the end (manhole, handhole, cabinet, FDT, site, POP, room, or a
  pole as a riser; design or live). Straight or along the roads. Size, sub-ducts (1-48) and ownership are recorded.
- **Mount on a pole**: click a box of the design (FAT, FDT, closure, enclosure, cabinet), then its pole (design or live).
- **Run a cable through ducts**: click the cable, then its ducts in the order it runs, then Finish (Finish with none
  takes it out of ducts).
- Ducts are drawn under the cables (earth brown, dashed). Undo/redo, revisions (save / restore / compare) and the
  edit delta all include ducts, placements and mountings.

**On the live map** -- ducts are a layer from street zoom (15+), clickable, with a popup (length, sub-ducts, cables).
The details panel gains:
- a device's **Support**: what it is mounted on (a box can record or change its pole by code, or clear it), what is
  mounted on it (a pole's boxes), and the ducts that end at it (a manhole);
- a cable's **Ducts**: the ducts it runs through, in order, with sub-duct and size; recorded or changed by duct code;
- a duct's own details: ends (each opens), size, sub-ducts, ownership, the cables in it by sub-duct, how many
  sub-ducts have no recorded cable, zoom to it, its timeline and history.
Recording on live plant is for plant built before this chunk (nothing was recorded for it); it needs `network.edit`,
follows the same rules as the design, and writes one audit entry on the cable / device with before and after (so it
shows in the timeline and history: "Edited · ducts").

## Rules (network/containment.py, one place for both paths)

- A duct runs between two different structures (types above). Its line's ends are always its end structures, also
  when redrawn. A duct with cables in it can't be deleted (they are named); a device that ducts end at can't be
  deleted (they are named).
- A cable's ducts are a chain: consecutive ducts must **share a recorded end structure** -- lines that merely touch
  don't count. A duct appears once. A sub-duct is within the duct's count.
- Only a pole carries mounted equipment, and only boxes are mounted. One support per box.
- Housing (`HOUSE`, parent_id): a host houses only what its type can (a site/room/rack the core equipment, a cabinet
  splitters/ODFs/closures, a box splitters, a chamber closures); no loops.
- **Nothing is inferred**: a FAT placed exactly on a pole has no support; a cable drawn along a duct isn't in it.

## Construction and handover

A duct is an item of a construction package like a cable: approved with the design, released (also chosen by itself),
installed, tested when the tenant requires a test for ducts (`settings.required_tests.duct.DUCT`, none by default),
verified (separation of duties as for cables), defects and evidence can be about it, accepted, and handed over -- live,
ACTIVE, origin recorded, in the handover `id_map`, with its own timeline. Dependencies (DC-41) gain two connectivity
rules: **a cable's package waits for the packages of the ducts it runs through; a mounted box's package waits for its
pole's package** (DC-42: they block handover only). Placements and mountings belong to the cable / box: they go live
with it and point at the live rows.

## Migration 0131

`net_ducts` (identity, design, package and lifecycle columns as cables; size, sub-ducts, ownership, ends), with codes
unique among live ducts and within a design; `net_cable_ducts` (cable, duct, seq, sub-duct; one row per (cable, seq)
and per (cable, duct)); `net_supports` (MOUNTED_ON; one per asset; not itself). Forced RLS and composite tenant FKs on
all three; `network_audit_row('duct')` trigger; the audit trail's entity types gain 'duct'; field tests, evidence and
defects may target a duct. Nothing is backfilled (proximity is not evidence). Downgrade refuses while any duct,
placement, mounting, duct audit entry or duct test/evidence/defect exists. Added to the field-collection readiness list.

## Fixed along the way (found by this chunk's own checks)

- The HTTP request models for package items, field steps, tests, evidence and defects still allowed only asset/cable,
  so the server could build a duct the API refused (the browser run: 422 on `deployment/progress`). Widened; a unit
  test pins it (`test_containment_requests.py`); as-built capture stays device/cable (no duct route submissions yet).
- Recording only a different sub-duct for a live cable wrote no audit entry (the comparison looked at duct codes only).
  The audit now records "DCT-0012 sub-duct 2".
- The design editor's change delta didn't carry ducts (a new duct would not show until a reload).
- A regression this chunk introduced and the gate caught: the "not verified yet" acceptance / handover message said
  "devices, cables and ducts" also for designs without ducts (6 as-built tests expect the established wording). It now
  names ducts only when unverified ducts are among them (`not_verified_words`, unit-tested both ways). The edit delta's
  `removed` gains `ducts` (one recalc test's exact comparison updated).

## Not in this chunk

- As-built route corrections for ducts (field submissions are for devices and cables).
- Duct BOQ lines and duct capacity / reservations (5.4).
- Proposing packages (DC-40 suggestions) doesn't place ducts in an FDT area; they are released with "everything left"
  or chosen by hand.

## Evidence (`evidence/chunk-5.2/`)

- New DB suites: `test_containment_db.py` (9: ducts between structures, ends kept on redraw, cables in ducts in order,
  the chain rule, sub-ducts, delete refusals, mounting and housing rules, nothing inferred, undo/redo, edit delta,
  revisions keep ducts / placements / mountings, forced RLS and tenant B sees nothing), `test_containment_lifecycle_db.py`
  (4: approved, released in three packages with both new dependencies, built and tested (a required duct test blocks
  verification), accepted, handover refused while upstream packages aren't in service, then live with relations,
  live reading and recording with audit, refusals, the duct's timeline, tiles from zoom 15, tenant-scoped search),
  `test_containment_requests.py` (6). Updated: `test_network_gis.py` (registry contract).
- Red checks (`red-green.txt`), each failing as intended: no chain rule; a cable not waiting for its ducts' package; a
  box not waiting for its pole's package; revisions without placements/mountings; handover leaving ducts in the
  design; the HTTP model refusing a duct. Green: 19 passed.
- Frontend: `ContainmentSections.tsx`, duct layers (live and design), three editor tools, inspector wiring, types and
  API. New `containment.test.tsx` (7). Vitest 444 passed; ESLint 0 errors (544 warnings, unchanged); tsc clean
  (`frontend.txt`).
- Browser: new `containment.e2e.ts` -- design built through to handover (API), then on the live map in the UI: the FAT's
  pole, the pole's FAT, manhole → duct → cable → its ducts; the cable re-recorded in sub-duct 2 and the FAT unmounted
  and mounted again, each read back after a reload; the cable's timeline shows the edit with who did it
  (`containment.png`).
- Backend gate (CI command): **1654 passed, 8 skipped, 1 xfailed**, 0 failed (`backend-full.txt`). An earlier run that
  day failed one unrelated test with 429 (the audit-export hourly limit kept in the test Redis across runs, U28;
  `backend-full-rate-limited.txt`); cleared, it passes.
- Browser, full suite (now 22 tests), three clean runs: **22 passed, 1 skipped** each (7.2, 7.5, 7.4 min;
  `browser-run-1..3.log`), each on a fresh `vite build` (U27 still applies to `npm run build`).
- Dev database migrated to 0131.
