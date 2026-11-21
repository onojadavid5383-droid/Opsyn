# Skills and tools — IF workstream

Date: 12 November 2026. The user authorized implementation and behavioral tests for each phase. This authorizes continuing independent chunks; it does not settle provider or shared-file decisions.

Local skill sources below were read directly from `C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main/.claude/skills/`. Their provenance is recorded in the existing module-restructuring skill manifest. They are file-based guidance, not claimed as registered Codex tools. No skills were installed or overwritten. The system skill-installer was read; installation is unnecessary because the required instructions are accessible.

IF-4B.6: lifecycle guidance applies to approved snapshot identity, publisher
assignment and preserving domain acceptance. PostgreSQL guidance applies to
append-only intents/confirmations, tenant FKs/RLS and consistent locking. Debugging
identified SQLSTATE 42501 from locking a read-only intent table; an advisory
serializer preserves immutable grants. Verification uses actual Java/ODK in the
API/DB suite: 52 focused and 12 publication/affected checks pass, zero skips,
with final Ruff and frozen-source hashes. Pinned Linux Java was installed only
as ignored test tooling; no shared dependencies, skills, subagents or browser UI.

IF-4B.7: lifecycle guidance applies to assignment versus capability and manual
brief issuance versus device receipt/accepted work. PostgreSQL guidance applies
to immutable delivery audit, tenant-safe FK/RLS and key/design-first locks.
Verification includes 57 focused and 11 delivery/affected checks, zero skips,
final Ruff and frozen-source hashes. Official Collect/Central docs and pinned
provider source inform the manual method and actual `app-user` role path;
controlled provider transport/manual entry are not a device pilot. No skill
installation, unrelated plugin, browser/frontend or subagent execution.

IF-4B.8: lifecycle guidance preserves assigned capture versus deployment approval.
PostgreSQL guidance applies to append-only pages/attempts, tenant FKs/FORCE RLS,
narrow checkpoint UPDATE privileges and design-first serialization. Provider I/O
precedes mutation locks; completion locks current receipt readiness. Debugging
guidance corrected the pinned OData string submitter contract and the historical
ready-count gap before final verification. Verification uses 63 focused and 14
discovery/affected API/DB checks, zero skips, plus frozen-source comparison;
targeted negative/restored proof is recorded in the implementation note. No
unrelated skill installation, scheduler, browser/frontend or subagent execution.

IF-4B.9: lifecycle guidance preserves current capturer authority and separates
finite discovery completion from domain approval. PostgreSQL RLS/short-transaction/
deadlock guidance applies to immutable events, narrow grants, separate committed
lease claims and job-last fencing after provider I/O. Verification requires a
fresh API/DB batch plus in-memory fence-negative/restored proof; actual results
are recorded in the IF-4B.9 note. Focused suite is 65 passing checks, zero skips,
with actual pinned ODK validation and compiler semantic proof. No shared scheduler,
stored login credentials, browser/frontend, unrelated plugin or subagent work.

IF-4B.10: lifecycle guidance keeps owned candidate migrations separate from shared
registration and preserves review/evidence gates. PostgreSQL RLS/locking guidance
applies to online maintenance preflight, actor tenant FKs, narrow distinct runtime
roles and empty-only transactional downgrade. Verification requires real Alembic
round trips, injected failures, actor-FK negative/restored proof and affected
current-0129 API/DB checks. Debugging isolated the INI path separator and missing
exact-artifact grant; retained evidence distinguishes initial failures from the
fresh final run. Final 69 focused, seven migration and ten affected API checks
pass, zero skips; actor-FK negative/restored proof and scoped Ruff pass.
No shared migration allocation, global dependency/skill edits,
frontend/browser or subagent work.

| Skill | Assigned task | Phases | Application |
|---|---|---|---|
| opsyn-gis-lifecycle | Domain identity, evidence, lifecycle and tenant invariants | All | Read; use existing services, no raw field-to-inventory writes |
| verification-before-completion | Evidence and completion claims | All | Read; fresh checks, notes and explicit limitations |
| systematic-debugging | Investigate failures before fixes | All | Read; reproduce, isolate, correct and retest |
| supabase-postgres-best-practices | Schema, RLS, locks, migration and query review | IF-0 assessment, IF-3–IF-5 when DB changes start | Read; apply to PostgreSQL/PostGIS, not platform migration |
| webapp-testing | Browser acceptance journeys | IF-3/IF-5 UI; IF-4 where applicable | Read; use repository TypeScript Playwright conventions over generic Python examples |
| frontend-design | Collector configuration/review/monitoring interfaces | IF-3/IF-5 UI | Read; preserve existing Opsyn visual system and accessibility |
| skill-installer (system) | Verify installation workflow if required | IF-0 | Read; no unnecessary installation |

