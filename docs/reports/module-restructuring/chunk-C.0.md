# Chunk C.0: Classification assessment and plan (Tasks / Engineering)

**Status: assessment written; user decisions DC-28…DC-31 recorded (2026-11-07). Q2 (meaning of External) not yet confirmed.** No code, schema or data changes.
Source: [Module classification addendum](../../plans/Module_Restructuring_Classification_Addendum.md) (2026-11-07), which supersedes the
classification exclusions in `plan-reconciliation.md` §1 (original 2.1, 3.1, 3.2.1), §2 (phases 6–19) and DC-4.

## 1. Inventory: what exists today (observed in the working tree after 0d2bbd2)

### Sidebar (`frontend/src/layouts/navigation.ts`, single source for sidebar, breadcrumbs, palette, mobile nav)

| Section | Areas today |
|---|---|
| Monitor | Command Center `/dashboard`, Alarms & outages `/outage`, Network map `/network` |
| Operate | **Tasks** `/tasks` (All tasks, Department inbox `/tasks/inbox`, Assignment analytics, Deleted), **Projects** `/projects`, Shifts, Customers |
| Engineer | **Infrastructure** `/infrastructure` (registry, upload, deletion, change history, monitoring rules), **FTTx Designer** `/fttx-designer`, **BOQs** `/boqs`, **Product catalogue** `/catalogue` |
| Analyze / Admin | unchanged by this work |

Gap against the addendum: there is no *Internal tasks* / *External tasks* entry. Projects sits under Operate, not Engineering. Design, BOQ,
Deployment and As-built aren't reached through a selected project. Today the routes are:
- **Design:** the project's "Network designs" tab, which opens `/network?mode=design&design=<id>`.
- **Auto design:** a separate FTTx Designer area.
- **BOQ:** a tenant-wide list.
- **Deployment:** a drawer in the map's design mode.

### Tasks (`app/modules/tasks`)

- **The field:** `tasks.task_scope` is `internal` (default) or `external`. The API validates it (`router.py:70`), returns it, and `GET /tasks` already
  filters by it (`service.list_tasks(…, task_scope)`).
- **Business meaning in code** (observed, to be confirmed with the user, Q2):
  - **Internal:** work inside the creator's department, assigned to a person (forward to staff).
  - **External:** a request **to another department**:
    - `department_id` is required;
    - the task is created unassigned in `backlog`;
    - it lands in that department's inbox, where managers (role level ≥ 3) see it;
    - it moves between departments (forward or return);
    - it **auto-creates a project** (`project_type='external'`, `auto_generated=true`, `source_task_id`). External apps (`POST /tasks/from-app/{app}`)
      always create external tasks.
- **UI:**
  - The scope is chosen only at creation, in `NewTaskModal`'s first step.
  - `TasksPage` views (Deadline board, Status board, List, Gantt, Calendar, Pending approvals) have **no scope filter**.
  - `TaskDetailModal` changes its actions by scope.
- **Permissions:** `tasks.manage` (create), `tasks.delete`. Inbox: role level ≥ 3.

### Projects (`all_modules.py` router_projects, `projects/models.py`)

- **`project_type`** is free-standing with the values `internal`, `external`, `cable_upgrade`, `olt_installation`, `procurement`, `infrastructure`,
  `software`, `operations`, `security`; customer onboarding creates `customer`. Nothing in the schema says "engineering project".
- **`ProjectsPage`** already splits two views:
  - **"network"** (`project_type == 'infrastructure'`), created by its "new network project" button;
  - **"task workflow"** (all other types).
- **`designs.project_id`** makes a project the design container (DC-4, kept). Construction records, BOQs (`project_boq.project_id`) and BOQ
  numbering all hang off the project.
- **`GET /projects`** requires only authentication (no feature permission); tenancy comes from RLS (0107).
- **Ambiguous on the dev DB:** "REF lifecycle project" is `project_type='internal'` but owns 5 designs. Only "david" is `infrastructure`, with 2.
  The current "network" view therefore hides an engineering project that has designs. This is exactly the legacy-classification case the addendum
  says to resolve with the user, not by inference.

### Engineering records and permissions

- **Design:** `design.edit` / `design.review` / `design.approve`.
- **BOQ:** `boq.review` / `boq.approve` / `boq.receive`, plus `catalogue.manage`.
- **Deployment:** `deployment.update`.
- **Infrastructure / map:** `infrastructure.view` / `.edit` / `.export`, `network.view`.
- **FTTx:** `fttx_designer.view` / `.edit`.
  - FTTx runs link to a design (`fttx_runs.design_id`, nullable), not directly to a project.
  - The design workspace's Auto design drawer already starts runs for the open design.
- **As-built:** no screen yet (3.5).

### Already working, and to be kept as is

The project → designs FK and design versions, the shared design model and validation for auto, manual and import, the BOQ chain per project (2.6),
the deployment promotion path, inventory handover, and RLS.

