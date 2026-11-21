# IF-4B.4 implementation note — assigned source intake

Date: 11 November 2026 (Africa/Lagos). Status: verified in isolated on-demand intake/API/service/DB scope; shared installation remains pending.

The user requested the next chunk. Implement on-demand authenticated intake for
known Central instance IDs, bound to already-issued work items. Retain the exact
published artifact, require an explicit work-item reference in the published
form, validate source actor/reference/box, fetch pinned XML/media, preserve inbox
replay/conflict/partial-media behavior, and expose safe assigned receipt status.
Do not infer project identity from a box code shared by multiple project designs.

Tests must cover capture→durable receipt→forward→existing review; wrong reference,
actor or permissions; missing media and replay; source conflicts; deactivation
during provider I/O; restricted pool; link failure after raw commit and retry;
tenant/FK/immutability behavior and existing API/lock regressions. New API accepts
only a canonical instance identifier, not raw XML, credentials or remote URLs.

No shared source, migration, startup registration, frontend, automatic worker or
batch-discovery implementation is authorized by this slice's ownership boundary.
Reuse the known frozen lifecycle snapshot and own disposable test resources.

## Implemented

- `intake_schema.sql`: exact publication artifacts, immutable reviewer-configured
  reference bindings and receipt/work associations. Tenant-safe FKs, FORCE RLS,
  bounded artifact sizes and actor/list indexes accompany SELECT/INSERT-only
  grants. No global migration or startup DDL is registered.
- `inbox.py`: controlled publication registration also stores exact XML/manifest
  when the intake schema exists, and rejects conflicting artifact provenance on
  retry. Existing hash-only schemas remain compatible. A separate effective-role
  probe refuses privileged inbox pools for the public intake path.
- `intake.py`/`intake_values.py`: current-role/assignment, explicit work UUID,
  collector and box checks; immutable published artifact/snapshot reconciliation;
  provider I/O outside row locks; design-first state revalidation; independently
  durable inbox capture followed by request-transaction association. No new
  approval or inventory engine.
- Strict `CaptureRequest` accepts only a canonical `uuid:` instance ID. The
  assigned reviewer chooses a distinct published required text reference field;
  the assigned capturer fetches through the server-resolved connection. Tokens,
  raw XML/media, URLs, projects and actor IDs cannot be supplied in this request.
- Router hooks accept a trusted restricted inbox; new binding/capture endpoints
  and bounded status lists include intake-associated, undispatched receipts.
  Source bodies/media/answers remain absent from status responses.
- Forwarding refuses an intake-associated receipt belonging to other work and
  requires matching intake association for configured work. Earlier unconfigured
  work remains compatible; rollout must coordinate legacy mapping/backfill.
  Staff soft deletion is also checked by the current-authority helper after
  provider I/O, covering deletion while a request is waiting.

