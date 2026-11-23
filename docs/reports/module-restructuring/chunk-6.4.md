# Chunk 6.4: Integration contracts

**The acceptance:** outbox and event contracts documented and tested. **Documented** in `integration-contracts.md`
(prose) and `backend/app/events/contracts.py` (machine-checked); **tested** by two new suites. Writing them down
exposed three defects, fixed here. No migration.

## The contracts

- **The handover outbox (durable),** `network.handover.completed`, v1:
  - **Payload:** `batch_id`, `design_id`, `design_name`, `project_id`, `actor_id`, `summary`, each typed.
  - **Batching:** one row per batch (database-unique).
  - **Delivery:** at least once, with retry after a minute; `last_error` stores the exception's class only.
  - **Concurrency and tenancy:** SKIP LOCKED for concurrent workers; tenant-scoped.
  - **Consumers** dedupe by `batch_id`.
- **The in-process bus:**
  - It is at most once and after commit.
  - It runs in the emitting request's context.
  - Nothing durable may depend on it.
  - **Catalogue:** nine events, each with its producer, payload and consumer. Two are informational (no consumer:
    `onboarding.manager_approved`, `workflow.published`). One is registered but never emitted (`staff.role_changed`, a
    log line).

## Defects found and fixed

1. **Bus events fired before commit.** The bus's docstring said "after commit", but every producer emitted straight
   after a flush, and handlers started immediately. A request that then failed had still:
   - queued its invite or onboarding email, with a token that was never saved;
   - written its notifications.

   **Fix:**
   - `event_bus.emit(..., db=db)` holds the event on the session until its commit, and drops it on rollback.
   - Handlers run in a copy of the context captured at emit time. Without it the handler lost the tenant, which a
     red check showed.
   - All 9 producers pass `db=db`.
   - The session hooks are registered once per session. Removing them during the commit callback raised "deque
     mutated during iteration", which the first test run showed.
2. **Every pipeline advance notified the next department twice.** `advance_stage` sends "New stage ready"
   transactionally, and the bus handler sent "Project action required" too. The duplicate handler is no longer
   registered. (`handlers/project_stage_advanced.py` stays, unused, and the catalogue says so.)
3. **A started pipeline notified no one.** `project.pipeline_started` reused the advance handler, but its payload
   names no department, so the handler returned early. `start_pipeline` and `start_graph_pipeline` now notify the
   department(s) of the first active stage(s) directly in their transaction, the same way advance does. The actor is
   excluded.

**Checked and not a defect:** the stage handlers query users without a tenant filter. But a handler runs in the
emitting request's context, and RLS scopes its session to that tenant. The test confirms the right department, and
only it, is told.

## Changed

- **`app/events/bus.py`:** emit after commit (`db=`), the context kept, the registrations.
- **New `app/events/contracts.py`:** `HANDOVER_V1`, `handover_v1_problems`, `BUS_EVENTS`.
- **`app/modules/projects/pipeline_service.py`:** `_notify_first_stages`; `db=db` on its emits.
- **`all_modules.py`, `organisation/workflow_service.py`, `staff/service.py`:** `db=db`.
- **New `docs/reports/module-restructuring/integration-contracts.md`.**

## Evidence (`evidence/chunk-6.4/`)

- **`test_integration_contracts.py` (4 tests):**
  - every `event_bus.emit` in the app is catalogued, sends the catalogued keys, and passes `db=` (found by parsing
    the source);
  - registered handlers match the catalogue's consumers;
  - an event waits for commit, is delivered once in the emitter's tenant context, and a rollback drops it (a later
    commit doesn't revive it);
  - a pipeline start notifies the first stage's department, and an advance notifies the next one exactly once,
    never the actor.
- **`test_integration_contracts_db.py` (4 tests, PostGIS, a real handover):**
  - one outbox row whose payload is valid v1 (keys, types, UUIDs, the summary's counts, its batch);
  - a second row for the batch is refused;
  - a failed delivery is retried in about a minute and stores `RuntimeError`, never the message; a success clears
    it;
  - the validator refuses a dropped key, a bad UUID or a retyped count.
- **Red checks (`red-green.txt`), each caught:**
  - an emit without `db=`;
  - the bus ignoring commit;
  - a rollback keeping the event;
  - the context not kept;
  - the duplicate handler back;
  - the start notifying no one;
  - the outbox dropping `actor_id`;
  - the outbox storing the message.
  - **Green:** 8 passed.
- **Backend gate (CI command):** **1737 passed**, 8 skipped, 1 xfailed, 0 failed (`gate-full.txt`). No existing
  test was broken by events now waiting for commit.
- **Browser, full suite:** runs 1, 2 and 4 clean, **29 passed, 1 skipped** each. Run 3 lost `reference-journey` to
  the Playwright worker crash (U34, `0xC0000409`, not an assertion), and run 4 replaces it. No reload and no 500 in
  any run.

## For the audit

`backend/contract_tests/` (the field-collection contract suites) is outside the gate's paths (`tests/unit`,
`tests/integration`, `tests/e2e`), so the CI gate never runs it. It's for the whole-system audit.
