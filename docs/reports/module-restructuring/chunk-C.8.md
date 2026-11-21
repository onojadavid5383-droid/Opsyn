# Chunk C.8: Classification acceptance journeys (addendum §5)

**Status: verified; complete.** No application change. C.7 is skipped
for now: it waits for the user's keyword list (DC-32).

## The journeys and where each is proven

| Addendum §5 journey | Browser | DB / API |
|---|---|---|
| Both task categories are reachable under Tasks, each showing only its own tasks | `classification-acceptance`, `task-scope` | — |
| Infrastructure and Projects appear under Engineering | `classification-acceptance`, `navigation` | — |
| Engineering vs task-workflow projects | `project-collections` | `test_project_classification_db` |
| A project exposes both design methods (Auto, Manual) for one design, and its BOQ, Deployment and As-built | `classification-acceptance`, `project-workspace` | — |
| FTTx Designer runs belong to projects; loose runs can be attached | `design-runs` | `test_design_methods_runs_db` |
| Hybrid: a hand edit replaces the engine's length everywhere | `hybrid-recalc` | `test_hybrid_recalc_db` |
| Existing links keep working (`/fttx-designer`, `?tab=designs`, `/network?mode=design&design=`) | `classification-acceptance`, `navigation`, `project-workspace` | — |
| **Completing a task changes no design, BOQ, deployment or inventory** | — | `test_classification_acceptance_db` |
| **Permissions hold** | — | `test_classification_acceptance_db` |
| **Tenant boundaries hold** | — | C.3 and C.5 suites, and the composite tenant FK on runs → designs |

## New evidence

- **PostGIS** (`tests/integration/test_classification_acceptance_db.py`, 2):
  - **Task completion is not a lifecycle transition.**
    - **Setup:** a task linked to the engineering reference project (which owns a design) is marked done by its assignee, and its completion is
      approved by the admin.
    - **Check:** the project's designs (status, current version, updated time), versions (count, last frozen), BOQs (status, release), every
      approval request, live inventory and deployments are **identical** before and after.
  - **Permissions:** a role without engineering grants is refused `design.edit`, `design.approve`, `boq.approve`, `deployment.update`,
    `fttx_designer.edit` and `catalogue.manage`. Each refusal is a real 403, with tenant context set, not the 400 "no context".
  - **Red checks:**
    - with `mark_done` made to approve the project's designs, the completion test fails;
    - with the viewer made an admin, the permission test fails;
    - both restored.
- **Browser** (`e2e/classification-acceptance.e2e.ts`, read-only, 1.1 min):
  - **Tasks:**
    - the Task section offers Internal, External and Task projects;
    - External tasks opens `/tasks/external`.
  - **Engineering:**
    - Infrastructure opens its page;
    - Projects lists the engineering projects;
    - the reference project opens on Design, with **Auto design** and **Manual design** links for the same design, and BOQ chain, Deployment
      and As-built tabs.
  - **Old links:** `/fttx-designer` is *Design runs* under Projects, `?tab=designs` lands on Design, and the design opens on the map.
- **Journey budgets:**
  - **The problem:** three specs from C.1–C.3 had no budget of their own, so they got Playwright's 30 s default for the whole test. On the busy dev
    backend that was too tight: `task-scope` timed out once while its board was still loading, with the data intact.
  - **The fix:** `navigation`, `task-scope` and `project-collections` now set 120 s. Every journey except the one-line smoke spec has a budget.

## Full runs

- **Backend CI:** **1411 passed**, 3 skipped, 2 xfailed, 0 failed. Ruff is clean. The C.6 suite alone was already green in the 1409-test run.
- **Browser, full suite ×3** (final set, 2026-11-08 16:48–17:22): **16 passed, 1 skipped in each run** (10.0, 11.5 and 12.6 min). The skip is
  `fttx-consistency.e2e.ts`, which needs `FTTX_E2E_INPUTS`.
- **Earlier sets, recorded honestly:**
  - **First C.6 set:** two clean runs; the third failed with `ERR_NETWORK_IO_SUSPENDED` (the PC slept).
  - **Two reruns:** one stalled on the login page across a ~10 h sleep. The other timed out `task-scope` at Playwright's 30 s default, so that spec
    got a 120 s budget.
  - **First C.6+C.8 set** (host at about 2× usual run time, `dllhost.exe` busy):
    - run 1 failed `asset-change` on a navigation that never finished;
    - run 2 was clean;
    - run 3 failed `task-scope`, whose reloaded page was still "Loading page" after 15 s.
    - **Fix:** `task-scope` now waits up to 60 s for the page after a reload.
  - No application code changed between these sets. No files changed and Vite didn't reload during the failing runs.
