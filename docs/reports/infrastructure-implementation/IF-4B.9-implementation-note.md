# IF-4B.9 implementation note

Date: 12 November 2026 (Africa/Lagos).
Status: verified in isolated current-authenticated job/API/PostGIS scope; shared installation pending.
Branch: `feat/infra-field-collection`; isolated worktree
`C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection`.
Base: `3bcafba9254b5d775ef232c75057883a439080a1`.

## Scope

User authorized proceeding. Implement finite durable retry jobs around existing
bounded discovery. Every create/read/claim/step/cancel uses current authenticated
assigned capturer capability; a stored job is not ongoing login authorization.
Lease claims commit before provider I/O. Fence stale, expired or cancelled steps
before atomically recording job progress with discovery/checkpoint changes.
Retain raw evidence independently. No stored credentials, privileged background
principal, refresh/session bypass, scheduler or shared startup registration.

Advances IF-R1/R2/R3/R7/R8 under the
[main requirements](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#87-realtime-and-field-synchronization)
and [complementary verification](../../plans/INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md#5-requirement-to-verification-matrix).
[Behavioral acceptance](behavioural-test-plan.md) precedes implementation.

Other agent acknowledgement remains absent. Main handoff still records chunk
4.2/0128 complete, 4.3/0129 next, DC-38/39. Only owned module/named tests/reports
and infrastructure plan/index documentation are edited. Tests reuse the frozen
385-file 0127 snapshot, not a combined current-main baseline.

## Implemented

- `jobs.py`, strict request contracts and five routes: create, status, claim,
  step and cancel. Creation is idempotent per tenant/work/key; an active-job unique
  index prevents competing job coordinators. Each operation uses current JWT,
  active staff capability and current capturer assignment, including terminal
  metadata replay. No request selects another actor, source URL, cursor or deadline.
- Claim is a separate committed request with a five-minute random UUID lease.
  Provider I/O precedes mutation locks. Steps call existing preparation or
  one-candidate intake, then lock the job last and recheck nonce/state/expiry using
  database time after the lock wait. Cancel/replacement during I/O fences out the
  old step. Job event and checkpoint/association commit together; raw inbox
  evidence remains independently durable after rollback.
- Finite initial policy: one hour, fifty claims/steps, at most three consecutive
  retryable failures; thirty/120-second due times, then PAUSED. Partial/conflicted
  evidence retains its saved page. Known scope/authority errors pause; unknown
  failures roll back and leave the lease recoverable. Completing the starting
  discovery cycle yields SUCCEEDED without forwarding/approving deployment.
- `job_schema.sql`: tenant-safe checkpoint/page FKs, FORCE RLS, unique active job,
  reference/actor indexes, immutable identity/deadline and append-only events.
  Only mutable state/counters/lease/timing columns receive candidate UPDATE grants.
  DDL is staged solely in generated disposable databases; no global migration.
- Extracted `DiscoveryFixture` without inheriting its test cases. New harness
  mode `IF_COLLECTION_JOBS=1` selects eight new job journeys plus saved-page
  raw/checkpoint rollback and generic/wrapper review concurrency regressions.
  In-memory negative/restored modes target cancellation fencing without changing
  source or shared databases. [API](../../../backend/app/modules/field_collection/API.md),
  [job contract](../../../backend/app/modules/field_collection/JOBS.md).

## Verification

65 focused checks pass, zero skips, 26.700 seconds, host Python 3.14.4. Actual
pinned ODK validation and compiler semantic negative/restored proof pass. Current
Ruff 0.17.4 passes for owned module/named tests and the bridge harness.

Fresh generated DB `if_bridge_05af529cc7264e6b`: **10 tests pass, zero failures,
errors or skips, 565.285 seconds**, Python 3.12.16. Eight job journeys plus two
affected discovery/review cases execute actual JWT/RBAC, restricted PostGIS,
independent raw inbox transactions and existing domain services. Central transport
is controlled; there is no new live Central/device/browser run. The 385 frozen
source files match before/after. The runtime image is
`sha256:d332429f71d192cdc0ae04e6c49132b6b6748d09c7375d440d087a938dbc69d0`.
Earlier suites are separate historical evidence and are not summed/rerun here.

Verified job outcomes: idempotent creation and exclusive active job; preparation/
capture to finite-cycle success and separate existing approval; concurrent claims,
expired replacement and duplicate-step fencing; cancellation during capture with
raw evidence retained but no checkpoint/work association; event failure after
processing with atomic rollback then retry; current capability revocation during
I/O, strict bodies, cross-tenant denial/RLS and immutable events/deadline; pending
media repair using one saved page; retry due denial/exhaustion; deadline and claim
budget refusal without provider calls. Actual provider-time PostgreSQL locks are
inspected for job/design/work/checkpoint mutation locks in the happy journey.

Targeted negative proof: only `_fence` is replaced in memory with a no-op. In the
generated DB with new fixture identities, cancelling during capture then returns
HTTP 200/SUCCEEDED instead of refusing HTTP 409. The test fails at the intended
`200 != 409` assertion, one failure, zero errors/skips, 56.471 seconds. The proof
runner accepts that specific failure as success. No source, RLS or shared state
is changed. The restored case passes in 75.300 seconds, zero failures/errors/
skips. This proves the regression detects cancellation bypass and that the
current implementation retains raw evidence without committing cancelled local
progress. It is separate targeted evidence, not another full batch.

Evidence: [behavioral log](evidence/IF-4B.9/tests.txt),
[counts](evidence/IF-4B.9/test-counts.json),
[source/scope](evidence/IF-4B.9/summary.json),
[runtime](evidence/IF-4B.9/runtime.json),
[focused results](evidence/IF-4B.9/focused-summary.json),
[focused log](evidence/IF-4B.9/focused-tests.txt),
[actual ODK validation](evidence/IF-4B.9/odk-validation.json),
[intended fence failure](evidence/IF-4B.9/job-red.txt),
[negative counts](evidence/IF-4B.9/job-red-counts.json),
[restored case](evidence/IF-4B.9/job-restored.txt),
[restored counts](evidence/IF-4B.9/job-restored-counts.json),
[final static/source/runtime-stop checks](evidence/IF-4B.9/static-checks.json),
[final owned-source fingerprints](evidence/IF-4B.9/owned-source-final.json).

Applicable lifecycle,
PostgreSQL/RLS/locking, verification and debugging guidance is used directly from
the repository; no skill installation, unrelated plugin or subagents.

## Reproduce

From the isolated worktree, reuse ignored frozen source/private inbox credentials
and the existing local dependency image. Start only the owned inbox PostGIS and
run:

```powershell
docker compose --env-file .if-tools/inbox-test/.env -f docs/reports/infrastructure-implementation/pilot/compose.inbox.yml up -d --wait --wait-timeout 40
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml run --rm -e IF_COLLECTION_JOBS=1 tests
python docs/reports/infrastructure-implementation/verify_field_collection.py --java .if-tools/python/jdk4py/java-runtime/bin/java.exe --jar .if-tools/python/pyxform/validators/odk_validate/bin/ODK_Validate.jar --jar-sha256 92756ea4aed195355a07e5572f025f0921a31282387a870ae63e1f5cdf37e0c3
& .if-tools/python/bin/ruff.exe check backend/app/modules/field_collection backend/tests/unit/test_field_collection_*.py backend/tests/integration/test_field_collection_*db.py docs/reports/infrastructure-implementation/pilot/verify_bridge.py --config backend/pyproject.toml
```

Targeted commands use the successful full batch's generated DB:

```powershell
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml run --rm -e IF_COLLECTION_JOBS=1 tests --job-red if_bridge_05af529cc7264e6b
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml run --rm -e IF_COLLECTION_JOBS=1 tests --job-restored if_bridge_05af529cc7264e6b
```

Only `if_bridge_[0-9a-f]{16}` names are accepted. Each targeted proof uses new
fixture identities; do not sum it with the batch as overlapping test coverage.

After verification, stop only owned Redis/PostGIS with data/volumes retained;
their exited states and a final 385-file frozen-source rehash are recorded in
the static evidence. The earlier Central pilot remains stopped. Shared Opsyn
services/databases are not restarted or migrated. No new code test failed during
the full batch; the only failed test here is the deliberately disabled-fence proof.
Final static checks parse 46 scoped Python files, find no trailing whitespace,
resolve 224 local document targets, and confirm all 385 frozen source hashes
still match after both targeted proofs. Owned-source fingerprints are recorded
for review; they do not claim a committed combined-main baseline.

## Remaining integration

Unattended durable delegation and worker/session lifecycle, shared migration/
startup, policy/validator lifecycle, native device/UI, current-baseline regression,
production scale/restore and the broader infrastructure plan remain pending.
The inspected frozen `get_current_user` validates access-token expiry and active
user state but does not inspect Redis refresh-session families. Jobs inherit that
policy; immediate access-token invalidation after refresh-family revocation is
not established. Current staff capability is separately rechecked after I/O.
No commits, merges or pushes.
