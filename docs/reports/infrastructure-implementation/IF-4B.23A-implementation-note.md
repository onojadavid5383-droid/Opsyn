# IF-4B.23A — Coordinator choice APIs: implementation note

Date: 14 November 2026, Africa/Lagos. Status: **integrated and verified in
disposable JWT/API/PostGIS scope**. Requirements:
[23 design](IF-4B.23-design.md),
[main plan](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md),
[complementary package F](../../plans/INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md).
Branch/worktree/base remain in [handoff](HANDOFF.md).

## Delivered behavior

Five bounded authenticated choice APIs expose current owner/admin-scoped designs,
approved connection labels/availability, released target/package identities,
eligible staff and registered publication mapping fields. Existing deployment.update
and the project-owner/settings.admin rule remain authoritative. The owner helper
is shared with existing issuance; no new permission engine or assignment grant.
Staff eligibility uses canonical effective departmental/role checks. Cursors
advance over scanned rows even when ineligible choices are filtered out.

Reads make no provider requests, resolve no credentials and issue no work. They
omit raw snapshots/XML, source credentials/collector IDs, staff emails/passwords,
private policy references and irrelevant form fields. Publication provenance is
verified through the existing artifact service. Closed/unavailable forms and
retired/drifted profiles are excluded or explicitly refused. Actual issuance
rechecks current local/source authority after choices were read.

## Verification

**Seven actual restricted-role/JWT/PostGIS cases pass**, zero failures/errors/skips:
four new coordinator journeys and three existing issuance regressions. Choices
drive real HTTP issuance/replay with the expected pinned deployment package;
current capability/owner/tenant, pagination/bounds, inactive staff, closed package/
form, minimal mapping metadata and profile retirement are checked. Existing
concurrent issuance, ownership revocation during provider I/O and complete
capture/forward/separate acceptance continue to pass.
[Counts](evidence/IF-4B.23A/restored-counts.json),
[log](evidence/IF-4B.23A/restored-tests.txt).

Removing the shared owner check only in memory causes exactly one intended
failure at the capable non-owner's target read (200 rather than 403). The same
case is present unchanged in the passing restored suite.
[Negative](evidence/IF-4B.23A/negative-tests.txt).
Repository-config Ruff passes. Finalization verifies the **438-file** immutable
source, four integrated copies, **15 immutable migration assets**, unchanged
negative-case AST and absence of credentials/JWTs in exported evidence.
[Summary](evidence/IF-4B.23A/static-checks.json).

## Retained fixture failures

The first batch had six passes/one fixture error: mapping v1 rejected a subset
export allowlist. The corrected fixture explicitly asserts that refusal, then
uses a reviewed full snapshot and checks that mapping choices omit irrelevant
fields/raw metadata. The second batch also had six passes/one fixture error: it
attempted to clear the immutable approved-profile map. The test now constructs
a replacement trusted runtime, as configuration restart does. Product/compiler
and immutable-map rules were never relaxed. Both failed logs/test sources/clones
remain; the complete final batch passes in a third clean clone.

Final native DB: **if_bridge_9efaff65d05c4e12**. Earlier clones
if_bridge_cc1bc68372494a74 and if_bridge_5fa8de260d6245d7 are retained. All use
the same 438-file app snapshot and existing 0130 schema; no migrations applied.
[Retry provenance](evidence/IF-4B.23A/regression-retry-database.json).

## Limits and next step

No frontend/browser/device completion is claimed for A. Its provider transport
is controlled; earlier real Central/OpenRosa evidence remains separate. Existing
lifecycle/PostgreSQL and verification/debugging guidance applies, including
privilege/RLS/explicit tenant filters, shared authorization and immutable inputs.
No unrelated skill installation, subagents, dependencies/schema changes,
development/production migrations, commits, merge, push or rollout.

Continue B: retained coordinator issuance history, selection/confirmation UI and
real browser/DB journeys. Current B drafts are **not integrated**:
collection.assignments.api.ts, issuance_workspace.py and its two native journeys.
They do not add live routes yet. Complete B's API registration/source capture and
verification before claiming those drafts delivered. Collector provisioning,
native prefill/devices, policy lifecycle, unattended authority, broader mappings,
IF-5 and operational gates remain open. DB/Redis/clones remain; HTTP pilots stopped.
