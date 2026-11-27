# IF workstream handoff

Date: 14 November 2026 (Africa/Lagos). This is the independent infrastructure field-collection workstream, not the module-restructuring handoff.

## Read first

1. [Ledger](implementation-ledger.md), [verification matrix](verification-matrix.md), implementation notes IF-0 through IF-4B.26; 26 is copied into main (head if_collection_0003; the restructuring 0135 chains after it).
2. [Main requirements](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md), [complementary plan](../../plans/INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md).
3. [Skills](skill-manifest.md), [behavioral acceptance design](behavioural-test-plan.md), latest source checkout's module-restructuring handoff/ledger before integrating.

## Location and baseline

Branch: `feat/infra-field-collection`.
Worktree: `C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection`.
Base: `3bcafba9254b5d775ef232c75057883a439080a1`; baseline ends at migration 0118. Newer deployment/migration work exists in the main checkout and was not incorporated into this branch. Through IF-4B.9, disposable tests use ignored `.if-tools/lifecycle-source` (385 files, 0127). IF-4B.10 separately captures `.if-tools/lifecycle-0129-source` (389 files, 0129), preserving the older source/evidence. Both manifests explicitly record uncommitted provenance, not a committed combined baseline. Copied plan provenance is in `planning-snapshots.json`.

Planning documents here are frozen IF-0 snapshots. Current decisions/sequencing are also maintained in the main checkout's plans and execution index; read those before acting on an older unresolved choice in a snapshot. ODK Central/local pilot have already been selected and IF-4 is split into A (raw intake) and B (domain integration).

Use command-scoped `git -c safe.directory=C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection ...` for Git reads if the sandbox ownership warning occurs. Do not change global config. Worktree creation and local tool invocation required elevation; no commits or pushes.

## Current behavior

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

Previous IF-4B.13: per-operation approved-reference token resolution with rotation, failure denial and post-resolution connection recheck is verified in the isolated owned runtime.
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

Previous IF-4B.12: bounded, cancellable publication validation with admission/queue/input/output/Java heap limits is verified in the isolated owned runtime.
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

Previous IF-4B.11: explicit managed ASGI startup/readiness and bounded inbox-pool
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

Previous IF-4B.10: module-owned `if_collection_0001` candidate after 0129,
ten pinned SQL assets, tenant/form/user FKs, distinct narrow app/raw-inbox grants,
online refusal of unknown staging/legacy markers and empty-only removal. Read
[note](IF-4B.10-implementation-note.md) and
[migration contract](../../../backend/app/modules/field_collection/MIGRATIONS.md).
The new snapshot is `.if-tools/lifecycle-0129-source` (389 uncommitted source files);
the older 0127 snapshot (385 files) is preserved. New source is not a committed
combined integration baseline. No acknowledgement/shared graph/startup edit.

**69 focused + 7 migration + 10 affected API/PostGIS checks pass, zero skips;
Ruff passes**. Final DB `if_bridge_3f58d5139c89427f`, schema 130.197 seconds, API
558.870 seconds; 389 source hashes unchanged. Actor-FK negative fails as intended
then passes restored. Actual pinned validation runs in the publication API case;
Central transport is controlled. Initial count/path/grant/legacy-fixture errors
are preserved with the corrected fresh result. Owned PostGIS/Redis are stopped
after verification with volumes/data retained; Central remains stopped.

Reproduce with the migration Compose overlay in the note/pilot README. Do not
overwrite either snapshot or apply old ad hoc staged DDL in migration mode.
The candidate is not registered in the default/shared graph; the branch's committed
parent set still ends at 0118. Next coordinate approved parent lineage, ownership,
staging adoption/backfill if needed and actual graph/startup/secret registration.
Unattended authorization/scheduler, validator/policy lifecycle, device/UI, domain
mapping/IF-5 and operational release gates remain pending. No commits/merges/pushes.

### Earlier IF-4B.9 checkpoint

