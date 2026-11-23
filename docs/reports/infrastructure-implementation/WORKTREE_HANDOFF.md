# Independent infrastructure workstream — execution index

Date: 14 November 2026 (Africa/Lagos).

This is a navigation/coordination record in the main checkout. The isolated worktree remains canonical. Under the confirmed shared-file handover, IF-4B.14 copies the owned collection module/tests to main and edits five shared integration files, preserving unrelated restructuring work. Dependency locks and the module-restructuring handoff are unchanged.

- Branch: `feat/infra-field-collection`.
- Worktree: `C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection`.
- Base: `3bcafba9254b5d775ef232c75057883a439080a1`.
- Scope: `backend/app/modules/field_collection/`, field_collection-named tests/fixtures and this workstream's report namespace.
- User authorized continuous implementation, chose ODK Central and authorized a disposable local pilot. On 13 November the user explicitly confirmed **"Shared files have been handed over."** Shared integration is verified in IF-4B.14, preserving existing uncommitted restructuring changes; production rollout is separate.

## Implementation notes and verification

23 November 2026: main incorporates the worktree's readiness compatibility through 0142.
The unconfigured development host now returns setup guidance on all six collection pages.
See the canonical worktree's field-collection-host-integration-repair.md for evidence and
the remaining operator setup.

