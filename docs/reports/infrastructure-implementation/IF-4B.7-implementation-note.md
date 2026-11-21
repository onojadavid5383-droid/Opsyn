# IF-4B.7 implementation note

Date: 12 November 2026 (Africa/Lagos).
Status: verified in isolated manual-brief/API/DB scope; native delivery and shared integration pending.
Branch/worktree: `feat/infra-field-collection`,
`C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection`.
Base: `3bcafba9254b5d775ef232c75057883a439080a1`.
Planning provenance: [IF-0 snapshot hashes](planning-snapshots.json).

## Scope and acceptance

User requested the next chunk. Add an authenticated manual assignment brief to
bridge issued work and reusable collection forms. This is a deliberate initial
delivery method, not completion of native prefill or the actual mobile-client
pilot. Advance IF-R1/R2/R3/R7/R8 under [main field requirements](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#87-realtime-and-field-synchronization)
and the [complementary matrix](../../plans/INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md#5-requirement-to-verification-matrix).
Acceptance design is in [behavioral plan](behavioural-test-plan.md).

The official [Collect API](https://docs.getodk.org/collect-api/) documents Android
intents/content providers. Based on that documented integration model, this
slice chooses manual entry of assignment values and makes no browser-prefill,
native import or Android compatibility claim. The [Central form-role API](https://docs.getodk.org/central-api-form-management/#listing-all-actors-assigned-some-form-role)
supports listing actors assigned a role on a specific form. Its `app-user`
system role was verified from the local pinned official provider source and the
earlier successful real pilot's assignment route; see provider-role evidence.
Online docs were read; the pinned raw-source URL was unavailable from the web
cache, so that specific role proof uses the local pinned checkout.

Other agent acknowledgement remains absent. Only owned module/tests/reports and
main infrastructure plan/index documentation are edited. Main's inspected handoff
remains 4.2 complete (0128), 4.3 next (0129), DC-38/39. Tests use the same frozen
uncommitted 0127 snapshot, not those newer changes. Shared app, lifecycle code,
routes/startup, migration graph and dependency locks remain unmodified by us.

## Implemented

- `delivery.py`, strict `DeliveryRequest`, and `POST /work-items/{id}/deliveries`:
  only the currently assigned capturer with `asbuilt.capture` can request a brief.
  Reviewers and unassigned admins have no delivery bypass. Existing JWT, tenant
  and DB-loaded active/nondeleted staff checks are reused; no literal role names.
- `delivery_packet.py`: deterministic bounded packet identifies exact form ID,
  version/title/XML digest and two manual values (work reference and box code).
  It names the GPS field/accuracy requirement but never prefills coordinates,
  photos, tests, customer data, source actors/tokens or raw form definitions.
  This is a JSON assignment brief, not an importable ODK file or deep link.
- Current local open package, target base, artifact and required reference binding
  are checked before I/O. New bounded `collector_form_access` verifies an exact
  open published form and explicit form-level `app-user` assignment, together with
  existing exact remote XML and active-collector probes. It returns only Boolean
  authority, not the actor list. JSON reads cap at 1 MiB / 1000 listed actors.
  Project/site inherited roles are conservatively unsupported in this path.
- After provider I/O, key advisory -> design -> connection -> work -> target lock
  order rechecks local staff/assignment/package/artifact/binding/base before audit.
  No provider request holds row locks. Issued brief, actor/time and canonical digest
  are stored in the request transaction; API returns only safe brief metadata.
  Replies explicitly disable caching. No provider mutation or grant provisioning.
- `delivery_schema.sql`: immutable tenant/key delivery records, bounded JSON packet,
  actor/time/digest, tenant-safe binding FK, FORCE RLS and reference/actor indexes.
  SELECT/INSERT-only grants; no read lock requiring UPDATE on append-only rows.
  Staged solely in generated disposable DBs, not a shared application migration.
- Concurrent same-key/actor/work/content retries reuse one record; key reuse for
  other work/actor/content conflicts. All retries still require current source
  and local authority. Audit storage failure rolls back without successful delivery.
  Recording issuance does not prove device receipt, field completion or approval.
- New runner mode and owned fixtures select eight delivery journeys plus three
  affected publication/intake/review cases; older modes stay independently runnable.
  Package description now correctly states no automatic registration side effects.

Contract: [manual delivery](../../../backend/app/modules/field_collection/DELIVERY.md),
[API](../../../backend/app/modules/field_collection/API.md).

## Verification and corrections

57 focused tests pass, zero skips, including real pinned ODK validation and the
compiler semantic negative/restored proof. Five new tests verify deterministic
minimal/manual packet values, refusal of invalid mapping/form/accuracy/code,
strict request authority, exact open form/live App User role and malformed/
oversize metadata denial. Ruff passes.

While checking provider compatibility before DB test import, the initially
assumed role name `dataCollector` was corrected to Central's actual `app-user`
system role. Both pinned provider migration and prior live pilot confirm that
route; the focused HTTP contract was rerun successfully after correction.
There was no new live-server run. The later raw-source fetch cache miss does not
replace the local source/pilot evidence with an assumed role name.

Designed DB batch: eight new journeys (manual brief -> simulated manual entry ->
capture/forward/separate review; concurrent retry and revoked replay; explicit
source access/drift/outage; connection deactivation during I/O; account/target
changes during I/O; post-insert audit failure/retry; assignment/body/tenant/
immutability/key scope; inactive work/closed package). Three affected checks
re-run real-validator publication through review, concurrent intake and generic/
wrapper review serialization. JWT/RBAC/PostGIS/transactions/domain services are
actual; Central transport and manual entry are controlled fixtures. No Android,
browser UI, fresh live Central or current-main integration outcome is implied.

Runtime and source scope are captured under `evidence/IF-4B.7/`. Skills: direct
local lifecycle, PostgreSQL/RLS/locking and verification guidance in [manifest](skill-manifest.md).
No skill installation, subagent or frontend work.
The fresh full batch passed **11 tests, zero failures/errors/skips**, in
**839.648 seconds**, database `if_bridge_1c7ad220797746cd`. All 385 frozen source
files matched their recorded manifest before and after. No required check remains
failing. Earlier 12/13/23-case batches are separate evidence, not added to or
claimed as freshly rerun with this result.

Evidence: [11-case behavioral log](evidence/IF-4B.7/tests.txt),
[counts](evidence/IF-4B.7/test-counts.json),
[source/scope](evidence/IF-4B.7/summary.json),
[57 focused checks](evidence/IF-4B.7/focused-summary.json),
[actual runtime](evidence/IF-4B.7/runtime.json),
[pinned provider-role contract](evidence/IF-4B.7/provider-role-contract.json).
Runtime: Python 3.12.16, FastAPI 0.115.14, SQLAlchemy 2.1.6, asyncpg 0.29.0,
httpx 0.27.2. Actual Java/JAR and immutable image identity are recorded because
the publication regression runs real validation. Focused host checks use Python
3.14.4. Final Ruff passes; all 39 owned Python files parse with no trailing
whitespace. Local API/contract/note/index file links are checked after final updates.

## Reproduce

Use existing ignored credentials/source, local dependency image and Linux Java
from IF-4B.6 for the affected publication case:

```powershell
docker compose --env-file .if-tools/inbox-test/.env -f docs/reports/infrastructure-implementation/pilot/compose.inbox.yml up -d --wait --wait-timeout 40
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml run --rm -e IF_COLLECTION_DELIVERY=1 tests
python docs/reports/infrastructure-implementation/verify_field_collection.py --java .if-tools/python/jdk4py/java-runtime/bin/java.exe --jar .if-tools/python/pyxform/validators/odk_validate/bin/ODK_Validate.jar --jar-sha256 92756ea4aed195355a07e5572f025f0921a31282387a870ae63e1f5cdf37e0c3
& .if-tools/python/bin/ruff.exe check backend/app/modules/field_collection backend/tests/unit/test_field_collection_*.py backend/tests/integration/test_field_collection_*db.py docs/reports/infrastructure-implementation/pilot/verify_bridge.py --config backend/pyproject.toml
```

## Integration, recovery and remaining work

No remote side effects to undo in this slice. A failed audit transaction returns
no successful brief and retries may create the original record; after success,
retries still revalidate. Source checks are observations, not distributed locks;
later revocation cannot erase a saved packet. Intake independently enforces its
current actor/reference/box/state requirements before evidence can progress.

Shared migrations/backfill/downgrade, user-reference hardening, retention/export
policy, secret/inbox/runtime registration, current-baseline regression and response-
transaction boundaries require coordination before product exposure. Do not run
staging DDL on shared Opsyn or confuse brief issuance with a completed export to
a device. Native delivery/prefill, actual client/version pilot and provisioning
UI remain pending; next independent slice can address authorized discovery /
worker/checkpoint recovery while client integration is coordinated. No customer/
occupancy updates, project completion changes, commits, merges or pushes.

End state: owned bridge Redis and inbox PostGIS stopped after successful checks
and inspected as exited; volumes, generated DBs and evidence retained. One-off
test container removed by `--rm`. No shared services or earlier Central pilot
were started/restarted/migrated. The main plan remains incomplete.
