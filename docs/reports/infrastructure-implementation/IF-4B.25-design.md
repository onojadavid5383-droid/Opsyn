# IF-4B.25 - Collector selection and provisioning preparation

Date: 15 November 2026. Status: **A verified at 0134 (18 Nov, [note](IF-4B.25A-implementation-note.md)); B next**.
Requirements: [main plan](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md),
[complementary packages C/F](../../plans/INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md).

Deliver A first: a read-only, bounded, authenticated collector-choice API for
coordinators who already have current deployment capability and project owner or
settings-admin scope. Resolve only a registered approved connection. List source
App Users in its exact Central project; expose numeric identity, bounded display
name and current availability, never tokens, QR URLs, source properties or staff
credentials. This removes the need for later UI users to guess source IDs while
keeping selection separate from authority or provisioning.

The [official Central API](https://docs.getodk.org/central-api-accounts-and-users/#listing-all-app-users)
lists App Users without source paging. Bound the streamed bytes and row count;
fail explicitly on oversized/invalid responses rather than fetching indefinitely
or claiming a truncated list complete. Apply bounded local cursor pagination.
Do not treat an active App User as permission to submit any form: existing
issuance must still check the published XML, active collector, assigned local
collector/reviewer and package, and delivery must still check the exact per-form
grant (corrected 18 Nov: the grant check lives at delivery, not issuance). Labels do not bind a source identity to a staff
member; the coordinator must make that association explicitly.

Recheck active staff, capability, ownership, tenant and active unchanged approved
connection after source I/O. Retired profiles, changed mappings, local revocation
and provider denial return sanitized failures and no cached partial choices.
The read makes no source mutation, local issuance, grants or credential export.

A acceptance: actual JWT/restricted PostGIS journeys prove scoped minimal pages,
selection -> existing issuance/replay, no local writes on reads, current owner/
tenant/capability boundaries, pause/retirement/provider errors and revocation
during source I/O. Unit HTTP contracts cover bounds, malformed/duplicate IDs,
wrong-project and missing/revoked token metadata. Demonstrate the post-I/O check
with an in-memory negative control and restored passing suite. Stage immutable
inputs; complete tests/lint before copying owned files into main. Record a note
and source hashes. A has no new UI and is not complete collector provisioning.

B then adds selection to the assignment UI and real browser persistence/denial
proof.

**B detail (18 Nov).** The coordinator chooses a named App User from the selected
connection's directory instead of typing a numeric ID.
- The picker appears only once a design and an approved connection are chosen.
- It pages with the numeric cursor and labels each option with the display name and ID.
- It disables inactive accounts and says that names do not bind to staff.
- Changing the design or connection clears the choice.
- The confirmation shows the chosen name and ID, and retry reuses the frozen body.
- Denial (401/403/404) clears the form, as before. A directory failure (409/5xx) is
  shown inline with a retry and blocks review, but does not clear other choices.
- There is no manual-entry fallback.

Acceptance:
- Feature tests for these behaviors.
- The existing 23B cases, navigation regressions, typecheck, lint and build.
- A real browser journey at 0134: the coordinator picks the App User from the
  controlled directory and issues, with the body proving the chosen ID. A revoked
  owner sees no directory names. The persisted issuance carries that ID. Later explicit provisioning, least-privilege per-form grants, credential
delivery, revocation and uncertain remote-write recovery require separate
behavioral gates; never expose App User tokens in normal metadata/history.
The [physical Android pilot](ANDROID_PILOT_BASELINE_2026-11-14.md) stays separate
and does not block A/B or compiler/server work.
