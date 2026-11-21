# IF-4B.10 implementation note

Date: 12 November 2026 (Africa/Lagos).
Status: verified in isolated namespaced-migration/current-0129 API/PostGIS scope; shared installation pending.
Branch/worktree: `feat/infra-field-collection`,
`C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection`.
Base: `3bcafba9254b5d775ef232c75057883a439080a1`.

## Scope and authority

User explicitly confirmed **Resume implementation**, superseding the preceding
document-only instruction. Advance remaining packages A/B from the
[complementary plan](../../plans/INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md#112-remaining-collection-and-integration-packages)
with an owned versioned migration candidate and a new 0129 test snapshot.
Advance IF-R2/R3/R4/R7/R8 under the
[main plan](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md).
[Acceptance design](behavioural-test-plan.md) precedes implementation.

No acknowledgement from the other agent is recorded. Keep all migration/source/
test/report edits in owned paths; do not allocate 0130 or modify main's migration
graph, lifecycle source, routers, dependencies or dev database. Candidate revision
is namespaced under the module and included only by the isolated test config.
This prepares integration; it does not close ownership or shared installation.

## Verification

69 focused checks pass, zero skips, including the actual pinned ODK validator and
compiler semantic negative/restored proof, 15.923 seconds, host Python 3.14.4.
Four new checks cover immutable bundle integrity and PostgreSQL statement
boundaries. Scoped Ruff 0.17.4 passes. The final fresh batch passes seven migration
checks and ten affected API/DB checks, zero failures/errors/skips. The earlier 385-file 0127
snapshot/evidence is preserved; the separate current snapshot contains 389 files
and has inspected parent head 0129. This remains uncommitted disposable input,
not a committed combined baseline. Actual PostGIS/Alembic and distinct restricted
runtime roles are used; controlled Central transport is not a device/provider pilot.

Current database evidence: the corrected fresh schema suite passes **seven tests,
zero failures/errors/skips, 130.197 seconds**, Python 3.12.16. The actor-FK negative
fails at the intended `ForeignKeyViolationError not raised` assertion (2.111
seconds); restored proof passes (1.331 seconds), zero errors/skips. Before the
negative, the harness drops only the owned connection-creator composite FK in
that generated database and restores it in `finally`; wrong-tenant test inserts
roll back. It never changes RLS, shared source or application databases.

The round-trip fingerprint compares public constraint definitions and record
counts before/after empty removal, not every public value. Existing namespace,
injected mid-upgrade failure, nonempty evidence refusal, unsafe-role rollback,
actor-FK/RLS denial, immutable role boundaries and legacy-marker preflight are
directly exercised.

Final API/affected batch: **10 pass, zero failures/errors/skips, 558.870 seconds**,
Python 3.12.16, DB `if_bridge_3f58d5139c89427f`. Actual JWT/RBAC, restricted separate
app/inbox roles and domain services execute; Central transport is controlled.
The real pinned ODK validator runs in the publication API journey as well as the
focused suite. Job success/separate review, cancellation, event rollback, current
authority, concurrency, partial-media/raw recovery, generic conflict refusal and
concurrent reviews pass against the owned revision and current 0129 snapshot.
All 389 source hashes match before/after. This is neither a full programme CI run
nor a committed combined baseline, device/browser pilot or shared installation.

Final image: `sha256:d332429f71d192cdc0ae04e6c49132b6b6748d09c7375d440d087a938dbc69d0`;
Alembic 1.20.1, Java 25.0.2 and pinned ODK JAR SHA-256 are recorded in runtime
evidence. Separate suites and earlier failed/targeted runs are not summed.

Evidence: [API log](evidence/IF-4B.10/tests.txt),
[API counts](evidence/IF-4B.10/test-counts.json),
[schema log](evidence/IF-4B.10/schema-tests.txt),
[schema counts](evidence/IF-4B.10/schema-tests-counts.json),
[source/scope](evidence/IF-4B.10/summary.json),
[schema inspection](evidence/IF-4B.10/schema-inspection.json),
[isolated graph](evidence/IF-4B.10/migration-graph.json),
[runtime](evidence/IF-4B.10/runtime.json),
[focused results](evidence/IF-4B.10/focused-summary.json),
[focused log](evidence/IF-4B.10/focused-tests.txt),
[ODK validation](evidence/IF-4B.10/odk-validation.json),
[actor-FK negative](evidence/IF-4B.10/actor-fk-red.txt),
[negative counts](evidence/IF-4B.10/actor-fk-red-counts.json),
[restored proof](evidence/IF-4B.10/actor-fk-restored.txt),
[restored counts](evidence/IF-4B.10/actor-fk-restored-counts.json),
[static/source/stop checks](evidence/IF-4B.10/static-checks.json),
[owned-source fingerprints](evidence/IF-4B.10/owned-source-final.json).

## Implemented

- Baseline delta records four added files (0128/0129 migrations, materials and
  inspections services), six changed files and 379 unchanged files relative to
  the older snapshot. The auth dependency is unchanged. [Delta/provenance](evidence/IF-4B.10/source-delta.json).
- Namespaced candidate `if_collection_0001` under the owned module, parent 0129,
  included only by explicit isolated Alembic version locations. No numeric shared
  revision or application graph/startup registration.
- Ten ordered SQL assets frozen with a pinned manifest and individual hashes.
  The statement reader preserves quoted semicolons, nested comments and trigger
  bodies. Future revisions must not edit these assets or their implementation.
- Online migration-owner preflight, transaction advisory serialization and
  fail-closed RLS maintenance reads. Existing unknown namespace and reserved
  legacy markers refuse automatic adoption. No public records are rewritten.
- Twenty-one FORCE-RLS tables, generic review guard, tenant/form-version FK and
  composite tenant/user FKs for all sixteen actor columns. Existing scalar FKs
  remain; candidate-owned parent uniqueness and reference indexes are reversible.
- Explicit distinct application/inbox role grants. The app can read retained raw
  evidence and mutate only named metadata/status fields; original payload/media
  insertion belongs to the raw inbox. The inbox can register exact publication
  mappings/artifacts and retain raw evidence, without deployment/user/work/job
  write access. No accounts, passwords or public-domain permissions are created
  by the migration itself; disposable fixtures provision a separate restricted
  raw role with a private test password.
- Empty-only downgrade with explicit dependency order and RESTRICT. Any owned
  evidence blocks removal. Unknown dependent objects cause transactional failure;
  no CASCADE, evidence deletion or automatic archival/backfill.
- New snapshot helper, read-only Compose overlay and migration harness. Fixture
  application/inbox pools are actually distinct; form/version parents commit
  before separate inbox transactions reference them. Older harness modes retain
  their existing staged-schema behavior.

Contract: [migration candidate](../../../backend/app/modules/field_collection/MIGRATIONS.md).

## Corrections and retained failures

The first four asset checks had one fixture failure (`21 != 20`): the bundle
contained twenty-one tables, and only the mistaken expectation was corrected.
[Diagnostic](evidence/IF-4B.10/initial-unit-diagnostic.json).

The first DB bootstrap failed before tests because version locations were joined
with spaces while the inspected Alembic INI uses `version_path_separator=os`.
Use `os.pathsep` and verify the full candidate graph before migrating. The
[original trace](evidence/IF-4B.10/bootstrap-path-red.txt) is retained.

The next run passed six migration cases and actor-FK negative/restored proof,
then its first API fixture failed with SQLSTATE 42501 on `publication_artifacts`.
Inspection showed the existing raw registration service stores the exact artifact
as well as its publication mapping. Grant only SELECT/INSERT on that additional
owned table to the inbox role; no domain or broad UPDATE grant was added.
[Initial migration checks](evidence/IF-4B.10/schema-initial-tests.txt),
[API failure](evidence/IF-4B.10/restricted-artifact-grant-red.txt),
[counts](evidence/IF-4B.10/restricted-artifact-grant-red-counts.json).
A fresh complete run includes the correction and an additional real legacy-marker
preflight case. Its passing final results are recorded above; initial failures
remain separate diagnostic evidence.

The added legacy fixture initially omitted migration 0121's mandatory
`package_number` and `package_seq` and failed with a not-null violation before
the marker check. Inspection of the actual parent migration established those
requirements; add a unique synthetic number/sequence to the fixture, preserving
the domain constraint. [Failure](evidence/IF-4B.10/legacy-fixture-red.txt),
[counts](evidence/IF-4B.10/legacy-fixture-red-counts.json). The corrected final fresh
run passes all seven schema cases before running the API batch.

That fixture then exposed migration 0122's target check: an ASSET_POSITION must
carry a target ID as well as target kind. Reading the full constraint established
the missing field; use an actual same-tenant fixture asset without relaxing it.
[Target-shape failure](evidence/IF-4B.10/legacy-target-red.txt),
[counts](evidence/IF-4B.10/legacy-target-red-counts.json). A targeted retry of only
the corrected legacy case passed in 14.902 seconds, zero failures/errors/skips:
[restored fixture](evidence/IF-4B.10/legacy-fixture-restored.txt),
[scope/counts](evidence/IF-4B.10/legacy-fixture-restored-counts.json). This diagnostic
used the latest generated 0129 database after verifying its stamp and absent
inbox namespace; it is not another full batch. The passing full fresh run followed it.

## Reproduce

From the isolated worktree, reuse recorded ignored source/credentials and the
existing local dependency image. Snapshot capture is a one-time operation and
refuses overwrite; omit it when the recorded 389-file capture already exists.

```powershell
python docs/reports/infrastructure-implementation/pilot/prepare_migration_snapshot.py
docker compose --env-file .if-tools/inbox-test/.env -f docs/reports/infrastructure-implementation/pilot/compose.inbox.yml up -d --wait --wait-timeout 40
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml -f docs/reports/infrastructure-implementation/pilot/compose.migration.yml run --rm tests
python docs/reports/infrastructure-implementation/verify_field_collection.py --java .if-tools/python/jdk4py/java-runtime/bin/java.exe --jar .if-tools/python/pyxform/validators/odk_validate/bin/ODK_Validate.jar --jar-sha256 92756ea4aed195355a07e5572f025f0921a31282387a870ae63e1f5cdf37e0c3
& .if-tools/python/bin/ruff.exe check backend/app/modules/field_collection backend/tests/unit/test_field_collection_*.py backend/tests/integration/test_field_collection_*db.py docs/reports/infrastructure-implementation/pilot/verify_bridge.py docs/reports/infrastructure-implementation/pilot/prepare_migration_snapshot.py --config backend/pyproject.toml
```

Migration/negative/restored checks run automatically before the API batch. Every
full command creates a new `if_bridge_<16hex>` database; do not reuse a populated
test DB for empty downgrade or apply standalone staged SQL. The targeted legacy
fixture diagnostic is historical overlapping evidence, not another full run.

After verification, owned Redis/PostGIS are stopped with data/volumes retained;
the earlier Central pilot remains stopped. No shared Opsyn services/databases
are restarted or migrated. Final static evidence checks current and older frozen
source hashes, local document targets, scoped Python and stopped container states.
Final static checks parse 51 scoped Python files, resolve 261 local document
targets and verify 122 frozen SQL statements, 21 FORCE-RLS tables and 16 actor
tenant FKs. Both current (389-file) and older (385-file) source snapshots remain
unchanged; the owned Redis and PostGIS containers are confirmed exited.

## Remaining work

Shared ownership/installation and startup/secret/validator lifecycle, unattended
authorization/scheduler, native device/UI, remaining domain mappings, IF-5 and
production retention/scale/restore remain pending. No commits, merges or pushes.
