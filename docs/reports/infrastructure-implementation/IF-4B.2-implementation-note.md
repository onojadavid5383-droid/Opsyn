# IF-4B.2 implementation note — review boundary

Date: 11 November 2026 (Africa/Lagos). Status: verified in isolated HTTP/service/DB scope; product installation remains pending.

User requested the next chunk. Close the known generic-acceptance bypass for
receipt-backed position submissions using an owned, staged database constraint;
verify the existing authenticated HTTP endpoints against actual PostGIS.
Reuse the recorded frozen source and existing review/permission engines. No
other-agent lifecycle file, global migration or shared startup registration is
edited. Product migration/registration remains coordinated work.

Acceptance: generic review cannot accept conflicted/inactive/unlinked evidence,
change immutable source provenance or bypass the separate assigned reviewer;
denial rolls back geometry and audit writes; valid review and ordinary manual
submissions still work; unauthenticated/other-tenant callers fail; receipt-wrapper
and generic review serialize without deadlock. Deliberately disable the guard
only in a generated test database to prove the regression detects the bypass,
then restore it and verify the behavior again. Retain exact commands/evidence.

## Implemented boundary

- `review_guard.sql` adds a staged `SECURITY INVOKER` constraint trigger on the
  existing submission table. Only linked/reserved-`if:` submissions receive the
  new provenance, reviewer, audited-actor and receipt-status checks. Ordinary
  manual submissions keep their existing review path. Terminal status cannot be
  reversed and captured source/target/payload/capturer provenance is immutable.
- Complete matching evidence and an active work item are required for acceptance.
  Source conflicts remain rejectable by the assigned reviewer. The constraint
  checks retained state, not Central network authority; current collector checks
  remain at forwarding, and current authentication/permissions remain in existing
  request dependencies and services.
- `review_guard.py` supplies an explicit registration hook that translates only
  structured SQLSTATE `PIF01` plus the named constraint to a fixed HTTP 409. It
  does not match error-message text, log SQL or mask unrelated database errors.
  Registration is idempotent and otherwise delegates to existing handling.
- `review_position` stamps the existing audit actor and follows the existing
  package service's design → submission → work-item/receipt lock order.
  Forwarding also locks the design first, resolving existing links before
  checking whether the package remains open. The trigger locks receipt
  but reads work-item provenance without another row lock. Locking that work item
  after the generic service's asset lock would invert forwarding's order. Active
  state is evaluated after any receipt wait with normal request-time semantics;
  this is not a serialized department/role revocation engine.
- A reusable fixture supports ten new HTTP/DB journeys alongside the original
  thirteen lifecycle journeys. The HTTP app uses the existing generic deployment
  router, tenant middleware, signed JWT verification, DB-loaded user and RBAC,
  audited dependency and actual review/geometry/audit services. Only the request
  database factory changes to the isolated restricted role/transaction factory.
  HTTP uses ASGITransport in-process; no browser, socket server, login/refresh or
  mobile compatibility claim follows.

The staged function has a fixed search path and public execution revoked; only
the isolated app role receives an explicit grant in the harness. Links and
assignment provenance have no update/delete app grants. The main application's
actual grants and schema migration must be reviewed during coordinated rollout.

## Test design and reproduction

