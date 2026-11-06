# Chunk 1.1 — Consistent lifecycle states

**Status: implemented and verified; complete under the continuous-execution authorisation ("proceed to next chunks").**
Decision taken in-chunk: **reopen stays allowed** (you chose "Allow reopen").

## What changed

| File | Change |
|---|---|
| `backend/app/modules/approval/service.py` | `set_lifecycle` now **enforces** `network/lifecycle.TRANSITIONS`. If any working-set row can't legally move to the target it raises 409 naming the states and changes nothing. It only moves rows from legal source states (rows already at the target are left). An optional `tables` argument was added |
| `backend/app/modules/network/lifecycle.py` | Two documented rework edges: `UNDER_REVIEW → DESIGNED` (sent back or withdrawn) and `APPROVED → DESIGNED` (reopened before deployment), matching the approval workflow's own documented paths |
| `backend/app/modules/deployment/service.py` | Promotion walks connections legally `CONSTRUCTION → INSTALLED → TESTING → VERIFIED → ACTIVE` (it jumped `CONSTRUCTION → ACTIVE`, off the graph). Connections are verified once both ends are, which promotion already requires |
| `backend/tests/unit/test_network_gis.py` | Allowed moves gain the two rework edges. The "approved design is locked" illegal case is replaced, per your decision, by `CONSTRUCTION → DESIGNED` and `APPROVED → ACTIVE` |
| `backend/tests/integration/test_lifecycle_enforcement_db.py` (new) | Illegal bulk move → 409, nothing changed; legal sequence submit → withdraw → submit → approve → reopen reaches every row |

The frontend reads `allowed_transitions` from the API, so it follows the graph without change.

## Off-graph moves found and resolved

| Move | Before | Now |
|---|---|---|
| Reject, withdraw: UNDER_REVIEW → DESIGNED | silent off-graph write | documented edge |
| Reopen: APPROVED → DESIGNED | silent off-graph write; contradicted a unit test | documented edge (your decision) |
| Promote, connections: CONSTRUCTION → ACTIVE | silent off-graph write | legal walk |

## Evidence

- **Red (enforcement on, edges not yet added):** the approval suite failed with `409: asset rows in UNDER_REVIEW can't move to DESIGNED` (reject and withdraw), plus 2 cascades. The deployment suite and reference journey **passed**, so the connection walk is correct.
- **Red (new test against the old helper):** `DID NOT RAISE`, so the old code wrote the illegal state silently.
- **Green:** lifecycle unit, enforcement, approval, deployment and reference-journey suites: **91 passed, 4 xfailed**; ruff clean.
- **Full CI:** run 1 had 1 failure, the PF-4 flake (`test_design_db.py:194`, same "Street 0" signature); run 2: **1166 passed, 3 skipped,
  5 xfailed, exit 0**.

## Note: PF-4 now affects verification

The pre-existing input-ordering flake (chunk 1.0) has now struck 2 of the last 4 full CI runs. That undermines the evidence for every later
chunk, so I'm taking it next as **chunk 1.1a** before 1.2. It's a defect fix with no policy choice, and it was already proposed in the 1.0 report.

## Skills used

- `systematic-debugging`: traced every off-graph writer before editing; enforcement introduced first to prove the need for the edges.
- `verification-before-completion`: red/green for both the edges and the new test; the flake identified by signature, not dismissed.
- `opsyn-gis-lifecycle`: explicit transitions; no silent state changes.