Latest IF-4B.9: finite current-authenticated jobs with separate committed leases,
job-last cancellation/expiry/replacement fences, bounded retries/exhaustion and
immutable events. Actual existing JWT/capturer capability is required on every
request; no stored login credentials, remembered staff identity or scheduler.
Job success means its finite discovery cycle ended; existing separate review
still controls deployment acceptance. Read [IF-4B.9 note](IF-4B.9-implementation-note.md)
and [job contract](../../../backend/app/modules/field_collection/JOBS.md).

**65 focused + 10 job/affected API/PostGIS checks pass, zero skips; Ruff passes.**
Generated DB `if_bridge_05af529cc7264e6b`, 565.285 seconds; all 385 frozen source
files unchanged. Eight new journeys cover races, rollback/retry, media, authority,
tenant/immutable metadata and expiry/budget. Two affected discovery/review cases
also pass. Provider transport is controlled; existing JWT/RBAC, restricted DB,
independent inbox and domain services execute. Disabling only the in-memory fence
causes the intended cancelled-step `200 != 409` failure (56.471 seconds); restored
case passes (75.300 seconds), zero skips. Owned inbox PostGIS/bridge Redis are
stopped after verification with data/volumes retained; Central remains stopped.

Reproduce with `-e IF_COLLECTION_JOBS=1`, then targeted `--job-red` and
`--job-restored` with the recorded generated DB. An unattended executor still needs
coordinated durable delegation/session revocation and startup ownership. The
frozen auth dependency does not inspect refresh-session families; do not infer
immediate access-token revocation from refresh-family revocation. Current staff
capability is rechecked after I/O. Shared installation/current baseline, validator/
policy lifecycle, native device/UI and production recovery/load remain pending.

### Earlier IF-4B.8 checkpoint

IF-4B.8: assigned, bounded OData discovery with saved immutable pages,
one intake per request, append-only attempts and atomic checkpoint completion.
Fixed collector-filtered endpoint, five-row/256 KiB pages and strictly reduced
opaque continuations; no arbitrary caller URL/filter/cursor. Current evidence
readiness is rechecked, so a later conflict pauses an earlier ready candidate;
new revisions can recover it. Raw commit survives failed linking/checkpoint;
EOF resets for a later requested full pass. No remote acknowledgement, automatic
forward/review or field-to-inventory write. Completion is historical evidence,
not a latest-source-state or deployment-completion guarantee.

**63 focused + 14 discovery/affected HTTP/PostGIS checks pass, zero skips; final
Ruff passes**. DB `if_bridge_0d3d60198e9a40a8`, 1419.722 seconds; all 385 frozen
source files unchanged. Eleven new journeys plus delivery/intake/review regressions
use actual JWT/RBAC, restricted PostGIS and existing domain services. Provider
transport is controlled; actual provider-time database locks are inspected.
[IF-4B.8 note](IF-4B.8-implementation-note.md) records proof and remaining limits.
Reproduce with `-e IF_COLLECTION_DISCOVERY=1` and the existing frozen snapshot.
Targeted old-count negative proof fails at `1 != 0`, then the restored case passes
in that same generated DB with new fixture identities. Owned Redis/PostGIS are
stopped after verification with volumes/data retained; Central remains stopped.

Next: coordinated installation/current-baseline verification and unattended job
delegation/session scope, lifecycle, bounded backoff and operational error queue.
Services are worker-callable but require a real authorized assigned principal;
no scheduler or ambient service identity is registered. Native client/device/UI,
policy/validator lifecycle and shared migration/startup remain coordinated work.
Main's 0128/0129 changes are outside the frozen 0127 test baseline.

### Earlier IF-4B.7 checkpoint

IF-4B.7: audited manual-entry assignment briefs only for the assigned
capturer. Packets contain exact form/version/digest, work UUID and box code;
no GPS/evidence, tokens or customer lists. Exact open Central form, active App
User and explicit `app-user` form grant are required, followed by current local
authority/package/mapping/target rechecks. Every retry rechecks current authority.
Immutable tenant/key audit, concurrent reuse and failed-write rollback are verified.

