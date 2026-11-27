# 7. Field collection and as-built capture

**Plan:** `docs/plans/Field_Collection_AsBuilt_Implementation_Plan.md` (phases 0–11) and the spec
`docs/Opsyn Field Collection & As-Built Capture — Specification.md`.

**Session:** "OpSyn implementation plan", active, working in its own worktree (`OpSyn-V1.1-field-asbuilt`, branch
`feat/field-asbuilt`, cut from `2dc5a14`). It runs its own test stacks (`opsyn-asbuilt-*`). In main it has written
only the two documents.

## Status: not assessable from main

None of the plan's code is in main yet, so this audit can't verify it. The session reports running full backend
regressions in its own CI project. Reading the plan against main shows overlaps to settle before it merges:

| Plan phase | Overlaps with what main already has |
|---|---|
| 3 Package assignment and issuance | Construction packages (3.1, 4.4); field-collection issuance (IF-4B) |
| 4 Intake and 5 Review workspace | Field submissions and review (3.2, 3.3); field-collection intake (IF-4B.4); the DEVICE_ID submission (C.9) |
| 6 Cascade placement and cable rebuild | Hybrid recalculation (C.6); the reroute and core-plan work of other sessions (U43 shows pole routing still changing) |
| 7 Two-step approval, reroute, lock, revoke | Approval (1.x), variations (3.3), handover (3.6) |
| 8 As-built BOQ | The as-built child BOQ (3.5) |

## Findings

1. **FA-1 (high, when it merges):** the plan reaches into nearly every lifecycle stage this programme built. Its copy
   into main needs:
   - a merge check like `merge-check-field-collection.md`;
   - the full gate, the rehearsal and three browser runs;
   - migration numbering agreed before writing. The head is 0143 today.
2. **FA-2 (info):** the session coordinates load and writes over peer messages. It held its CI for this audit's
   runs, and has worked to that protocol so far.
