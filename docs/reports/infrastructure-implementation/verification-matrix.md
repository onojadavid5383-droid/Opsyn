# Main-plan requirement verification

See [requirement definitions](../../plans/INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md#5-requirement-to-verification-matrix) and [behavioral journeys](behavioural-test-plan.md). This matrix does not check off main-plan product acceptance from isolated library tests.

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

Previous IF-4B.5: **49 focused tests + 13 issuance/affected HTTP/PostGIS checks
pass, zero skips**. [Note](IF-4B.5-implementation-note.md),
[log](evidence/IF-4B.5/tests.txt), [counts](evidence/IF-4B.5/test-counts.json),
[source/scope](evidence/IF-4B.5/summary.json),
[focused/ODK result](evidence/IF-4B.5/focused-summary.json).
Nine new issuance journeys and four affected regressions use the frozen 0127
source, not current main's 0128/0129 work. The initial closed-state fixture error
is retained separately; the corrected fresh batch passes. Earlier suites are
separate evidence, not summed. Provider transport is controlled here.

Previous IF-4B.6: **52 focused tests + 12 publication/affected HTTP/PostGIS checks
pass, zero skips**. [Note](IF-4B.6-implementation-note.md),
[log](evidence/IF-4B.6/tests.txt), [counts](evidence/IF-4B.6/test-counts.json),
[source/scope](evidence/IF-4B.6/summary.json),
[actual Java/JAR runtime](evidence/IF-4B.6/runtime.json).
Nine new publication journeys execute the real pinned validator in the API/DB
suite; three affected issuance/intake/review concurrency cases also pass. Central
transport is controlled. A real restricted-role row-lock privilege error was
diagnosed, corrected with an advisory serializer and retained separately before
the fresh passing full batch. No wider/mobile/current-main integration claim.

Previous IF-4B.7: **57 focused tests + 11 manual-delivery/affected HTTP/PostGIS
checks pass, zero skips**. [Note](IF-4B.7-implementation-note.md),
[log](evidence/IF-4B.7/tests.txt), [counts](evidence/IF-4B.7/test-counts.json),
[source/scope](evidence/IF-4B.7/summary.json),
[provider role](evidence/IF-4B.7/provider-role-contract.json).
Eight new brief journeys and three affected publication/intake/review cases
passed. Source transport and manual entry are simulated; native prefill/device
delivery is not claimed. Current authority is required even on brief replay.

Previous IF-4B.8: **63 focused tests + 14 discovery/affected HTTP/PostGIS checks
pass, zero skips**. [Note](IF-4B.8-implementation-note.md),
[log](evidence/IF-4B.8/tests.txt), [counts](evidence/IF-4B.8/test-counts.json),
[source/scope](evidence/IF-4B.8/summary.json),
[provider contract](evidence/IF-4B.8/provider-discovery-contract.json).
Eleven new journeys and three affected delivery/intake/review regressions passed
in 1419.722 seconds; all 385 frozen source files match. Current conflicted
evidence blocks pending progress even after an earlier ready attempt. Provider
transport is controlled; actual JWT/RBAC, restricted PostGIS and domain services
execute. No unattended worker, current-main installation or device claim.

The [targeted old-readiness negative](evidence/IF-4B.8/discovery-red.txt) fails at
the intended `1 != 0` assertion; the
[restored case](evidence/IF-4B.8/discovery-restored.txt) passes. Only an in-memory
function is patched, using fresh synthetic identities in the generated DB.

Previous IF-4B.9: **65 focused tests + 10 job/affected HTTP/PostGIS checks pass,
zero skips**. [Note](IF-4B.9-implementation-note.md),
[log](evidence/IF-4B.9/tests.txt), [counts](evidence/IF-4B.9/test-counts.json),
[source/scope](evidence/IF-4B.9/summary.json), [runtime](evidence/IF-4B.9/runtime.json).
Eight new job journeys plus discovery rollback and generic review concurrency
passed in 565.285 seconds; all 385 frozen source files match. Current JWT/RBAC,
restricted PostGIS and existing services execute; provider transport is controlled.
Separate committed claims, cancellation/expiry/replacement fencing, retry bounds,
media recovery, current authority and atomic event/checkpoint rollback are tested.
Targeted in-memory fence negative/restored proof is recorded separately in the
note. This does not install unattended identity, scheduler, shared app or device UI.

The [disabled-fence negative](evidence/IF-4B.9/job-red.txt) fails at the intended
cancelled-step `200 != 409` assertion; the
[restored case](evidence/IF-4B.9/job-restored.txt) passes. Only the in-memory fence
is changed in the negative, with new synthetic identities in the generated DB.

Previous IF-4B.10: **69 focused + 7 migration + 10 affected API/PostGIS checks
pass, zero skips; Ruff passes**. [Note](IF-4B.10-implementation-note.md),
[schema checks](evidence/IF-4B.10/schema-tests.txt),
[API checks](evidence/IF-4B.10/tests.txt), [source/scope](evidence/IF-4B.10/summary.json),
[schema inspection](evidence/IF-4B.10/schema-inspection.json),
[runtime](evidence/IF-4B.10/runtime.json). Actual owned Alembic installation after
0129 replaces ad hoc DDL for this mode; 21 FORCE-RLS tables, 16 actor tenant FKs
and distinct restricted app/inbox roles are inspected. Empty round trips,
transaction rollback/refusal, current-authority/review/recovery and real-validator
publication pass; provider transport remains controlled. The new 389-file current
snapshot is unchanged and the older 385-file snapshot/evidence is retained.

The [actor-FK negative](evidence/IF-4B.10/actor-fk-red.txt) detects removal of one
owned FK; the [restored case](evidence/IF-4B.10/actor-fk-restored.txt) passes.
Initial config/grant/fixture failures are retained in the note. This is a
namespaced candidate and selected current-snapshot integration proof, not shared
registration, legacy staging adoption, full programme CI, browser/mobile or a
committed combined baseline.

| Requirement | Verified evidence | Coverage limit / next owner |
|---|---|---|
| IF-R1 collection | Real-validator prepare/publish → exact registration → issuance/reference binding → manual assignment brief → bounded saved-page discovery/intake → forward/separate review; earlier live Central/OpenRosa evidence | Partial: Central transport/manual entry controlled in current suite; native delivery/prefill/device journey, unattended worker and main installation pending |
| IF-R2 access | Existing role/department/assignment engine and guard; current staff/source authority; privileged-pool denial; namespaced migration with 16 tenant/user FKs, FORCE RLS, separate narrow application/inbox grants and actor-FK negative/restored proof; managed startup rejects actual-role, schema, policy, guard and ACL drift before enabling routes | Partial: isolated apps only; shared graph/startup, unattended delegation and UI/export integration pending |
| IF-R3 provenance | Immutable export policy/artifact/validator intent/confirmation; exact source identity; raw evidence; reference/work ownership; tenant FKs; actor-stamped issuance/binding/manual brief, saved discovery pages, attempts/completions and append-only job events | Partial: policy administration/lifecycle, production backfill, late-version policy, main installation and committed baseline pending |
| IF-R4 handover | Receipt alone changes no geometry; position acceptance delegates to existing review; stale/variation/installer gates hold and attachments do not replace optical tests | Position service acceptance verified only; project/street handover and operational publication remain with existing lifecycle/IF-5 |
| IF-R5 reconciliation | No customer/occupancy writes introduced | Deferred: service uniqueness, target revisions and box update acceptance need integration tests |
| IF-R6 monitoring | PCC/expansion and access journeys specified | Deferred to coordinated IF-5; no UI/map implementation |
| IF-R7 recovery/performance | Concurrent/replay/partial/conflict handling; publication reconciliation; retry-safe issuance/brief; raw-commit/link/checkpoint recovery; saved pages and current readiness; finite current-authenticated jobs with separate leases, cancellation/expiry fencing, bounded retry/exhaustion and immutable events; no provider I/O under mutation locks | Partial: request-driven job API only; unattended delegation/scheduler/session lifecycle, distributed remote rollback, production validator resource limits and disaster restore/throughput proof pending |
| IF-R8 delivery | Isolated worktree, notes/skill map/evidence; namespaced Alembic candidate and selected current-0129 service regression; separate preserved source snapshots and delta | Partial: acknowledged/committed combined baseline, shared graph/startup registration, full programme regression and actual client pilot pending |

Actual local evidence: [test log](evidence/IF-2/tests.txt), [summary](evidence/IF-2/summary.json), [validator](evidence/IF-2/odk-validation.json), [semantic red](evidence/IF-2/semantic-red.txt), [restored](evidence/IF-2/semantic-restored.txt), [real Central protocol pilot](evidence/IF-3/central-api-pilot.json). Tests use synthetic records. HTTP MockTransport checks are not server/client end-to-end results; the separately executed protocol pilot uses real Central/PostgreSQL/TLS, but is not an actual Android client or accepted Opsyn deployment journey.

IF-4B adds [13 real lifecycle/PostGIS journeys](evidence/IF-4B/tests.txt), [runtime/counts](evidence/IF-4B/test-counts.json), [unchanged frozen-source proof](evidence/IF-4B/summary.json) and [implementation limits](IF-4B-implementation-note.md). Source authority is mocked in the lifecycle suite and separately exercised against actual Central. These are service/DB acceptance tests, not product API/browser/mobile end-to-end coverage.

IF-4B.2 extends that suite to **23 passing lifecycle/HTTP/PostGIS checks**, zero
skips, with [final results](evidence/IF-4B.2/tests.txt),
[unchanged-source/guard summary](evidence/IF-4B.2/summary.json),
[intended disabled-guard failure](evidence/IF-4B.2/guard-red.txt),
[restored result](evidence/IF-4B.2/guard-restored.txt), and
[scope/diagnostics](IF-4B.2-implementation-note.md). HTTP uses the real existing
generic router/authentication/RBAC/audited services through ASGITransport and an
isolated request DB factory. It is not a socket/browser/mobile run or installation
in the shared app. That chunk's focused suite was 39 passing tests.

IF-4B.3: **43 focused tests and 12 collection API/affected regression checks pass**,
zero skips. Eight new API journeys plus four existing concurrency/rollback/stale
checks are [recorded](evidence/IF-4B.3/tests.txt), with
[runtime](evidence/IF-4B.3/test-counts.json),
[source/API scope](evidence/IF-4B.3/summary.json),
[index definitions/query plan](evidence/IF-4B.3/indexes.json), and
[limits/reproduction](IF-4B.3-implementation-note.md). This is a focused new run,
not a fresh 23-case run or a sum of overlapping checks. Provider transport is
mocked; JWT/RBAC/DB/domain services are actual. Shared installation remains pending.

IF-4B.4: **47 focused tests and 13 intake/affected checks pass**, zero skips,
with [log](evidence/IF-4B.4/tests.txt), [counts](evidence/IF-4B.4/test-counts.json),
[source/scope](evidence/IF-4B.4/summary.json), [runtime](evidence/IF-4B.4/runtime.json)
and [transaction/coverage limits](IF-4B.4-implementation-note.md). Nine new intake
journeys and four earlier regression cases are included. The controlled provider
transport exercises the existing bounded revision-pinned adapter, not a new live
Central or mobile run. Earlier suites are not summed or claimed as rerun.
