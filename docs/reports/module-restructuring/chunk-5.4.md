# Chunk 5.4: Capacity measures and reservations

Status: complete and verified. Date: 2026-11-16. Migration: **0133** (`0133_capacity_claims.py`).

The plan's acceptance: *design, installed, reserved, allocated and observed are distinct, each with a source. Double
allocation is refused; reservations have an owner and an expiry.*

## What the user sees (live details panel)

- **Capacity measures** (a device with a capacity, and every cable): five rows, each with a value and where it comes
  from --
  - *Design*: the planned capacity / fibre count -- "From design X", or "Changed on the live record by Ada Eze, 12 Nov
    2026" when it was edited after handover, or "Recorded on the live record";
  - *Installed*: what is physically there -- the serving ports recorded on the device ("9 ports recorded on the
    device": 8 outputs serve, the input doesn't), the cable's fibres less the faulty ones;
  - *Reserved* / *Allocated*: active claims on its ports / fibres;
  - *Observed in use*: the latest measured or reported figure -- "NMS, observed 15 Nov 2026 11:45, recorded by …".
  **Record an observation**: ports/fibres in use, the source (field, NMS, import), an optional note.
- **Claims** on each port (Ports section: Free / Reserved / Allocated) and on the chosen fibre (Fibres section):
  who holds it and until when, by whom; **Reserve** (for whom, purpose, held until -- two weeks by default, at most a
  year), **Allocate** (an owner's reservation becomes their allocation, the owner carried over), **Release**. A claim
  by someone else is refused and said in words: "OUT 3 is already reserved for Customer 4471 until 1 Dec 2026".
Each change is one audit entry on the device / cable ("claims", "observed").

## Rules (network/capacity.py)

- One active claim per port and per fibre -- refused by the service with who holds it, and by the database
  (partial unique indexes) whatever the caller; a race between two claimants gets "was just claimed by someone else".
- A reservation has an owner and an expiry, in the future and at most a year ahead; an allocation has an owner and no
  expiry. A faulty port or fibre can't be claimed; a fibre number is within the cable's count.
- Expired reservations are released (reason "expired", at their expiry) before anything reads or claims, so an expired
  hold never blocks anyone. Releasing records who and when; converting a reservation records reason "allocated".
- Observations are kept as history; the latest by observed time counts; none in the future.

## Migration 0133

`net_capacity_claims` (port XOR cable fibre; kind; owner; purpose; expiry required for a reservation; source; who/
when claimed and released, reason) with partial unique indexes on unreleased claims; `net_capacity_observations`
(device XOR cable; value; source field/nms/import; observed at; note; who). Forced RLS, composite tenant FKs. Nothing
backfilled. Downgrade refuses while any is recorded. Added to the field-collection readiness list.

## Not in this chunk

- Claims made from a design (source 'design' is allowed by the schema; a design reserving the ports it will use is
  for 5.5 / a later chunk) and imports of observations (source 'import' is accepted; there is no import screen yet).
- Duct and sub-duct capacity claims (ducts' occupancy is shown by 5.2's "sub-ducts without a recorded cable").

## Evidence (`evidence/chunk-5.4/`)

- New `test_capacity_db.py` (7): the five measures with their sources (a direct capacity change names who); reserve,
  refused for someone else (reserved / allocated), the owner's allocation, a fibre allocated and released; a
  reservation needs an owner, an expiry in the future and within a year; a faulty port and a fibre out of range are
  refused; an expired reservation is released as "expired" and the port taken again; the database refuses a second
  active claim on a port and on a fibre directly; observations (latest counts, source, none in the future, bad source
  refused); audit entries; forced RLS and tenant B gets "not found".
- Red checks (`red-green.txt`): no service check of the holder (the database index still refuses -- the test catches
  the lost explanation); reservations never expiring; anyone converting someone's reservation; reservations of years;
  claiming a faulty port. Each fails; green 7 passed.
- Frontend: `CapacitySections.tsx` (measures, observation form, ClaimBox), claims in the Ports and Fibres sections,
  types, API, queries; new `capacity.test.tsx` (3). Vitest 450 passed; ESLint 0 errors (544 warnings, unchanged); tsc
  clean (`frontend.txt`).
- Browser: new `capacity.e2e.ts` on REF-OLT-01 -- measures sourced; PON-3 reserved in the UI, a second claim refused by
  the server, allocated to the same customer in the UI, an NMS observation recorded in the UI; after a reload the
  allocation, counts and observation read back; released in the UI (`capacity.png`). The test releases its claims.
- Backend gate (CI command): **1669 passed, 8 skipped, 1 xfailed**, 0 failed (`backend-full.txt`; test Redis cleared).
- Browser, full suite (now 24 tests): runs 1, 2 and 4 **24 passed, 1 skipped** (7.7, 7.6, 7.8 min). Run 3 had one
  failure that never reached the application: `apiRequestContext.get: read ECONNRESET` in the reference journey's API
  set-up; the backend logged no request, error, reload or restart in that window (the Windows → Docker port forwarding,
  as U18/U22). Not counted; run 4 replaces it (`browser-run-1..4.log`).
- Dev database migrated to 0133.
