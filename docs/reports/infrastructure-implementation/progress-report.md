# Infrastructure complementary implementation — progress report

Date: 14 November 2026 (Africa/Lagos).

## Implemented

### 23 November 2026 host integration repair

Main now includes the worktree's readiness support through 0142 and accepts the optional
collection operator file through development Compose. Chromium verified the setup guidance
and retry on all six collection screens on the unconfigured host.
[Diagnosis, results and setup status](field-collection-host-integration-repair.md).

Latest IF-4B.26 (18 November): collector form-access provisioning is verified in the worktree.
The issuing coordinator explicitly grants or revokes the assigned App User's access to the exact
form, as a durable intent followed by an audited apply. Outcomes are decided by readback, with no
blind re-write; a shared grant is never revoked. A new table comes with the coordinated
`if_collection_0003` migration. Results: 23/23 unit, migration cycle with nonempty-downgrade
refusal, 23/23 real-DB journeys, negative controls (backend and UI), 52/52 UI, 462/462 full
Vitest, and a 5/5 browser journey (grant -> instructions; shared revoke refused; revoke ->
refused). [Note](IF-4B.26-implementation-note.md). Copied into main 18 November (single head if_collection_0003).

Latest IF-4B.25B (18 November): the assignment UI now picks the collector's Central App
User by name from the 25A directory, replacing the typed numeric ID. Inactive accounts are
disabled; a denial clears the form; other directory failures stay inline. Results:
47/47 feature, 26/26 navigation, typecheck/lint/build, and two negative controls caught
and restored. A real browser journey at 0134 passed 3/3: the issued body and the persisted
work item carry #123 with one issuance, owner loss shows no directory names, and the
chosen collector gets instructions. [Note](IF-4B.25B-implementation-note.md). The three
frontend files were copied into main on 18 November (user-approved; hashes verified).

Latest IF-4B.25A (18 November): the read-only collector directory API is verified at
**0134** in disposable scope. The capture is the IF-4B.24 snapshot of main plus four owned
files. Results: 9/9 unit; 11/11 real JWT/restricted-role/PostGIS journeys (collector,
assignment-options, issuance workspace) on a fresh clone; the post-I/O recheck negative
control fails as intended (200 instead of 403) and the restored suite passes. Run 1's
three test defects are recorded (the form grant is enforced at delivery, not issuance;
connection metadata is immutable to the app role). Also fixes **U31** (choices
filtered after paging could return empty pages with `has_more`), with before/after
proof. [Note](IF-4B.25A-implementation-note.md). No UI, no provisioning. The restructuring
session's tenant sweep passes 4/4 against current main plus the owned files (all 38
routes registered; no tenant-B provider I/O). The four files were copied into main on
18 November (user-approved; hashes verified; main originals backed up). Next: IF-4B.25B (selection in the assignment UI).

Latest IF-4B.24 (16-18 November): collection compatibility retargeted to main's
**0134** and verified in disposable scope. 0130->0134 upgrade/downgrade/re-upgrade
cycle passes (nine new forced-RLS tables; fc_inbox objects, 21 policies and review
guard unchanged; exact rows restored; only the known CHECK array-order delta);
readiness negative refuses as intended; source DB unchanged. The review-guard
error was a stale probe after main's chunk 4.4 (`require_any_open`), fixed; the
lockless control shows the wait is not attributable to the design lock alone.
Assignment-options tests now follow cursors (shared tenant outgrew page 1).
Final fresh-clone 28-case run: **27 pass, 0 failures, one sanitized
`startup_unavailable`** in the 0134 startup case during heavy host contention
(2.4x slower run); that case then passed 3/3 alone on fresh clones. Not a clean
single 28/28 run; cause most likely, not provably, contention.
[Note](IF-4B.24-implementation-note.md), evidence `evidence/IF-4B.24/head-0134/`.
Nonempty-downgrade guard not re-exercised; duct intake stays disabled. Next:
IF-4B.25A collector directory. Message the restructuring session before any copy
into main.