**Nothing here needs new schema to get the addendum's navigation.** Only the legacy classification question (Q1) might.

## 2. Target organisation and how each piece maps

```text
Tasks                       /tasks                     (section; replaces Operate › Tasks)
  Internal tasks            /tasks?scope=internal      existing views, filtered task_scope=internal; "New task" defaults to internal
  External tasks            /tasks?scope=external      same views, filtered external; "New task" defaults to external
  Department inbox          /tasks/inbox               unchanged (external work waiting for a department)
  Assignment analytics, Deleted tasks                  unchanged
Engineering                 (section; replaces "Engineer")
  Infrastructure            /infrastructure            unchanged pages (registry, upload, deletion, history, rules)
  Projects                  /projects                  engineering project collection (rule: Q1)
    <project>               /projects/:id              project workspace with tabs:
      Design                /projects/:id?tab=design   design list; each opens Auto (FTTx run for that design) or Manual (map design mode)
      BOQ                   /projects/:id?tab=boq      this project's BOQ chain (master/child), links to /boqs/:id
      Deployment            /projects/:id?tab=deployment  promotion/deployment state per approved design
      As-built              /projects/:id?tab=as-built    honest "available after construction acceptance (3.5)" until then
  BOQs, Product catalogue   /boqs, /catalogue          kept as Engineering sub-pages (cross-project register and admin)
  FTTx Designer             /fttx-designer             kept reachable (bookmarks); entry moves under project Design › Auto
```

**Rules:**
- **Routing:**
  - Every existing route keeps working.
  - New sub-destinations are query tabs or redirects, so bookmarks such as `/projects/:id?tab=designs` resolve. The old tab id is aliased to
    `design`.
  - `/fttx-designer/:runId` is unchanged.
- **Shared records:**
  - Auto and Manual are two ways into the same design and validation.
  - Import stays as it is.
  - Moving navigation creates no records and bypasses no approval.
- **Task scope:**
  - It is never inferred from department, contractor or membership.
  - A filter shows the stored `task_scope`.
  - Creating from a scoped view only pre-selects that scope; the user can still change it in the modal's first step.
- **Tasks and engineering records:**
  - A task may link to an engineering project (existing `tasks.project_id`).
  - Completing a task changes no design, BOQ, deployment or inventory state. That is true today and is asserted in C.6.
- **Task-workflow projects:** projects auto-created by external tasks stay reachable from their task and from a "Task workflow projects" view.
  Whether they also appear under Engineering › Projects is Q1.

## 3. Legacy records

- **No bulk reclassification:** navigation changes (C.1–C.4) don't touch data.
- **If Q1 needs explicit classification:** C.5 adds it, additive and reversible:
  - **What it is:** a nullable column, or the existing `project_type` values.
  - **Backfill:**
    - fill only the unambiguous cases: `infrastructure` → engineering; `external` with `auto_generated=true` → task workflow;
    - list everything else (e.g. `internal` with designs) for the user to decide **per record**;
    - record the decision, actor and time in the audit log.
  - **Rollback:** dropping the column, or restoring the previous `project_type` from the audit rows.
- **Tasks:** nothing to migrate. `task_scope` already holds the business meaning and is NOT NULL with a default. The dev DB has 0 tasks. Production
  counts get checked before C.2 ships, with a read-only count by scope.

## 4. Reconciliation of earlier decisions

| Earlier verdict | Now |
|---|---|
| DC-4 "Keep `projects` as the design container" | **Kept** |
| DC-4 "No reclassification of existing project data" | **Kept** as "no *bulk* reclassification". Per-record classification by the user is allowed (C.5, only if Q1 needs it) |
| DC-4 "Task unification (phases 6–15) stays out of scope" | **Superseded** for classification: Internal and External views under Tasks are in scope (C.2) |
| Original 3.1 "Unified task UI on `task_scope`" (Drop) | **Restored in reduced form:** scoped views, filters and creation defaults on the existing list API. No new task model or unified board API is needed, because `GET /tasks?task_scope=` exists |
| Phases 6–15 (scope index, list/board APIs, badges, creation modal) | Index: only if a production count shows it's needed (C.2 measures it). APIs: already present. Badges and modal defaults: C.2. Boards: reuse the existing views with the filter |
| Phases 16–19, original 2.1 / 3.2.1 (Engineering organisation) | **Restored** as C.1, C.3 and C.4, on existing records |
| Review plan §4 "reassess the Internal/External terminology" | **Replaced:** both categories stay |
| Review plan §12 navigation (Engineering / Work management) | **Reconciled to the addendum tree** above: "Work management" becomes *Tasks*; §12's project-workspace stages map to the Design, BOQ, Deployment and As-built tabs. Survey, packages and handover live inside those tabs as their chunks (3.x) land |

## 5. User decisions (2026-11-07)

