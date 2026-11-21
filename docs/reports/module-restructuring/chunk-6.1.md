# Chunk 6.1: Tenant boundary sweep

The goal: no organisation can see or change another organisation's records, through the database, over the API, on
the map, in exports or in background jobs. The checks run over the application's own catalogues (every table, every
route), so new tables and endpoints are covered without anyone adding them.

## What was checked

1. **Database (`test_tenant_sweep_db.py`)**:
   - **The catalogue test.** Every table with a `tenant_id`, in `public` and `fc_inbox` (140 tables), must have row-level
     security on and forced, with a policy that reads and writes on `app.tenant_id`. The tables without a tenant
     column are a reviewed list of 15; a new one makes the test fail until it is reviewed.
   - **As the restricted application role.** With no tenant set, every table returns 0 rows; with tenant A set, it
     returns exactly A's rows.
2. **Every route with a record in its path (`test_tenant_sweep_api.py`)**:
   - Tenant B's administrator (role level 5, which passes every permission check) calls each route with tenant A's
     ids, using every method.
   - Each probe runs in a savepoint. Any 2xx is a finding, and so is any 500.
   - Result: 131 route/method pairs. 113 answer "not found", 18 refuse the input, none leak (`api-sweep-routes.txt`).
   - **Closed by U33 (same day):** with valid bodies and query parameters (`_body`, `_params`) all 131 answer 404, and a record route
     must answer 403/404 (`api-sweep-routes-u33.txt`, `red-green-u33.txt`, gate 1683 passed: `gate-u33.txt`). Before that,
   - the 18 answered 422 because the probe's empty `{}` body fails validation before the handler runs, so
     they show no leak but don't prove the handler checks the tenant. Most are 3.x deployment writes and design
     operations; their tenant checks rest on those chunks' own tests and on RLS.
3. **Every list route (`GET`, no record in the path)**:
   - As tenant B, none of the 101 list, search, summary and export routes may show any of tenant A's ids, codes or
     names. Tenant A's data includes a deleted ticket, so the deleted list is covered too.
4. **Without a token**: every route except the public ones (login, health, webhooks and so on) is refused.
5. **The detector checks itself**: tenant A's own admin does see A's FAT, so the sweep can recognise a leak.
6. **Map tiles**:
   - Every layer's SQL, the revision digest, the counts and the bounds all filter by tenant, and the tile cache key
     includes the tenant.
   - New: another tenant's tile of the same place shows no duct (`test_containment_lifecycle_db.py`). Assets and
     cables were already covered (`test_network_gis_db.py`).
7. **Exports and attachments**:
   - The audit CSV, customer and staff exports filter by the caller's tenant.
   - Evidence downloads were already tested (tenant B can't read the content: `test_evidence_download_db.py`).
8. **Background jobs (code review)**:
   - Jobs connect as the system role on purpose, to sweep every tenant.
   - Each job carries the tenant of the record it processes: the design run uses `run.tenant_id`; handover events
     refuse a design from another tenant; the export monitor and reminders work per tenant row.

## Found and fixed

| Problem | Where | Fix |
|---|---|---|
| Tenant B's admin could open tenant A's tickets: get them, read their timeline and audit trail, and start, unblock, submit for review and clone them | tasks, activity routers | New `app/dependencies/tenant_guard.py`. Before any route with `{task_id}` or `{project_id}` in its path runs, the guard checks the record is the caller's, and answers "not found" otherwise. Child tables such as `task_comments` and `task_audit_entries` have no `tenant_id`, so RLS can't stand in there |
| Projects fetched by id without a tenant filter | projects router (`{id}`) | The same guard |
| Ticket lists showed other tenants' tickets: board, status board, pipeline, reopened, deleted, archive search and the plain list | `tasks/router.py` | `Task.tenant_id == caller.tenant_id` added to each query |
| The audit log list showed every tenant's entries | `audit/router.py` | The query helper now requires the tenant |
| Starting a project pipeline without a template crashed (500, KeyError) | `start_project_pipeline` | 422, "Give a template_id or a workflow_id" |
| Four of this programme's own endpoints (5.2 duct support and cable ducts, 5.4 port and fibre claims) answered another tenant's id with an empty result | `containment.py`, `capacity.py` | Now "not found" |

In production the restricted database role would have hidden other tenants' `tasks` and `audit_logs` rows. The
application filters were still missing, though, and the task child tables have no such backstop. Three older tests
that relied on a random task id reaching validation now use a real task (`test_task_router.py`, `test_sprint4.py`).

## Evidence (`evidence/chunk-6.1/`)

- **Red checks:**
  - `red-green-db.txt`: three reds, each caught:
    - a new tenant table without row-level security;
    - a new table without `tenant_id` that nobody reviewed;
    - a policy on `net_ducts` that lets everyone read.
  - `red-green-api.txt`: the guard removed from the tasks router, then from the projects router; the sweep fails each time.
  - `red-green-lists.txt`: the tenant filter removed from the audit log list, the deleted-ticket list and the ticket
    board in turn; each time the list sweep names exactly that route. Green: passed.
- **Backend gate (CI command):** **1683 passed, 8 skipped, 1 xfailed**, 0 failed (`gate-full.txt`; test Redis cleared).
- **Frontend:** Vitest 452 passed, 1 failed (`vitest.txt`). The failure is the field-collection workstream's untracked
  `CollectionAssignmentsPage.test.tsx`, which times out under full-suite load and passes 9/9 alone (U30). ESLint:
  0 errors (544 warnings, unchanged).
- **Browser, full suite (25 tests):** runs 1, 2 and 3 each **25 passed, 1 skipped** (11.7, 11.0, 11.0 min;
  `browser-run-1..3.log`).
- **Test noise, not a fault:** "export.audit_write_failed" in the sweep logs. Export audit rows are written in their own
  session, which can't see the test's uncommitted tenant-B user (foreign key), so this only happens in rolled-back tests.

## Not in this chunk

- A database-level backstop for the task child tables (adding `tenant_id` and RLS to `task_comments`,
  `task_audit_entries` and the others). The guard covers every route today; the migration is a candidate for 6.3.
