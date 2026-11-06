# Chunk 1.7: Frozen revisions immutable in the database

**Status: implemented and verified; complete.** Migration **0114**.

A frozen design version (one whose snapshot is stored: approval, the BOQ baseline, release and handover all point at one) is now refused any
change **by the database**, whatever the role. Before this chunk only the service code kept it unchanged, and any UPDATE could rewrite it.

## What changed

`backend/alembic/versions/0114_frozen_versions_immutable.py`: the `BEFORE UPDATE` trigger `design_versions_frozen_guard`.

| On a frozen row (`snapshot` or `frozen_at` set) | |
|---|---|
| **Refused** (SQLSTATE 55000, "design version N is frozen and cannot be changed") | `snapshot` (including setting it back to NULL), `snapshot_counts`, `frozen_at`, `boq_snapshot`, `optical_summary`; `id`, `tenant_id`, `design_id`, `version_no`, `parent_version_id`, `creation_method`, `created_by`, `created_at`; renaming a `label` it already has |
| **Allowed** | `validation_summary`, which records validation runs *about* the version (a version under review is frozen and still validated); giving a label **once** if it has none (`checkpoint`, submit and auto design name the version right after freezing it) |
| Unfrozen (working) versions | unchanged: freely updated, and the freeze itself is such an update |

Restore never edits a version; it starts a new one, so it is unaffected. DELETE is out of scope: versions go only with their design or tenant
(ON DELETE CASCADE), which must keep working. No application code changed: every existing flow already respected these rules, which the full suite
below confirms with the trigger in place.

## Evidence

- `backend/tests/integration/test_frozen_versions_db.py`, 15 tests:
  - 11 refusals, one per column group, including unfreezing and renaming.
  - The same refusal as the restricted `opsyn_app` role.
  - A validation summary is still recorded, and a frozen version can be named once but not renamed.
  - The working version stays writable.
  - Restore creates a new version, and the restored one stays **byte-identical**: SHA-256 of the snapshot, plus counts, `frozen_at` and label.
- **Red/green on the lifecycle DB:** without the trigger (downgraded to 0113), **13 failed / 2 passed**. The 2 are the allowed-writes checks,
  which pass either way. With 0114: **15 passed**.
  (Note: the lifecycle suites use the separate `opsyn_gis_test` database. A first "red" attempt downgraded the main test DB instead and
  proved nothing, so it was redone against the right database.)
- **Migration:** upgrade → downgrade 0113 → upgrade, clean. Dev DB migrated to **0114**.
- **Flows that freeze versions stay green with the trigger:** versions, approval, deployment, auto design, asset change: 65 passed (one test
  artefact fixed first: `created_at = now()` doesn't change anything inside one test transaction).
- See *Full runs* below for CI and the browser suite.

## Full runs

- **Backend CI:** **1257 passed**, 3 skipped, 2 xfailed, 0 failed (trigger in place, lifecycle suites included).
- **Browser:** **3/3 runs, 7/7 journeys** (the review journey submits and approves, so it freezes versions under the trigger).
  - The first three runs failed 2 journeys each, for a reason outside this chunk. The user was editing the design UI at the same time (`AppShell`, `DesignToolbar`,
    `DesignWorkspace`, `Design.module.css`: the summary strip is moving into the toolbar, 10:34–10:40). The toolbar then holds a second
    "BOQ lines" button, so the specs' `{ name: 'BOQ' }` matched two buttons. The specs now use exact names for toolbar buttons
    (`BOQ`, `Versions`).
  - One run also saw a popup form not open after a click. That run overlapped the file saves (Vite hot reload), and it didn't happen again.
  - The rerun was checked for UI edits during it: none.
- **Frontend:** no app code changed in this chunk (only e2e locators). Lint on `e2e/`: clean.

## Notes

- `validation_summary` stays writable by design (see above). If an approved version's recorded validation should also be frozen, that is a
  decision for the BOQ baseline work (2.1). Any approval request already stores its own copy of the summary at submission.
