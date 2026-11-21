# IF-4B.6 implementation note

Date: 12 November 2026 (Africa/Lagos).
Status: verified in isolated real-validator/publication/API/DB scope; shared integration pending.
Branch/worktree: `feat/infra-field-collection`,
`C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection`.
Base: `3bcafba9254b5d775ef232c75057883a439080a1`.
Planning hashes: [captured IF-0 snapshots](planning-snapshots.json).

## Scope and acceptance

User requested the next phase. Implement authenticated publication against
trusted export scope and actual pinned validator, advancing IF-R1/R2/R3/R7/R8.
Authority: [main field requirements](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#87-realtime-and-field-synchronization)
and [complementary matrix](../../plans/INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md#5-requirement-to-verification-matrix).
[Behavioral design](behavioural-test-plan.md) precedes execution.
Require durable intent before remote writes, exact artifact/source identity,
existing permission/assignment, current-state rechecks, retry reconciliation
after uncertain source result or failed local confirmation, and no new domain
approval shortcut. Do not claim a distributed transaction or actual mobile pilot.

Other agent acknowledgement remains absent. Own module/tests/reports only;
infrastructure plan/index documentation is also updated in main. Main's inspected
handoff remains 4.2 complete (0128), 4.3 next (0129), DC-38/39. Tests reuse the
hash-verified frozen uncommitted 0127 snapshot, not those newer changes. No shared
app, lifecycle source, migrations, dependency locks or startup registration edits.

## Implemented

- `publication_runtime.py`: operator-supplied immutable export policies pin
  tenant/connection/version/fields/review reference. Pinned validator paths/hash
  and bounded timeout are trusted configuration, not body parameters. Real
  subprocess validation runs outside the event loop via `asyncio.to_thread`.
- `publication.py` and strict request DTO: prepare/publish/status API uses existing
  JWT, tenant and DB-loaded active/nondeleted staff/RBAC. Preparation needs
  `forms.admin`; publish/status also need preparer assignment or `settings.admin`.
  No literal role names. Client cannot choose XML, manifests, field allowlists,
  authenticated actor, tenant, credentials, tool paths or validation results.
- Preparation compiles actual published source, executes pinned ODK Validate,
  rechecks authority/connection/source after validation and saves exact bytes,
  fingerprints, validator identity, actor and time. It makes no provider request.
  Tenant/key serialization, key/preparer/policy checks and unique connection/version
  intent prevent accidental duplicates or silently changed exports.
- Publishing is a separate request against the committed PREPARED intent. It
  validates stored provenance/current export policy and source, executes the
  real parser again, then uses existing Central reconciliation/readback. No
  provider/validator I/O occurs under row locks. Local finalization rechecks
  authority and active connection/source, then atomically stores publication
  mapping/exact artifact and an append-only confirmation. It does not use an
  independently committed inbox registration that could outlive confirmation.
- Confirmed replay returns historical status without provider/validator I/O;
  current work issuance retains its independent exact remote/collector preflight.
  Form renaming cannot reconstruct prepared XML. Existing remote version/XML
  conflicts remain refused; no automatic overwrite/draft upgrade is added.
- `publication_schema.sql`: immutable jobs/confirmations, tenant-safe FKs, FORCE
  RLS, uniqueness, artifact-size constraints and lookup/actor indexes. Staged
  only in a fresh generated test DB, SELECT/INSERT grants only.
- Existing isolated API fixture now supports configuring an owned runtime; new
  mode installs owned publication DDL and selects nine new journeys plus three
  affected concurrency/review cases. Older modes remain independently runnable.

Contract: [publication](../../../backend/app/modules/field_collection/PUBLICATION.md),
[API](../../../backend/app/modules/field_collection/API.md).

## Recovery and security semantics

There is no cross-server transaction. Prepared intent exists before remote I/O.
If Central creates a form but response/readback/local confirmation fails, or
current authority/source/connection is revoked afterward, PREPARED remains and
local mapping/confirmation do not claim success. Retry the same ID under valid
current authority; exact Central readback avoids a second create. No remote
delete/acknowledgement/watermark is sent. A remote write already in progress may
finish after transfer is disabled; the final local check refuses confirmation.
Connection disable does not revoke remotely published forms or cancel in-flight
writes. Manual reconciliation and remote revocation remain separate operations.

Locks: prepare key advisory -> connection share -> version share -> schema share;
publish connection -> version -> schema -> tenant/job advisory serializer ->
local mapping/confirmation. Immutable jobs are read without row locking, which
would require UPDATE privilege; no UPDATE grant is added to those tables.
Version-before-schema follows the existing form publisher. No design/package
lock is acquired here and no network request holds these row locks. Mapping,
artifact and confirmation roll back together if any local step fails.

Trusted export policies are operator configuration at this stage; no frontend
policy admin or dynamic cross-instance revocation registry is introduced. Existing
role/department grants remain frontend-manageable through the current engine.
Current policy means the runtime configuration of the handling instance; deployment
must coordinate policy reload/draining before exposure. Do not treat a public
form-builder permission as permission to invent export scope in the request.

## Verification and fixes

52 focused tests pass, zero skips, including actual pinned parser positives,
malformed-reference rejection and compiler semantic negative/restored proof.
Three new policy/configuration/body tests cover pinned target/version/fields,
tenant policy lookup, policy identity, validator bounds and forbidden supplied
authority. Ruff initially found an unused UUID import, removed; rerun passed.

Initial DB batch: real parser/preparation succeeded, but the first publication
returned 500. Reproducing in the same generated database with structured
diagnostics identified SQLSTATE 42501, permission denied on `publication_jobs`:
the proposed `FOR UPDATE` serializer requires UPDATE permission, conflicting
with intended SELECT/INSERT-only grants. Replaced that read lock with a scoped
transaction advisory serializer and retained immutable grants. The failed run
and diagnostic are saved in this chunk's evidence. The corrected fresh full batch
passed **12 tests, zero failures/errors/skips**, in **595.553 seconds**, database
`if_bridge_4830cdb309ac430d`. All 385 frozen source files matched the recorded
manifest before and after. No required check remains failing. The earlier
12/13/23-case batches are separate evidence, not summed or claimed as rerun.

Evidence: [behavioral log](evidence/IF-4B.6/tests.txt),
[counts](evidence/IF-4B.6/test-counts.json),
[source/scope](evidence/IF-4B.6/summary.json),
[52 focused checks](evidence/IF-4B.6/focused-summary.json),
[actual runtime/JAR identity](evidence/IF-4B.6/runtime.json),
[initial failure](evidence/IF-4B.6/publication-red.txt), and
[structured DB diagnostic](evidence/IF-4B.6/db-diagnostic.json).
Current container: Python 3.12.16, FastAPI 0.115.14, SQLAlchemy 2.1.6,
asyncpg 0.29.0, httpx 0.27.2; immutable image ID is recorded. Focused host tests
use Python 3.14.4. Final Ruff passes; 35 owned Python files parse with no trailing
whitespace. Local contract/note/index links are checked after final updates.

Designed behavioral batch: nine new publication cases plus concurrent issuance,
concurrent intake and generic/wrapper review serialization. Actual JWT/RBAC,
restricted PostGIS, request transactions, source/artifact persistence, real Java/
ODK validation and existing submission/review services are used. Central HTTP
transport is controlled. Validator-failure branch also uses a controlled negative
report; real parser rejection is separately exercised by the focused suite.
No browser/socket/mobile or fresh live Central publication is claimed here.

The base dependency image has no Java executable. Pinned `jdk4py==25.0.2.1`
was installed only in ignored `.if-tools/linux-validator` using a disposable
resource-limited tool container. Java reports Temurin 25.0.2+10; the JAR is the
existing ODK Validate 1.20.0 pin below. No product dependency/lockfile changed.
Skills: direct local lifecycle, PostgreSQL/RLS/locking and verification guidance
in [manifest](skill-manifest.md); no skill installation or subagent/browser work.

## Reproduce

Prerequisites: existing ignored credentials/source, local dependency image and
the ignored Linux Java runtime above. Run only owned services:

```powershell
docker compose --env-file .if-tools/inbox-test/.env -f docs/reports/infrastructure-implementation/pilot/compose.inbox.yml up -d --wait --wait-timeout 40
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml run --rm -e IF_COLLECTION_PUBLICATION=1 tests
python docs/reports/infrastructure-implementation/verify_field_collection.py --java .if-tools/python/jdk4py/java-runtime/bin/java.exe --jar .if-tools/python/pyxform/validators/odk_validate/bin/ODK_Validate.jar --jar-sha256 92756ea4aed195355a07e5572f025f0921a31282387a870ae63e1f5cdf37e0c3
& .if-tools/python/bin/ruff.exe check backend/app/modules/field_collection backend/tests/unit/test_field_collection_*.py backend/tests/integration/test_field_collection_*db.py docs/reports/infrastructure-implementation/pilot/verify_bridge.py --config backend/pyproject.toml
```

## Integration and remaining work

Application migration/backfill/downgrade, user-FK/grants review, trusted export
policy approval/lifecycle, production validator resource/rate limits, secret/
inbox/runtime/startup wiring and transaction-response boundaries need coordinated
current-baseline verification. Staging SQL must not be applied to shared Opsyn.
Do not discard PREPARED intents merely because remote outcome is uncertain;
reconcile exact source state before any integration rollback/removal.

Next independent work: deliver/prefill the required work reference to actual
field clients, then authorized discovery/worker/checkpoint recovery. Collection
client/provisioning UI, late-version upgrades, remaining mappings, live combined
Central/device pilot and full application CI/recovery/load gates remain pending.
No customer/occupancy automation, project-completion shortcut, commits/merge/push.

End state: only owned bridge Redis and inbox PostGIS were stopped successfully
after verification; volumes, generated databases and evidence remain. The test
container was removed by `--rm`. Shared Opsyn and the earlier stopped Central
pilot were not started, restarted or migrated.