Latest IF-4B.23B: coordinator issuance/history and assignment UI are integrated
and verified at schema **0130**: **three native, 43 feature, 26 navigation and
four actual browser journeys pass**, with owner/retry negative-restored, lint,
full typecheck/build, inspected phone/desktop proof and persisted DB checks.
Uncertain response reuses one assignment; issuer metadata grants no evidence
rights; assigned collector and separate reviewer complete the position journey
without completing the project. Original rows in 16 table groups are preserved.
[Note](IF-4B.23B-implementation-note.md),
[checks](evidence/IF-4B.23B/static-checks.json).
439 backend/400 frontend source files, nine integrated copies and 15 unchanged
migration assets verified. Overnight evidence is excluded; fresh rerun passes.
Main's external 0131 migration/readiness entry is preserved but not yet verified.
Continue IF-4B.24 compatibility. Stage and verify before further shared copies
after the other workstream's U27 disruption. Physical Android remains a separate
nonblocking milestone; collector/IF-5/operational work remains open.

Latest IF-4B.23A: coordinator choice APIs are integrated and verified:
**four new and three affected issuance JWT/API/PostGIS journeys pass**, zero
failures/errors/skips, with owner negative/restored, lint and immutable-source/
migration/privacy proof. Existing capability and project-owner/admin rules scope
designs, approved connections, released targets/packages, eligible staff and
exported publication mapping choices. Reads perform no provider I/O or writes.
[Note](IF-4B.23A-implementation-note.md),
[checks](evidence/IF-4B.23A/static-checks.json).
438-file source and four integrated copies preserve existing shared behavior.
Both fixture failures and clones are retained; product export/profile rules were
not weakened. Final DB is if_bridge_9efaff65d05c4e12. Continue IF-4B.23B retained
issuance history and coordinator UI/browser verification. Its three current
draft files are not integrated. Collector/device/IF-5/operational gates stay open.

Latest IF-4B.22: assigned collection instructions are integrated and verified:
**33 feature checks and three actual shared-host browser journeys pass**, with
retry-key negative/restored, lint/typecheck/build and inspected desktop/phone
proof. The assigned collector explicitly obtains the exact published form and
manual reference/box values. Interrupted-response retry retains one audit ID;
current source denial clears cached instructions and a reviewer is refused.
[Note](IF-4B.22-implementation-note.md),
[checks](evidence/IF-4B.22/static-checks.json).
One delivery audit is added; nine domain/raw evidence tables remain unchanged.
The backend reuses IF-4B.21's 437-file capture, frontend contains 396 files and
five integrated copies. Windows UTF-8/newline harness failures are retained,
then strict byte restoration passes. Browser/preview stopped, DB/Redis retained.
This is manual instructions; devices/native prefill and collector provisioning
remain open. Continue IF-4B.23 coordinator issuance administration, then broader
collection, IF-5 and operational work.

Latest IF-4B.21: deployment-package compatibility is integrated and verified:
**seven new multi-package and six affected single-package JWT/API/PostGIS cases
pass**, zero failures/errors/skips, plus the package-selection negative/restored
control and repository-config lint. The reviewed master U24 patch is adopted into
the canonical worktree. Work pins its released asset's package; a closed assigned
package never falls through to another open package. Original issuance/forward
replays retain identity. Two reproduced asset/package-drift failures are fixed
before association/delivery/dispatch and after provider I/O.
[Note](IF-4B.21-implementation-note.md),
[checks](evidence/IF-4B.21/static-checks.json).
Two 437-file snapshots and fresh disposable clones preserve the failures, main's
network timeline updates and all 15 immutable migration assets. No schema,
dependency or development/production migration; Central transport is controlled.
Continue [IF-4B.22 assigned collection instructions](IF-4B.22-design.md). The new
396-file frontend draft is not yet integrated/browser verified. Broader issuance/
collector administration, devices, IF-5 and operations remain open.

Latest IF-4B.20B: publication administration is integrated and verified:
**29 feature UI/transport/navigation cases, 26 affected navigation regressions
and three actual shared-host browser journeys pass**, with negative/restored
denial guard and final desktop/phone visual proof. Approved policy selection,
real pinned ODK preparation, separate explicit publication and uncertain-response
retry retain one intent, one remote create and one confirmation. Current permission
revocation hides cached records; another preparer and a collector are denied.
[Note](IF-4B.20B-implementation-note.md),
[checks](evidence/IF-4B.20B/static-checks.json).
The initial peer-login fixture failure is retained; the successful authority
journey resumes the already-confirmed attempt without another publication.
436 backend/394 frontend files and six integrated copies are recorded. Original
domain rows, immutable migrations and concurrent restructuring changes are
preserved. Central transport is controlled; physical-client/production acceptance
is still open. Owned browser/preview stopped; disposable DB/Redis retained.
Continue [IF-4B.21 package compatibility](IF-4B.21-design.md), then collector/
issuance administration, broader mappings, IF-5 and operational gates.

