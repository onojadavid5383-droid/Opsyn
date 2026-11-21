# Chunk 2.8: Release compatibility on approved BOQs

**Status: implemented and verified; complete.** No migration.

**The rule (review plan §4):**
- **Before approval:** estimates are allowed.
- **To release a design to construction:** it needs the approved design version **and** its approved BOQ, bound to that same version.
- **Otherwise:** any mismatch answers 409 with reasons.

## What was already there, and the gap

- **Already there:** `approval.gate()` (used by `deployment.deploy()` and the Deployment and Review drawers) required:
  - an approved `DESIGN_VERSION` request for the design's current version;
  - an approved `BOQ` request for that version.
- **The gap:** it read only the **requests**. The frozen relational **baseline** (`project_boq`, chunks 2.1–2.6) is what the BOQ Manager, the PDF
  and procurement read, and the gate never checked it.

## What changed

- **`approval/service.py` `gate()`:** when the BOQ request is approved, the gate also loads that request's baseline and requires:
  1. **it exists:** otherwise *"Its approved BOQ has no frozen baseline"*;
  2. **it is `approved`:** otherwise *"Its BOQ baseline PRJ-…-BOQ-000k is submitted, not approved"*;
  3. **it is bound to the design's current version:** otherwise *"Its approved BOQ PRJ-… is for version N, not the current version M"*.
  - Each failure sets `boq_approved = false` and `can_deploy = false`. `deploy()` already answers **409 with the reasons**.
  - The gate now also returns **`baseline`** (id, BOQ number, content hash and version), meaning exactly what release hands to construction.
- **Deployment drawer:** when release is allowed it says **"Released with BOQ \<number\> for design version N (fingerprint \<12 chars\>)"**.
- **Not changed:** estimating before approval (the working-set BOQ and priced BOQ) is untouched.

## Evidence

- **PostGIS** (`tests/integration/test_release_gate_db.py`, 5):
  - **Estimates are allowed before any approval:** the priced working set comes to NGN 1,000.00. The gate refuses with both named reasons, and
    with no baseline.
  - **Approved design and its approved baseline release:** `can_deploy`, with the gate naming the baseline (id, number, content hash, current
    version number).
  - **Refused, each through the gate and `deploy()` (409 with the reason):**
    - the approved request has no baseline;
    - the baseline is `submitted` while the request is approved;
    - the baseline is bound to another version.
  - **Restored:** after each savepoint is rolled back, the gate allows release again.
  - **Earlier suite still green:** `test_approval_db.py` (8), so the existing gate behaviour is unchanged.
  - **Red check:** with the baseline rules disabled, the 3 refusal tests fail; then restored.
- **Browser** (`boq-manager.e2e.ts`, extended):
  - after the design and its BOQ are approved, the design's **Deployment** panel says *"Released with BOQ \<that BOQ's number\>"*;
  - nothing is deployed, and the journey's cleanup reopens the design.
  - **Green.**
- **Typecheck and lint:** clean. **Ruff:** clean. **Vitest:** 363/363.

## Notes

- **Recording the released baseline:** the deployment record isn't changed here. The construction package of 3.1 will reference the exact design
  version and baseline (a migration then), using the gate's `baseline`.
- **Scope of "current":** the gate checks the design's current version. A reopened design gets a new version, so its old approved BOQ no longer
  releases it. That is the existing 2.x behaviour, and these tests keep it.

## Full runs

- **Backend CI:** **1436 passed**, 3 skipped, 2 xfailed, 0 failed. Ruff is clean.
- **Vitest:** 363/363. **Typecheck and lint:** clean.
- **Browser, full suite ×3** (guarded against concurrent runs): **17 passed, 1 skipped in each run** (9.7, 9.6 and 9.2 min).
