# Position receipt bridge (IF-4B candidate)

This module is an integration candidate. It has no public routes, worker
registration, startup DDL or application migration. Product integration must
install the receipt guard before exposing dispatch.

`register_position_work_item` binds an existing open deployment/asset, immutable
published form version, explicit capture staff member, separate reviewer, Central
connection/project/origin/collector and GPS accuracy policy. Current tenant staff
capabilities are loaded through the existing permission engine. Department access
alone does not supply assignment or review authority.

`forward_position` checks current capture permission, assignment and the bound
Central collector's active token. It checks complete, conflict-free receipt bytes,
source submitter identity, form snapshot, assigned box code and unchanged target
base. ODK geopoints use latitude/longitude; stored GeoJSON uses longitude/latitude.
Finite coordinates and explicit accuracy limits are required. Form answers pass
through the existing published-form validator before submission.

Within a savepoint, existing deployment submission and evidence services create
one `ASSET_POSITION` submission, upload all retained attachments and record the
receipt link. The caller must commit the outer request transaction. Failures roll
back all three together. Work-item/receipt row locks and a logical-source advisory
lock serialize retries and revisions. A revision cannot supersede a pending or
accepted submission; a rejected one can be followed by a correction.

`review_position` checks the separate reviewer assignment and delegates to the
existing accept/reject service. Acceptance requires a conflict-free source;
conflicting evidence can still be rejected. Existing stale-base and variation
rules apply. Capture creates no accepted geometry change. Accepting a position
does not verify installation, satisfy optical testing, complete a project or
publish infrastructure into operational inventory.

`review_guard.sql` stages a database review constraint for **all** writes to the
existing submission table. Receipt-backed source/target/capturer provenance is
immutable. Terminal reviews require the retained link, matching work item, active
assigned reviewer and the existing audited request actor. Acceptance additionally
requires active work and complete, conflict-free receipt status. Ordinary manual
submissions keep existing behavior; `if:` is reserved for receipt-backed work and
an unlinked submission with that marker cannot be reviewed.

The constraint is `SECURITY INVOKER`, with a fixed search path and no public
function grant. Configure the restricted app role explicitly in the coordinated
migration. It is a consistency boundary, not authentication or a replacement
permission/approval engine. Existing authenticated routes still supply those.
Receipt links and assignment provenance must remain append-only/immutable under
app-role grants; only work-item `active` is mutable in the candidate grants.

Generic acceptance locks the design in the package service, then the submission.
The wrapper follows design → submission → work item/receipt; forwarding also
locks the design before work item/receipt. The trigger locks the source receipt,
then reads the work item without acquiring another row lock: generic acceptance
already holds the asset lock, while forwarding locks work item before asset.
An extra work-item lock in the trigger would create a cycle for a different
observation of the same target. The existing design lock serializes field
mutations and package acceptance. The active flag is checked after any receipt wait;
department/role and active-status checks retain normal request-time semantics.

`register_review_guard_handler(app)` is an explicit startup hook after standard
exception registration. It translates only structured SQLSTATE `PIF01` plus
constraint `if_receipt_review_guard` to a fixed 409 response, without printing SQL
or provider data. Other database errors use existing handling. Importing the
module registers nothing. With no HTTP handler, the database still refuses an
invalid review, but the existing endpoint may report a generic server error.

Integration requirements:

- Convert the staged schemas into coordinated Alembic migrations after inspecting
  the actual graph. Add the real tenant-owned connection/configuration references;
  review staff-reference constraints and all applicable row-level policies.
- Install the staged receipt/reviewer/conflict constraint and error hook for
  **all** existing acceptance paths, including generic deployment APIs. The
  wrapper alone is insufficient. Audit existing `if:` operation IDs before
  reserving the prefix; investigate collisions rather than reclassifying records.
- Supply authenticated request transactions, server-managed connection credentials
  and allowlists, assignment configuration, polling/worker scheduling and audit/UI
  entry points. Never accept a client-supplied adapter or caller identity as auth.
- Define source form-assignment revocation policy separately from the implemented
  active collector-token check. Reconcile any shared API or schema changes against
  the committed combined baseline before rollout.
- Cable capture, substitutions, connections, customer/migration updates, late-form
  version policy, publication upgrades and actual mobile clients remain separate
  work. This slice writes no customer or occupancy data.

The test harness exercises actual lifecycle services against a frozen snapshot
of the concurrently edited main backend. That ignored copy is disposable test
input, not implementation source to commit. See the IF-4B implementation note
and evidence manifest for provenance and limitations.
