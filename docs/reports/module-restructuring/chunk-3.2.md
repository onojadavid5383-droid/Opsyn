# Chunk 3.2: Field submissions separate from working rows

**Status: implemented and verified; complete.** Migration **0122**.

**Before:** as-built capture wrote straight into the design's working rows (`net_assets` / `net_cables` geometry). Now everything the field reports
against a released construction package is a **submission**, and the working rows don't change until a reviewer **accepts** it.

## What changed

- **Migration 0122**, table **`field_submissions`**:
  - **Links:** tenant, the package (`deployments`, via a new tenant-safe unique key) and the design.
  - **Kinds:**
    - `ASSET_POSITION`: a point;
    - `CABLE_ROUTE`: a line;
    - `SUBSTITUTION`: name, capacity or attributes, with a reason;
    - `CONNECTION`: add or remove between two of the package's devices.
  - **Fields:** target, payload, `base_updated_at` (the target as captured) and `client_op_id` (unique per tenant).
  - **Status:** SUBMITTED, then ACCEPTED or REJECTED. A rejection needs a reason, and review time is set exactly when the status leaves
    SUBMITTED (DB checks).
  - **Isolation:** FORCEd tenant policy (0107 shape).
- **`app/modules/deployment/submissions.py`:**
  - **`submit`** (the package must be open):
    - checks each kind with a named refusal: geometry type, two distinct points, installed first, a substitution needs a reason, a connection
      joins two different devices that are or aren't already linked;
    - records the target's `updated_at`;
    - **a repeated `client_op_id` returns the first submission** (also under a concurrent race, via `ON CONFLICT`).
  - **`accept`:**
    - locks the submission and its target, and **refuses if the target changed since capture** (409, "*capture it again*");
    - then applies the change: geometry and as-built geometry, with a cable's route method set to IMPORTED; name, capacity and attributes plus
      the substitution reason; or a FEED connection added (lifecycle of its source) or soft-deleted.
  - **`reject`:** needs a reason and applies nothing.
- **Router:** `POST`/`GET /designs/{id}/deployment/submissions`, plus `…/{sid}/accept` and `…/{sid}/reject`. The existing
  `POST …/deployment/asbuilt` now creates a submission and accepts an optional `client_op_id`.
  - **Permissions (unchanged model):** submitting is `asbuilt.capture`, reviewing is `deployment.update`. Separation of duties is DC-10 in 3.4.
  - `progress()` lists the submissions, pending first.
- **UI** (`DeploymentDrawer.tsx`):
  - **Capture:** the as-built card's button is now **Submit as-built for review**, with one operation id per capture.
  - **Field submissions panel:**
    - each submission, with its kind, code and what changes;
    - **Accept**, and **Reject…** with a reason;
    - a **"Changed since it was captured"** warning, which disables Accept.
- **Existing suites adapted:** `test_deployment_db.py` and `test_cable_lengths_allowances_db.py` relied on instant as-built writes. They now capture,
  then accept, as a reviewer does. Their assertions are unchanged.

## Evidence

- **PostGIS** (`tests/integration/test_field_submissions_db.py`, 7, on a released and installed design):
  - **Point, line, substitution and connection** each create a submission, and **every working row is byte-for-byte unchanged**: assets,
    cables and connections, including `updated_at`.
  - **Retry:** the same `client_op_id` returns the first submission, and there is one row.
  - **Accepting applies each kind:**
    - the FAT's geometry and as-built geometry move to the captured point;
    - the cable has 3 points and route method IMPORTED;
    - the substitute's name, capacity 16, model and reason are set;
    - the connection FAT → FAT2 exists.
    - **Reviewed once only:** a second review is 409.
  - **Rejection:** without a reason it is 422. With one, the working rows are unchanged.
  - **Staleness:** a target renamed after capture makes the submission `stale`, and accepting it is 409.
  - **Invalid captures are refused by name** (5 cases).
  - **Tenancy:** another tenant sees no submissions and can't load the design.
  - **Red checks:** if `submit` touches the working rows, or the staleness check is removed, 5 tests fail; then restored.
- **Affected suites:** deployment, cable lengths, construction package and reference journey are green (39 with 1 expected xfail).
- **Browser** (`e2e/construction-package.e2e.ts`, extended, 52 s): after releasing the package:
  - **Setup:** the items are installed, and a **substitution** and a **device position** are submitted by API, the position twice with one
    operation id.
  - **Before review:** the FAT's name hasn't changed, and the panel shows "**2 to review**".
  - **Accept the substitution:** the API shows the new name.
  - **Reject the position with a reason:** it shows "Rejected: …", and the FAT hasn't moved.
  - **No duplicates:** the list has exactly 2 submissions, so the retry made none.
  - **Red check:** with the review buttons hidden, the journey fails; then restored.
- **Typecheck and lint:** clean. **Ruff:** clean. **Vitest:** 363/363. **Dev DB:** migrated to 0122.

## Notes

- **Tolerance:** a submission outside tolerance needing an approved variation is chunk 3.3. Today any submission can be accepted by a
  `deployment.update` holder.
- **Recapture:** the field's map picker (`AsBuiltPicker`) is unchanged. Only what Submit does has changed.

## Full runs

- **Backend CI:** **1448 passed**, 3 skipped, 2 xfailed, 0 failed. Ruff is clean.
- **Vitest:** 363/363. **Typecheck and lint:** clean.
- **Browser, full suite ×3** (guarded): **18 passed, 1 skipped in each run** (10.2, 10.3 and 10.2 min).
