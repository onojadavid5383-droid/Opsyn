# IF-4B implementation note — position receipt dispatch

Date: 11 November 2026 (Africa/Lagos). Status: first position slice verified in isolated service/DB scope; IF-4B product integration remains partial.

## Authorized slice and criteria

User requested the next phase. Implement the first reviewable IF-4B vertical slice: an explicitly assigned, complete position receipt becomes an existing deployment field submission with complete attached evidence, not an approval or an inventory update. Reuse existing permissions, published-form validation, submission and evidence services.

Acceptance: current active staff/capture capability and assignment are checked; Central collector identity is bound and current authority is checked; incomplete/conflicting/mismatched source is refused; ODK latitude/longitude is converted correctly; poor/nonfinite GPS and stale work-item base are refused; replay/concurrent calls link one submission; submission/evidence/link failures roll back together; later correction/review uses existing variation/stale/separation-of-duty gates.

## Source and ownership boundary

Branch baseline remains `3bcafba`, with uncommitted main deployment changes through 0127 and no other-agent acknowledgement. No main lifecycle files are edited or incorporated into this branch. An initial read-only live mount changed during verification and was invalidated. A subsequent coherent, allowlisted snapshot of 385 backend source/config/template/seed files was captured at `2026-11-11T11:53:48.506409+00:00`, copied only to ignored `.if-tools/lifecycle-source`, mounted read-only and hash-checked against its manifest before/after the successful run. Credentials, environment files and generated data are excluded. This is an inspected source-contract test, not a claim that those changes are committed or merged. Candidate bridge DDL stays in the owned module and runs only in a generated disposable database. No global migration, shared route or worker registration is performed.

Published form and deployment tables/services must be present in the test source. A future product migration and shared acceptance-route guard still require coordination. Do not make a standalone approval/verification engine or silently bypass the existing service invariants.

## Implemented

- `position.py`: bounded, finite ODK geopoint parsing, latitude/longitude conversion, explicit accuracy policy; unit negatives cover invalid ranges, NaN/Infinity, missing accuracy and malformed policies.
- `deployment_bridge.py`: explicit asset/work-item/form/collector bindings; current active staff and existing role/department capability checks; assigned capture and separate review; scoped live collector check; source identity/form/GPS/box-code validation; stale-base checks; existing form validation and submission/evidence/review services.
- Dispatch is atomic under a savepoint and the caller's outer transaction. Row/advisory locks and a durable receipt link make concurrent retries idempotent. A corrected source revision cannot silently supersede a pending/accepted submission. Rejection permits a later corrected receipt; conflicting evidence prevents acceptance but remains rejectable.
- `bridge_schema.sql`: staged work-item/dispatch contracts, tenant-scoped publication/form/design/deployment/asset/submission references and FORCE RLS. Only generated disposable databases receive this SQL.
- `central.py`: optional explicit connection identity and bounded `collector_active` lookup. Raw access tokens are neither returned nor logged by the method. The real pilot verifies active and revoked states with a scoped publisher.
- `test_field_collection_bridge_db.py`, `pilot/compose.bridge.yml`, snapshot preparation and runner: actual current lifecycle services under Python 3.12, isolated PostGIS and Redis, restricted non-BYPASSRLS app role. The field-collection package overlays the frozen test source; the application lifespan and shared stack never run.

Usage and integration boundaries: [bridge contract](../../../backend/app/modules/field_collection/BRIDGE.md).

## Behavioral verification