Main requirements: [field synchronization](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#87-realtime-and-field-synchronization),
[complementary IF-R matrix](../../plans/INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md#5-requirement-to-verification-matrix).
This chunk advances IF-R2/R3/R4/R7/R8 without declaring product integration.

The new journeys cover conflict refusal plus geometry/audit rollback and valid
rejection; capable but unassigned capturer review; valid audited acceptance;
missing/invalid JWT, wrong tenant and disabled reviewer; inactive work item;
immutable provenance; unlinked reserved operation IDs; unaffected manual review;
simultaneous generic/wrapper review; and an intentionally paused different-source
forward with review waiting on the existing design lock, then both completing.
That last test uses events to stage the ordering rather than arbitrary sleeps.

From the existing isolated worktree and previously prepared ignored credentials,
source snapshot and local backend dependency image:

```powershell
docker compose --env-file .if-tools/inbox-test/.env -f docs/reports/infrastructure-implementation/pilot/compose.inbox.yml up -d --wait --wait-timeout 40
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml run --rm -e IF_REVIEW_GUARD=1 tests
python docs/reports/infrastructure-implementation/verify_field_collection.py --java .if-tools/python/jdk4py/java-runtime/bin/java.exe --jar .if-tools/python/pyxform/validators/odk_validate/bin/ODK_Validate.jar --jar-sha256 92756ea4aed195355a07e5572f025f0921a31282387a870ae63e1f5cdf37e0c3
& .if-tools/python/bin/ruff.exe check backend/app/modules/field_collection backend/tests/unit/test_field_collection_*.py backend/tests/integration/test_field_collection_*db.py docs/reports/infrastructure-implementation/pilot/verify_bridge.py --config backend/pyproject.toml
```

The bridge runner with `IF_REVIEW_GUARD=1` creates a fresh `if_bridge_<hex>` DB,
applies only there, disables the trigger for one intended regression failure,
restores it, repeats that test and runs the combined suite. Source checks use the
[unchanged frozen manifest](evidence/IF-4B/source-snapshot.json). Evidence for this
chunk is under `evidence/IF-4B.2/`; bootstrap/process output stays private and no
tokens/passwords are exported.

## Verification

39 focused tests passed with zero skips, including actual pinned ODK validation
and semantic compiler negative/restored proof. The new guard-error tests require
exact structured identity and terminate cyclic exception chains. Ruff passed.

The deliberate negative reproduced the generic endpoint accepting a conflicted
receipt (`200 != 409`, status `ACCEPTED`); its sole expected assertion failure is
preserved in `guard-red.txt`. Restoring the trigger passed the same scenario,
including refusal, unchanged geometry/audit, pending submission and subsequent
assigned rejection. The initial combined suite passed 22 of 23 cases and failed
concurrent wrapper/generic review with responses `[200,500]`; the actual DB driver
reported a deadlock. The wrapper locked submission before the package service's
design lock, opposite to generic acceptance. Forwarding had the same missing
design-first rule. Both paths now follow the existing design serializer; the
concurrency tests run first in the fresh verification run. The failed run is
preserved in [lock-order red](evidence/IF-4B.2/lock-order-red.txt) and
[diagnosis](evidence/IF-4B.2/lock-order-diagnostic.json). No retry or arbitrary
timeout increase masks the fault.

**Final corrected run: 23 tests passed, zero failures/errors/skips**, in
912.424 seconds under Python 3.12.16. This includes all thirteen earlier lifecycle
journeys and ten new review-boundary journeys. Both concurrency checks run first
and pass. The original source's 385 files matched the captured manifest and were
unchanged before/after the successful run. The generated database is
`if_bridge_72d1814823524278`; its only authoritative purpose is disposable testing.

The final deliberate guard-disable regression produced exactly the intended
`200 != 409` assertion (39.581 seconds). Restoring the guard passed that case
(44.225 seconds), then the combined suite passed. These separate negative and
restored runs are not extra passing tests in the 23-case total. The initially
interrupted bootstrap and the earlier 22/23 run are not counted as successful
verification. No unresolved failure remains in this chunk's required checks.

Evidence: [final test log](evidence/IF-4B.2/tests.txt),
[counts/runtime](evidence/IF-4B.2/test-counts.json),
[source/DB/guard summary](evidence/IF-4B.2/summary.json),
[intentional guard-disabled failure](evidence/IF-4B.2/guard-red.txt),
[restored behavior](evidence/IF-4B.2/guard-restored.txt), and
[39 focused checks/ODK result](evidence/IF-2/summary.json). Ruff passed after the
lock-order correction; Python syntax, owned-file whitespace and report links
are checked before handoff. The actual Central pilot was not rerun in this chunk
because its adapter did not change; its earlier live results remain separate
evidence, not part of these HTTP/DB checks.

Skills used: local lifecycle, PostgreSQL/RLS/locking, systematic debugging and
verification guidance recorded in [skill assignments](skill-manifest.md).
No frontend/browser execution, skill installation or subagent work was needed.

## Integration limits and resumption

No main application source, startup, worker, migration or ownership handoff from
the other agent is changed. Shared code remains concurrently edited and the test
source is a frozen uncommitted snapshot, not a committed combined baseline.
The guard and its HTTP registration hook are staged candidates, **not installed
in the shared application**. No receipt-backed feature should be exposed there
until a coordinated migration installs the constraint/grants and startup hook.
Review existing `if:` IDs before reserving the prefix. Keep current authenticated
permission checks; do not treat actor GUCs or this consistency trigger as user
authentication. Superusers/owners remain outside the restricted-app threat model.

Authenticated collection configuration/capture/dispatch APIs, polling/worker,
real connection ownership references, remaining typed mappings, late versions,
form-assignment revocation policy, mobile testing, monitoring UI and recovery/load
proof remain open. Existing infrastructure promotion and customer accounting
behavior is unchanged. No commits, merges, pushes or shared DB migrations.

After the final checks, only the owned bridge/inbox runtimes are stopped using
the commands in [pilot README](pilot/README.md); volumes/databases and evidence remain.
Resume with the same `IF_REVIEW_GUARD=1` command against a fresh generated DB.
