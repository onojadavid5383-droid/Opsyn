# IF-4B.5 implementation note

Date: 12 November 2026 (Africa/Lagos).
Status: verified in isolated issuance/API/service/DB scope; shared integration pending.
Branch: `feat/infra-field-collection`.
Worktree: `C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection`.
Baseline: `3bcafba9254b5d775ef232c75057883a439080a1`.
Planning hashes: [IF-0 snapshots](planning-snapshots.json).

## Scope and acceptance

User requested continuation. Advance IF-R1/R2/R3/R7/R8 by making work issuance
available through authenticated HTTP against an already registered publication.
Follow [main field requirements](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#87-realtime-and-field-synchronization)
and [complementary verification requirements](../../plans/INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md#5-requirement-to-verification-matrix).
Acceptance design is recorded in [behavioral test plan](behavioural-test-plan.md).
Create assignment, required reference binding and audit atomically; verify exact
published remote form/current collector; preserve assignment versus capability,
separate review, request idempotency and current-state rechecks after I/O.

Other agent ownership acknowledgement remains absent. Application edits stay
within the owned field_collection module/tests; reports stay in this namespace.
Only infrastructure plan/execution-index documentation is updated in main.
No shared app, lifecycle source, migration, route registration or lockfile edit.
Main's inspected handoff says 4.2 complete (0128), 4.3 next (0129), with DC-38/39
inspection/defect decisions. Those changes are not included in the frozen 0127
test input and are neither changed nor claimed verified here.

## Implemented

- `issuance.py`: issuer must have existing `deployment.update` and current project
  ownership or `settings.admin`; uses existing DB-loaded RBAC and active/nondeleted
  staff. This narrow adapter assignment rule uses `projects.owner_id`, not a new
  project membership system or blanket department approval grant. Capture/review
  assignments are separate. Existing work-item reads still require assignment.
- `WorkIssuanceRequest` and `POST /work-items`: strict UUID identities, explicit
  collector, finite positive GPS tolerance and bounded mapping field identifiers.
  Body cannot supply caller/tenant/URL/project/token/XML/manifest. Returns safe
  metadata and retry result, without private source/policy/credential fields.
- Exact stored publication is selected by tenant/connection/version, verified
  against current published snapshot and reused without rebuilding from names.
  New read-only `CentralAdapter.require_published` checks current published version
  and bounded XML digest; assigned collector authority is checked before locks.
  It never publishes remote forms or provisions collectors.
- Key advisory lock precedes design/project/connection/form/asset locks. Rechecks
  current issuer/ownership, connection and form after remote I/O; existing
  registration enforces open package, target membership, staff capabilities,
  separation and mapping, and captures the current target base timestamp.
- Internal reference-binding storage is extracted from `bind_intake` and reused
  only after issuer authorization. Audit records the actual issuer; it does not
  impersonate the assigned reviewer. Legacy binding API still requires reviewer.
  Work, binding and issuance commit in one request transaction/savepoint.
- `issuance_schema.sql`: immutable tenant/key and work uniqueness, request digest,
  issuer/time, FORCE RLS, tenant-safe binding FK and actor/publication lookup
  indexes. Installed only in fresh generated test DB; app grants SELECT/INSERT.
- Same key/issuer/normalized body reuses original work, even concurrently. Changed
  body/issuer conflicts. Replay requires current issuer authority but no provider
  I/O or active transfer/open package, and never refreshes/reactivates work.
- Fixture extraction avoids inheriting/rerunning intake tests accidentally.
  New harness flag stages only owned schemas in a fresh database and retains
  frozen-source hash checks; existing harness modes remain separate.

Contract: [issuance](../../../backend/app/modules/field_collection/ISSUANCE.md),
[API](../../../backend/app/modules/field_collection/API.md).
Skills: existing Opsyn lifecycle, PostgreSQL/RLS/locking and verification guidance
read directly from local skill files; [manifest](skill-manifest.md). No skill
installation, frontend/browser test or subagent execution is claimed.

## Verification and fixes

49 focused tests passed, zero skips, including actual pinned ODK validation and
the existing compiler semantic negative/restored check. Final Ruff 0.17.4 passed
after the fixture correction. All 31 owned Python files parsed and had no trailing
whitespace; local contract/note/index file links were checked.

Designed DB batch: nine new issuance journeys plus four affected earlier checks.
Actual JWT/RBAC, restricted PostGIS, request transactions, exact stored artifacts,
inbox commits and existing review services are used; provider HTTP is controlled.
New cases exercise full issuance/capture/forward/separate-review, concurrent
idempotency and payload conflict, project authority/revocation/replay, closed
package replay versus new work, connection deactivation during I/O, remote form
drift/outage/revoked collector, invalid identities/separation/private body fields,
binding/write failure rollback and RLS/immutable audit. Affected checks cover
legacy reviewer-only binding, concurrent intake, generic/wrapper serialization
and evidence-upload rollback. This is not a new live Central/device run or full CI.

Initial behavioral batch: first three cases passed, then the closed-package
fixture errored on `deployments_accepted_check`. Migration 0125 requires a
non-null `accepted_at` for ACCEPTED rows; the test arranged status alone.
The fixture now supplies acceptance time/actor when arranging a closed package;
no product constraint or acceptance service was weakened. This arrangement tests
closed-state issuance, not successful completion of package acceptance gates.
The failed log/counts are retained as `closed-fixture-red.txt` and
`closed-fixture-red-counts.json` under this chunk's evidence. The corrected fresh
batch passed all **13 tests**, zero failures/errors/skips, in **570.481 seconds**,
using generated database `if_bridge_19d41f1680a64dff`. All 385 frozen source files
matched their captured manifest before and after. No required check remains
failing. Earlier 12/13/23-case batches are separate evidence, not summed or
relabeled as freshly rerun.

Evidence: [behavioral log](evidence/IF-4B.5/tests.txt),
[counts](evidence/IF-4B.5/test-counts.json),
[source/DB/API scope](evidence/IF-4B.5/summary.json),
[focused checks](evidence/IF-4B.5/focused-summary.json),
[runtime](evidence/IF-4B.5/runtime.json),
[static checks](evidence/IF-4B.5/static-checks.json), and
[initial fixture failure](evidence/IF-4B.5/closed-fixture-red.txt).
Runtime versions were read from the actual test container: Python 3.12.16,
FastAPI 0.115.14, SQLAlchemy 2.1.6, asyncpg 0.29.0, httpx 0.27.2. Its immutable
image ID is in the runtime artifact. Focused host checks use Python 3.14.4.

## Reproduce

Use existing ignored credentials, frozen source and pinned local image:

```powershell
docker compose --env-file .if-tools/inbox-test/.env -f docs/reports/infrastructure-implementation/pilot/compose.inbox.yml up -d --wait --wait-timeout 40
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml run --rm -e IF_COLLECTION_ISSUANCE=1 tests
python docs/reports/infrastructure-implementation/verify_field_collection.py --java .if-tools/python/jdk4py/java-runtime/bin/java.exe --jar .if-tools/python/pyxform/validators/odk_validate/bin/ODK_Validate.jar --jar-sha256 92756ea4aed195355a07e5572f025f0921a31282387a870ae63e1f5cdf37e0c3
& .if-tools/python/bin/ruff.exe check backend/app/modules/field_collection backend/tests/unit/test_field_collection_*.py backend/tests/integration/test_field_collection_*db.py docs/reports/infrastructure-implementation/pilot/verify_bridge.py --config backend/pyproject.toml
```

## Integration, recovery and next work

Candidate schema/API are not installed in shared Opsyn. Coordinate committed
current baseline, migration/backfill/downgrade and app-role grants/user FKs,
secret-source/restricted inbox lifecycle and explicit startup registration before
product exposure. Never run staging SQL on the existing app database. A failed
issuance transaction leaves no partial assignment; retry the original key after
reconciliation. Issuance has no remote writes to undo. Restrict integration
rollback to its coordinated migration and owner-reviewed module registration.

Remote verification is a point-in-time observation, not a distributed lock;
later source revocation is checked again on capture/forward. Manual target
selection is against current asset state at issuance; existing forward gates
reject subsequent target drift. No client prefill/delivery is supplied: the field
form must contain the returned work UUID. Publication/collector provisioning
API/UI, automatic discovery/authorized worker/checkpoint recovery, late-version
policy, remaining mappings, actual device pilot and full recovery/load/combined
CI remain pending. Customer/occupancy and project completion rules are unchanged.

Next independent slice: authenticated publication integration against trusted
export policy and pinned validator, then explicit field-client assignment delivery
and authorized discovery/checkpoints. Shared installation waits for coordinated
ownership and current-baseline regression verification. No commits/merge/push.

End state: owned disposable bridge Redis and inbox PostGIS stopped successfully
after verification, volumes and generated databases retained. Test container
removed by `--rm`; existing Opsyn and the earlier stopped Central pilot were not
started, restarted or migrated in this slice.
