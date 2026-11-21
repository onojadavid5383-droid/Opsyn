# Chunk 3.3: Variation approval

**Status: implemented and verified; complete.** Migration **0123**. Decision **DC-33**
(tolerances) is proposed and awaits the user's confirmation.

Update 2026-11-09: the user confirmed these defaults during chunk 3.5; see `plan-reconciliation.md`.

**The rule (review plan §8):** changes after release follow a variation process with scope, cost, schedule and approval impact. A field submission
outside tolerance needs an **approved variation** before it can be accepted, and an unapproved variation blocks acceptance.

## Tolerances (DC-33, proposed)

| Submission | Measured against the released design | Needs a variation when |
|---|---|---|
| Device position | distance from its designed point (geodesic) | moved **> 2 m** |
| Cable route | change of geodesic length from the designed route | change **> max(5 m, 5 % of the designed length)** |
| Substitution | scope | **always** |
| Connection added or removed | scope | **always** |

A tenant overrides the numbers in `tenants.settings.field_tolerances` (`position_m`, `cable_length_m`, `cable_length_pct`). The values are
proposed by me as common GPS and survey practice. Please confirm or change them.

## What changed

- **Migration 0123:**
  - `approval_requests.subject_type` admits `VARIATION`;
  - `field_submissions` gains `measure`, `needs_variation` and `variation_request_id` (a tenant-safe FK, one submission per variation);
  - existing submissions keep `needs_variation = false`, since nothing is invented.
- **Submissions** (`deployment/submissions.py`):
  - **Measuring:** each submission is measured at capture and stores what was measured and against which limit.
  - **`accept`:** checks staleness first (a stale capture must be redone whatever its variation says). Then, if the submission needs a
    variation, it is **refused (409) until that variation is APPROVED**, with the variation's state in the message.
  - **`raise_variation`:**
    - **What it takes:** a reason (required), a cost impact (exact decimal) and a schedule impact in days.
    - **What it creates:** an approval request (`VARIATION`, subject = the submission). Its payload is the scope: the item, what changed, the
      measure, the reason, cost and schedule. There are two steps: *Engineering review of the variation* (`design.review`) and *Variation
      approval* (`design.approve`).
    - **Limits:** a pending or approved variation can't be duplicated. A rejected or withdrawn one can be replaced by the next revision.
- **Approval engine** (reused, with no parallel process): `VARIATION_STEPS`. `decide()` skips its design-version currency check for variations,
  whose subject is a field submission, and names them "Variation n". The release gate is unaffected.
- **Router:** `POST …/deployment/submissions/{sid}/variation`.
- **UI:**
  - **Field submissions** (Deployment drawer):
    - each item shows its measure, e.g. "*Moved 11.2 m (tolerance 2 m)*" or "*A change of scope*", and its variation state;
    - **Accept** is disabled until an approved variation exists;
    - **Raise variation…** asks for the reason, cost impact and schedule impact.
  - **Review drawer:** a **Variations** section shows each variation (item, measure, reason, cost, days) with the existing timeline and
    decision controls.
- **Existing suites adapted to the new rule:** deployment, cable lengths and field submissions. Their acceptance helpers now raise and approve a
  variation when one is needed, as a reviewer would. The 3.2 position test now uses a 1.1 m move, which is within tolerance.

## Evidence

- **PostGIS** (`tests/integration/test_variations_db.py`, 7):
  - **Within tolerance:** a FAT moved about 1.7 m (limit 2 m) is accepted directly.
  - **Beyond tolerance:** about 11 m is refused (409 "*needs an approved variation*").
    - A variation without a reason is 422. With a reason it creates a `VARIATION` request, subject = the submission, carrying
      reason, cost `12500.50`, 2 days and the measure.
    - A second raise is 409. A pending variation still blocks, as does one after the first step only. After both approvals, the submission is
      accepted.
  - **Rejected variation:** a rejected one (substitution, scope) keeps the submission blocked. A new one is revision 2, and once approved the
    submission is accepted.
  - **Cable limit:** it is max(5 m, 5 % of designed). A small detour needs no variation, a wide one does.
  - **Refusals:** a variation for a within-tolerance submission is refused (409 "*needs no variation*").
  - **Tenant tolerance:** a tenant's own `position_m: 20` makes an 11 m move acceptable.
  - **Gate:** the release gate still reads design APPROVED and BOQ APPROVED.
  - **Red checks:**
    - with the variation requirement removed from `accept`, 2 tests fail;
    - with every submission treated as outside tolerance, 3 fail;
    - both restored.
- **Adapted suites:** field submissions, deployment, cable lengths, approval and release gate are green (39).
- **Browser** (`construction-package.e2e.ts`, extended, 60 s): after release, the substitution shows "Outside tolerance" with **Accept disabled**.
  - **Raise variation…** (reason, cost 4500, 0 days) gets 201, and it shows "*Variation 1 is in review*".
  - The variation is approved twice by API. After a reload it shows "*Variation 1 approved*", **Accept** works, and the substitution is applied.
  - **Red check:** with Accept not gated on the variation, the journey fails; then restored.
- **Typecheck and lint:** clean. **Ruff:** clean. **Vitest:** 363/363. **Dev DB:** migrated to 0123.

## Full runs

- **Backend CI:** **1455 passed**, 3 skipped, 2 xfailed, 0 failed. Ruff is clean.
- **Vitest:** 363/363. **Typecheck and lint:** clean.
- **Browser, full suite ×3** (guarded): **18 passed, 1 skipped in each run** (10.2, 9.9 and 10.0 min).
