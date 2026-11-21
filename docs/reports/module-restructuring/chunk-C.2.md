# Chunk C.2: Internal and External task views

**Status: implemented and verified; complete.** No migration and no backend change.
The meaning of External (Q2) is unconfirmed, so this chunk changes no meaning. It shows the stored `task_scope` only and never infers it.

## What changed

- **Routes:** `/tasks/internal` and `/tasks/external` render the existing `TasksPage` with a `scope`. `/tasks` (All tasks) is unchanged. The Tasks
  area lists *All tasks, Internal tasks, External tasks, Department inbox, Assignment analytics, Deleted tasks* (in the "Task section" picker,
  breadcrumbs and palette).
- **Filtering** (`TasksPage.tsx` `scopeTasks` / `scopeBoard`, client-side on the already-loaded payloads):
  - It applies to every view: Deadline board, Status board, List, Gantt, Calendar and Pending approvals.
  - Counts follow the filter.
  - A task without the field counts as internal, the column's default.
  - The API's `_task_dict` always returns `task_scope`. The shared `Task` type now declares it.
- **Scope badge** (`ScopeBadge.tsx`): "Internal" or "External" as text, not colour alone, on board cards and list rows.
- **Creation default:** "+ New Task" in a scoped view opens directly on that scope's form ("New internal task" / "New external task"). "← Back"
  returns to the scope choice, so the user can still change it.
- **Fix found by the journey** (`AppShell.tsx`):
  - **The bug:** after a route change, the shell moves focus to the new page's heading. For a lazy page it retries for about 30 frames, then falls
    back to `<main>`. That took focus from a control the user had opened in the meantime: the *Task section* list snapped shut about 450 ms after an
    early click (recorded: `focusin MAIN` at 451 ms, then `expanded=false`).
  - **The fix:** if the user moved focus since the navigation started, it stays where they put it.

## Evidence

- **Vitest:**
  - `task-scope-views.test.tsx` (5):
    - `scopeTasks` keeps only the stored scope; a missing field counts as internal;
    - rendered, External tasks shows only the external task, with heading "External tasks", and Internal shows only internal;
    - All tasks shows both, each labelled;
    - `/tasks/internal` and `/tasks/external` breadcrumbs are *Operate › Tasks › Internal/External tasks*.
    - **Red check:** with the board filter disabled, the two view tests fail; then restored.
  - `shell.test.tsx` +1: a page whose heading arrives late, while the user focuses a field, keeps the user's focus. **Red check:** without the guard
    it fails; then restored.
  - **Full suite: 354/354.** `equipment-toolbar.test.tsx` failed once under full-suite load and passed alone twice and in the next full run; it is
    unrelated (the user's toolbar area).
- **Browser** (`e2e/task-scope.e2e.ts`):
  - **Fixtures:** two permanent fixture tasks, found by title or created once. An external task auto-creates a project and no project delete exists,
    so the fixture is kept, like "REF design B (e2e)".
  - **Checks:**
    - the picker offers All, Internal and External tasks;
    - each view shows its own task and not the other, after reload too;
    - "+ New Task" opens that scope's form, and "← Back" reaches the scope choice;
    - All tasks shows both, and the external card says "External".
  - **Green.**
- **Typecheck and lint:** clean (0 errors). Note: earlier `tsc=0` lines in C.1 printed `tail`'s exit code. Re-run with the real exit code: 0.

## Full runs

- **Browser, full suite ×3 on a quiet stack:** **11 passed, 1 skipped in each run** (7.4, 7.8 and 7.0 min). The new `navigation` and `task-scope`
  journeys are included. The skip is `fttx-consistency.e2e.ts`, which needs `FTTX_E2E_INPUTS`.
- **Vitest:** 354/354. **Typecheck and lint:** clean.
- **Backend:** unchanged in this chunk.

## Notes

- The tenant had 0 tasks before this chunk. The two fixture tasks and one auto-generated external project now exist in the Development Tenant.
- The server-side `GET /tasks?task_scope=` filter already existed and is used by the fixture lookup. The boards stay client-filtered, because the
  board endpoints take no scope parameter and the payloads are small. An index or server filter is for a later chunk, only if production counts need
  it.