Latest IF-4B.19: assigned finite submission scans verified: **four API,
21 UI/transport, 26 navigation regressions and three actual browser journeys
pass**, plus denial guard negative/restored and corrected final visual proof.
Collectors create/resume by stable URL, explicitly claim/perform one bounded step,
see retry/expiry/history and cancel while transfer is paused. Separate reviewers
and unassigned admins cannot operate scans. Lease tokens are not persisted in
browser state; scan completion does not approve evidence. Exact scan events and
original XML/photo/domain records are verified in separate native/browser clones.
[Note](IF-4B.19-implementation-note.md),
[checks](evidence/IF-4B.19/static-checks.json),
[browser](evidence/IF-4B.19/browser-results.json).
The source is 435 backend/389 frontend files; older captures and concurrent changes
remain preserved. Proceed to IF-4B.20 approved form-publication administration.
Collector/issuance, actual clients, broader domains, IF-5 and operations remain open.

Latest IF-4B.18: approved connection administration verified: **13 API,
12 UI (seven new/five workspace), 26 navigation regressions and four real browser
journeys pass**, plus a negative/restored denial guard and final visual proof.
Create/reuse preserves transfer state; pause/enable require confirmation; actual
RBAC grant/revocation hides cached data; unassigned administration grants no work
review. One connection/three audit events and original XML/photo/domain records
are verified. [Note](IF-4B.18-implementation-note.md),
[checks](evidence/IF-4B.18/static-checks.json),
[browser](evidence/IF-4B.18/browser-results.json).
The 386-file frontend and unchanged 435-file backend are captured separately.
An initial regression fixture isolation mistake is retained in the note; the
successful native rerun uses a fresh disposable clone. No development/production
DB or dependency change. Proceed to IF-4B.19 assigned finite discovery controls;
policy/publication, collector/issuance administration, devices, IF-5 and operations
remain open.

Latest IF-4B.17: assigned collection workspace verified with **five actual
JWT/API/PostGIS cases, five behavioral UI cases, 26 navigation regressions and
five real shared-host browser journeys passing**, plus UI guard negative/restored
and final read-only visual proof. Capture/retry, explicit forward, retained
position/photo reads and separate manager acceptance/rejection persist correctly.
A technician and an unassigned administrator cannot review assigned work.
[Note](IF-4B.17-implementation-note.md), [checks](evidence/IF-4B.17/static-checks.json),
[browser](evidence/IF-4B.17/browser-results.json),
[DB outcomes](evidence/IF-4B.17/browser-database-outcomes.json).
The controlled provider and synthetic accounts do not establish a physical-client
or live-Central/browser pilot. A 435-file 0130 backend capture and 384-file combined
frontend preserve concurrent restructuring changes; earlier evidence remains
separate. Proceed directly to IF-4B.18 approved connection administration.

Latest IF-4B.16: five disposable **production-mode** topology cases pass,
zero failures/skips, plus deliberate core-check negative/restored and recovered
good-startup proof. The owner-run binder now grants the selected application's
read-only `alembic_version(version_num)` access, fixing incompatibility with
core 0108's default denial. No stamp writes/raw stamp access are granted.
The new 432-file source capture changes only `install_roles.py`; prior source
and both earlier databases remain intact. The dedicated probe system login is
retired. [Note](IF-4B.16-implementation-note.md),
[cases](evidence/IF-4B.16/cases.json), [checks](evidence/IF-4B.16/static-checks.json).
This is not production deployment or a complete system-role privilege catalog.
Proceed directly to IF-4B.17, the assigned collection workspace and real-browser
verification; remaining policy/client/domain/operational/IF-5 gates stay open.

