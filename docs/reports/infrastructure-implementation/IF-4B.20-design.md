# IF-4B.20 — Approved form-publication administration

Date: 14 November 2026, Africa/Lagos. Authority: continuous execution and shared
handover. Status: starting after verified IF-4B.19. Requirements: complementary
package F, IF-R1/R2/R3/R7/R8 and main-plan form/collection/access requirements.

Implement in two verifiable increments. **IF-4B.20A** adds safe policy and
publication-intent reads needed by the UI. **IF-4B.20B** adds the protected
prepare/status/explicit-publish UI and real browser verification. Completing A
does not complete B or the overall administration package.

The operator remains responsible for approving tenant, connection, published
form version, exact permitted field keys and validator pin. HTTP callers select
an existing approved policy and retry key. The browser cannot author arbitrary
export scope, XML, origins, credentials, secret references or validator settings.
No schema or permission engine is added. Existing forms.admin and preparer or
settings.admin rules remain authoritative. General departmental membership does
not grant another staff member's publication attempts.

A: list only this tenant's safe approved policy metadata (published form name /
version, connection/profile transfer availability and permitted field names).
Bound pagination to 100 and never return operator approval reference text, raw
snapshots/XML, DSNs or tokens. Show unavailable sources/mappings honestly rather
than implying successful validation. List retained publication attempts for the
current preparer, or tenant-wide for a caller who also has settings.admin.
Status must still work after removal of the original policy; no stored payload
is exposed. Use existing runtime proxies so actual shared-host behavior matches
direct runtime tests. No provider or validator I/O occurs during these reads.

B: use existing Opsyn tokens, Page/table/select/solid confirmation panel. Select
an approved policy, display its exact version/allowed fields and prepare with a
stable retry key. Persisted PREPARED is distinct from CONFIRMED. Explicit publish
uses the stored intent; network uncertainty retries that same intent, not a new
form or key. Stable URLs recover status after reload. Revocation hides cached
metadata and disables actions. Missing validator/runtime/profile and policy
drift give useful errors without false confirmation. No automatic publishing.

Acceptance before implementation:

1. Real restricted-role JWT/API: current forms-authorized staff receive only
   tenant-approved policy metadata; unauthorized/other-tenant calls fail. Check
   source/mapping availability, bounded cursor validation and absence of secrets.
2. Prepare a form with the actual pinned ODK validator; own intent is listed and
   another forms-authorized preparer sees none. A settings-authorized forms admin
   can see tenant intents. Source/version/policy removal does not erase history.
   Runtime proxy exposes the same policy selection as the direct runtime.
3. Native checks use a fresh regression clone and immutable source snapshot,
   separate from browser fixtures. Verify no remote calls or new preparation /
   confirmation side effects from read APIs; preserve prior migrations/source.
4. B: real browser login → approved selection → valid prepare → separate explicit
   publish → persisted confirmation/reload. Uncertain response retries same intent
   without duplicate remote/local publication; denied/stale cases never claim
   success. Retain unit/transport, native/API, negative/restored guard, build/lint,
   affected navigation and inspected desktop/phone evidence. Label controlled
   provider transport and keep raw traces private. Actual devices remain open.

Skills: existing lifecycle, PostgreSQL, verification/debugging guidance; frontend
design and Python Playwright testing apply to B. Record a separate implementation
note and current plan status after each increment. No new user decision is needed
for this approved-policy path; production export approvals remain explicit.
