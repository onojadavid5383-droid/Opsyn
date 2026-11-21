# IF-4B.3 implementation note — connections and collection API

Date: 11 November 2026 (Africa/Lagos). Status: verified in isolated API/service/DB scope; shared application installation remains pending.

User requested the next chunk. Implement tenant-owned connections to trusted
server profiles and an explicitly registered authenticated API for connection
metadata, assigned work-item status, forwarding retained receipts and existing
review. No client-supplied credentials, origins, projects, actor IDs or adapters.
Keep source fetching, work-item issuance, polling/worker, UI and shared migration
registration outside this bounded slice. Use existing permission, form,
submission/evidence/review engines and the staged review guard.

Accept: scoped configuration creation/retry and transfer toggles have audit
events; only assigned staff with current capabilities see/forward/review work;
metadata responses exclude raw payload/media/credentials; inactive/rebound
connections fail closed; deactivation during a provider wait is rechecked under
the existing design-first lock order; unknown/forged request fields fail;
missing guard blocks API use; tenant references and transaction rollback hold.

Main handoff now reports chunk 4.1 complete and 4.2 next, with migration head
0127 and uncommitted shared source. Ownership acknowledgement remains absent.
This work edits only owned module/tests/reports and the infrastructure plan/index.
Reuse the recorded 385-file frozen test snapshot; new current progress reporting
is outside that snapshot and is not claimed as part of this verification.

## Implemented

- `connections.py`: immutable operator-approved, tenant-scoped server profiles;
  credential-free profile projections; connection-to-profile target reconciliation;
  server-side adapter construction; installed-schema/guard readiness check; active
  connection check under a share lock.
- `connections_schema.sql`: tenant connections and append-only actor-stamped
  configuration events, FORCE RLS and tenant/project-safe publication/work-item
  references. Metadata is immutable under the test app grants; only transfer
  `active` can change. Assigned-list, connection-FK and actor-reference indexes
  support the new access paths. No credential/token is stored in these tables.
- `api_contracts.py` and `router.py`: explicit registration hook, strict request
  bodies, configuration/profile metadata, bounded UUID-cursor lists, assigned
  work-item/linked-receipt status, forwarding and guarded existing review.
  Connections use existing `settings.admin`; capture/review use current existing
  capabilities plus corresponding assignment. Even an unassigned admin cannot
  read or forward another work item through these endpoints.
- `deployment_bridge.py`: when the registry is installed, forwarding rechecks its
  connection after provider authority returns, following design → connection
  share lock → work-item/receipt. Connection deactivation cannot slip between
  that check and commit; no provider request holds the connection row lock.
- No new approval, form, inventory or customer engine. Disable transfer stops
  forwarding; a separately assigned reviewer can still resolve retained evidence
  through existing review/variation/stale rules. No action here completes a
  project, satisfies optical testing or promotes infrastructure.

The runtime accepts trusted server configuration, not HTTP-selected credentials,
origins, tenants, projects or transports. Frontend/API clients select an approved
profile and toggle transfer. Operator secret loading/rotation policy and a
configuration UI are not implemented by this slice. Credential values and CA
paths are excluded from API metadata. Source XML/media/answers are not exported
by status APIs. Authorized review returns the existing submission projection,
including the position being reviewed.

Full route/permission/installation contract: [API documentation](../../../backend/app/modules/field_collection/API.md).

## Behavioral verification