Latest IF-4B.15: disposable custom-archive restore matches **144 tables / 1,704
rows**, including retained XML/media/artifacts/audit. Four actual-host/restricted-role
checks pass, zero skips; deliberate RLS-preflight bypass fails as expected and
restored protection passes. Source/final-restored fingerprints match; shared
application inputs remain the verified 432-file IF-4B.14 capture. Observed changes
in the other workstream's reports are recorded without overwriting them.
[Note](IF-4B.15-implementation-note.md), [restore](evidence/IF-4B.15/restore-summary.json),
[checks](evidence/IF-4B.15/static-checks.json), [runbook](../../../backend/app/modules/field_collection/RECOVERY.md).
Same-cluster logical recovery does not prove WAL/PITR, off-site retention, new-host
role/bootstrap or production RPO/RTO. Proceed directly to IF-4B.16 disposable
production-mode startup/role-topology verification, then remaining packages.

Latest IF-4B.14: shared application factory/lifespan, trusted operator-file
binding, default namespaced migration graph and core-role guard access are
integrated in main under the user's confirmed handover. **92 focused + four
actual-host API/PostGIS checks pass, zero skips**; shared-hook negative/restored
proof passes. Combined backend: **1621 passed, 4 skipped,
1 xfailed**, zero failures/errors, with lint, default migration and
GIS setup gates passing. These are separate scopes, not summed.
[Note](IF-4B.14-implementation-note.md),
[host contract](../../../backend/app/modules/field_collection/HOST.md),
[combined CI](evidence/IF-4B.14/combined-ci-counts.json),
[preservation](evidence/IF-4B.14/preservation.json).
The 1,166-file baseline preserves unrelated restructuring files; only five
explicit shared source paths and owned additions changed. Frozen v0001 assets
and older source captures remain unchanged. Default graph head is
`if_collection_0002`; no development DB migration, production rollout or commit.
Field native suites live under main's `backend/contract_tests/field_collection/`
and run separately from ordinary pytest with real restricted-role PostGIS.
Historical IF-4B.14 next step: IF-4B.15 (now verified above);
continue automatically without routine phase confirmation.


Latest IF-4B.13: per-operation approved-reference token resolution with rotation, failure denial and post-resolution connection recheck is verified in the isolated owned runtime.
**88 focused + 8 API/PostGIS checks pass, zero skips;
Ruff passes**, plus the intended credentials negative/restored proof. Actual pinned
Java validation runs in publication. Source-provider transport is controlled.
[Implementation note](IF-4B.13-implementation-note.md),
[contract](../../../backend/app/modules/field_collection/CREDENTIALS.md) and
[scope/database](evidence/IF-4B.13/summary.json) record exact results.
The 389-file 0129 snapshot, older 385-file snapshot and immutable v0001 assets
remain unchanged. Shared installation, production binding/OS isolation,
unattended authorization, client/UI and IF-5 remain open. No commits or deployment.
Owned test services are stopped with data retained at this checkpoint.
Continuous execution proceeds to the next independent slice after this note.


Latest IF-4B.12: bounded, cancellable publication validation with admission/queue/input/output/Java heap limits is verified in the isolated owned runtime.
**82 focused + 7 API/PostGIS checks pass, zero skips;
Ruff passes**, plus the intended resources negative/restored proof. Actual pinned
Java validation runs in publication. Source-provider transport is controlled.
[Implementation note](IF-4B.12-implementation-note.md),
[contract](../../../backend/app/modules/field_collection/VALIDATION.md) and
[scope/database](evidence/IF-4B.12/summary.json) record exact results.
The 389-file 0129 snapshot, older 385-file snapshot and immutable v0001 assets
remain unchanged. Shared installation, production binding/OS isolation,
unattended authorization, client/UI and IF-5 remain open. No commits or deployment.
Owned test services are stopped with data retained at this checkpoint.
Continuous execution proceeds to the next independent slice after this note.