Main-plan links: [field synchronization](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#87-realtime-and-field-synchronization), [configuration](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#81-project-template-and-shared-record), and [complementary IF-R matrix](../../plans/INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md#5-requirement-to-verification-matrix). This slice advances IF-R1/R2/R3/R4/R7/R8; it does not check off integrated product acceptance.

**37 focused tests pass, zero skips**, including actual pinned ODK parsing and semantic negative/restored proof. **13 actual lifecycle/PostGIS tests pass, zero skips**, in 327.283 seconds under Python 3.12.16. **Ruff passes.** The real Central pilot passes its previous publication/OpenRosa journey plus the new active/revoked collector adapter check (8.6 seconds). The lifecycle test uses synthetic receipt inputs and MockTransport only for the live authority response; it uses actual permission, form, submission, evidence, geometry and review services against real PostGIS. These are separate verified legs, not a single mobile-to-application end-to-end run.

The 13 domain journeys prove: pending capture leaves geometry unchanged until acceptance; replay and concurrent independent transactions create one submission/evidence set; assignments and capabilities are independent; disabled staff, revoked collector and wrong source submitter fail; reviewer/installer duties hold; stale work-item and later stale review fail; pending media and invalid GPS fail; injected failure after an actual evidence write rolls back all effects and retry succeeds; source conflict blocks acceptance but permits rejection; a new revision waits for rejection; large movements require the existing variation approval; wrong tenant context cannot read/forward the work item. Attachments do not satisfy the existing `OPTICAL_POWER` test requirement.

Evidence: [test log](evidence/IF-4B/tests.txt), [counts/runtime](evidence/IF-4B/test-counts.json), [source/DB summary](evidence/IF-4B/summary.json), [frozen provenance](evidence/IF-4B/source-snapshot.json), [focused suite](evidence/IF-2/summary.json), [real Central](evidence/IF-3/central-api-pilot.json).

Exact commands from the worktree:

```powershell
python docs/reports/infrastructure-implementation/pilot/prepare_lifecycle_snapshot.py
docker compose --env-file .if-tools/inbox-test/.env -f docs/reports/infrastructure-implementation/pilot/compose.inbox.yml up -d --wait --wait-timeout 40
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml run --rm tests
python docs/reports/infrastructure-implementation/verify_field_collection.py --java .if-tools/python/jdk4py/java-runtime/bin/java.exe --jar .if-tools/python/pyxform/validators/odk_validate/bin/ODK_Validate.jar --jar-sha256 92756ea4aed195355a07e5572f025f0921a31282387a870ae63e1f5cdf37e0c3
docker compose --env-file .if-tools/central-pilot/.env -f docs/reports/infrastructure-implementation/pilot/compose.yml start
python docs/reports/infrastructure-implementation/pilot/run_central_pilot.py
& .if-tools/python/bin/ruff.exe check backend/app/modules/field_collection backend/tests/unit/test_field_collection_*.py backend/tests/integration/test_field_collection_bridge_db.py docs/reports/infrastructure-implementation/pilot/verify_bridge.py docs/reports/infrastructure-implementation/pilot/prepare_lifecycle_snapshot.py docs/reports/infrastructure-implementation/pilot/run_central_pilot.py --config backend/pyproject.toml
```

Snapshot creation is one-time and refuses overwrite. Reuse its manifest for reproduction; coordinate a new snapshot/baseline explicitly when the shared source changes. The harness requires the existing ignored inbox credentials and restricted test role prepared by IF-4A. The test image is locally available `opsyn-mr-ci-tests:latest`; a clean machine must supply equivalent pinned backend dependencies before reproduction.

## Fixes and diagnostics

- The repository's `alembic/` package shadowed the installed Alembic distribution in the overlay. Importing the installed distribution before source attachment restores normal CLI behavior.
- Seed-owned async engines are explicitly disposed before changing event loops.
- The conflict fixture initially held a receipt row lock while a second simulated request waited to sync it. Committing the first request before the second request models actual transaction boundaries; production bridge savepoints do not commit for callers.
- Nine scenarios passed with a live source mount, but its before/after hashes differed while the other agent worked. That run is invalid and not counted as final evidence. The final 13-scenario run uses the frozen, unchanged snapshot.
- Source authority is checked before row locks, and staff capability is checked again afterward. Completed receipt replay resolves its prior link before attempting to open a possibly closed construction package.

The local lifecycle, verification, debugging and PostgreSQL guidance in [skill assignments](skill-manifest.md) was applied. No frontend/browser or image work was necessary for this service slice. A Docker progress read hit an automatic approval-review timeout; its permitted retry completed. No required action remains rejected.

## Remaining integration and recovery

This is **position mapping only**. No cable/substitution/connection/customer mapping, monitoring UI, worker, public route, production migration, handover automation or actual Android/KoboCollect/GIC run is claimed. No customer/occupancy writes were introduced. Backup/load targets and full application/browser CI remain unverified.

Before exposing receipt-backed submissions, the shared owner must wire the receipt/conflict/assignment guard into **every acceptance path**: existing generic deployment acceptance routes currently do not know about the receipt link. The guarded wrapper proves the intended behavior, but must not be treated as sufficient release protection. Review real connection and staff-reference constraints, form-assignment revocation/late-version policies, credentials and polling contracts in the coordinated migration/application slice. Reverify against a committed combined baseline; this snapshot of dirty source is not that baseline.

Only own disposable runtime services are stopped after verification; volumes and generated databases are retained. To resume, start the inbox database and rerun the bridge command above; each run creates a fresh `if_bridge_<hex>` database. No application rollback is needed because nothing was installed there. Do not apply staged SQL directly to Opsyn or delete shared databases. No commits, merges or pushes were made.
