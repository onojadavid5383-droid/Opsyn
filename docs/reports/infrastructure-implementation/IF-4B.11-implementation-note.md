# IF-4B.11 implementation note

Date: 13 November 2026 (Africa/Lagos); implementation began 12 November.
Status: verified in isolated managed startup/ASGI/API/PostGIS scope; shared installation pending.
Branch/worktree: `feat/infra-field-collection`,
`C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection`.
Base: `3bcafba9254b5d775ef232c75057883a439080a1`.

User authorized proceeding. Advance remaining package B's owned startup/readiness/
resource boundary under the current [complementary plan](C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main/docs/plans/INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md#112-remaining-collection-and-integration-packages)
and [main plan](C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main/docs/plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md), mapped to IF-R1/R2/R3/R7/R8. [Behavioral design](behavioural-test-plan.md)
precedes implementation. No other-agent acknowledgement is recorded; preserve
shared main/startup/migration/dependency files and the immutable v0001 revision.

Reuse the recorded 389-file uncommitted 0129 test snapshot, not a new capture or
committed combined baseline. Startup tests install the unchanged owned candidate
in a fresh generated database; IF-4B.10's migration round trips remain separate
evidence. No shared startup registration, production secrets, provider/device
pilot or unattended service identity is introduced.

Implementation and the fresh full behavioral batch pass. 74 focused
checks pass, zero skips, including actual pinned ODK validation and compiler
semantic negative/restored proof. Initial scoped Ruff reported one unused test
import; removing it leaves Ruff passing. The initial private metadata probe also
needed PostgreSQL character bytes decoded for JSON display; no DB/schema change
was made by that read-only probe. Applicable lifecycle, PostgreSQL/RLS, verification
and debugging guidance is used directly from repository skills; no unrelated skill
installation, plugin, browser/frontend or subagents.

## Implemented boundary

- Immutable trusted profile/secret-reference configuration and finite resource
  limits; publication policies and the pinned validator must be configured together.
- Explicit `ManagedCollection.register()` and composed ASGI lifespan. Collection
  routes return 503 before readiness/after shutdown, and retain existing JWT,
  tenant, capability, assignment and domain-state checks when available.
- Actual app/raw session preflight: exact candidate head, same-database advisory
  challenge, distinct restricted roles, 21 FORCE-RLS tables, exact policy shape,
  17 validated tenant FKs, immutable invoker guard and exact narrow ACLs. Unknown
  collection views/functions and raw access to public business views are refused.
- No startup DDL, migration, source-provider request or domain transition. Failures
  use sanitized codes. Startup cancellation/failure and normal shutdown close the
  owned inbox pool; bounded close falls back to terminate. The host application
  engine remains externally owned and host lifecycle errors retain their identity.
- [Host contract](../../../backend/app/modules/field_collection/STARTUP.md),
  [configuration](../../../backend/app/modules/field_collection/startup_config.py),
  [lifecycle](../../../backend/app/modules/field_collection/startup.py),
  [readiness](../../../backend/app/modules/field_collection/readiness.py),
  [unit checks](../../../backend/tests/unit/test_field_collection_startup.py) and
  [ASGI/PostGIS journeys](../../../backend/tests/integration/test_field_collection_startup_db.py).

## Review and verification record

Native metadata probes established PostgreSQL's actual policy/trigger/ACL
representation before tests. Review added rejection of extra collection objects,
raw guard EXECUTE and public-view privileges. A preliminary batch was deliberately
stopped to incorporate that review; its partial negative output is retained as
[preliminary evidence](evidence/IF-4B.11/preliminary-policy-red.txt), not final proof.
The replacement full batch starts with a fresh generated database and an unchanged
candidate. The policy negative test bypasses only the structural policy checker
while an extra permissive policy exists on an empty table; the expected failure
is `InstallationError not raised`. Restoration repeats that case before the
full managed-startup/affected suite. Published-form tests run last so the empty
table proof cannot be accidentally satisfied by existing-row visibility checks.

Remaining shared graph/startup registration, production secrets/rotation, policy
administration/validator execution limits, unattended delegation, native clients,
UI, legacy adoption and release/restore/scale gates stay open. Preflight is a
startup check, not continuous database attestation or a complete security-definer
audit. No shared application installation, new live Central run or device result
is claimed. Migration round trips are IF-4B.10 historical evidence, not rerun here.

## Final results and evidence

The fresh generated database is `if_bridge_84f133ea66ca4268`. All **11 ASGI/API/
PostGIS checks pass in 930.440 seconds**, zero failures/errors/skips. Eight startup
journeys cover managed readiness/job capture/separate review, policy and schema
drift, cancellation/concurrent entry/restart/host failures, close timeout,
excessive grants/roles, missing local validator/CA and wrong database/secrets.
Two affected cases prove job-event rollback/retry and generic/wrapper review
serialization. The final managed publication journey executes actual Java/ODK
validation, publication, issuance, capture and separate acceptance. It reuses
the extracted `PublicationFixture`; existing publication test behavior is retained.

The structural-policy negative detects the intended missing rejection in
82.735 seconds (one failure, zero errors/skips); the restored case passes in
81.563 seconds. Only the checker is bypassed in memory; the extra disposable
policy is removed in `finally`. The full batch then passes with normal checks.
74 focused checks, the compiler semantic negative/restored proof and actual
pinned ODK validation pass; scoped Ruff passes. Earlier migration checks are
not included in these counts. Provider transport is controlled; current JWT,
RBAC, tenant middleware, transactions and domain services execute against real
restricted-role PostGIS, with actual ASGI lifespan messages.

- [Full test log](evidence/IF-4B.11/tests.txt),
  [counts](evidence/IF-4B.11/test-counts.json),
  [scope/database/source result](evidence/IF-4B.11/summary.json).
- [Policy negative](evidence/IF-4B.11/startup-policy-red.txt),
  [negative counts](evidence/IF-4B.11/startup-policy-red-counts.json),
  [restored log](evidence/IF-4B.11/startup-policy-restored.txt),
  [restored counts](evidence/IF-4B.11/startup-policy-restored-counts.json).
- [Focused summary](evidence/IF-4B.11/focused-summary.json),
  [focused log](evidence/IF-4B.11/focused-tests.txt),
  [ODK result](evidence/IF-4B.11/odk-validation.json),
  [Ruff](evidence/IF-4B.11/ruff.txt),
  [runtime](evidence/IF-4B.11/runtime.json).
- [Source before](evidence/IF-4B.11/source-before.json),
  [source after](evidence/IF-4B.11/source-after.json),
  [original capture provenance](evidence/IF-4B.10/source-snapshot.json),
  [candidate graph](evidence/IF-4B.11/migration-graph.json),
  [owned source fingerprint](evidence/IF-4B.11/owned-source-final.json),
  [final static/service checks](evidence/IF-4B.11/static-checks.json).

Native runtime: Python 3.12.16, FastAPI 0.115.14, SQLAlchemy 2.1.6,
asyncpg 0.29.0, Alembic 1.20.1 and httpx 0.27.2. Actual Java 25.0.2 and
ODK Validate JAR SHA-256
`92756ea4aed195355a07e5572f025f0921a31282387a870ae63e1f5cdf37e0c3`.
Docker image identity:
`sha256:d332429f71d192cdc0ae04e6c49132b6b6748d09c7375d440d087a938dbc69d0`.
Focused runtime is Python 3.14.4. These are observed test identities, not a
claim of a newly supported production platform or latest library versions.

## Reproduce and resume

From the isolated worktree, reuse the existing ignored 0129 snapshot,
credentials, dependency image and pinned local validator. Do not recapture or
overwrite either source snapshot. Start only the owned inbox database, then:

```powershell
docker compose --env-file .if-tools/inbox-test/.env -f docs/reports/infrastructure-implementation/pilot/compose.inbox.yml up -d --wait --wait-timeout 40
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml -f docs/reports/infrastructure-implementation/pilot/compose.startup.yml run --rm tests
python docs/reports/infrastructure-implementation/verify_field_collection.py --java .if-tools/python/jdk4py/java-runtime/bin/java.exe --jar .if-tools/python/pyxform/validators/odk_validate/bin/ODK_Validate.jar --jar-sha256 92756ea4aed195355a07e5572f025f0921a31282387a870ae63e1f5cdf37e0c3
& .if-tools/python/bin/ruff.exe check backend/app/modules/field_collection backend/tests/unit/test_field_collection_*.py backend/tests/integration/test_field_collection_*db.py docs/reports/infrastructure-implementation/pilot/verify_bridge.py docs/reports/infrastructure-implementation/pilot/prepare_migration_snapshot.py --config backend/pyproject.toml
```

The focused runner writes its rolling IF-2 evidence; copy that run's summary,
test log and validator result into this chunk's evidence when reproducing a new
chunk. The startup overlay creates a fresh DB and runs negative/restored/full
modes automatically. It does not repeat IF-4B.10's seven migration round trips.
Use the owned stop commands in the pilot README afterward, preserving volumes.

Owned Redis/PostGIS are stopped after verification, with test data retained.
Central stays stopped. Source snapshots, frozen v0001 helper/assets/revision,
documentation links and Python syntax/whitespace are checked at finalization.
The main complementary plan, requirement matrix, ledger, progress, skill map
and execution index now identify this slice and remaining work. No shared
lifecycle/auth/startup/router/migration/dependency source, module-restructuring
handoff, dev stack or production data was changed. No commits/merges/pushes.

Next is coordinated host/baseline/graph registration and production secret/
validator binding, alongside the independently scoped remaining C-H packages.
Do not reimplement this managed boundary or the existing finite authenticated
job mechanism as if absent. Unattended execution still requires explicit
durable authorization; monitoring IF-5 remains planned with its own owners.