16 November 2026 takeover (updated 18 November): a new session continues this
workstream in the worktree only. IF-4B.24 retargeted to main's 0134 and verified
in disposable scope: 0130->0134 cycle, readiness negative and the fixed
review-guard probe pass; the final fresh-clone 28-case run had 27 passes and one
sanitized startup error under host contention, and that case passed 3/3 alone.
Details in the worktree's IF-4B.24-implementation-note.md. IF-4B.25A (read-only collector directory, plus the U31 paging
fix) is verified in the worktree at 0134 (11/11 DB journeys, negative control). On 18 November, with the user's approval and
after the restructuring session's tenant sweep passed 4/4, four files were copied into
`backend/app/modules/field_collection/`: assignment_options.py, central.py, router.py,
collector_choices.py (hashes in the worktree's IF-4B.25A note). On 18 November, also user-approved,
IF-4B.25B copied three frontend files into `frontend/src/features/field-collection/`:
collection.assignments.api.ts, CollectionAssignmentsPage.tsx and its test (hashes in the
worktree's IF-4B.25B note). Also on 18 November, user-approved, IF-4B.26 copied collector
form-access provisioning: 7 backend files including migration `if_collection_0003` (after 0134;
the restructuring 0135 chains after it) and the same 3 frontend files (hashes in the worktree's
IF-4B.26 note). Message the
restructuring session before any further copy.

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
[Note](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/docs/reports/infrastructure-implementation/IF-4B.14-implementation-note.md),
[host contract](C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main/backend/app/modules/field_collection/HOST.md),
[combined CI](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/docs/reports/infrastructure-implementation/evidence/IF-4B.14/combined-ci-counts.json),
[preservation](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/docs/reports/infrastructure-implementation/evidence/IF-4B.14/preservation.json).
The 1,166-file baseline preserves unrelated restructuring files; only five
explicit shared source paths and owned additions changed. Frozen v0001 assets
and older source captures remain unchanged. Default graph head is
`if_collection_0002`; no development DB migration, production rollout or commit.
Field native suites live under main's `backend/contract_tests/field_collection/`
and run separately from ordinary pytest with real restricted-role PostGIS.
Next: IF-4B.15 disposable restore rehearsal, then remaining independent packages;
continue automatically without routine phase confirmation.

Previous IF-4B.13: per-operation approved-reference token resolution with rotation, failure denial and post-resolution connection recheck is verified in the isolated owned runtime.
**88 focused + 8 API/PostGIS checks pass, zero skips;
Ruff passes**, plus the intended credentials negative/restored proof. Actual pinned
Java validation runs in publication. Source-provider transport is controlled.
[Implementation note](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/docs/reports/infrastructure-implementation/IF-4B.13-implementation-note.md),
[contract](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/backend/app/modules/field_collection/CREDENTIALS.md) and
[scope/database](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/docs/reports/infrastructure-implementation/evidence/IF-4B.13/summary.json) record exact results.
The 389-file 0129 snapshot, older 385-file snapshot and immutable v0001 assets
remain unchanged. Shared installation, production binding/OS isolation,
unattended authorization, client/UI and IF-5 remain open. No commits or deployment.
Owned test services are stopped with data retained at this checkpoint.
Continuous execution proceeds to the next independent slice after this note.

Previous IF-4B.12: bounded, cancellable publication validation with admission/queue/input/output/Java heap limits is verified in the isolated owned runtime.
**82 focused + 7 API/PostGIS checks pass, zero skips;
Ruff passes**, plus the intended resources negative/restored proof. Actual pinned
Java validation runs in publication. Source-provider transport is controlled.
[Implementation note](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/docs/reports/infrastructure-implementation/IF-4B.12-implementation-note.md),
[contract](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/backend/app/modules/field_collection/VALIDATION.md) and
[scope/database](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/docs/reports/infrastructure-implementation/evidence/IF-4B.12/summary.json) record exact results.
The 389-file 0129 snapshot, older 385-file snapshot and immutable v0001 assets
remain unchanged. Shared installation, production binding/OS isolation,
unattended authorization, client/UI and IF-5 remain open. No commits or deployment.
Owned test services are stopped with data retained at this checkpoint.
Continuous execution proceeds to the next independent slice after this note.

Previous IF-4B.11: explicit managed ASGI startup/readiness and bounded inbox-pool
ownership are verified in the isolated app. Trusted references supply approved
profiles/secrets; actual sessions must match the exact migration/RLS/policy/FK/
guard/grant/database contract before routes become available. Cancellation,
failed startup, restart and shutdown release owned resources; host resources and
errors retain their ownership/identity. **74 focused + 11 ASGI/API/PostGIS checks
pass, zero skips; Ruff passes**, plus the intended policy-negative/restored proof.
Publication executes the real pinned validator. The same 389-file 0129 snapshot,
older 385-file snapshot and immutable v0001 migration/assets remain unchanged.
[Implementation note](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/docs/reports/infrastructure-implementation/IF-4B.11-implementation-note.md) and
[startup contract](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/backend/app/modules/field_collection/STARTUP.md)
record exact scope. No shared graph/startup registration, production secret source,
unattended identity, browser/device or fresh live Central result is claimed.
Migration round trips remain separate IF-4B.10 evidence. Owned test services are
stopped with data retained; no commits, merges or pushes.

Previous IF-4B.10: module-owned `if_collection_0001` Alembic candidate after 0129,
pinned SQL assets, tenant-user integrity and distinct app/inbox grants. **69
focused + 7 migration + 10 affected API/PostGIS checks pass, zero skips; Ruff
passes**. Empty round-trip, rollback/refusal and actor-FK negative/restored proof
pass; actual validator runs in publication. A separate 389-file uncommitted 0129
snapshot stays unchanged and preserves older 0127 evidence. No shared graph/router/
dev-stack change or numeric revision reservation. The linked note records initial
config/grant/fixture failures and final results (`if_bridge_3f58d5139c89427f`).
Owned runtimes are stopped after verification with data retained. Shared ownership,
committed combined baseline, startup/graph registration, legacy adoption/backfill,
unattended worker and device/UI remain pending. No commits, merges or pushes.

Previous IF-4B.9: **65 focused + 10 job/affected HTTP/PostGIS checks pass, zero
skips; Ruff passes**. Finite current-authenticated discovery jobs add separate
committed leases, cancellation/expiry/replacement fencing, bounded retries and
immutable events. Raw evidence survives failed local progress; current capability
revocation during I/O denies commit. All 385 frozen source files match. The targeted
disabled-fence negative fails at the intended cancelled-step `200 != 409` assertion
and the restored case passes. Owned test services are stopped with data retained.
See the IF-4B.9 note for exact proof/runtime. No unattended
identity, shared scheduler/installation, browser/device or current-main combined
proof is claimed; existing access-token/session policy is inherited. No commits.

Previous IF-4B.8 (12 November): bounded assigned discovery and checkpoint recovery
are verified in isolation. **63 focused + 14 discovery/affected HTTP/PostGIS
checks pass, zero skips; final Ruff passes**. Immutable pages precede capture,
each request processes at most one candidate, current evidence readiness blocks
later conflicts, and completion/checkpoint commit together. Raw evidence survives
local failure; retries reuse saved pages and EOF allows a later full rescan.
All 385 frozen source files match; real JWT/RBAC/restricted PostGIS/domain services
execute with controlled provider transport. Exact source OData contract was
checked against pinned official source. No unattended scheduler, shared app
installation, native device delivery or combined current-main proof is claimed.
The old-readiness negative check fails at the intended `1 != 0` assertion and the
restored implementation passes. Owned test services are stopped with data retained.
See the IF-4B.8 note below for exact evidence and remaining delegation/job lifecycle,
backoff/error queue, policy/validator and shared migration/startup work. No commits.

Previous IF-4B.7 (12 November): audited manual assignment briefs are verified in
isolation. **57 focused checks + 11 delivery/affected HTTP/PostGIS tests pass,
zero skips; final Ruff passes**. Only the assigned capturer can obtain exact
form/work-reference/box values after current source/local checks; no GPS/evidence
or credentials are prefilled/exported. Retries reuse one immutable audit record
but still require current authority. Eight new cases plus publication/intake/
review regressions pass; all 385 frozen source files match. This is simulated
manual entry and controlled provider transport, not native Android prefill or
device receipt. The actual `app-user` grant path is verified against pinned
provider source and prior pilot. See the linked IF-4B.7 note for exact runtime,
scope and remaining shared/current-main/client/worker integration. No commits.

Previous IF-4B.6 (12 November): authenticated form publication/recovery is verified
in isolation. **52 focused checks + 12 publication/affected HTTP/PostGIS tests
pass, zero skips; final Ruff passes**. The API/DB suite executes real pinned ODK
validation; Central transport is controlled. Durable PREPARED intent precedes
remote I/O, and local mapping/artifact/confirmation commit together. Lost remote
responses/local failures recover by exact readback without another remote create.
Current publisher/assignment, policy/source/validator identity, tenant isolation
and immutable grants are checked. A real row-lock privilege error was diagnosed
and fixed with an advisory serializer; its red evidence is retained. All 385
frozen 0127 source files match before/after. See the linked IF-4B.6 note for exact
runtime/results and pending current-main installation, policy administration,
client delivery/discovery/worker and live device gates. No shared lifecycle edits
or commits. Earlier checkpoint results below remain historical, not summed.

Previous IF-4B.5 (12 November): authenticated issuance is verified in isolation:
**49 focused tests + 13 issuance/affected HTTP/PostGIS checks pass, zero skips;
final Ruff passes**. Issuers require current deployment capability and project
ownership/admin authority; capturer and reviewer remain separately assigned.
Exact published form/collector checks precede local locks; assignment, reference
binding and audit commit atomically. Retry keys reuse one historical assignment.
The initial closed-package fixture error is retained and the corrected fresh
full run passes; all 385 frozen source files match before/after. See the linked
IF-4B.5 note for runtime/evidence. This uses the frozen 0127 snapshot, not main's
latest 4.2/0128 or planned 4.3/0129 changes. Shared installation, authenticated
publication, client delivery, discovery/worker/checkpoints and actual devices
remain pending. No shared lifecycle edits or commits.

- [Current progress report and verified limits](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/docs/reports/infrastructure-implementation/progress-report.md)
- [Live workstream handoff](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/docs/reports/infrastructure-implementation/HANDOFF.md)
- [Implementation ledger](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/docs/reports/infrastructure-implementation/implementation-ledger.md)
- [IF-0 bootstrap note](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/docs/reports/infrastructure-implementation/IF-0-implementation-note.md)
- [IF-1 compiler note](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/docs/reports/infrastructure-implementation/IF-1-implementation-note.md)
- [IF-2 artifact/validation note](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/docs/reports/infrastructure-implementation/IF-2-implementation-note.md)
- [IF-3 Central adapter/pilot note](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/docs/reports/infrastructure-implementation/IF-3-implementation-note.md)
- [IF-4A durable evidence inbox note](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/docs/reports/infrastructure-implementation/IF-4A-implementation-note.md)
- [IF-4B position bridge implementation and verification](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/docs/reports/infrastructure-implementation/IF-4B-implementation-note.md)
- [IF-4B.2 generic review boundary and regression evidence](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/docs/reports/infrastructure-implementation/IF-4B.2-implementation-note.md)
- [IF-4B.3 connection configuration and collection API](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/docs/reports/infrastructure-implementation/IF-4B.3-implementation-note.md)
- [IF-4B.4 assigned source intake and pending status](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/docs/reports/infrastructure-implementation/IF-4B.4-implementation-note.md)
- [IF-4B.5 authenticated work-item issuance](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/docs/reports/infrastructure-implementation/IF-4B.5-implementation-note.md)
- [IF-4B.6 authenticated form publication and recovery](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/docs/reports/infrastructure-implementation/IF-4B.6-implementation-note.md)
- [IF-4B.7 audited manual assignment briefs](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/docs/reports/infrastructure-implementation/IF-4B.7-implementation-note.md)
- [IF-4B.8 bounded discovery and checkpoint recovery](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/docs/reports/infrastructure-implementation/IF-4B.8-implementation-note.md)
- [IF-4B.9 authenticated discovery jobs and retry lifecycle](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/docs/reports/infrastructure-implementation/IF-4B.9-implementation-note.md)
- [IF-4B.10 versioned migration candidate and 0129 verification](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/docs/reports/infrastructure-implementation/IF-4B.10-implementation-note.md)
- [Skill task assignments](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/docs/reports/infrastructure-implementation/skill-manifest.md)
- [Behavioral test design for all phases](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/docs/reports/infrastructure-implementation/behavioural-test-plan.md)
- [Main-plan verification matrix](C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/docs/reports/infrastructure-implementation/verification-matrix.md)

These absolute local links are for the current shared workstation. On integration, convert them to repository-relative report links. The live notes, not this index, own test outcomes and remaining limitations. No commits or pushes have been made.

IF-4B first position slice is verified at service/DB level: 37 focused tests and 13 actual lifecycle/PostGIS scenarios pass, plus the real Central active/revoked collector pilot. Testing uses a frozen, hash-checked snapshot of uncommitted main source. No shared application route, worker or migration is registered. All acceptance entry points still need coordinated receipt guards before product exposure; read the linked note for evidence and remaining work.

IF-4B.2 extends verification to **39 focused tests and 23 lifecycle/HTTP/PostGIS
checks**, zero skips, with an intentional guard-disable/restore proof. A real
concurrent-review deadlock was detected and corrected by following the existing
design-first lock order. The owned staged constraint/error hook protects generic
review in the isolated test app/DB; it is **not installed in the shared app**.
Next: coordinated migration/startup installation, authenticated collection
configuration/capture routes and workers against a stable combined baseline.

IF-4B.3 implements the staged configuration/assigned-status/retained-receipt
forward/review API. **43 focused tests and 12 current API/affected checks pass**,
zero skips; the earlier 23-case result remains separate evidence. Deactivation
during provider I/O blocks dispatch, assigned review of retained evidence remains
available, and request bodies cannot select credentials/origins/projects/actors.
Five metadata/FK indexes were applied and inspected in the generated DB after
functional checks, without a scale claim. The shared app remains unchanged:
coordinated migration/backfill, secret-source/startup registration, authenticated
work-item issuance and actual intake/worker/checkpoint recovery are next. Main's
other workstream is at 4.1 complete / 4.2 next at last inspection; its files were
not edited. See the new note for the recovered bootstrap interruption and scope.

IF-4B.4 adds on-demand known-ID intake, exact stored artifacts and required
work-reference binding for reused forms. **47 focused tests and 13 current
intake/affected checks pass**, zero skips; the initial legacy fixture flag error
is retained separately and the corrected batch passes. Pending/conflicted status,
cross-work refusal and recovery after raw commit but failed linking are verified.
Source transport is controlled in these HTTP tests; earlier live-provider legs
remain separate evidence. Shared schemas/API/startup remain uninstalled.
Next: coordinated migration/backfill/secret/inbox wiring, authenticated issuance/
publication, and automatic discovery with an authorized worker/checkpoint policy.
