# IF-4B.17 — Assigned collection workspace: design and acceptance

Status: implementation starting after verified IF-4B.16. Authority: main-plan
field collection/separate departmental acceptance, complementary package F and
the user's continuous phase instruction. Local frontend-design and webapp-testing
guidance is applied to the existing product, with backend authorization retained.

## Scope and ownership

Own `backend/app/modules/field_collection/` and field-named tests/reports. Add a
new `frontend/src/features/field-collection/` feature. Under the confirmed shared
handover, make only additive registration edits to `frontend/src/App.tsx` and
`frontend/src/layouts/navigation.ts`, after hashing the live frontend baseline.
Preserve the current auth client/store, dependency locks, other features and the
other workstream's reports. Canonical worktree plans remain frozen; current
main plans and owned execution notes carry progress.

Backend adds tenant/assignment-safe descriptive labels and current authorized
action hints to existing work-list/detail responses. Reuse current capability
queries and exact assignment; no approval policy, customer import, inventory,
workflow engine or permission model is duplicated. Mutation endpoints still
perform their own current-state authorization. No role-level guess enables
capture or acceptance. Existing request-driven capture/forward/review paths are
used by the workspace, with separate confirmation for review.

The workspace lists only assigned work, opens a stable URL, shows asset/design,
form identity and active/paused transfer, then retained receipts and their
capture/review states. An assigned collector can fetch a known source submission
and forward a ready receipt; a separately assigned reviewer can accept/reject
forwarded evidence. Missing media, provider errors, stale/conflicting state and
revoked access are surfaced without optimistic acceptance. No browser receives
provider secrets, raw database credentials or operator profile settings.

## Visual plan and review

Use the established IBM Plex Sans for content and IBM Plex Mono only where an
identifier must be copied. Keep the existing theme tokens: canvas #F4F6F8,
surface #FFFFFF, ink #0B1520, action teal #00C2A8, accessible link teal #007A70
and divider #E2E8F0. Existing dark-mode tokens remain authoritative. Use the
product's table, page header, buttons and form controls; no new font or palette.

Left-align work labels and evidence. Prefer an assignment list with an explicit
detail route over a generic metrics dashboard. A small state description beside
each receipt explains the next applicable action; a distinct review confirmation
keeps acceptance separate from raw capture. Narrow screens present one readable
work list/detail at a time. Keyboard focus, loading/empty/error/retry and stale
selection behavior are first-class states.

```text
Field collection                         Refresh
Assigned asset / Design / Form / Transfer / Open

Assigned work: box code                  Back to assignments
Design and form identity                 Transfer state
Capture a submission (assigned collector only)
Receipt / Media readiness / Review state / Applicable action
Review confirmation: decision + note + explicit confirm
```

Design self-review: reject a stock statistics-card header because the user's job
is handling specific assigned field evidence. Asset/design labels and separate
receipt/review states replace UUID-only rows and a single ambiguous "complete"
badge. Keep existing application chrome and typography rather than introducing
a second visual system. These choices follow field capture and departmental
review needs rather than a generic admin-page template.

## Behavioral acceptance before implementation

1. Actual API/JWT/PostGIS: assigned collector/reviewer receive correct labels and
   action hints; capable unassigned/cross-tenant staff see neither records nor
   metadata. Department membership or role level alone does not grant review.
2. Reload a real browser on the work URL and retain selection/receipt state from
   the server. Empty, loading, unavailable integration and denied states have
   usable messages and retry; no stale previously authorized data persists after
   a denied refresh or identity change.
3. Through a real isolated backend: collector captures known evidence, interrupted
   or missing media remains pending, duplicate/retry creates no duplicate accepted
   work, explicit forward creates pending review, separate reviewer confirms
   acceptance/rejection and persisted domain state follows the existing engine.
   Browser reload proves persistence. Provider transport may be controlled and
   must be labelled; do not claim a physical-client/live-Central journey.
4. Collector cannot see/use review controls; direct forbidden requests are denied.
   Reviewer can review retained evidence while transfer is disabled. Revocation
   or conflict causes a refresh/error and no false success/optimistic completion.
5. Save headless browser journeys, traces/screenshots and HTTP/DB observations.
   Inspect rendered DOM before choosing selectors. Verify keyboard/narrow-screen
   layout, no secret output, affected unit/API checks, TypeScript/lint/build and
   applicable regressions. Deliberately bypass one frontend separation condition
   in an isolated test copy, detect the regression, restore and rerun.

Collector provisioning, broad publication-policy administration, issuance/job
management UI, actual field devices and IF-5 monitoring remain later packages.
The phase closes only with its implementation note and executed evidence; design
or a compiled page alone is not an end-to-end pass.