Latest IF-4B.11: explicit managed ASGI startup/readiness and bounded inbox-pool
ownership are verified in the isolated app. Trusted references supply approved
profiles/secrets; actual sessions must match the exact migration/RLS/policy/FK/
guard/grant/database contract before routes become available. Cancellation,
failed startup, restart and shutdown release owned resources; host resources and
errors retain their ownership/identity. **74 focused + 11 ASGI/API/PostGIS checks
pass, zero skips; Ruff passes**, plus the intended policy-negative/restored proof.
Publication executes the real pinned validator. The same 389-file 0129 snapshot,
older 385-file snapshot and immutable v0001 migration/assets remain unchanged.
[Implementation note](IF-4B.11-implementation-note.md) and
[startup contract](../../../backend/app/modules/field_collection/STARTUP.md)
record exact scope. No shared graph/startup registration, production secret source,
unattended identity, browser/device or fresh live Central result is claimed.
Migration round trips remain separate IF-4B.10 evidence. Owned test services are
stopped with data retained; no commits, merges or pushes.


- IF-4B.10 owned migration candidate after 0129, pinned SQL assets, tenant actor/
  publication references, distinct narrow application/inbox roles and empty-only
  downgrade. A separate current snapshot preserves older evidence. 69 focused,
  seven migration and ten affected API checks pass, zero skips, after retained
  configuration/grant/fixture corrections. Actor-FK negative/restored proof and
  actual validator publication pass. No shared installation.

- IF-4B.9 finite current-authenticated job API: separate committed leases,
  cancellation/expiry fencing, bounded backoff/exhaustion and immutable events.
  Ten-case behavioral batch and targeted negative/restored fence proof pass.
  No unattended identity, scheduler or shared installation.

- IF-4B.8 bounded assigned discovery: immutable candidate pages, one intake per
  request, append-only attempts and atomic checkpoint completion. Current
  conflicts/partial evidence pause progress; retries recover durable raw evidence
  and end-of-feed resets for a later requested full scan. Fixed OData endpoint
  and verified opaque continuation; no unattended scheduler is registered.

- IF-4B.7 audited minimal manual assignment briefs with exact form/version/work
  reference/box code; current capturer, source form/App User grant and local state
  checks on all attempts, immutable audit and retry protection. No GPS/evidence
  prefill, native import or device-receipt claim.

- IF-4B.6 authenticated prepare/publish/status with trusted export policies, real
  pinned validation, durable immutable intent and atomic local confirmation.
  Recovery reconciles exact remote state after lost response/local failure;
  publisher capability and preparer/admin assignment are rechecked.

- Separate worktree/branch at a recorded committed baseline, hashed planning snapshots, skill-to-task assignments and behavioral acceptance journeys for every phase.
- Bounded XForm compiler for thirteen basic types, explicit publication/export contracts, deterministic output and fail-closed unsupported policy/rule handling.
- Reproducible publication manifest with integrity/provenance checks and hash-pinned actual ODK validation.
- Bounded async ODK Central publication adapter with validated-artifact binding, allowlisted HTTPS origin, tenant/project consistency, exact readback, replay/conflict reconciliation and sanitized errors.
- User-authorized disposable real Central API/OpenRosa pilot, isolated PostgreSQL/TLS, reproducible commands and sanitized evidence. API-only, not a full Central UI installation.
- IF-4A version-pinned source capture, bounded raw XML/media preparation and an append-only evidence inbox with immutable publication mappings, database-generated byte hashes, conflict preservation and tenant isolation. Staged schema is installed only in disposable test databases.
- IF-4B first position slice: explicit form/asset/collector/staff assignments, current existing permission checks, GPS validation and atomic dispatch into actual deployment submission/evidence services. Guarded review delegates acceptance/rejection to existing services. No product route or migration is registered.
- IF-4B.2 staged database guard protects receipt-backed review/provenance across existing submission writes, with an explicit HTTP 409 translation hook. Existing authenticated generic review endpoints are exercised in an isolated app; the guard is not installed in the shared app.
- IF-4B.3 tenant connections to approved server profiles, configuration audit events, bounded assigned metadata/status and authenticated retained-receipt forwarding/review API. Tokens/CA paths stay server-side. Candidate schema/explicit registration hook are exercised only in the isolated app.
- IF-4B.4 on-demand assigned source intake using exact stored artifacts and a published required work-item reference. Captured pending/conflicted receipts have assigned status; retries recover association after raw commit without automatic approval.
- IF-4B.5 authenticated issuance requires current deployment capability and project ownership/admin authority; exact remote form/collector checks, atomic reference binding and audit, concurrent retry protection and historical replay. Existing capture and separate review remain the domain path.

## Fixed

