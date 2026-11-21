# IF-4B.19 — Assigned finite discovery controls: design and acceptance

Date: 14 November 2026, Africa/Lagos. Status: implementation starting after
verified IF-4B.18. Continuous implementation and shared-file handover apply.
Main-plan collection/access/evidence requirements IF-R1/R2/R4/R7/R8 and
complementary package F provide scope. Policy/publication, collector provisioning,
issuance/delivery, physical clients, IF-5 and operations remain open.

Expose the existing authenticated finite discovery-job services to assigned
collectors. Add a bounded, tenant/actor/work-scoped job list by reusing jobs._base;
never expose stored lease tokens. No schema, permission engine, scheduler,
background browser loop or service identity is introduced. Status and cancel
remain available for retained jobs even when transfer is paused; new creation and
steps still pass current server scope/connection/package checks.

The collector opens discovery from assigned work, creates one finite scan, opens
its stable URL, explicitly requests one bounded step, refreshes state or confirms
cancellation. Claim commits in its own HTTP request before step. Keep the returned
lease only in the mutation call; do not put it in browser persistence, query
cache, URL, exported HTTP logs or screenshots. On uncertain failure, show the
current server state and advise refresh/recovery instead of assuming progress.
Persisted receipt status remains separate from domain acceptance.

Use existing Opsyn IBM Plex/tokens, Page/DataTable/Button/Modal and solid evidence
surface. Left-aligned job state, counters, retry time/expiry, sanitized reason and
bounded recent history describe actual progress. Avoid a misleading percent or
project-complete badge. Existing secondary navigation stays unchanged; only add
protected nested routes and an assigned-work link. Preserve main auth/dependency
files, other workstreams and prior source/evidence snapshots.

Acceptance stated before implementation:

1. Current assigned capturer can list/create/open a job; cursor pagination is
   bounded. Capable unassigned staff, separate reviewers and other tenants cannot
   read or operate it. Current authority is checked by every server endpoint.
2. Explicit create/retry reuses an idempotency key; an active server job is visible
   after reload so a lost response does not start duplicate work. No optimistic
   success follows denied, conflicted or uncertain requests.
3. One click performs one claim and one fenced step, never automatic repetition.
   READY/RUNNING/RETRY/PAUSED/SUCCEEDED/CANCELLED/EXPIRED have truthful controls;
   retry-not-due and live-lease conflict remain server decisions. No lease token is
   persisted or rendered. Reload keeps the selected job via its route.
4. Real API/browser/DB journey discovers a source candidate, retrieves/retries
   retained evidence through bounded steps and ends one cycle without forwarding
   or accepting it. A second job cancels explicitly. Transfer pause preserves
   status/cancel while new transfer is blocked. Duplicates and unauthorized direct
   calls do not change domain acceptance. Provider transport is labelled controlled.
5. Verify native restricted-role API cases in a fresh clone separate from browser
   fixtures; frontend behavior/guard negative-restored, lint/typecheck/build and
   affected navigation/workspace/connection regressions. Inspect desktop/phone
   screenshots; retain failures and sanitized evidence, keep raw traces private.
   Verify original accepted/rejected work independently after browser operations.

Skills: existing Opsyn lifecycle, PostgreSQL guidance, verification-before-
completion, systematic-debugging, frontend-design and webapp-testing. Record an
implementation note and update current main plans after verified completion.
