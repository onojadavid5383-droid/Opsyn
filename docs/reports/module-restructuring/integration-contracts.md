# OpSyn integration contracts

This is the source of truth in prose. The machine-checked form is `backend/app/events/contracts.py`, enforced by
`tests/integration/test_integration_contracts.py` and `test_integration_contracts_db.py` (chunk 6.4).

OpSyn has two event channels. Pick by what a missed event would cost.

| | Handover outbox | In-process event bus |
|---|---|---|
| **Use for** | Anything another system or process must not miss | Notifications and email triggers inside OpSyn |
| **Where** | `handover_outbox` table, `deployment/outbox.py` | `app/events/bus.py` |
| **Written** | In the handover's own transaction: no handover, no event | After the emitting transaction **commits**; dropped on rollback |
| **Delivered** | Celery beat task `network.deliver_handover_events` | Background asyncio tasks in the API process |
| **Guarantee** | At least once, retried; survives restarts | At most once; lost if the process stops after commit |
| **Tenant** | Row `tenant_id`, forced RLS; the consumer refuses another tenant's design | The emitting request's context (its tenant) |
| **Consumer duty** | Dedupe by `batch_id` | None (it isn't durable) |

## 1. Handover outbox: `network.handover.completed`, v1

One row per handover batch. The database enforces `UNIQUE (batch_id)`, and the batch is
`FK (tenant_id, batch_id) → handover_batches`.

**Payload v1.** Every key is always present. Extra keys may be added later; removing or retyping one is a v2.

| Key | Type | Meaning |
|---|---|---|
| `batch_id` | UUID string | The handover batch: the dedupe key |
| `design_id` | UUID string | The design handed over |
| `design_name` | string | Its name at handover |
| `project_id` | UUID string | Its project |
| `actor_id` | UUID string | Who handed it over |
| `summary` | object | What went live (below) |

`summary` holds whole-number counts `assets`, `cables`, `ducts`, `reused`, `modified`, `retired` and `version_no`,
and a number `cable_m`. Extra keys such as `remaining`, `package` and `abbreviation_released` may appear.

**Delivery:**
- A worker takes due rows `FOR UPDATE SKIP LOCKED`, so concurrent workers never deliver one row twice at once.
- Each row is delivered in a savepoint. On success it gets `delivered_at`, `attempts + 1` and `last_error = NULL`.
- On failure: `attempts + 1`, `last_error` = the exception's **class name only** (its message may carry data), and
  `next_attempt_at` = now + 1 minute. One failing row doesn't block the others.
- Today's only consumer writes in-app notifications ("In service: …") to holders of `network.view`. Since it runs
  in the delivery transaction, a failure leaves nothing half-written.

## 2. In-process bus

**Rules:**
- Every producer emits with its session, as `emit(name, payload, db=db)`. The event waits for that session's commit,
  and a rollback drops it.
- Handlers run in a copy of the emitting request's context, so they act for the right tenant.
- A handler's failure is logged and never reaches the caller.

| Event | Producer | Payload (always) | Consumer |
|---|---|---|---|
| `staff.created` | staff service | user_id, email, invite_method, invite_token, actor_id | Invite email (Celery) when invited by email |
| `outage.logged` | outage route | incident_id, title, severity, reported_by | Outage alert (Celery) when critical |
| `onboarding.approved` | onboarding route | email, candidate_name, invite_token, invite_url, user_id | Onboarding-approved email (Celery) |
| `onboarding.manager_approved` | onboarding route | request_id, candidate_name, manager_id | None (informational) |
| `workflow.published` | workflow service | workflow_id, name, actor_id, published_at | None (informational) |
| `project.pipeline_started` | pipeline service | project_id, project_name, started_by (+ template_name or workflow_id) | None. The first stage's department is notified directly |
| `project.stage_advanced` | pipeline service | project_id, project_name, from_stage_name, to_stage_name, to_department_id, to_department_name, advanced_by_name | None. The next department is notified directly |
| `project.stage_pushed_back` | pipeline service | project_id, project_name, from_stage_name, to_stage_name, to_department_id, reason, pushed_back_by_name | Notification to the receiving department |
| `staff.role_changed` | none | user_id, new_role_name | A log line (nothing emits it) |

## 3. What changed in 6.4

These were defects before this chunk.

- **Bus events fired before commit.** A rolled-back request could still have sent its invite or onboarding email,
  for a token that didn't exist, or written its notifications. They now wait for commit.
- **Every pipeline advance notified the next department twice.** The service sent "New stage ready" and the bus
  handler sent "Project action required". The bus handler is no longer registered.
- **A started pipeline notified no one.** The start reused the advance handler, but its payload names no
  department. The start now tells the first stage's department(s) directly, in its own transaction.
- **The contract existed only as a docstring.** It is now catalogued, documented here, and tested.

## 4. Field collection

The field-collection workstream's integration with ODK Central (publication, inbox, receipts) has its own durable
contracts. Those are documented and tested in that workstream (`docs/reports/infrastructure-implementation/`, the
`contract_tests/field_collection` suites). It doesn't use this bus.