- Test-helper duplicate label keyword.
- Malformed policy-container validation and case-insensitive reserved XML names.
- Manifest-to-XML tenant/version/field/media consistency.
- Readiness harness assumed anonymous project listing; actual Central returns 401.
- Original form ID was 71 characters, exceeding Central's 64-character limit. Reproduced with real server and failing regression; corrected with stable 58-character full-SHA-256 Base32 identity.
- Concurrent generic/wrapper review exposed a real database deadlock: the bridge missed the existing package service's design-first lock. Both forwarding and review now follow that lock order; concurrency regression passes.

## Verified

**69 focused tests, 7 migration checks and 10 current API/affected checks pass,
zero skipped.** Actual ODK parser and compiler negative/restored proof pass in
the focused suite and the publication API case. [Focused evidence](evidence/IF-4B.10/focused-summary.json),
[migration counts](evidence/IF-4B.10/schema-tests-counts.json),
[API/DB counts](evidence/IF-4B.10/test-counts.json),
[source/scope](evidence/IF-4B.10/summary.json). Schema/API durations: 130.197/558.870
seconds; all 389 current source files match. Earlier 385-file evidence is retained.
Earlier suites remain separate evidence,
not new full runs or summed overlapping counts.

Real Central: one form after publication replay; publisher denied a different project; collector form hidden before assignment; exact form download; locally queued synthetic XML/media submitted over OpenRosa; duplicate upload leaves one submission; two complete attachments with matching hashes and stored answers; revoked collector denied. Rerun also verifies the adapter's active/revoked collector lookup with a scoped publisher. [Pilot evidence](evidence/IF-3/central-api-pilot.json).

IF-4A: concurrent replay creates one receipt/observation, missing media completes without erasing the earlier observation, contradictory XML/media stays in a sticky conflict, revisions remain distinct, injected write failure rolls back, and restricted-role RLS/tenant-safe FKs deny cross-tenant evidence. Disabling RLS made the test fail and restoring it made it pass. Real Central XML/two attachments were then captured byte-for-byte in the inbox and replayed without duplication; deployment/inventory remained untouched.

IF-4B: actual current lifecycle services under Python 3.12.16 verify pending-to-reviewed position changes, replay/concurrency, capability/assignment/active-staff/source identity checks, tenant isolation, stale targets, GPS/media rejection, rollback/retry, conflicts, revision correction, variation and installer/reviewer separation. Tests use a frozen, hash-verified snapshot of the concurrently edited main backend. Central authority responses are mocked in this suite and separately tested live. See [IF-4B note](IF-4B-implementation-note.md).

IF-4B.2: existing generic HTTP endpoints reject conflicted/inactive/unlinked
receipt reviews and capable but unassigned reviewers, roll back geometry/audit
effects, preserve provenance and accept valid assigned/manual reviews. Real JWT,
tenant middleware and DB-loaded authorization are used. Disabling the guard in a
generated DB reproduced acceptance of conflicted evidence; restoring it passed.
The final 23-case run passed after the deadlock fix; all 385 frozen source files
remained unchanged. [Implementation note](IF-4B.2-implementation-note.md).

IF-4B.3 verifies current capture/reviewer assignment, unassigned-admin denial,
connection replay/audit/privacy, retained evidence review while transfer is off,
deactivation during provider wait, profile drift, missing guard, tenant/project
FKs, app-role immutable metadata and affected lock/rollback/stale behavior.
Five candidate indexes were applied/inspected after the functional run; a
restricted-role query plan is recorded without a scale claim. A first disposable
bootstrap interruption recovered; a fresh DB passed all checks. See the
[implementation note](IF-4B.3-implementation-note.md) for the exact sequence.

IF-4B.4 verifies source work UUID/collector/box matching, exact publication
artifact reuse despite name changes, concurrent capture, partial-media completion,
sticky conflicts, current/deleted-staff and collector denial, privileged-pool
refusal, tenant isolation, wrong-work forward denial and raw-commit/link-failure
recovery. A legacy fixture-mode setup error was corrected and the full fresh
13-case batch passed. [Note](IF-4B.4-implementation-note.md) includes limits and
the captured image/library versions. Provider transport is controlled here.

## Limits and next work

