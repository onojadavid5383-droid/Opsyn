# IF-4B.20A — Approved publication metadata and retained attempts

Date: 14 November 2026, Africa/Lagos. Status: **verified in the native/API scope
below**. The publication administration package remains partial until IF-4B.20B.
Branch `feat/infra-field-collection`, worktree
`C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection`, base
`3bcafba9254b5d775ef232c75057883a439080a1`. IF-0 planning snapshots remain frozen;
current main plans record progress. Continuous execution/shared-file handover
remain authorized.

## Scope and requirements

Follow the [pre-implementation two-increment design](IF-4B.20-design.md),
complementary package F, IF-R1/R2/R3/R7/R8 and main-plan
[access](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#51-access-model),
[collection](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#xform-and-collection-server-integration)
and [validation](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#11-validation-strategy).
Own field-collection backend/tests/reports. No shared startup factory/auth file,
frontend, dependency or migration change is made by this increment.

## Implemented

Add bounded GET `/field-collection/publication-policies`: existing forms.admin
authorizes access to this tenant's trusted approved-policy IDs, pinned version,
permitted field names, published source name/version and connection availability.
Tenant-bound joins are batched for the selected page. Missing/deleted/unpublished
sources are unavailable; current approved profile mapping and transfer state are
reported separately. Metadata is not a successful validation result.

Add bounded GET `/field-collection/publications`: current preparers see their
retained attempts; callers who also have settings.admin may see tenant attempts,
matching existing publication-status authority. PREPARED and CONFIRMED remain
distinct. Policy removal does not erase attempts/history. Reads do not validate,
publish, export payloads or contact the provider.

Both endpoints use existing permission dependencies and tenant/RLS handling.
No approval reference text, raw snapshot/XML/artifact, validator settings,
credential, secret reference or database DSN is returned. Existing mutation
services remain authoritative. Add tenant-filtered policy enumeration to
PublicationRuntime and its managed `_Publication` proxy; otherwise the real
configured host would lack the method used by the new policy endpoint.

Product files: new publication_workspace.py plus router.py,
publication_runtime.py and owned startup.py. One new field-collection native test
is copied into main's separate contract-test directory.
[Five-file manifest](evidence/IF-4B.20A/copied-files.json).
Saved preparation/verification/compose assets reproduce the isolated native gate.
Skills: existing lifecycle/PostgreSQL, verification-before-completion and
systematic-debugging guidance. Frontend/browser skills apply separately to B.

## Fixed and retained diagnostics

The first run passed metadata/proxy/pagination and actual pinned prepare/publish
checks but failed a denial assertion because an earlier case had granted the
shared fixture role forms.admin. Establish the denial case's initial permission
explicitly, preserving real RBAC checks; do not weaken product authorization.
Retain [failure](evidence/IF-4B.20A/permission-fixture-red.txt) and
[counts](evidence/IF-4B.20A/permission-fixture-red.json). Re-run all three checks
in a fresh clone to avoid committed preparation rows from the first attempt.

The final preservation gate detected the other workstream adding an explicit
IPv4 proxy target to frontend/playwright.config.ts (chunk 4.4/U22). Review and
record that isolated change; never overwrite it or claim the live frontend was
frozen. [Preservation](evidence/IF-4B.20A/frontend-preservation.json).
All other 389 observed main frontend inputs retain their prior hashes except
that externally owned configuration update. This increment edits none of them.

## Verification

**Three native JWT/RBAC/PostGIS cases passed, zero failures/errors/skips**:
[counts](evidence/IF-4B.20A/api-counts.json),
[log](evidence/IF-4B.20A/api-tests.txt). They verify tenant policy projection,
actual runtime proxy delegation, safe cursor validation, mapping/transfer warnings,
own-preparer versus administrative visibility, actual pinned ODK prepare/publish,
policy removal/history, revocation and wrong-tenant denial. Read paths cause no
provider calls; only the explicit publish creates one remote form.
Provider transport is controlled; no browser or physical-client claim is made.

The full passing fixture run took 183.240s, not a production-latency benchmark.
ODK validator JAR SHA-256 is
`92756ea4aed195355a07e5572f025f0921a31282387a870ae63e1f5cdf37e0c3`,
verified from the existing local binary and actual Java execution. No validator
download or dependency change is needed. Repository-configured Ruff passes:
[log](evidence/IF-4B.20A/lint.txt).

Run:
`docker compose --env-file .if-tools/publication-ui.env -f docs/reports/infrastructure-implementation/pilot/compose.publication-api.yml run --rm tests`.
The runner selects the explicitly recorded retry clone when present. Keep source
and failed/successful clone provenance together; do not overwrite tested source.

## Integration and recovery

Capture **436 backend inputs**, based on the preserved IF-4B.19 source plus four
owned changes. Earlier source captures remain unchanged. Native verification uses
**if_bridge_d7db91bde6c14dc6**, cloned from the stopped disposable
**if_discovery_c4a163563de847ce**. The initial failed
**if_bridge_8580a4edb5ce4b58** is retained.
[Source](evidence/IF-4B.20A/backend-source.json),
[retry provenance](evidence/IF-4B.20A/regression-retry-database.json).
Head remains 0130; no migration is applied. All fifteen immutable migration
assets/helpers preserve their hashes. No development/production DB, commit,
merge, push or release is touched.

[Final checks](evidence/IF-4B.20A/static-checks.json) verify owned copies, source,
validator pin, lint, frontend preservation and absence of known passwords/JWTs
in exported evidence. There are no public trace archives. Previously completed
HTTP pilots/previews remain stopped; DB/Redis and disposable clones remain for
continuation. Rollback removes the new reads/enumeration/proxy delegate after
ownership review; preserve prepared artifacts/confirmations and existing APIs.

## Remaining work and resumption

Continue **IF-4B.20B** directly. Its UI draft and tests now exist in the canonical
feature namespace; [progress note](IF-4B.20B-implementation-note.md) records the
isolated checks and remaining registrations/browser gate. Native proxy delegation
is verified here; actual shared-host publication UI/lifespan verification belongs
to B. Do not label the overall publication administration package complete.

Collector provisioning, issuance/delivery administration, supported physical
clients, broader domains, IF-5 and operational rollout remain open. Production
export scope and secrets continue to require approved operator configuration;
no new user decision is required for the next independent UI integration.