**57 focused checks + 11 manual-delivery/affected HTTP/PostGIS tests pass, zero
skips; final Ruff passes**. DB `if_bridge_1c7ad220797746cd`, 839.648 seconds; all
385 frozen source files unchanged. Eight new cases plus real-validator publication,
concurrent intake and generic/wrapper review are included. Source transport and
manual entry are simulated; native prefill/import, UI and device receipt are not
claimed. Provider role path was checked against pinned official source and prior
live pilot. [IF-4B.7 note](IF-4B.7-implementation-note.md) owns detailed evidence.
Reproduce with `-e IF_COLLECTION_DELIVERY=1`, using IF-4B.6 Linux Java prerequisites.

At that checkpoint, next was authorized discovery/worker/checkpoint recovery. Native
client delivery/version pilot, provisioning UI and shared migration/startup stay
coordinated work. Main's 0128/0129 work is outside the frozen 0127 test baseline.

### Earlier IF-4B.6 checkpoint

Latest IF-4B.6: authenticated prepare/publish/status with trusted export policy,
actual pinned ODK validation, immutable durable intent, exact Central reconciliation
and atomic local mapping/artifact/confirmation. Publisher needs `forms.admin`
plus preparer assignment or `settings.admin` for publish/status. PREPARED remains
recoverable after remote success followed by local failure or lost response;
connection disable/account revocation refuses local confirmation without claiming
remote rollback. Retry reconciles the same remote form rather than recreating it.
Confirmed replay is historical metadata, not a fresh remote-state guarantee.

**52 focused checks + 12 publication/affected HTTP/PostGIS tests pass, zero skips;
final Ruff passes**. DB `if_bridge_4830cdb309ac430d`, 595.553 seconds; all 385
frozen source files unchanged. The initial append-only-table row-lock privilege
error was diagnosed and fixed with a tenant/job advisory serializer; grants were
not widened. Read [IF-4B.6 note](IF-4B.6-implementation-note.md) and evidence.
Reproduce with `-e IF_COLLECTION_PUBLICATION=1`; Linux Java prerequisites are in
the pilot README and `.if-tools/linux-validator` (ignored, no app dependency edit).

Next: client work-reference delivery/prefill and authorized discovery/checkpoint
recovery; coordinate policy/validator lifecycle and shared startup/migration
installation against a stable current baseline. Operator policies are not yet a
frontend administration feature. No actual device or new live Central run.

### Earlier IF-4B.5 checkpoint

IF-1/IF-2 compile and validate immutable XForms; IF-3 has real Central/OpenRosa protocol evidence; IF-4A retains source bytes. IF-4B.1–4 add position dispatch/review guard, connection API, exact-artifact assigned intake and safe pending status. IF-4B.5 adds authenticated, atomic, retry-safe issuance/reference binding/audit against an existing exact publication. Latest checks: **49 focused tests + 13 issuance/affected HTTP/PostGIS checks, zero skips; final lint passed**. Earlier suites/live-provider legs remain separate evidence. Shared schemas/startup remain uninstalled; publication/client delivery, discovery/authorized worker/checkpoints, UI and actual device pilot remain pending.

Latest behavioral DB: `if_bridge_19d41f1680a64dff`, 13 passes in 570.481 seconds;
all 385 frozen source files unchanged. Read [IF-4B.5 note](IF-4B.5-implementation-note.md)
for the retained closed-fixture error and corrected fresh full run. Reproduce
with `-e IF_COLLECTION_ISSUANCE=1` in the existing disposable bridge command.
Issuer needs current `deployment.update` and project ownership or `settings.admin`;
existing capturer/reviewer assignment still controls reads and receipt operations.
Same-key authorized replay returns original work without provider I/O or base
refresh. New issuance requires an active connection/open package/current exact
remote form and collector; binding and audit are atomic with assignment.