Contract: [assigned intake](../../../backend/app/modules/field_collection/INTAKE.md),
[API](../../../backend/app/modules/field_collection/API.md),
[main field requirements](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#87-realtime-and-field-synchronization)
and [complementary verification matrix](../../plans/INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md#5-requirement-to-verification-matrix).
This advances IF-R1/R2/R3/R7/R8 without checking off integrated product acceptance.

## Transaction and recovery semantics

The original receipt/observations/media commit in the existing restricted inbox
transaction. The association commits with the authenticated API request's own
transaction. A later association failure cannot undo already durable raw bytes;
it returns no successful intake result. Retry reuses the canonical receipt and
recovers association. This is deliberate recovery across two transactions, not
a claim of one atomic commit across both pools. No Central acknowledgement,
deletion or remote discovery checkpoint is performed.

Network reads finish before design/connection/work/receipt locks. Current staff,
connection, work/package and form provenance are checked again before retention.
Association locks the receipt before checking previous dispatch/ownership, so
conflicting assignment attempts cannot silently overwrite historical work.
Duplicate intake calls serialize on the existing design lock and retain one
canonical receipt; observations may accumulate when evidence/metadata changes.

The exact artifact is loaded, not reconstructed from mutable form names. A
required reference disambiguates reused forms even where box code and collector
match another work item. Wrong or unresolvable assignment data is refused through
this endpoint and remains on Central for separately authorized recovery. Partial
or contradictory evidence with a valid assignment can be retained as pending or
conflicted. RECEIVED is raw storage state, not valid geometry, verified work or
project completion. Accepted changes still use existing validation/review gates.

## Checks and scope

**47 focused tests passed, zero skips**, including the existing pinned actual
ODK validator and compiler semantic negative/restored proof. Four new pure checks
cover exact reference/actor/box matching, malformed/boolean actor metadata,
missing-reference refusal and strict instance/field contracts. Ruff passed.

The 13-case DB suite is designed as nine new intake journeys plus four affected
earlier API/concurrency/rollback cases. It uses actual JWT/RBAC, restricted
PostGIS, exact artifact storage, inbox transactions and domain services;
provider HTTP transport is controlled. The unchanged bounded/version-pinned
adapter has earlier real Central evidence, but this suite is not a new live
Central, socket/browser or mobile-client pilot.

New journeys cover intake→pending status→forward→existing review; concurrent
retry; immutable/exact artifact and reviewer/reference binding; wrong-work
refusal despite matching box/collector; forbidden reforwarding to other work;
missing media completion and sticky conflict; provider failure and staff deletion
while waiting; connection deactivation/revoked collector; privileged pool and
tenant denial; raw-commit/association-failure recovery. The success case also
renames the form after publication to prove export bytes are not reconstructed.

An initial run passed all nine new intake cases and two earlier API cases, then
an older regression fixture failed at setup: it registered connections only for
`IF_COLLECTION_API=1`, not the new intake flag. The real connection FK correctly
refused publication under its unregistered connection. The fixture now treats
either flag as requiring registration. Its red log is retained at
`evidence/IF-4B.4/fixture-mode-red.txt`. That failed batch is not counted as final
verification. The fresh full batch passed **13 tests, zero failures/errors/skips**,
in 465.878 seconds under Python 3.12.16. The generated database is
`if_bridge_7dda4553c94c4566`; all 385 frozen source files matched before/after.
No required check remains failing. Earlier full suites are separate evidence,
not added to these overlapping current counts.

Evidence: [13-case log](evidence/IF-4B.4/tests.txt),
[counts/runtime](evidence/IF-4B.4/test-counts.json),
[source/DB/API scope](evidence/IF-4B.4/summary.json),
[test image/library identity](evidence/IF-4B.4/runtime.json),
[47 focused/ODK checks](evidence/IF-2/summary.json), and
[fixture setup failure](evidence/IF-4B.4/fixture-mode-red.txt).

Runtime: FastAPI 0.115.14, SQLAlchemy 2.1.6, asyncpg 0.29.0, httpx 0.27.2;
the immutable local test image ID is captured in the runtime artifact. The
existing request transaction factory is part of the tested response boundary;
recheck that boundary when integrating with different dependencies/lifecycles.
Skills applied: existing lifecycle, PostgreSQL/RLS/privilege/consistent-lock-order,
systematic debugging and verification guidance in [skill assignments](skill-manifest.md).
No frontend/browser, skill installation or subagent execution is claimed.

## Reproduce

Use the existing ignored credentials, frozen 385-file source snapshot and local
backend dependency image; only own disposable databases/Redis are used:

```powershell
docker compose --env-file .if-tools/inbox-test/.env -f docs/reports/infrastructure-implementation/pilot/compose.inbox.yml up -d --wait --wait-timeout 40
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml run --rm -e IF_COLLECTION_INTAKE=1 tests
python docs/reports/infrastructure-implementation/verify_field_collection.py --java .if-tools/python/jdk4py/java-runtime/bin/java.exe --jar .if-tools/python/pyxform/validators/odk_validate/bin/ODK_Validate.jar --jar-sha256 92756ea4aed195355a07e5572f025f0921a31282387a870ae63e1f5cdf37e0c3
& .if-tools/python/bin/ruff.exe check backend/app/modules/field_collection backend/tests/unit/test_field_collection_*.py backend/tests/integration/test_field_collection_*db.py docs/reports/infrastructure-implementation/pilot/verify_bridge.py --config backend/pyproject.toml
```

Old harness modes remain separate earlier checks. Do not sum overlapping suites
or describe them as freshly rerun. Evidence for this chunk is `evidence/IF-4B.4/`.

## Remaining integration

Still uninstalled in the shared app. Coordinate a committed combined baseline,
actual migration/backfill/downgrade, user-reference hardening, secret-source and
inbox lifecycle wiring, and explicit startup registration before exposing it.
No staging SQL is applied to Opsyn and no foreign source is copied into the branch.

Pending: authenticated work-item issuance and publication integration, automatic
submission discovery/polling, authorized worker identity and checkpoint recovery,
late-version/form-assignment revocation policies, frontend, actual devices and
the full shared-app restore/load/CI gates. One request reads a pinned revision;
concurrent remote edits require another capture, not a distributed latest-state
guarantee. No customer/occupancy automation or project-completion shortcut is added.

After final checks, only owned bridge/inbox runtime services are stopped, retaining
volumes/evidence for resumption. No commits, merges, pushes or shared migrations.
