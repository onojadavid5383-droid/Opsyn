# IF-4B.18 — Approved collection connections: design and acceptance

Date: 14 November 2026 (Africa/Lagos). Status: implementation starting.
Authority: continuous implementation and explicit shared-file handover.
Requirements: complementary package F; main-plan collection integration, RBAC,
separate acceptance and retained evidence. Use existing settings.admin and
tenant-scoped connection APIs; do not add a permission engine or migration.

Own the field-collection feature and reports in the isolated worktree. Hash live
frontend input before edits. Add only the connection route/lazy import in App.tsx
and subpages in navigation.ts. Preserve concurrent deployment/package work,
auth, dependencies and earlier tested source copies. Record a fresh combined UI
snapshot. The existing 435-file backend snapshot and disposable workspace DB
serve this phase; no development/production database is touched.

Use the established IBM Plex type, canvas #F4F6F8, surface #FFFFFF, ink #0B1520,
action #00C2A8, link #007A70 and divider #E2E8F0 through existing theme tokens.
Left-align a connection list and an approved-profile selector. Each row names
the approved server/project, shows transfer state and offers an explicit
pause/enable confirmation. Avoid metric cards: this task is selecting a known
server and controlling transfer. Use existing responsive tables, controls and
solid dialog surface; keyboard, error, pending, empty and narrow states apply.

Approved profiles expose safe labels/server/project metadata only. The browser
cannot enter origins, tokens, passwords, database DSNs or secret references.
Create/reuse does not reactivate a paused connection. A removed/changed profile
is visibly unavailable for enable; active legacy connections can still be paused.
Successful mutation waits for the API and refreshes current state. A denial hides
previously visible connection/profile data. Query keys include tenant and actor;
no role-level or department-membership guess grants access. Server checks remain
authoritative for every read and mutation. Pausing never deletes retained work.

Behavioral acceptance, stated before implementation:

1. An actual settings-authorized synthetic user opens the protected route,
   selects a trusted profile, creates it, repeats to reuse the same connection,
   pauses and enables through confirmation; reload shows persisted state.
2. A low-role user with an explicit existing permission override can use the UI;
   high role alone is not used in frontend authority. Unauthorized API/UI access
   is denied, including direct reads and mutations; no cached data survives a
   denied refresh or actor/tenant change.
3. A paused connection remains paused after reuse. Missing/changed approved
   profiles cannot be enabled. Failed mutation shows no false success. Cursor
   pagination preserves unique records and supports retry.
4. Connection administration does not grant work review: an unassigned admin
   still receives 404 for assigned evidence. Retained evidence and prior domain
   acceptance/rejection survive transfer changes. Verify DB audit events and one
   row per tenant/profile after repeat create. No credential fields/values are
   rendered or exported.
5. Execute focused UI/API behavior, affected shell/navigation regressions,
   lint/typecheck/build and real headless browser journeys against the isolated
   backend/DB. Inspect screenshots at desktop and phone widths. Deliberately
   bypass a denial-display guard in a private copy, observe failure, restore and
   rerun. Keep raw auth-bearing traces private and export only sanitized logs
   and hashes. Controlled provider transport is not a live client/device claim.

Skills: existing Opsyn lifecycle, verification-before-completion,
systematic-debugging, frontend-design and webapp-testing. PostgreSQL guidance
applies to restricted-role persisted/audit verification, not new schema work.
Next: policy/publication, collector/issuance and finite-job administration remain
separate packages, alongside physical client, IF-5 and operational release gates.