Main's latest handoff is 4.2 complete (0128), 4.3 next (0129), with DC-38/39.
Those changes are outside the frozen 0127 test source. Reconcile current code,
owner acknowledgement, migration graph and combined regression gates before
installation. Next independent work is authenticated publication against trusted
export policy/validator, client reference delivery and authorized discovery.

User selected ODK Central and authorized a disposable local pilot. It was provisioned using pinned official backend source, its own PostgreSQL and Caddy TLS on loopback 8443; reproduction is in [pilot README](pilot/README.md). Publication/readback/replay, scoped project access, collector assignments, locally queued instance/media uploads, deduplication, persisted answers/media hashes and revocation all passed. Evidence: [real pilot results](evidence/IF-3/central-api-pilot.json). The protocol client is Python, not Android/KoboCollect. No ownership acknowledgement from other agent. Continue independent work only; no modifications to shared deployment/design/network/workflow/routes/migrations.

## Reproduce

After IF-4B.7 verification, owned bridge Redis/inbox PostGIS are stopped and
inspected as exited; volumes/evidence remain. Test container removed by `--rm`.
Shared services and the earlier stopped Central pilot were not started or migrated.

After IF-4B.6, owned bridge Redis/inbox PostGIS are stopped successfully, volumes
retained. The one-off test container was removed. Other workstreams' services
and the earlier Central pilot were not started/restarted/migrated.

After IF-4B.5 verification, only the owned bridge Redis and inbox PostGIS services
were stopped successfully; volumes/evidence remain. The one-off test container
was automatically removed. No shared services were restarted or migrated.

See IF-2 note for exact runner/lint commands. Tools are isolated in ignored `.if-tools/python`: pyxform 4.5.0, ODK Validate 1.20.0, jdk4py 25.0.2.1, Ruff 0.17.4. Validator SHA-256 is pinned in the note and runner command. Verify tool access rather than assume it; run validator with elevation if installed files are inaccessible to sandbox. Only owned Central/inbox/bridge test services were started; their runtimes are stopped after verification with volumes preserved. No shared Opsyn DB was migrated or service restarted.

Evidence summary is generated by `verify_field_collection.py`; it runs the focused field_collection unit suite, real validator cases and an in-memory semantic mutation/restoration check. Tests are stdlib unittest to avoid app-wide pytest conftest DB bootstrapping. The separate IF-4B harness uses actual services and Python 3.12.16; production runtime/full application CI/browser/recovery/load gates remain unverified.

IF-4A adds `pilot/verify_inbox.py --live-central`: creates a fresh generated database in `opsyn-if-inbox-test` on loopback 55438, applies only the staged package schema there, grants a restricted non-BYPASSRLS role and verifies actual transaction/tenant behavior. It briefly disables/restores RLS only in that generated test database as a negative proof. No global Alembic revision was allocated or application schema installed. Test credentials stay in ignored `.if-tools/inbox-test`; runtimes are stopped with volumes retained. [IF-4A note](IF-4A-implementation-note.md) has exact commands and evidence.

## Next

Read the [managed startup note](IF-4B.11-implementation-note.md) and host contract first.
Next is coordinated integration after owner agreement and a stable combined
baseline. Read [migration note](IF-4B.10-implementation-note.md), earlier notes
and [migration contract](../../../backend/app/modules/field_collection/MIGRATIONS.md).
Configuration, publication, issuance, manual briefs, assigned intake, bounded
discovery/checkpoint recovery, finite authenticated retry jobs and explicit
forward/review are staged and tested. The namespaced migration candidate, tenant
actor FKs, narrow distinct roles and empty-only removal are verified against 0129.
Coordinate shared graph/parent lineage, any existing staging adoption/backfill,
host secret/validator binding and shared registration of the verified managed lifecycle; do not apply staged SQL directly
to Opsyn. Unattended discovery still needs verified durable delegation/session
revocation, scheduler lifecycle and operational reconciliation/alerts around the
existing finite jobs and retry bounds. Resolve late-version/reference reconciliation policy
and perform a live combined client pilot. IF-5 needs coordinated project/workflow/
UI ownership. RECEIVED means retained bytes, not approval or project completion.

