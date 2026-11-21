# IF-4B.23 — Coordinator assignment issuance

Date: 14 November 2026. Status: **A and B implemented and verified at 0130**; [A note](IF-4B.23A-implementation-note.md), [B note](IF-4B.23B-implementation-note.md).
Requirements: [main plan](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md),
[complementary package F](../../plans/INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md).

Implement in two verifiable increments. A supplies bounded authenticated choices
for the existing issuance service: eligible designs, approved connections,
released box targets/packages, capable staff and exact registered publications
with only exported mapping fields. B exposes the coordinator UI, then proves
real browser issuance, replay, assigned collector delivery and separate review.
Collector provisioning/native prefill are separate work.

B also needs bounded retained issuance history and detail for its current
authorized coordinator. It must not grant the issuer capture/review assignment.
Show descriptive identity/status and internal staff names, not raw request hashes,
source collector IDs, credentials or source payloads. Recheck current capability
and project scope on history reads. Reload after an uncertain response can find
the retained work without creating another assignment. A mounted creation
attempt freezes its exact body/key across retries; changing selections must not
silently regenerate that key after an uncertain write.

Reuse the current deployment.update capability and project owner or settings.admin
rule. Refactor only the shared owner check inside the owned issuance service so
choice reads and issuance use the same rule. Department or role level alone is
insufficient. Staff eligibility uses the existing effective-permission resolver,
including explicit role overrides and department minimum levels. Choosing staff
does not grant permissions; creation rechecks the actual existing issuance gates.

Read APIs must not perform provider I/O, resolve credentials, issue work or expose
emails/passwords, raw snapshots/XML, private export fields or customer lists.
Use UUID cursors, explicit tenant predicates, bounded rows and an explicit scanned
next cursor where ineligible staff/publications were filtered out. Choices can
become stale: the eventual mutation still checks current local/source authority.

Acceptance A before completion:

1. Actual JWT/restricted PostGIS: authorized coordinator obtains only tenant/
   owner-scoped designs/targets, current approved connection metadata, eligible
   staff and exported form mapping fields. Assert no provider calls or writes.
2. A capable non-owner cannot read another project's choices; current owner loss,
   capability revocation and cross-tenant context are denied. Low-role staff must
   not gain reviewer eligibility merely by departmental membership.
3. Cursor/bounds, inactive staff, closed packages/forms, retired/drifted profiles
   and invalid mapping provenance have explicit safe outcomes. No raw snapshots,
   source credentials or non-exported fields appear.
4. Values returned by the actual options API issue a package-pinned assignment
   through the existing HTTP service and replay returns the same work identity.
5. Preserve source captures/failures, demonstrate an owner-boundary negative/
   restored check, run affected lint and retain an implementation note. A is not
   a completed UI or physical-device pilot.

B then verifies real selection/confirmation, uncertainty/replay, current denial,
collector instructions and separate review through the shared app with persisted
API/DB and desktop/narrow browser evidence. Record a separate note after each
increment and continue to remaining collector/lifecycle/IF-5 work.