Requirements: [field synchronization](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#87-realtime-and-field-synchronization),
[configuration](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#81-project-template-and-shared-record),
[complementary IF-R matrix](../../plans/INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md#5-requirement-to-verification-matrix).
Advances IF-R1/R2/R3/R7/R8; no integrated product acceptance is checked off.

**43 focused tests pass, zero skips**, including actual pinned ODK parsing and
compiler semantic negative/restored proof. **12 actual HTTP/service/PostGIS
checks pass, zero failures/errors/skips**, in 489.002 seconds under Python 3.12.16.
Ruff passes. All 385 frozen source files matched before/after the successful run.
The generated test database is `if_bridge_0e2158944e4847e1`.

Eight new journeys prove configuration creation/retry/audit, strict body and
pagination contracts, metadata/credential privacy, current-role/active-staff and
assignment checks, unassigned-admin denial, forwarding/replay/review with persisted
geometry, transfer disabling during a provider wait with no domain writes,
rebound targets refused before provider I/O, tenant/project FKs, immutable app-role
metadata and refusal when the real database review guard is temporarily disabled.
That test restores the guard in `finally`, only in the generated disposable DB.
Four affected regression cases recheck both concurrent review/forward orderings,
evidence-write rollback and stale work-item refusal with registered connections.

The prior 23-case IF-4B.2 suite remains separate earlier evidence. This chunk does
not claim a fresh full 23-case run or sum overlapping tests. Its harness mode
reports `guard_negative_and_restored: false` because it did not repeat that older
generic-acceptance mutation proof; the new API readiness test separately proves
503 with the guard disabled and restores it. `app_route_registered: false` means
shared startup was unchanged; `collection_api_in_isolated_test_app: true` records
the explicit hook exercised in the isolated app.

HTTP uses actual JWT verification, tenant middleware, DB-loaded user/RBAC and
request transactions via ASGITransport. Only the DB factory and provider authority
transport are controlled test dependencies. The provider response is mocked in
this suite; the earlier real Central pilot is not relabeled as a new live round
trip. No browser, socket-server, mobile-device or shared-app registration result
is claimed.

Evidence: [focused/ODK summary](evidence/IF-2/summary.json),
[API/regression log](evidence/IF-4B.3/tests.txt),
[counts/runtime](evidence/IF-4B.3/test-counts.json),
[source/DB/API scope](evidence/IF-4B.3/summary.json), and
[index definitions/query plan](evidence/IF-4B.3/indexes.json).

Five indexes were added after the functional run, applied from the final candidate
SQL to that same generated database, and inspected in its catalog. A real
restricted-role assignment query plan was saved. These are structural/query-plan
checks, not a scale or latency benchmark; `performance_target_proven` is false.
Future fresh runs install those indexes during bootstrap.

## Reproduce

From the isolated worktree, using the previously prepared ignored credentials,
385-file frozen source snapshot and local backend dependency image:

```powershell
docker compose --env-file .if-tools/inbox-test/.env -f docs/reports/infrastructure-implementation/pilot/compose.inbox.yml up -d --wait --wait-timeout 40
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml run --rm -e IF_COLLECTION_API=1 tests
python docs/reports/infrastructure-implementation/verify_field_collection.py --java .if-tools/python/jdk4py/java-runtime/bin/java.exe --jar .if-tools/python/pyxform/validators/odk_validate/bin/ODK_Validate.jar --jar-sha256 92756ea4aed195355a07e5572f025f0921a31282387a870ae63e1f5cdf37e0c3
& .if-tools/python/bin/ruff.exe check backend/app/modules/field_collection backend/tests/unit/test_field_collection_*.py backend/tests/integration/test_field_collection_*db.py docs/reports/infrastructure-implementation/pilot/verify_bridge.py --config backend/pyproject.toml
```

`IF_COLLECTION_API=1` installs the owned candidate schemas and guard only in a
fresh `if_bridge_<hex>` database, grants only active-column updates on connections
and executes these 12 named checks. It creates no shared app routes or migration
revision. Default older harness modes remain separately available.

## Interruptions and fixes

The first bootstrap was interrupted before any API tests by a disposable
PostgreSQL backend exiting with code 2 at 13:57:31 UTC. The server recovered;
cgroup memory counters recorded no OOM event, and the underlying exit cause is
undetermined. No new schema error or code fix was inferred from that interruption.
An approval-service usage limit temporarily prevented further privileged log
inspection; after the user's continuation, the normal approval path succeeded.
No approval was bypassed. A fresh generated DB then bootstrapped and passed all
checks without changing database resource settings. The interrupted attempt is
not counted as verification.

Request contracts were separated from router imports so focused validation tests
do not initialize application DB/settings. Test fixtures commit their connection
registration before separately committed inbox operations, preserving real
request boundaries and avoiding self-held FK waits.

Skills: existing lifecycle, verification/debugging and PostgreSQL RLS/privilege,
consistent-lock-order, WHERE/JOIN and FK-index guidance in [skill assignments](skill-manifest.md).
No frontend/browser execution, skill installation or subagent work is claimed.

## Remaining integration and resumption

The shared application has no collection API or staged schemas installed.
Coordinate a committed combined source baseline, actual graph migration/backfill/
downgrade, public-user reference hardening, approved secret-source wiring and the
explicit startup hook before exposing this feature. Do not run these test SQL
files directly against Opsyn. Main-plan deployment/street/customer acceptance
remains with existing services and coordinated IF-5 work.

Still pending: authenticated work-item issuance, source fetching, discovery of
undispatched receipts, polling/worker scheduling and source checkpoint recovery;
publication/upgrade integration; actual clients and late-version/form-assignment
revocation policy; configuration/monitoring UI; full shared-app CI and restore/load
targets. This slice handles already issued work items and already retained
receipts only. It introduces no customer/occupancy writes.

Stop only the owned bridge/inbox runtimes after verification, preserving volumes
and generated databases; [pilot README](pilot/README.md) records the commands.
Resume with the API harness command above, which always creates a fresh test DB.
No commits, merges, pushes or shared DB migrations were made.
