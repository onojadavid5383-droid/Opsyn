# Chunk C.3: Engineering › Projects and Tasks › Task projects (DC-28)

**Status: implemented and verified; complete.** No migration.

## The rule

A project is an **engineering project** if its `project_type` is `infrastructure`, `cable_upgrade` or `olt_installation`, **or** it owns a design.
Every other project is a **task-workflow project**. The rule is computed (`app/modules/projects/classification.py`), so:
- nothing is reclassified;
- a project becomes engineering the moment it gets a design.

## What changed

- **API (`all_modules.py`):**
  - `GET /projects?category=engineering|tasks`. An unknown category gets 422; without one, all projects are listed.
  - Every project in the list and in `GET /projects/{id}` carries `engineering: true|false`.
  - The list also filters by the caller's tenant explicitly, in addition to RLS.
- **Engineering › Projects** (`/projects`, `ProjectsPage category="engineering"`):
  - lists engineering projects only;
  - "New engineering project" asks for the kind (Network rollout, Cable upgrade, OLT installation) and opens the new project's designs;
  - rows open the project's designs.
  - The old All / Network / Task workflows tabs are gone. Their "network" view was by type only and hid "REF lifecycle project", which is
    `internal` but has designs.
- **Tasks › Task projects** (`/tasks/projects`, new): the task-workflow projects with "Create External Task". Rows open
  `/tasks/projects/:id/pipeline`, so the URL and breadcrumb stay in the Tasks context. `/tasks/projects/:id` is the detail page.
- **Project context:**
  - The detail page's back link reads "← Engineering projects" or "← Task projects" by the project's flag, and its pipeline link stays in the same
    context.
  - Old `/projects/:id` and `/projects/:id/pipeline` links keep working.

## Evidence

- **PostGIS** (`tests/integration/test_project_classification_db.py`, 6):
  - **Engineering** lists the three engineering types and the `internal` reference project (it owns a design). The external-task project and an
    `operations` project are not listed.
  - **Tasks** lists exactly the rest.
  - The two categories partition the full list, and every row carries the flag.
  - **An `operations` project becomes engineering** when a design is created in it, in the list and in `GET /projects/{id}`.
  - **Second tenant:** tenant B's engineering project never appears for tenant A in any category, and does appear for tenant B.
  - **Validation:** `category=network` gets 422.
  - **Red check:** with the rule reduced to type only, 4 of the 6 fail; then restored.
- **Dev API smoke:**
  - all: 2;
  - engineering: "REF lifecycle project" (`internal`, `engineering: true`);
  - tasks: the C.2 external-task project;
  - a bogus category: 422.
- **Vitest** (`project-collections.test.tsx`, 3):
  - each page asks the server for its own category;
  - Engineering creates with the chosen type (`olt_installation`) and offers no External Task button;
  - Task projects offers "Create External Task" and no engineering create;
  - breadcrumbs for `/projects`, `/tasks/projects` and `/tasks/projects/p1/pipeline`.
  - **Red check:** without the category parameter, 2 fail; then restored.
  - **Full suite: 357/357.**
- **Browser** (`e2e/project-collections.e2e.ts`):
  - the reference project (`internal`, flagged engineering by the API) is under Engineering › Projects, and the external-task project is not;
  - Tasks › Task projects is the reverse;
  - opening the task project keeps `/tasks/projects/<id>/pipeline` and a "Task projects" breadcrumb, which leads back;
  - the detail page's "← Task projects" returns there.
  - It creates nothing; it reuses the C.2 fixture.
  - **Green.**
- **Typecheck and lint:** clean.

## Full runs

- **Backend CI:** **1401 passed**, 3 skipped, 2 xfailed, 0 failed. Ruff is clean.
- **Vitest:** 357/357. **Typecheck and lint:** clean.
- **Browser, full suite ×3:** **12 passed, 1 skipped in each run** (7.6, 6.5 and 6.7 min). The skip is `fttx-consistency.e2e.ts`, which needs
  `FTTX_E2E_INPUTS`.

## Notes

- Creating an engineering project through the browser isn't in the journey, because projects can't be deleted and every run would leave one. It is
  covered by the unit test (payload) and the existing create endpoint.
- `ProjectCard.tsx` (not used by these pages) still links to `/projects/:id`. That works and resolves under Engineering.
