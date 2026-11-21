# Chunk C.5: The FTTx Designer folded into project Design (DC-30, DC-31)

**Status: implemented and verified; complete.** No migration.

## What changed

- **A design's method** (`design/service.py` `design_out`, `DesignOut.method`):
  - **`auto`, the hybrid,** applies once any version of the design came from the engine (`AUTO`) or an imported run (`IMPORTED`). It stays `auto` after
    later hand edits, which is exactly the hybrid the user described.
  - **`manual`** applies otherwise.
  - The project's Design tab says *"Auto design (hybrid): engine result, adjusted by hand"* or *"Manual design: placed step by step"*.
- **Runs belong to designs and projects** (`fttx_designer/router.py` `_with_owner`):
  - every run in `GET /fttx-designer/runs` and `GET /fttx-designer/runs/{id}` carries `design_id`, `design_name`, `project_id` and `project_name`;
  - they are filled in one tenant-scoped query, and are `null` when the run is in no project.
- **The run register** (`/fttx-designer`, now titled **Design runs**, reached at *Engineering › Projects › Design runs*):
  - a **Project** column links *project › design* to the project's Design tab;
  - **"Not in a project (n)"** filters the runs (`?show=unlinked`).
  - **Attaching (DC-31):** a completed run without a project offers **"Attach to a project…"**. It:
    - picks an **engineering** project (category filter, C.3);
    - creates a design named after the run there;
    - imports the run into it through the existing `import-run`, which also records `run.design_id`;
    - opens the project's Design tab.
  - Drafts and failed runs can't be attached, because the import needs a completed run with results. There is no bulk move.
- **A run's page:** a note reads "Part of *project › design*" (linked), or "Not in a project yet…" with a link to attach it.

## Evidence

- **PostGIS** (`tests/integration/test_design_methods_runs_db.py`, 4):
  - **Method:** a new design is `manual`, and stays `manual` after a MANUAL version. An AUTO version makes it `auto`, and it **stays `auto` after a
    later MANUAL version** (hybrid). The project's design list agrees. An IMPORTED version also makes a design `auto`.
  - **Runs:** a run linked to a design names that design and its project, in the list and in the single run. A loose run names nothing.
  - **Second tenant:** another tenant's list never shows these runs. A tenant-B run **can't be linked to tenant A's design at all**: the composite
    tenant FK from 0110 refuses it, which the test asserts.
  - **Red check:** with the engine-version rule disabled, 2 fail; then restored.
- **Dev API smoke:**
  - "REF design A" is `auto`, and the e2e designs are `manual`;
  - 1 of the tenant's 6 runs names *REF lifecycle project › REF design A*, and the others name none.
- **Vitest** (`design-runs-attach.test.tsx`, 3):
  - **Columns:** the linked run links to `/projects/p1?tab=design`. A completed loose run offers Attach; a draft doesn't.
  - **Filter:** "Not in a project (2)" hides the linked run.
  - **Attaching:**
    - lists engineering projects (`category: 'engineering'`);
    - creates the design in the chosen project, named after the run;
    - imports the run (`importRun('new-design', 'run-loose', false)`).
  - **Full suite: 363/363.**
- **Browser** (`e2e/design-runs.e2e.ts`, read-only):
  - the API marks the reference design `auto`;
  - "Design runs" lists the linked run's project link, and the filter hides it;
  - every completed loose run offers Attach;
  - the attach form lists the engineering reference project but not the task project, and Cancel changes nothing;
  - the linked run's page says where it belongs;
  - the project's Design tab shows "Auto design (hybrid)" for the reference design.
  - **Green**, with `navigation.e2e.ts` updated for the renamed heading.
  - The real attach isn't run in the browser, because it would permanently tie one of the user's real runs to a design. It is covered by the unit
    test and the existing import-run tests.
- **Typecheck, lint, ruff:** clean.

## Full runs

- **Backend CI:** **1405 passed**, 3 skipped, 2 xfailed, 0 failed. Ruff is clean.
- **Vitest:** 363/363. **Typecheck and lint:** clean.
- **Browser, full suite ×3:** **14 passed, 1 skipped in each run** (7.9, 7.9 and 7.6 min). The skip is `fttx-consistency.e2e.ts`, which needs
  `FTTX_E2E_INPUTS`.

## Notes

- **On dev:** the tenant's 5 loose runs stay where they are until an engineer attaches them (DC-31). The other 9 of the 15 runs found during
  planning belong to other tenants.
- **Starting an auto design** inside a project is unchanged: the design's own Auto design drawer runs the engine for that design (C.4 links straight
  to it). "New design run" on the register still starts a standalone run, which can then be attached.
