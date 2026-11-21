# Chunk 5.3: Fibre and port path tracing

Status: complete and verified. Date: 2026-11-15. Migration: **0132** (`0132_fibre_paths.py`).

The plan's acceptance: *a known fibre path OLT port → splices → FAT port is traceable.*

## What the user sees (live details panel)

- **Ports** (OLT, splitter, FAT, ODF, ONU): each port with the fibre on it -- cable, fibre number, tube and colour,
  named in words beside the colour dot. **Connect** a fibre from the cables that end at this device (or at the device
  it is housed in: a splitter in an FDT), by fibre number; **Change** / **Disconnect**.
- **Trace** on any port: every path from it, hop by hop -- port, fibre (colour, the device it runs to), splice (where,
  its loss), splitter ("1 to 8" or "fed through its input"), the far port -- with the total splice loss of each path.
  A path ends at a port, at a free output ("Free port: no fibre on it"), or where nothing is recorded ("Nothing
  recorded at REF-CLO-01 for FDR-01 fibre 6") -- never guessed. The heading says whether every path is recorded to the
  end. From an OLT port a 1:8 FAT gives 8 paths; from a customer's port one path leads up to the OLT port.
- **Splices** (a device where cables end, e.g. a closure or an FDT): the splices made in it, in the order recorded,
  with loss and note; **Record a splice** (two fibres of cables ending here, optional measured loss); remove one.
Recording needs `network.edit`; each change is one audit entry on the device ("port PON 3", "splices": before and
after), so it shows in its history and timeline.

## Model and rules (network/fibre_paths.py)

- A fibre is (cable, fibre number); **side A** is at the cable's source device, **side B** at its destination.
- **Ports** are made on first use from the device's type and capacity (OLT: PON 1..n; splitter and FAT: IN 1 + OUT
  1..n; ODF: 1..n; ONU: PON 1) -- **only for a device that has no ports yet**: ports already recorded (the reference
  OLT's "PON-1".."PON-4", imported ones) are the device's ports and nothing is added beside them.
- **Terminations**: a fibre end on a port of the device its cable ends at (or of one housed in it). **Splices**: two
  fibre ends of cables that both end at that device. A fibre end is used once and a port takes one fibre -- enforced
  by the database (migration 0132: one row per fibre end, either a port or a splice, never both; unique per end and
  per port), not only by the service. A fibre is not spliced to itself; a fibre number is within the cable's count; a
  cable with both ends at the same device is refused (ambiguous end).
- **Trace**: from a port along its fibre to the far end; there, a port (the path ends, or a splitter input fans out
  to every output, or an output arrived at goes up through the input) or a splice (continue along the other fibre).
  Loops are cut and reported; a hop budget bounds it.

## Migration 0132

`net_splices` (where, loss 0-30 dB, note) and `net_fiber_ends` (cable, fibre, side; port XOR splice). Forced RLS and
composite tenant FKs; a splice's ends go with it; a port's fibre end goes with the port. Nothing backfilled. Downgrade
refuses while any is recorded. Added to the field-collection readiness list (carry to that worktree with 0131).

## Fixed along the way

- Ports would have been generated beside a device's existing ports when labelled differently (the reference OLT has
  "PON-1".."PON-4"); found while preparing the browser run. Recorded ports are now authoritative (DB test pins it).
- A splice's two fibres were listed by cable code, not in the order recorded ("from" first); found by the browser
  run. Ends are now stamped with the clock and listed as recorded.

## Not in this chunk

- Splice / termination plans inside a design (recorded on live plant here; a design's fibre plan would go live with
  the handover -- later, with 5.5).
- Patch cords between ODF ports, port reservations and allocation (5.4), optical budget beyond the sum of recorded
  splice losses.

## Evidence (`evidence/chunk-5.3/`)

- New `test_fibre_paths_db.py` (8): ports from type and capacity (and existing ports kept), a path recorded hop by hop,
  from the OLT port to all 8 FAT ports and down the drop to the ONU (colours, loss), from the customer up to the OLT
  port, nothing guessed (no fibre / far end not recorded → open), refusals (cable not ending here, fibre out of range,
  second use by port or splice, splice to itself, and the database refusing a second use directly), audit entries,
  removing a splice opens the path, forced RLS and tenant B gets "not found".
- Red checks (`red-green.txt`): no splitter fan-out; following a fibre back to its own end; ports added beside
  existing ones; connecting where the cable doesn't end. Each fails; green 8 passed.
- Frontend: `FibrePathSections.tsx` (ports, connect, trace view, splices), types, API, queries; new
  `fibre-paths.test.tsx` (3). Vitest 447 passed; ESLint 0 errors (544 warnings, unchanged); tsc clean (`frontend.txt`).
- Browser: new `fibre-paths.e2e.ts` -- an FDT and FAT built and handed over from the reference closure; the OLT side by
  API; then in the UI the FDT's splice (with loss) and the FAT input's fibre are recorded, Trace from REF-OLT-01 PON-2
  shows 8 paths through both splices and the splitter (path 1 hop by hop, its loss), and after a reload a FAT output
  traces back up to PON-2 (`fibre-paths.png`). The test clears what it recorded on the reference plant.
- Backend gate (CI command): **1662 passed, 8 skipped, 1 xfailed**, 0 failed (`backend-full.txt`; test Redis cleared
  first, U28).
- Browser, full suite (now 23 tests), three clean runs: **23 passed, 1 skipped** each (7.2, 7.2, 7.0 min), each on a
  fresh `vite build` (U27).
- Dev database migrated to 0132.