Imagegen, Sites, Pets, plugin management, OpenAI product documentation and skill creation are not assigned to unrelated repository work. A skill is used when its task applies, not just because it exists. No subagents are required or spawned.

Tools observed: Python 3.14.4 and pytest available; Java, Ruff and pyxform absent from PATH/environment at bootstrap. Playwright MCP tools available; saved project Playwright remains the regression convention. Docker read attempt denied by sandbox permissions, so no Docker-backed result is claimed. Pure compiler checks do not need the application database. External validator tooling will be isolated without changing shared dependency locks.

Git worktree creation needed escalation for protected Git metadata and succeeded. Worktree Git reads use a command-scoped `safe.directory` for the known path; global Git configuration is not changed.

Subsequent tools: installed pinned local pyxform/JDK/Ruff under ignored `.if-tools` (see IF-2 note). Actual ODK parser and all 25 focused tests passed with zero skips. Docker access succeeded with elevation; user-authorized disposable Central API/PostgreSQL/TLS pilot passed its real protocol journey, then its runtime was stopped with volumes preserved. No Opsyn UI/PostGIS behavior or Android client was tested. Skills are assigned by task: reading frontend/browser/PostgreSQL guidance does not imply executing an unavailable frontend or Opsyn DB phase.

IF-4A update: PostgreSQL RLS/short-transaction guidance was applied to the staged inbox schema and capture service. Actual isolated PostGIS database tests use a non-superuser/non-BYPASSRLS role. Nine database checks, an intentional RLS-negative/restored check and real Central→inbox byte retention/replay passed. Expanded focused suite is 34 tests. These verify the independent inbox, not integrated Opsyn RLS or domain approval.

IF-4B update: lifecycle guidance applied to existing submission/evidence/review reuse, explicit capture/reviewer duties and no receipt-to-inventory promotion. PostgreSQL guidance applied to tenant context, savepoints and row/advisory locks; actual concurrent transactions and injected partial-write failure were exercised. Debugging isolated Alembic shadowing, fixture transaction boundaries and moving-source evidence; verification now uses a frozen uncommitted source snapshot. Current results: 37 focused tests, 13 actual lifecycle/PostGIS tests under Python 3.12.16, real Central active/revoked adapter checks, zero skips and Ruff passing. Frontend/browser skills have no execution claim in this service-only slice; no subagents spawned.

IF-4B.2 update: read PostgreSQL privilege/RLS/consistent-lock-order references and
applied them to the staged invoker trigger, app-role grants and existing design
serializer. Systematic debugging traced an actual concurrency failure to a
design/submission lock inversion; corrected both bridge paths and verified all
23 lifecycle/HTTP/PostGIS cases. Disabling/restoring only the guard in a generated
DB proves regression sensitivity. Existing JWT/RBAC/audited HTTP dependencies are
exercised in-process; no browser, new skill installation or subagent work is
claimed. Focused suite is 39 passing tests, zero skips; Ruff passes. Product
migration/startup registration remains pending.

IF-4B.3: lifecycle and permission guidance applied to existing engine reuse and
explicit assignment; PostgreSQL privilege/RLS/lock, WHERE/JOIN and FK-index
references applied to tenant connections/events, target bindings and transfer
deactivation. Actual API/DB tests use the restricted role, real JWT/RBAC and
transaction boundaries; provider authority is mocked. 43 focused tests and 12
API/affected regression checks pass, zero skips; five indexes/query plan inspected
without a scale claim. Debugging kept the interrupted disposable bootstrap
separate from code failures; a fresh run passed. Verification notes identify
exact scope and pending shared migration/startup. No frontend/browser execution,
extra skill installation or subagent work.

