# Chunk 3.1: Construction package release (DC-4, DC-9) plus UI

**Status: implemented and verified; complete.** Migration **0121**.

## Design: no parallel system

- **DC-9:** the handover unit is a construction package, initially one per design.
- **Extended, not replaced:** the existing `deployments` row was already the per-design release (design, version, who and when, note, status), so it
  is extended into the package rather than adding a parallel table.
- **Permission:** release stays under `deployment.update`, so existing roles keep working. Separating verify and accept (DC-10) is 3.4.

## What changed

- **Migration 0121** (`deployments`):
  - **Columns:**
    - `package_number`: `{project}-PKG-000k`, one sequence per project as for BOQs, unique per tenant;
    - `package_seq`;
    - `boq_id`: a tenant-safe FK to `project_boq`, RESTRICT;
    - `boq_content_hash`: the baseline's fingerprint at release.
  - **Check:** a fingerprint never stands without its BOQ.
  - **Backfill:**
    - existing deployments are numbered by start time within their project;
    - they are linked to the approved baseline of the version they released, where one exists;
    - nothing is invented: pre-baseline releases keep `boq_id` NULL, and pre-2.1 baselines may have no fingerprint.
- **Release** (`deployment/service.py deploy()`):
  - **Lock and gate:** it locks the design row, then reads the 2.8 gate against that state.
  - **Concurrency token:** it takes `expected_version_id` and `expected_boq_id`, meaning what the user was shown. If the design version or the
    BOQ baseline changed meanwhile, the release is refused with a **409**, "*… changed since this release was prepared: review what is released
    and try again*", and nothing is written.
  - **Numbering:** it locks the project row, numbers the package, and stores the version and the **exact baseline with its fingerprint**.
  - **Audit and notice:** the audit summary names package, BOQ and fingerprint. The notification reads "Construction package released:
    PRJ-…-PKG-000k … with BOQ …".
  - **Compatibility:** the API keeps the expected values optional for existing clients. The new UI always sends them.
  - **`progress()`:** returns the package number, BOQ number, fingerprint and design version.
- **Gate:** the baseline now also carries the amount and currency, for the dialog.
- **UI** (`DeploymentDrawer.tsx`):
  - **Release construction package…** opens a confirmation listing exactly what is released: design and version, BOQ number, amount, the
    device and cable count, and the fingerprint, with a note for the field.
  - **Release package** confirms it.
  - Afterwards the panel shows the **Construction package** (number, design version, BOQ, fingerprint), and its subtitle starts with the package
    number.

## Evidence

- **PostGIS** (`tests/integration/test_construction_package_db.py`, 4, project `PRJ-2026-0099`):
  - **A stale release is refused, and writes nothing:**
    - another BOQ id gets 409 "*The BOQ changed … (now \<the real number\>)*";
    - another version id gets 409 "*The design changed …*";
    - the package count is unchanged.
  - **Release makes `PRJ-2026-0099-PKG-0001`** with the current version, the gate's baseline id and fingerprint, and the note. `progress()` and
    the audit summary name the package and BOQ.
  - **The next release in the project** is `PRJ-2026-0099-PKG-0002`.
  - **The DB refuses** a duplicate package number, and a fingerprint without its BOQ.
  - **Red check:** with the concurrency checks removed, the stale-release test fails; then restored.
- **Migration rehearsal** (`test_boq_backfill_migration_db.py` +1):
  - a deployment written at 0120 (no package fields) becomes `PRJ-0A000000-PKG-0001` on upgrade;
  - it is linked to the approved baseline of its version, with the same fingerprint;
  - downgrade and upgrade again work.
  - **Found by it:**
    - a `LATERAL` reference to the update target is invalid in Postgres, so the backfill was rewritten;
    - pre-2.1 baselines may have no fingerprint, so the check is now "never a fingerprint without a BOQ".
- **Release gate, deployment and reference journey suites:** green, 26 with 1 expected xfail. The 2.8 gate test was updated for the baseline's new
  amount and currency.
- **Browser** (`e2e/construction-package.e2e.ts`, 32 s):
  - **Setup:** a fresh small design in the dedicated *E2E construction packages* project, design and BOQ approved by API.
  - **The dialog** lists the design with its version, the BOQ number, the device and cable count and the fingerprint.
  - **Release package** gets 201. The panel shows the **package number** and the **BOQ**, and the API confirms the package recorded that BOQ and
    fingerprint.
  - **Red check:** with the dialog's BOQ hidden, the journey fails; then restored.
  - **Data:** released designs can't be deleted, so each run leaves one in that dedicated project, apart from the REF data.
- **Typecheck and lint:** clean. **Ruff:** clean. **Vitest:** 363/363. **Dev DB:** migrated to 0121.

## Full runs

- **Backend CI:** **1441 passed**, 3 skipped, 2 xfailed, 0 failed. Ruff is clean.
- **Vitest:** 363/363. **Typecheck and lint:** clean.
- **Browser, full suite ×3** (guarded): **18 passed, 1 skipped in each run** (9.8, 9.8 and 9.5 min).