Latest IF-4B.10: owned `if_collection_0001` candidate after 0129 passes seven
schema checks and ten affected API/DB journeys with separate restricted roles.
Twenty-one FORCE-RLS tables and sixteen actor tenant FKs are inspected. Unknown
namespace/legacy markers, nonempty removal and unsafe roles refuse safely;
injected upgrade failure rolls back. Actor-FK negative/restored proof passes.
[Note](IF-4B.10-implementation-note.md) retains each initial config/grant/fixture
failure and the corrected fresh result. No numeric shared migration is reserved;
the new snapshot is explicitly uncommitted test input. Shared ownership/registration,
staging adoption/backfill and full combined programme/device/UI gates remain open.

Previous IF-4B.9: finite current-authenticated job API passes eight new journeys
plus two affected discovery/review regressions. Separate committed claims avoid
provider I/O under job mutation locks; final fencing atomically rolls back stale
or cancelled local progress while independent raw evidence remains recoverable.
Retry/exhaustion, media repair, event failure, current authority, RLS, immutable
metadata and finite expiry/budget are verified. [Implementation note](IF-4B.9-implementation-note.md)
records the targeted negative/restored proof, runtime and limits. Existing
access-token/session policy is inherited; no unattended login delegation,
scheduler or shared current-main installation is claimed.

Previous IF-4B.8: bounded request-authorized discovery/checkpoint recovery passes
eleven new journeys plus three affected delivery/intake/review regressions.
Actual JWT/RBAC and restricted PostGIS execute with controlled provider transport.
Late media, later conflict, new revision, concurrent retry, raw/local failure,
unmatched rows, cycles, continuation tampering and provider-time lock inspection
are covered. [Implementation note](IF-4B.8-implementation-note.md) records exact
proofs and limits. Durable unattended delegation/job lifecycle/backoff/error queue,
shared installation/current baseline and actual device remain pending.

Previous IF-4B.7: **57 focused and 11 delivery/affected HTTP/PostGIS checks pass**,
zero skips, final Ruff and 385 unchanged frozen source files. The initial manual
path is verified with simulated transcription and controlled Central transport;
the publication regression runs the real pinned validator. [Implementation note](IF-4B.7-implementation-note.md)
records source-role verification, runtime, retry/rollback/revocation evidence and
native/shared integration limits.

Previous IF-4B.6: **52 focused tests and 12 publication/affected HTTP/PostGIS
checks pass**, zero skips; final Ruff passes, all 385 frozen source files match.
Real Java/ODK is executed within the API/DB suite; Central transport is controlled.
The initial row-lock privilege error was fixed with an advisory serializer while
keeping intents immutable. [Note](IF-4B.6-implementation-note.md) retains red/
diagnostic evidence, exact runtime, successful fresh run and recovery limitations.

IF-4B.5 passes **49 focused checks and 13 issuance/affected HTTP/PostGIS checks**,
zero skips, plus final Ruff. All 385 frozen source hashes match before/after.
The closed-package fixture initially omitted required acceptance time; its error
is retained and the corrected fresh full batch passes. No product constraint was
weakened. [Implementation note](IF-4B.5-implementation-note.md) records exact
commands, runtime and remote-check limits. Provider transport remains controlled
in this suite; no new live Central/client or combined current-main run.

IF-0 remains partial for shared-file acknowledgement; IF-1/IF-2 verified only in isolated library scope; IF-3 partial for actual field-client/product integration; IF-4A verified as isolated raw intake; IF-4B partial with a verified position service slice; IF-5 planned. No Android/KoboCollect/GIC validation, integrated Opsyn UI/API/worker/migration, production deployment, full application CI, restore/load proof or commits.

Other agent acknowledgement is unconfirmed. Next coordinate migration/backfill,
trusted policy/validator lifecycle and startup/secret-source/inbox registration,
native client delivery/prefill, and unattended authorized delegation/session lifecycle
against a stable combined baseline. Publication, intake, issuance, manual briefs
and bounded discovery/checkpoint recovery with finite authenticated jobs are implemented in isolation; shared
installation, frontend and live combined client pilot remain pending. IF-5 is
coordinated work. Runtime stop state is recorded in the handoff after verification.
See [handoff](HANDOFF.md), [ledger](implementation-ledger.md),
[coverage](verification-matrix.md) and notes through IF-4B.10. The main plan is not complete.