IF-4B.4: lifecycle guidance applied to immutable exact artifacts, explicit work
references and received-versus-approved state. PostgreSQL guidance applied to
tenant FKs/RLS, restricted pools, design-first locks and explicit two-transaction
recovery. Existing JWT/RBAC/DB/domain services are exercised with controlled
provider transport. 47 focused tests and 13 intake/affected checks pass, zero
skips; the first failed batch isolated a legacy fixture flag, corrected before
a fresh full passing run. Image/library identities and source hashes are saved.
No skill install, browser/frontend or subagent execution is claimed.

IF-4B.5: lifecycle guidance applies to assignment versus permission, separation
and existing acceptance boundaries. PostgreSQL guidance applies to tenant-safe
issuance/binding FKs, FORCE RLS, immutable grants, lookup indexes and key-first /
design-first consistent locking. Verification guidance requires a fresh full
behavioral batch; the closed-state fixture omitted migration 0125's required
acceptance timestamp, was diagnosed from its constraint, and was corrected
without changing product rules. The initial error is preserved, then 49 focused
and 13 issuance/affected checks pass, zero skips, with final Ruff and source hash
checks. Only applicable guidance/tools were used; no unrelated skill installation,
frontend/browser or subagent work.

IF-4B.11: lifecycle guidance preserves capture versus separate approval and
the owned/shared integration boundary. PostgreSQL/RLS and short-transaction
guidance informs actual-role, same-database, strict policy/FK/guard/ACL preflight
with no provider calls or DDL. Verification guidance requires fresh focused,
native ASGI/PostGIS and negative/restored proof. Debugging/review established
native catalog representations, corrected one unused test import and added
missing namespace/public-view privilege checks before a fresh full batch.
74 focused and 11 ASGI/API/DB checks pass, zero skips, plus policy regression
sensitivity. Actual pinned validation runs; provider transport is controlled.
No unrelated skill installation, frontend/browser or subagent execution.

IF-4B.12: lifecycle guidance preserves publication/capture/separate review and
the owned/shared boundary. Verification requires fresh focused and restricted-role
API/PostGIS evidence plus negative/restored sensitivity. Debugging retains actual
fixture failures and corrected reruns. 82 focused and
7 native checks pass, zero skips; actual Java/ODK runs with
controlled provider transport. No DB schema change, unrelated skill installation,
browser/device or subagent work. PostgreSQL invariants remain exercised through
existing tenant/session/transaction services without new schema or auth logic.

IF-4B.13: lifecycle guidance preserves publication/capture/separate review and
the owned/shared boundary. Verification requires fresh focused and restricted-role
API/PostGIS evidence plus negative/restored sensitivity. Debugging retains actual
fixture failures and corrected reruns. 88 focused and
8 native checks pass, zero skips; actual Java/ODK runs with
controlled provider transport. No DB schema change, unrelated skill installation,
browser/device or subagent work. PostgreSQL invariants remain exercised through
existing tenant/session/transaction services without new schema or auth logic.

IF-4B.14: lifecycle guidance preserves single review/promotion engine and
role/assignment boundaries during real-factory integration. PostgreSQL guidance
informs narrow core-role grants, existing public CREATE compatibility, strict
raw-role isolation and migration transaction placement. Debugging retains
missing asset, loop ownership, fixture-scope, generated-name and pytest-import
failures, followed by targeted and combined checks. Verification: 92 focused,
four actual-host cases, shared-hook negative/restored, 1621 combined
passes (4 skips/1 xfails documented separately).
No frontend/browser/client/subagent or new unrelated skill installation claim.

IF-4B.15: lifecycle guidance preserves reported versus accepted field evidence and existing domain rows during recovery. PostgreSQL guidance applies to trusted transactional restores, role/ACL/RLS checks and parser-based CHECK normalization. Verification/debugging retains failed comparison/fixture attempts, four passing real-host checks and deliberate RLS negative/restored proof. No app/schema changes, unrelated skill/plugin installs or subagents. IF-4B.16 next verifies production-mode role topology in disposable scope.

IF-4B.16: lifecycle and PostgreSQL guidance preserve explicit owner installation, default core restrictions, app/raw/system separation and immutable migration assets. Systematic debugging traces SQLSTATE 42501 on alembic_version before adding only the selected app column-read grant. Five real production-mode cases and negative/restored proof pass; final source/data/effective-ACL checks retire the dedicated login. Next, local frontend-design and webapp-testing apply to the existing app workspace; no unrelated plugin or subagent use.