- **DC-28 Engineering › Projects (Q1 = b).**
  - **The rule:** engineering projects are `project_type` ∈ {`infrastructure`, `cable_upgrade`, `olt_installation`} **or any project that owns a
    design**. All other projects stay under Tasks as task-workflow projects.
  - **No migration:** it is a computed rule (server-side filter). "REF lifecycle project" (`internal`, 5 designs) counts as engineering through its
    designs. The conditional classification migration (old C.5) is **not needed** and is dropped.
- **DC-29 (Q3):** BOQs and Product catalogue stay as their own entries under Engineering.
- **DC-30 The FTTx Designer becomes part of Projects.**
  - **The project as planning home:** a project houses all planning and design.
  - **The two design methods:**
    - **Auto design (hybrid):** the engine designs, then the engineer may adjust anything by hand. The system recalculates what the edit affects. For
      example, a designed cable of 2 m that becomes 3.5 m after an adjustment has its length replaced by 3.5 m everywhere: the design, validation,
      BOQ and priced BOQ.
    - **Manual design:** everything is placed one item after another. The planner can import homepasses and structures (poles, handholes and
      manholes), and in future underground routes.
  - **BOQ link:** every design, hybrid or manual, has its BOQ link (the 2.x chain).
- **DC-31 FTTx Designer routes and runs.**
  - **Routes:** `/fttx-designer` and `/fttx-designer/:runId` stay reachable (bookmarks) and lead into the project workspace.
  - **Runs on dev:** 15 runs, of which 2 are linked to a design.
  - **Linked runs** appear under their design's project.
  - **Unlinked runs:**
    - they are listed as "Runs not in a project", where an engineer attaches each one to a project (no invented history, no bulk move);
    - until attached they keep their engine preview BOQ only;
    - the authoritative BOQ is always the design's.
- **Q2 (meaning of External):** not answered yet. C.2 changes no meaning (it only filters the stored `task_scope`), so it can proceed. The
  code's meaning (a request to another department or from an outside app, routed through the department inbox, auto-creating a project) stays until
  the user says otherwise.

## 6. Chunks added to the ledger

| # | Outcome | Depends on |
|---|---|---|
| C.0 | This assessment and plan | — |
| C.1 | Navigation: *Tasks* section (Internal, External, inbox, analytics, deleted) and *Engineering* section (Infrastructure, Projects, BOQs, Product catalogue). The FTTx Designer entry goes (its routes stay). Vitest on `resolveNav` (every old path resolves, breadcrumbs correct); Playwright opens each entry | C.0 |
| C.2 | Internal and External task views: the scope filter on every task view, scope badge, creation defaults from the view, URL-persisted. Playwright: one of each is created and each is found only under its own view after reload | C.1 |
| C.3 | Engineering › Projects collection by the DC-28 rule (server filter, tested on PostGIS, including second-tenant denial). Task-workflow projects listed under Tasks. New engineering projects choose an engineering type. Project selection sets context. Playwright | C.1 |
| C.4 | Project workspace: Design, BOQ (the project's chain), Deployment, As-built (honest empty state until 3.5). Old `?tab=designs` aliased. Playwright | C.3 |
| C.5 | FTTx Designer folded into project Design (DC-30, DC-31): each design shows its method (Auto/hybrid or Manual) and its BOQ link. Auto runs live under their design. `/fttx-designer*` leads into the project. "Runs not in a project" with attach-to-project. Playwright: start Auto from a project, open the result, see its BOQ; attach an unlinked run | C.4 |
| C.6 | Hybrid recalculation proved (DC-30): after an Auto design, a manual move, extend and redraw each change the cable's length, and validation, the BOQ (route length, allowances) and the priced BOQ use the new length. Fix any path that doesn't. DB test with a hand-computed geodesic length, plus Playwright | C.5 |
| C.7 | Manual-design imports: homepasses and poles (exist), plus **handholes and manholes** as import layers, in the same all-or-nothing validator; imported structures usable by the design. Underground route import reserved (named, not built). Tests per layer | C.5 |
| C.8 | Classification acceptance journeys (addendum §5) plus negatives: permission, second tenant, old links, task completion changing no design or BOQ state | C.2, C.6 |

**Scheduling:**
- Run C.1–C.8 **before 2.7**, because they decide where the BOQ PDF, release and as-built screens appear.
- **C.7: DC-32, the user's direction (2026-11-07):**
  - **The rule:** keywords in an import tell whether each imported structure is **new** (to be built and bought) or **already exists** in the
    database (reused, not bought).
  - **Pending:** the user will specify the keywords later. C.7 waits for them.
  - **The design:**
    - one configurable keyword list per outcome, matched case-insensitively on a named attribute;
    - an existing-match must resolve to a real inventory asset of the tenant (e.g. by code). If it doesn't, the import fails with a named
      error; a guess is never made;
    - features without a keyword are reported, not silently classified.
