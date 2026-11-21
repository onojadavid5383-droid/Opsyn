# Chunk 3.4: Tests, evidence and separation of duties (DC-10)

**Status: implemented and verified; complete.** Migration **0124**. Decisions DC-34
(required tests) and DC-35 (evidence storage) are proposed and await the user's confirmation.

Update 2026-11-09: the user confirmed both defaults during chunk 3.5; see `plan-reconciliation.md` and `chunk-3.5.md`.

**The rules:**
- **Tests:** each asset type has required tests.
- **Evidence:** it counts only when its upload is complete.
- **Separation of duties:** the installer can't verify their own work, verifying is a permission separate from `deployment.update`, and an admin
  self-verification is an explicit, recorded override with a reason rather than a silent bypass.

## What changed

- **Migration 0124:**
  - **Who did each step:** `net_assets` / `net_cables` get `installed_by/at`, `verified_by/at` and `verify_override_reason`.
  - **`field_tests`:** item, kind (e.g. OPTICAL_POWER, OTDR), PASS/FAIL, reading, who and when.
  - **`field_evidence`:** item, optional test, file name, type, **declared size and SHA-256**, status PENDING then COMPLETE (checked).
  - **`field_evidence_content`:** the bytes (DC-35).
  - **Isolation:** all three tables have FORCEd tenant policies and tenant-safe FKs.
  - **Permission `deployment.verify`:** registered. Existing holders of `deployment.update`, by role or department, get it too, so **nobody's work
    stops on upgrade**; the admin can then take it from installers.
- **`app/modules/deployment/quality.py`:**
  - **Required tests (DC-34):** FDT and FAT need OPTICAL_POWER, closures SPLICE_LOSS, and feeder, distribution and box-to-box cables OTDR. A
    tenant overrides them in `settings.required_tests`.
  - **`record_test`:** only for an installed item. A FAIL needs a reason.
  - **Evidence upload:**
    - **`declare_evidence`:** name, type (images, PDF, text, CSV or binary), size of 10 MB or less, and SHA-256, optionally for a test.
    - **`upload_evidence`:** COMPLETE only when the bytes match the size and hash. A truncated or damaged upload is refused by name and stays
      PENDING.
  - **`missing_for`:** what stops verification. For each required kind it reports *no test*, *its last test failed*, or *the test has no
    complete evidence*, the last including evidence still PENDING.
  - **`item_quality`:** per-item status for the UI.
- **`deployment.advance()`:**
  - **Install** records the installer.
  - **Verify** requires `deployment.verify` (403 otherwise). Each item is refused by name when:
    - the caller installed it: "*You installed it, so someone else has to verify it*". Only an administrator may proceed, with
      `override_reason`, which is stored on the row and in the audit log as `verification_override`. A non-admin override is a 403.
    - its required tests or evidence are missing: "*Not ready to verify: …*".
  - **On success** it records the verifier.
- **Endpoints:**
  - `POST …/deployment/tests`;
  - `POST …/deployment/evidence`, then `PUT …/deployment/evidence/{id}/content` (raw bytes, 413 above 10 MB);
  - `override_reason` on `…/deployment/progress`;
  - `progress()` lists each item's tests and evidence status.
- **UI** (Deployment drawer):
  - **Tests and evidence:**
    - each item that needs tests shows its required tests, what's missing or "Ready to verify", and the tests recorded with their evidence
      count;
    - **Record a test…** takes the test, the result, a reading, a failure reason and an evidence file. The browser computes the file's SHA-256,
      declares it, then uploads it.
  - **Field updates:** an optional **verify override reason**, for administrators.
- **Existing suites adapted** (asset change, asset reuse, deployment, reference journey) through a shared helper (`tests/integration/field_helpers.py`):
  - record the required passing tests with real, hash-verified evidence;
  - verify with an explicit administrator override where one administrator plays every role. That is the recorded override path, not a bypass.

## Evidence

- **PostGIS** (`tests/integration/test_tests_evidence_duties_db.py`, 6, with real users and roles):
  - **Who installed:** install records the installer.
  - **Permission:** a user without `deployment.verify` gets 403.
  - **Separation of duties:** the installer (who holds `deployment.verify`) is refused as installer, and a non-admin override is a 403.
  - **Required tests and evidence**, with a separate inspector, refused step by step:
    - **no OPTICAL_POWER test**;
    - **last test failed**;
    - **PASS without evidence**;
    - **evidence still PENDING**;
    - a **truncated** upload ("*… were declared*") and a **same-size damaged** upload ("*doesn't match its SHA-256*") both stay PENDING.
    - **Then** the correct bytes make it COMPLETE (stored byte-for-byte), it is **VERIFIED**, and `verified_by` is the inspector.
  - **Administrator override:** an administrator who installed it is refused "*(or give an override reason)*". With a reason it is verified, and
    the reason is on the row and in the audit log (`verification_override`).
  - **Tenant override:** a tenant whose `required_tests` clears box-to-box cables can verify one without OTDR.
  - **Red checks:**
    - with the installer rule removed, 2 fail;
    - with the test and evidence rule removed, 1 fails;
    - both restored.
- **Adapted suites:** asset change, reuse, deployment, reference journey, field submissions, variations and construction package are green (60
  with 1 expected xfail).
- **Browser** (`construction-package.e2e.ts`, extended, 1.3 min):
  - **Before:** the released FAT shows "Missing: no OPTICAL_POWER test".
  - **Record a test…** (PASS, a reading, an evidence file) gets the content PUT with 200, then "**Ready to verify**" and "OPTICAL_POWER PASS
    (1 evidence)".
  - **Verify:** the e2e administrator (the installer) is refused without a reason. With a reason it is verified, and the panel shows "*verified by
    override: …*".
  - **Red check:** with the UI skipping the evidence upload, the journey fails; then restored.
- **Typecheck and lint:** clean. **Ruff:** clean on `app/` and the changed tests. **Vitest:** 363/363. **Dev DB:** migrated to 0124.

## Notes

- **Not yet built:**
  - **Evidence download and preview:** the bytes are stored, but there is no screen for them yet.
  - **Required tests per tenant:** set in tenant settings. There is no settings screen yet.
- **Cleanup found along the way:** running ruff over all of `tests/integration` shows unused imports in an unrelated form-builder test. CI lints
  only `app/`. It is not changed here.

## Full runs

- **Backend CI:** **1461 passed**, 3 skipped, 2 xfailed, 0 failed. Ruff is clean.
- **Vitest:** 363/363. **Typecheck and lint:** clean.
- **Browser** (guarded): runs 1 and 2 had **18 passed, 1 skipped** each. The set was paused by the user during run 3.
  - **Resumed run 3:** `asset-change` failed on a search that was still "Searching…" after 15 s on the loaded dev backend (usually 2–3 s). The
    helper now waits up to 45 s for the search result.
  - **Run 4:** **18 passed, 1 skipped** (11.2 min).
  - That gives three clean runs: 1, 2 and 4.