IF-4B.17: frontend-design guides the existing Opsyn workbench tokens, assignment list and distinct evidence/review states. webapp-testing was read and its with_server.py --help used before the helper; native Python Playwright 1.64.1 is isolated test tooling matching cached Chromium. Real UI login/refresh, backend roles/assignment and DB effects are exercised; raw traces remain private. Verification/debugging records domain-state, float/selector, seed-assignment, default-API, URL-predicate and cleanup diagnostics. Explicit test API/origin controls, a solid evidence surface and truthful detail/status labels are verified. No skill installation, unrelated plugin, subagent or application dependency change.

IF-4B.18: existing frontend-design/workbench guidance, Python Playwright/webapp-testing, verification-before-completion and systematic debugging were applied to connection administration. Existing RBAC/assignment and PostgreSQL audit/role checks remain authoritative. Real grant/revocation, negative/restored denial rendering, bounded server readiness, scoped text wrapping and separate regression cloning are verified. Historical diagnostics and private traces are retained; no unrelated skill/plugin installation or subagent.

IF-4B.19: existing lifecycle/PostgreSQL guidance preserves current assigned-capturer, tenant, finite lease/audit and separate acceptance invariants. Frontend-design/webapp-testing guides existing Opsyn components and actual Python Playwright journeys, including readable breadcrumb and narrow layout. Verification/debugging proves denial guard negative/restored, actual source failure/early retry, cancellation while paused, lease privacy and independent native/browser clones. No unrelated skills, dependency installation or subagents.

IF-4B.20A: lifecycle/PostgreSQL and verification/debugging guidance preserve tenant/form permission, current preparer/admin visibility, immutable source and actual pinned ODK evidence. The native denial fixture now establishes its initial permission explicitly; a fresh clone retains the earlier failed attempt. Review/preserve the other workstream's Playwright IPv4 proxy change. IF-4B.20B uses existing frontend-design guidance in a canonical draft; 27 tests/lint/typecheck/build pass, while shared registration/browser guidance remains pending. No unrelated skills, new dependencies or subagents.

IF-4B.20B completion: existing frontend-design/webapp-testing and verification/debugging guidance applies to explicit protected routes, page-specific breadcrumb, real browser login/current denial/recovery and private traces. The fixture failure is retained and resumed against the same confirmed intent. Final guard restores 29 cases; navigation 26 and browser three pass. IF-4B.21 applies lifecycle/PostgreSQL guidance to reuse the existing package engine and design-first locks. No new dependency, unrelated skill installation or subagent.

IF-4B.21: lifecycle/PostgreSQL guidance preserves the existing package engine, explicit work identity and design-first lock order. Verification/debugging reproduces two missing-membership guards, retains the failed source/DB, then verifies seven new and six single-package journeys plus negative/restored implicit selection and lint. No schema/dependency change or subagents. IF-4B.22 continues existing frontend-design/webapp-testing guidance for manual instructions.

IF-4B.22: frontend-design reuses the existing workbench and readable manual field values. webapp-testing exercises real collector/reviewer login, intercepted response loss after actual commit, current source-grant denial, same-origin controls and private traces. Verification/debugging retains Windows UTF-8 and newline-restoration harness failures before exact-byte negative/restored proof, 33 UI and three browser passes. Nine domain/raw tables remain unchanged; no new backend product code, dependency or subagent.

IF-4B.23A: lifecycle/permission/PostgreSQL guidance reuses current ownership/capability and immutable publication rules, bounded scanned cursors and explicit tenant queries. Verification/debugging retains rejected subset and immutable-profile fixture attempts, then seven actual native checks and the owner negative/restored gate pass. No auth/schema/dependency changes or subagents. B continues existing frontend-design/webapp-testing guidance after its new read/API verification.

IF-4B.23B: lifecycle/permission guidance preserves owner/capability, evidence assignment and separate review. Frontend-design and webapp-testing cover confirmation, frozen retry body/key, retained history, denial, real collector/reviewer and inspected phone/desktop screenshots. Verification/debugging retains selector/typecheck/host-pressure failures and excludes overnight evidence; fresh native/UI/browser/DB gates pass. U27 requires future pre-copy verification; preserve external 0131 for explicit compatibility review. No device compatibility claim.