IF-4B reproduction: start the inbox database, then `docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml run --rm tests`. Reuse the recorded ignored lifecycle snapshot. A live main mount was invalidated by concurrent source edits; do not substitute it and claim stable evidence. The final snapshot's 385 files matched before/after, and each test run creates a fresh generated database. Existing Opsyn services/databases were untouched. See [pilot commands](pilot/README.md) for prerequisites and stop/resume commands.

IF-4B.2 reproduction adds `-e IF_REVIEW_GUARD=1` before `tests` in that command.
It installs the candidate constraint only in a fresh generated DB, proves an
intended disabled-trigger failure, restores it and runs all 23 checks. Final
evidence is under `evidence/IF-4B.2/`. Critical locking rule: the existing package
service locks **design first**. Forward/review must do so before receipt or
submission locks. The missing design lock caused a real deadlock in the initial
23-case run; its red log and diagnosis are retained, and the corrected run passes.
Do not add a work-item lock inside the trigger after the asset lock. Keep app-role
links/assignment provenance immutable and review existing `if:` IDs before
reserving that source marker during integration. Runtimes are stopped with data retained.

IF-4B.3 reproduction uses `-e IF_COLLECTION_API=1`. It installs candidate connection
tables/FKs and the guard only in a generated DB, then executes eight new API
journeys plus four affected lock/rollback/stale checks. Evidence is under
`evidence/IF-4B.3/`; the successful run is `if_bridge_0e2158944e4847e1` (12 passes,
489.002 seconds). The first bootstrap was interrupted by a disposable DB backend
exit/recovery; no tests ran then, and its underlying cause remains undetermined.
A fresh run passed without resource-setting changes. Five metadata indexes were
applied/inspected after functional checks; a restricted-role query plan is saved,
with no scale claim. The 385-file source snapshot stayed unchanged. New current
main chunk 4.1 progress reporting is outside that snapshot; reread main's handoff
(4.2 next at last inspection) before integration.

Connection transfer controls differ from evidence review: disabling transfer
blocks forwarding and is rechecked after provider I/O under a share lock after
the design lock. Existing assigned review of retained evidence remains possible.
The API has no arbitrary URL/token/actor/project inputs and refuses use when its
connection schema or enabled review guard is absent. Profiles/secret loading are
trusted operator inputs; no credential-management or configuration UI is added.

IF-4B.4 reproduction uses `-e IF_COLLECTION_INTAKE=1` with the same harness. It
installs exact-artifact/binding/receipt-association candidate tables in a fresh
generated DB and executes nine new intake plus four affected regression checks.
Final run: `if_bridge_7dda4553c94c4566`, 13 passes, 465.878 seconds; source files
unchanged. Runtime image/library identities are saved in `evidence/IF-4B.4/`.
The first batch's legacy fixture missed the intake connection-registration flag;
its FK setup error is retained separately and the corrected full batch passes.

Intake requires an explicit published required text field with the work UUID;
box code/collector alone cannot select a project. Exact artifact bytes are stored
at controlled publication registration and never rebuilt from mutable names.
The restricted inbox commits raw evidence before the request transaction links
it to work; failed linking gives no successful result, and retry recovers the
canonical receipt. Source transport is controlled in these HTTP tests. No remote
watermark, automatic poller or client-device evidence is claimed. Preserve the
design-first lock order and current-authority checks after provider I/O. Captured
pending status exposes no raw answers/XML/media. Owned runtimes are stopped with
volumes retained after verification.

Real pilot uncovered a Central-specific maximum 64-character form ID. Original 71-character ID was rejected with 400.13 despite ODK parser acceptance; the regression failed before correction. Shared identity helper now produces 58-character full-SHA-256 Base32 IDs. Read IF-3 note before changing identity/version behavior; do not bypass existing-form conflicts.

After every chunk/correction update its implementation note, ledger, matrix and this handoff. Do not label the entire main plan complete from the local tests.
