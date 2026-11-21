# Complementary infrastructure implementation plan

Date: 13 November 2026  
Status: Shared application code verified through IF-4B.14; operational/client integration and IF-5 pending  
Workstream: IF — Field collection and subsequent monitoring integration

Execution records: [worktree handover and implementation-note index](../reports/infrastructure-implementation/WORKTREE_HANDOFF.md). The user authorized implementation, phase-by-phase behavioral tests, selected ODK Central, and authorized a disposable local Central pilot. Follow the linked notes for verified progress; this plan does not claim all phases are implemented.

Current remaining work is consolidated in [section 11](#11-current-status-and-remaining-implementation). Earlier chunk descriptions record their original scope and dependencies; references there to work subsequently completed are historical. Use section 11 and the linked evidence when selecting the next task. After the document-only reconciliation, the user explicitly confirmed **Resume implementation**. IF-4B.10 verifies the owned migration candidate; IF-4B.11 verifies its managed startup/readiness/resource boundary against the preserved 0129 snapshot. IF-4B.14 integrates the shared factory/default graph/operator binding and verifies the combined backend. Environment rollout, applicable legacy adoption and the remaining packages stay open.

## 1. Authority, purpose and limits

The [main infrastructure implementation plan](INFRASTRUCTURE_IMPLEMENTATION_PLAN.md) owns product requirements, decisions, acceptance criteria and rollout policy. This document defines a complementary execution sequence, isolation rules and evidence requirements. It does not replace or claim completion of the main plan.

Use the [module restructuring review plan](Module_Restructuring_Review_Plan.md) for existing engineering lifecycle invariants and the [implementation agent prompt](Module_Restructuring_Implementation_Prompt.md) for the established chunk-based working pattern. Read the latest [handoff](../reports/module-restructuring/HANDOFF.md), [Codex handover](../reports/module-restructuring/CODEX_HANDOVER.md), [ledger](../reports/module-restructuring/implementation-ledger.md) and [decision reconciliation](../reports/module-restructuring/plan-reconciliation.md) before execution. Verify current source; older scheduling entries are historical.

The original parallel scope was IF-0 through IF-2. Isolated implementation has since advanced through IF-4B.14 under subsequent user authorization. Remaining shared changes require explicit integration coordination; further work must follow the user's current instruction. No additional agents, commits or deployment are authorized by this plan itself.

Every implementation chunk must end with a durable implementation note covering all work performed, including incidental fixes and unsuccessful verification. A chunk without its note and requirement-to-evidence mapping is incomplete.

Continuous execution direction (13 November 2026): once a phase passes its applicable behavioral verification and its implementation note is recorded, proceed directly to the next independent phase. Do not request routine phase-by-phase confirmation. Continue unaffected work while resolving dependencies; ask only for genuinely missing decisions or shared integration coordination. This does not authorize production release or overwrite another workstream's files.

## 2. Observed starting point and overlap

At the read-only review on 11 November 2026:

- The handoff records chunk 3.6 complete, with 3.7 next. The main working directory also contains a 0127 migration associated with 3.7 and reference-journey artifacts; these show activity, not verified completion.
- `main` is at `3bcafba`. Extensive later work is uncommitted or untracked. Another worktree exists for `fix/gap-remediation`. Recheck all of this at IF-0; it is not a permanent baseline.
- Form builder provides published `FormSchemaVersion.field_snapshot` values, field definitions, associations and permissions. Its snapshot contract is the proposed compiler input, subject to IF-0 verification.
- Deployment already provides field submission review, operation-ID deduplication, variation handling, evidence checks, acceptance and promotion. Extend these through an integration boundary rather than implementing a second acceptance engine.
- The restructuring ledger already schedules progressive quantities (4.1), partial handover/dependencies (4.4), offline collection (4.5), capacity (5.4) and legacy reconciliation (6.2). These require shared ownership decisions, not independent competing implementations.

## 3. Worktree and baseline procedure

The separate branch and worktree have been created; reuse them for this workstream:

| Item | Recorded value |
|---|---|
| Branch | `feat/infra-field-collection` |
| Worktree | `C:\Users\David\Desktop\Devop\gis\.worktrees\opsyn-infra-field-collection` |
| Report namespace | `docs/reports/infrastructure-implementation/` |
| Test Compose projects | `opsyn-if-inbox-test` and `opsyn-if-bridge-test`; separate Central pilot recorded in the execution notes |

For any replacement worktree, first verify the resolved destination is unused, inside the writable workspace and excluded from the parent checkout's status/search/build contexts. Check Git permissions for linked-worktree metadata. Record any required environment approval rather than claiming creation succeeded. The existing worktree does not need to be recreated.

Execution decision: the GIS writable root was used to avoid nesting beneath the main checkout and changing shared ignore/build files. Branch creation required approved Git-metadata escalation. Base commit and planning-document hashes are recorded in the workstream notes; no dirty source tree was copied.

Record branch, base commit, source-tree status, occupied migration revisions and baseline test environment. A worktree from `HEAD` does not include uncommitted or untracked source from the main checkout. Never stash, clean, reset, copy wholesale or commit another agent's work to manufacture a baseline.

Copy only the main and complementary planning documents into the new worktree as reviewed snapshots if absent/different at the chosen base. Record source paths, timestamps and SHA-256 hashes. Keep their relative locations intact. Record referenced documents missing from that base as baseline gaps; access the source checkout read-only for assessment. Do not present dirty source as committed provenance.

IF-1/IF-2 may proceed only if their inspected schema contract exists at the base and their tests run there. Otherwise select a stable integration commit with the owning agent/user. Dependent deployment integration waits for its required changes to be available in a stable shared baseline. Recheck divergence before each chunk.

Do not create commits, merge, rebase or push without the user's authorization. Integration may be provided as a reviewed diff if no commit operation is authorized.

## 4. File ownership and coordination

Proposed exclusive paths for this workstream:

```text
backend/app/modules/field_collection/
backend/tests/unit/test_field_collection_*.py
backend/tests/fixtures/field_collection/
docs/reports/infrastructure-implementation/
```

New integration/browser tests receive dedicated `field_collection` names after their scope is agreed. Existing shared test helpers remain owned by the current programme unless explicitly delegated.

Initially treat these as read-only dependencies: deployment, design, approval, network and FTTx modules; form-builder routers/models; project/workflow/RBAC services; application router registration; frontend navigation and engineering workspaces; dependency manifests/locks; existing migrations; shared Compose/CI configuration; and the module-restructuring ledger/handoffs.

IF-1/IF-2 introduce no database migration, route registration, shared dependency edit or frontend edit. Compiler code accepts an explicit versioned snapshot contract; it does not query mutable draft fields or mutate deployment records.

Before implementation, establish an ownership acknowledgement with the active agent through an available authorized channel or user-relayed message. Record actual receipt; a drafted note alone is not acknowledgement. If no channel is available, preserve the proposed boundary and report that coordination is unconfirmed. Do not independently start overlapping integration work.

Later shared edits require an explicit owner, agreed interface and narrow change list. Allocate migration IDs only after checking all active workstreams and the actual revision graph; do not assume 0127 or its successor is free. Do not modify the other agent's handoffs to report this workstream's progress.

## 5. Requirement-to-verification matrix

Each implementation note must reference these IDs, the linked main-plan sections and actual evidence. These IDs are tracking labels, not substitute requirements.

| ID | Main-plan requirement | Planned chunks | Required verification |
|---|---|---|---|
| IF-R1 | [§8.7 XForm collection](INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#87-realtime-and-field-synchronization) | IF-1–IF-4 | Snapshot → validated XForm → provider/client round trip → reviewed submission |
| IF-R2 | [§5.1 access model](INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#51-access-model) | IF-0, IF-3–IF-5 | Tenant, department, role, assignment, field and state denial checks; no unauthorized device export |
| IF-R3 | [§4.3 identity/time](INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#43-identity-and-time), [§8.1 configuration](INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#81-project-template-and-shared-record) | IF-1–IF-4 | Stable form/version identities, immutable provenance, delayed-version and revision tests |
| IF-R4 | [§8.3 handover](INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#83-departmental-pipeline-and-handover-engine), [§8.4 delivery](INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#84-delivery-phases) | IF-4–IF-5 | Receipt is not approval; evidence/exception/dependency gates remain effective |
| IF-R5 | [§6.4 reconciliation](INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#64-manual-customer-to-box-reconciliation), [§8.6 migration](INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#86-customer-migration-events-and-charts) | IF-4–IF-5 | Service uniqueness, unknown occupancy preservation, estimates versus actual targets and deduplicated progress |
| IF-R6 | [§8.5 maps](INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#85-polygon-only-map), [§8.8 acceptance](INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#88-phase-3-acceptance) | IF-5 | Portfolio filtering, polygon-only monitoring, GIS evidence visibility and PCC/expansion completion |
| IF-R7 | [§5.4 recovery](INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#54-backup-and-recovery), [§11 validation](INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#11-validation-strategy) | IF-2–IF-5 | Reproducible artifacts, payload/media recovery, retry/failure checks and measured latency |
| IF-R8 | [§10 increments](INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#10-implementation-backlog-and-dependencies), [§12 rollout](INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#12-rollout-and-migration) | All | Isolated evidence, integration diff review, pilot and rollback instructions |

IF-0 marks each requirement covered, partial, deferred or blocked, with an owner for work outside this stream. Passing a compiler test does not satisfy end-to-end collection, workflow or infrastructure acceptance. Full recovery/performance gates remain programme-wide obligations until directly demonstrated.

## 6. Implementation chunks

### IF-0 — Bootstrap, baseline and interface agreement

Deliverables: isolated worktree; baseline manifest; current capability matrix; ownership acknowledgement; snapshot input contract; provider decision list; workstream ledger and verification matrix.

Inspect the existing [skill manifest](../reports/module-restructuring/skill-manifest.md). Verify required skills in this agent's environment before dependent implementation; another agent's installation or activation is not proof. Follow the implementation prompt's bootstrap requirements and record actual skill paths/status. Do not install or claim activation during this planning task.

Acceptance: worktree and source baseline are identifiable; no foreign work altered; schema snapshot fields/types and permission metadata verified; overlapping ledger chunks assigned an integration boundary; baseline checks have recorded results. Record provider/client choices and GIC identification as unresolved if unanswered.

### IF-1 — Deterministic XForm compiler

Depends on IF-0. Build a pure compiler for an explicit immutable published-snapshot input and export context. Define a schema/mapping contract version and structured diagnostic output. No server, ORM mutation or network publishing.

Start with verified mappings for text, numbers, dates, single/multiple choices, coordinates and basic media. Publish a supported-field/rule matrix. Translate required/default/constraint behavior only where semantics are verified. Reject unsupported calculations, conditions, repeats, lookups, permission combinations and field types with field-specific errors; never silently omit them. Validate field keys, XML escaping, choice identifiers and duplicate names. Preserve deterministic form/version identity and byte output for identical inputs.

The compiler is not an authorization boundary: it consumes an explicitly permitted export snapshot/context and fails closed on unresolved permission-dependent content. No raw unfiltered form snapshot may be exposed to collectors by later integrations.

Acceptance: structural and semantic fixtures cover supported types, Unicode, XML-sensitive labels, stable ordering, invalid keys, duplicate fields/options and unsupported semantics. Same input produces the same artifact without modifying its snapshot. Negative checks demonstrate that broken mappings/escaping are detected.

### IF-2 — Validated publication artifact

Depends on IF-1. Produce XForm XML, version/mapping metadata, attachment/lookup manifest as applicable, content fingerprint and validation diagnostics. Keep canonical fingerprint inputs separate from variable build timestamps.

Use an appropriate XForm validator in a pinned, isolated tool environment. Record validator/version and actual results. Avoid adding dependencies to shared manifests without ownership agreement. XML well-formedness alone does not establish XForm validity, and validator success does not establish mobile compatibility.

Acceptance: representative artifacts pass validation; intentionally invalid artifacts fail; repeated compilation is reproducible; source snapshot/mapping provenance is recoverable; bundle contents contain no credentials or unauthorized dataset. No actual form publication or application integration is claimed.

### IF-3 — Collection-provider publication and client pilot

Depends on IF-2, selected provider/hosting model, supported client versions, coordinated shared changes and stable baseline. Integrate one provider behind an adapter; do not implement both an external provider and an Opsyn OpenRosa server by default.

Add scoped credentials, explicit permission checks, publication identity and retry-safe provider mappings. Agree any route, model, migration, task or UI edits with their owners. Support old-form/version policy and restricted offline lookup data. Test with the selected actual client and isolated provider; record compatibility rather than assuming ODK Collect/KoboCollect/GIC equivalence.

Acceptance: authorized publication, permitted form download and offline completion/upload round trip work; unauthorized/other-tenant publication fails; revoked access and stale forms have defined outcomes; network retries do not create duplicate provider resources. Document provider retention, attachment access and recovery responsibilities.

### IF-4 — Evidence ingestion through existing domain services

Execution split: **IF-4A** implements the independently testable Central capture/durable evidence inbox in owned module files and an isolated test database; **IF-4B** wires reviewed receipts into existing deployment services after shared-interface/baseline agreement. IF-4A neither approves work nor replaces acceptance services. Its staged schema contract requires a coordinated application migration before product integration. Mobile compatibility remains an IF-3 obligation; the already verified server protocol permits independent IF-4A capture testing without claiming that mobile gate passed.

First IF-4B slice: explicitly assigned asset-position receipt → existing pending deployment submission and complete evidence → separately assigned existing review service. Verify current staff capability/assignment/source identity, GPS and form validation, stale/variation gates, conflict/revision handling, concurrent retry and atomic rollback against isolated PostGIS. Where concurrent source is uncommitted, a hash-recorded frozen copy may be used only as ignored disposable test input; it is not a committed integration baseline. Before product exposure, coordinate the migration/routes/workers and enforce receipt guards in **every** acceptance entry point, including generic deployment APIs. Track implementation evidence and outstanding integration through the [workstream execution index](../reports/infrastructure-implementation/WORKTREE_HANDOFF.md).

IF-4B.2 stages the review boundary across existing submission writes, with an explicit HTTP error hook and tests through the existing authenticated generic review endpoints. Check retained source state, immutable provenance, assigned reviewer and audited actor while preserving ordinary manual review. Prove conflict refusal rolls back geometry/audit effects and deliberately disable/restore the candidate constraint only in a generated test database to demonstrate regression sensitivity. Exercise generic/wrapper/forward lock ordering. This candidate must still become a coordinated application migration/registration; isolated test installation does not install it in the shared app. The execution index links the per-chunk implementation note and actual results.

IF-4B.3 adds tenant connections to approved server profiles, configuration audit events and an explicitly registered API for connection metadata, assigned work/status, forwarding retained receipts and existing review. Credentials/origin/project/actor are resolved server-side; requests cannot supply them. Recheck transfer availability after provider I/O under the existing design-first lock order. Verify deactivation while a provider request waits, assignment versus capability (including unassigned admins), safe metadata, idempotent configuration/replay, tenant/project FKs, immutable target metadata and refusal when the database guard is absent. Bounded assigned lists and FK/reference indexes support these APIs; query-plan checks do not prove scale targets. This slice does not implement source fetching, work-item issuance, worker/checkpoint recovery or UI, and remains uninstalled in the shared app until coordinated migration/startup/secret-source integration. Link results and resumption through the execution index.

IF-4B.4 adds on-demand intake for known Central instance IDs and already-issued work. Store the exact approved publication artifact with its immutable mapping; an assigned reviewer configures a published required text field containing the work UUID. Validate that reference, collector and box rather than guessing project identity from reused box codes. Fetch pinned source bytes outside row locks, then recheck current staff/connection/work/form state. Retain raw evidence durably before request-transaction association; failed linking gives no successful result and retry recovers the canonical receipt. Expose bounded assigned pending status and prevent reforwarding to other work. Verify replay/concurrency, partial/conflicting media, current authority after I/O, restricted pool/tenant behavior and raw-commit/link-failure recovery. This on-demand slice does not add automatic discovery/worker/checkpoints, work issuance/publication, UI or shared installation. Record exact runtime/source evidence and remaining integration in its linked note.

IF-4B.5 adds authenticated work-item issuance against an already registered exact publication. The initial adapter assignment policy combines current `deployment.update` with current project ownership (`projects.owner_id`) or `settings.admin`; general departmental capability alone is insufficient. Separately assign a current capturer and reviewer, positive GPS tolerance, scoped collector and published mapping/reference fields. Check the exact published Central form/collector before row locks, then recheck local authority, connection, publication and open package under the existing design-first order. Assignment, required reference binding and actor-stamped issuance record commit atomically. Tenant-scoped retry keys reuse one assignment; changed requests conflict, and authorized replay preserves the original result after transfer/package closure without refreshing its base. Verify the complete issue/capture/forward/separate-review flow, concurrency, rollback, current-owner revocation during I/O, closed-package policy, remote drift/outage, tenant isolation and immutable audit. The binding records the real issuer; existing legacy binding remains reviewer-only. This is an isolated candidate API/schema, not shared installation or form publication/client delivery. Link the note/results through the execution index; publication policy/validator integration, actual field-client delivery and authorized discovery/checkpoint recovery remain pending.

IF-4B.6 adds authenticated prepare/publish/status for collection forms. A trusted export policy pins tenant, connection, published version, exact fields and review reference; validator paths/hash are also server configuration. Requests select policy and retry key, never supply XML, export scope, credentials or validation claims. Require existing `forms.admin` plus preparer assignment or `settings.admin` for publishing/status. Prepare with the actual pinned validator and durably retain exact artifacts before a separate publication request. Revalidate stored provenance/current authority, publish/reconcile exact Central version/XML outside row locks, then atomically register mapping/artifact and confirmation after local state checks. Retain PREPARED intent when remote success is followed by uncertain response, local failure or revoked authority; retry reconciles exact remote state without blind recreation. In-flight remote effects cannot be undone by local rollback or connection disable. Keep immutable grants; use a transaction advisory serializer for confirmation rather than granting UPDATE to lock append-only intent rows. Verify real-validator publication through issuance/capture/separate review, concurrency, remote-success/local-failure recovery, lost responses, deactivation/account revocation during I/O, policy/source/validator drift and tenant/immutability behavior. No shared installation, dynamic policy administration, client delivery or automatic worker is implied; record actual evidence in the linked implementation note.

IF-4B.7 adds a minimal authenticated manual-entry assignment brief as an initial delivery method, without claiming native prefill or completion of the mobile pilot. Only the assigned capturer with current `asbuilt.capture` can obtain form/version/digest, work UUID and box code; never prefill GPS/evidence or export tokens/customer lists. Verify exact open Central form, active App User and explicit form-level `app-user` grant through bounded reads. After provider I/O, recheck current local actor/assignment, active connection, open package, exact artifact/binding and unchanged target under design-first locks. Persist an immutable actor/time/packet/digest audit with tenant/key retry protection; audit failure yields no successful brief. Retries still require current authority; old downloaded packets cannot be remotely erased. Verify manual entry through existing intake/forward/separate review, concurrency, revocation/target changes during I/O, source access/format/outage, rollback and tenant/immutable grants. The packet is an API brief, not an ODK import/deep link, delivery acknowledgement from a device or implementation of the client UI. Native integration/device-version pilot, provisioning and authorized discovery/checkpoints remain follow-up work. Link the note/evidence through the execution index.

IF-4B.8 adds explicit request-authorized bounded discovery and checkpoint recovery. Current capturer assignment/capability and exact open form/App User scope gate a fixed five-row selected OData feed. Validate continuations against the configured origin/path/filter/selection and store only an opaque cursor; request bodies cannot select source URLs/cursors/actors. Commit immutable matching candidate IDs before processing. Process one candidate through existing intake per request so provider I/O does not hold locks from previous captures. Record partial/conflicting/review-required receipts without consuming their candidate, select the first currently unready index, and lock/recheck referenced receipt readiness before committing page completion/checkpoint. Later-ready revisions may repair a previously ready receipt that became conflicted without erasing history. Failures after raw commit leave saved page/raw evidence recoverable, with no checkpoint advance. End-of-feed resets for a future full pass; this is not a timestamp watermark or latest-state guarantee. Verify pagination/unmatched privacy, prepared-page reuse despite feed change, one-intake/I/O lock behavior, late conflicts, concurrency, raw/link/checkpoint failure, current authority and tenant/immutable metadata. An isolated negative/restored readiness check must detect the old historical-count bypass. No generic worker identity, scheduler/Celery/shared startup or native client integration is implied; delegation, operational backoff/error queues and current-baseline installation remain coordinated follow-up work. Link actual results and exact scope through the execution index.

IF-4B.9 adds finite durable discovery jobs under the assigned capturer's current authentication on every request. Creating a job does not delegate ongoing login authority. Commit a five-minute lease in a separate claim request before preparation/capture I/O; fence token, state, lease expiry and job expiry again before atomically committing job events with local discovery progress. Cancellation or a replacement lease during I/O must roll back checkpoint/association changes while independent raw evidence remains recoverable. Initial bounds: one-hour job expiry, fifty claims/steps, three consecutive retryable failures with thirty/120-second backoff, then explicit PAUSED state; these are candidate operator defaults, not programme performance targets. Process one existing preparation/capture step, and finish only the finite discovery cycle, never deployment approval. Keep tenant-safe job/page FKs, FORCE RLS, immutable identity/deadline/audit and minimal status; only the claim response exposes its nonce with no-store caching. Verify current authority, concurrency, stale fencing, cancellation, retry due/exhaustion, partial-media repair, audit-failure rollback, expiry/budget, tenant isolation and separate review. Prove the cancellation regression fails with the fence disabled in memory, then passes restored. No JWT/refresh token is stored and no service principal, scheduler or shared startup is registered. An unattended worker still needs coordinated durable delegation/session lifecycle and installation. Link exact outcomes and limits through the execution index.

IF-4B.10 prepares a module-owned Alembic candidate `if_collection_0001`, parent `0129`, included only by an isolated test configuration. Freeze and hash-pin the existing SQL assets; add tenant/user and publication/version integrity plus explicit distinct restricted application/inbox grants. Refuse unknown existing staging schemas, unreconciled `if:` source markers and downgrade with retained evidence. Verify transactional failure recovery, empty upgrade/downgrade/upgrade, immutable evidence and tenant denial, including an actor-FK negative/restored proof. Capture a separate current 0129 snapshot without overwriting the older 0127 evidence and exercise affected actual services against the candidate migration. Do not reserve a numeric shared revision, register shared routes/startup or claim a committed combined baseline. Existing staging adoption/backfill, owner agreement and production installation remain separate gates; link actual results through the execution index.

IF-4B.11 adds an explicitly registered managed startup boundary in owned files only. Resolve trusted secret/profile references, optionally bind approved publication policy/validator, and verify the actual app/inbox sessions before routes admit requests. Require the exact owned migration head, same database, distinct restricted identities, FORCE RLS/exact tenant policies, tenant FKs, invoker guard and narrow grants. Refuse drift without DDL or source-provider calls; keep error codes sanitized. Bound startup/pool/query/shutdown resources and close only the owned inbox pool on failure, cancellation and shutdown. Verify actual ASGI readiness, current-authenticated job capture/separate review, schema/policy/ACL/identity denial, restart/concurrency, cleanup and real-validator publication, including a structural-policy negative/restored proof. Shared registration, production secret binding and continuous operations remain coordinated follow-up work; link its implementation note through the execution index.

IF-4B.12 adds bounded, cancellable publication validation with admission/queue/input/output/Java heap limits. Reuse existing policy/artifact identities, JWT/RBAC, tenant-safe services and explicit review. Verify failure/retry boundaries in a fresh candidate DB, preserve the earlier results and link its implementation note through the execution index. Shared startup/auth/deployment installation and remaining business/client decisions stay separate gates.

IF-4B.13 adds per-operation approved-reference token resolution with rotation, failure denial and post-resolution connection recheck. Reuse existing policy/artifact identities, JWT/RBAC, tenant-safe services and explicit review. Verify failure/retry boundaries in a fresh candidate DB, preserve the earlier results and link its implementation note through the execution index. Shared startup/auth/deployment installation and remaining business/client decisions stay separate gates.

IF-4B.14 integrates the actual shared factory/lifespan, strict operator configuration and mounted-secret references, default namespaced graph through v0002, narrow core guard access and explicit restricted-role binding. Preserve form-builder public CREATE and existing receipt review even with collection routes disabled; register default event handlers once across failed-start/restart. Verify actual host/JWT/CORS/publication/review/cleanup, schema-only/role activation, unchanged unrelated source and combined backend gates. IF-4B.15 follows with disposable restore rehearsal. Neither phase itself deploys production.

Depends on IF-3 and an agreed stable deployment submission/evidence contract. Coordinate with restructuring chunks 3.2/3.4/3.6 and planned 4.5. Use a dedicated adapter into the existing services; do not duplicate review, variation, verification or promotion engines.

Durably retain original payload, provider instance/revision identity, provenance and attachment state before acknowledging receipt. Revalidate tenant, actor scope, references, current assignment/state and base version. Define atomicity, idempotency-key scope, revision semantics, retry checkpoints and conflict routing. Missing attachments cannot satisfy required evidence. Reconcile polling/webhook results with the provider. Received evidence remains distinct from accepted domain updates.

Acceptance on isolated PostGIS/provider fixtures: duplicate/revised submissions, partial media, interrupted transfer, stale base, revoked collector, cross-tenant reference, unknown target and failure/retry produce no duplicate occupancy, migration event or acceptance. Installer/approver separation and applicable workflow gates remain effective. Accepted changes trace back to original evidence and existing audit/promotion services.

### IF-5 — Coordinated project monitoring and rollout

Depends on IF-4 and explicit ownership of project/workflow/frontend integration. Coordinate with restructuring chunks 4.1/4.4 and infrastructure increments 6–8. Split into smaller named vertical slices before implementation; this is not permission for one large cross-module change.

Cover portfolio/template selection; published workflow bindings; role/department/assignment/ownership policy; street acceptance with shared dependencies; PCC estimates versus approved actual service scope; migration confirmation; expansion without migration; scoped handover exceptions; polygon-only charts/maps and authorized GIS links.

Acceptance: real application journeys prove a PCC street completes deployment while another remains pending, then completes migration only after confirmation; an expansion closes without customers; technician and manager actions differ; sufficient-reason exceptions transfer only authorized responsibility without false completion; counts reconcile to accepted records. Perform the main-plan pilot, applicable recovery/performance checks and integration regression review. The rest of inventory/catalog/capacity implementation remains with its assigned programme owner.

## 7. Verification and shared resources

Use an isolated Compose project, database, Redis namespace and worktree source mounts. The existing test Compose uses a relative backend mount; verify it resolves to this worktree, not the main checkout. Do not restart or migrate the other agent's development stack. Later browser/provider stacks use separately checked ports and disposable data.

Run focused tests first, then affected regressions and the checks required by the established programme. Database behavior requires real PostGIS; UI behavior requires saved Playwright journeys against a real isolated backend. Record intentional negative/red checks; do not mutate shared source to perform them. Compilation, screenshots or server startup alone are not behavioral proof.

Coordinate full backend, frontend and browser runs because worktrees share host resources. Record exact commands, versions, exit results, artifact paths, durations and pre-existing failures. Do not print credentials or raw sensitive customer data. A blocked tool/provider means that outcome remains unverified; independent work can continue, but dependent chunks cannot claim completion.

No database migration is planned for IF-1/IF-2. Later schema changes need unique revisions, isolated upgrade/backfill/downgrade checks and current-head integration verification. Re-run relevant lifecycle gates after combining branches; separate green branches do not prove a green combined system.

## 8. Mandatory implementation notes and handover

IF-0 created the workstream ledger, verification matrix and handoff; implementation notes/evidence now extend through IF-4B.9 in the isolated worktree. Access them through the execution index. The structure below remains the reporting convention; `final-report.md` is still a completion deliverable, not a claim that the programme has finished:

```text
docs/reports/infrastructure-implementation/
  implementation-ledger.md
  verification-matrix.md
  HANDOFF.md
  IF-0-implementation-note.md
  IF-1-implementation-note.md
  ...
  evidence/IF-<n>/
  final-report.md
```

After every chunk, save its note, update the ledger/matrix/handoff and provide a user summary. If interrupted mid-chunk, save a progress note before stopping when possible; do not label partial work complete. Subsequent corrections append dated evidence or an identified revision to the same chunk note, preserving prior failures and outcomes.

Required implementation-note template:

```markdown
# IF-<n> implementation note
Date/time and timezone:
Status: implemented/verified | partial | blocked | unverified
Branch, worktree, base commit and planning-snapshot hashes:

## Scope and requirements
Main-plan section links and IF-R IDs:
Acceptance criteria stated before implementation:
Coordination acknowledgement and owned/shared paths:

## Implemented
Every behavior added or changed and why:
Files/services/routes/migrations/dependencies changed:
Snapshot/provider/domain contracts and compatibility:
Skills/tools actually used:

## Fixed
Incidental fixes, root causes and authorization/scope:
If none, state none.

## Verification
Exact commands, environment, versions and outcomes:
Positive, negative/red, tenant and permission evidence:
PostGIS/provider/Playwright results where applicable:
Artifacts and requirement-to-evidence mapping:
Pre-existing failures, skipped checks and blocked verification:

## Integration and recovery
Shared-file changes and owner review:
Migration/recovery/rollback steps where applicable:
Security, performance and operational limitations:

## Remaining work and resumption
What is deferred or incomplete, with responsible owner:
Next chunk, dependencies and exact resume steps:
Decision or authorization needed:
```

Link each completed ledger row to its note and evidence. Use statuses `planned`, `in progress`, `partial`, `blocked`, `verified`, and `integrated`; verified on an isolated branch does not mean integrated into the main application. Do not check off main-plan acceptance criteria without direct evidence and integrated verification where required.

Follow the established chunk report/review rhythm. Do not inherit another session's continuous-execution permission automatically; use the user's continuation instruction for this workstream. Routine work within an authorized chunk proceeds without repeated permission requests. User summaries must identify implemented behavior, fixes, verification, limitations and the next dependent chunk.

At completion, produce `final-report.md` linking every implementation note, the final verification matrix, integration baseline, unresolved decisions and operating/rollback instructions. Keep a resumable `HANDOFF.md` throughout; never rely only on chat history.

## 9. Decisions and readiness gates

Established: continuous implementation was authorized, the isolated worktree exists, ODK Central was selected and the disposable local server pilot was authorized/executed. On 13 November the user explicitly confirmed **"Shared files have been handed over."** Do not ask for these choices or routine phase confirmations again. Shared integration proceeds with baseline hashes and narrow additive edits that preserve the restructuring work; production release remains separate.

Remaining IF-3 gates: production hosting, supported clients/versions, GIC identity, production credential/retention arrangements, actual device pilot and environment release arrangements. Shared-file handover and code integration are now verified; real server protocol evidence does not close these gates.

Before IF-4/IF-5: street/package boundaries and shared dependencies; actual departmental role/delegation policies; mandatory evidence and exception rules; the confirmed one-customer/one-service rule; approved scope/target revision policy. Preserve unresolved choices from [main-plan §13](INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#13-decision-register-and-remaining-discovery-choices); do not turn earlier recommendations into confirmed decisions.

Before integration: review current source and migration graph again, reconcile overlapping changes, verify combined behavior, complete implementation notes and handover, and obtain authorization for any requested commit/merge/push. Production release remains a separate action.

## 10. Skill assignments and behavioral test design

The execution handover links the detailed skill manifest and behavioral acceptance plan. Use verification and debugging guidance throughout; apply the local Opsyn lifecycle skill to identity/evidence/state invariants, PostgreSQL guidance to database/RLS/migrations, browser-testing guidance to real UI journeys, and frontend-design guidance within the established Opsyn design system. Existing local skill files were read directly; do not assume another agent's skill registration transfers to this environment. Unrelated image, Sites and Pets skills have no task assignment here.

| Phase | Behavioral journey and required observable result |
|---|---|
| IF-0 | Separate worktree and known baseline; no copied foreign source or shared lifecycle edits; recorded snapshot contract and evidence ownership |
| IF-1 | Published installation snapshot → typed XForm; deterministic identity/output and unchanged input; invalid types, policies, keys and tenant scopes fail closed |
| IF-2 | Snapshot → reproducible publication bundle → pinned real ODK parser; valid forms pass, invalid references fail, tampering is detected, semantic mutation is detected then restored |
| IF-3 | Actual isolated Central → scoped publication/readback/replay → assigned collector download → queued instance/media upload → one submission after retry → revocation denial; distinguish protocol-client evidence from Android/KoboCollect evidence |
| IF-4 | Received external instance → existing deployment review/evidence services → accepted domain change; missing attachments, stale edits, wrong tenant and interrupted retries do not produce unauthorized or duplicated effects |
| IF-5 | Real UI/API/DB journeys prove role separation, portfolio visibility, street/upstream dependencies, PCC estimate-to-actual reconciliation/confirmation, expansion without migration and scoped exceptions without false completion |

Every phase's implementation note must link the relevant main-plan requirement, exact executed checks and evidence, plus unexecuted checks and limitations. Designing a journey is not a passing end-to-end result. Do not label isolated parser/HTTP-contract tests as a complete mobile/server/application journey.

## 11. Current status and remaining implementation

Status reconciliation: 15 November 2026, after verified IF-4B.23B at schema 0130; IF-4B.24 reviews external 0131 compatibility. The earlier remaining-work update was document-only. Under the user's subsequent **Resume implementation** instruction, IF-4B.14 now verifies the shared application factory, default migration graph, restricted-role binding and combined backend regressions. Environment-specific deployment and the remaining packages below stay open.

### 11.1 Verified scope and limits

| Phase | Current position | What remains |
|---|---|---|
| IF-0 | Worktree, baseline/provenance records, skill assignments and behavioral designs exist; shared-file handover explicitly confirmed on 13 November | Combined source hashes and preservation verified; committed release baseline remains pending |
| IF-1 / IF-2 | Deterministic compiler, immutable artifacts and actual pinned ODK validation verified in isolated scope | Operator/product administration and supported-field expansion where required; current compiler/publication path is verified in the combined runtime |
| IF-3 | ODK Central adapter and real disposable API/OpenRosa protocol pilot verified | Actual supported client/device round trip, production arrangements, collector provisioning and version/retirement policy |
| IF-4A | Durable original XML/media, revision/conflict handling, replay and restricted-role tenant isolation verified | Environment-specific adoption/backfill where applicable, production secrets, retention/export and recovery installation |
| IF-4B through IF-4B.14 | Position review bridge, generic review guard, connection API, assigned intake, issuance, publication/recovery, manual briefs, bounded discovery/checkpoints, finite authenticated jobs, namespaced Alembic candidate and managed ASGI startup/readiness/cleanup verified; IF-4B.14 additionally verifies actual shared-host integration and combined backend gates | Committed release baseline, environment deployment, legacy staging adoption/backfill where applicable, unattended authorization/scheduler, administration UI, broader mappings and operational gates below |
| IF-5 | Behavioral requirements designed | Project-monitoring workflow, portfolio, department/role configuration, street progress, PCC reconciliation/confirmation, expansion closure, maps/charts and integrated pilot |

Latest IF-4B.23B verifies integrated coordinator assignment selection/confirmation, frozen retry body/key and retained history through existing owner/capability rules. Three native, 43 feature, 26 navigation and four actual browser journeys pass, with full lint/typecheck/build and owner/retry negative-restored checks. DB proof preserves 16 original table groups, one issuance/delivery/capture/dispatch and separate position review without completing the project. The overnight run is excluded; fresh verification passes. See the [note](../reports/infrastructure-implementation/IF-4B.23B-implementation-note.md). Evidence covers 0130; main's new 0131 migration/readiness entry is preserved, not yet verified. Continue IF-4B.24 compatibility in disposable scope. Future shared copies follow completed gates after U27. Physical Android remains separate and nonblocking; collector/IF-5/operations remain open.

Latest IF-4B.23A verifies bounded coordinator choice APIs and the shared owner helper: four new and three affected issuance JWT/API/PostGIS journeys pass, zero failures/errors/skips, with owner negative/restored, lint and source/migration/privacy proof. Both unsupported fixture attempts are retained; full-snapshot export and immutable profile rules are unchanged. The 438-file backend preserves previous inputs; no schema/dependency or development/production migration. See the [note](../reports/infrastructure-implementation/IF-4B.23A-implementation-note.md). Continue IF-4B.23B retained issuance history and coordinator UI/browser verification; its current drafts are unintegrated. Collector/device/IF-5/operational gates remain open.

Latest IF-4B.22 verifies assigned manual collection instructions: 33 feature checks and three actual shared-host browser journeys pass, with retry-key negative/restored, lint/typecheck/build and desktop/phone evidence. The assigned collector receives the exact form and entry values; interrupted-response retry creates one audit, source denial clears instructions, and the separate reviewer is refused. Nine domain/raw evidence tables remain unchanged. Source is 437 backend/396 frontend files; no backend/schema/dependency or development/production change. See the [note](../reports/infrastructure-implementation/IF-4B.22-implementation-note.md). Continue coordinator assignment issuance administration; collector provisioning, native prefill/devices, broader mappings, IF-5 and operational acceptance remain open.

Latest IF-4B.21 adopts and verifies the restructuring workstream's multi-package collection patch: seven new real JWT/API/PostGIS cases and six affected single-package regressions pass, with negative/restored package selection, repository lint and immutable-source/migration/privacy proof. Two reproduced asset/package-drift failures are corrected before delivery, association and forwarding, including changes during provider I/O. Two 437-file captures preserve failures and concurrent network timeline work. See the [note](../reports/infrastructure-implementation/IF-4B.21-implementation-note.md). Continue [IF-4B.22 assigned collection instructions](../reports/infrastructure-implementation/IF-4B.22-design.md); its 396-file frontend draft is not yet integrated/browser verified. Collector/issuance administration, devices, broader domains, IF-5 and operations remain open.

Latest IF-4B.20A/B verifies approved publication metadata and administration: 29 feature UI/transport/navigation cases, 26 affected navigation regressions and three actual shared-host browser journeys pass, with real pinned ODK preparation, separate explicit publication, same-intent uncertain-response recovery, current permission denial and persisted one-create/one-confirmation proof. Initial peer-login fixture failure is retained; recovery reused the already-confirmed attempt. Final sources contain 436 backend/394 frontend files and preserve concurrent restructuring work. No schema/dependency or development/production migration; provider transport is controlled and actual devices remain open. See the [completed B note](../reports/infrastructure-implementation/IF-4B.20B-implementation-note.md). Continue [IF-4B.21 package compatibility](../reports/infrastructure-implementation/IF-4B.21-design.md), adopting the reviewed restructuring patch into the canonical worktree and verifying real multi-package field collection before collector/issuance administration. Broader domains, IF-5 and operations stay open.

Latest IF-4B.19 verifies assigned finite submission scans: a bounded public job list, stable URLs, explicit one-step claim/retrieval, retry/expiry/history and cancellation while transfer is paused. Four API, 21 UI/transport, 26 navigation and three actual browser journeys pass; guard negative/restored, corrected final visual, exact audit sequences and original XML/photo/domain records are verified. The native and browser clones are separate, and lease tokens do not enter browser persistence. Scan completion is separate from acceptance. See the [note](../reports/infrastructure-implementation/IF-4B.19-implementation-note.md). The 435-file selected backend and 389-file combined frontend preserve earlier captures; no dependency/schema or development/production migration. Proceed to IF-4B.20 approved form-publication administration; collector/issuance administration, real clients, broader domains, IF-5 and operations stay open.

Latest IF-4B.18 verifies approved connection administration using existing settings.admin: create/reuse, explicit pause/enable, preserved paused state, denied unknown mappings and actual staff grant/revocation. Thirteen API, twelve UI, 26 navigation and four real browser journeys pass, with guard negative/restored, final responsive screenshots, one connection/three audit events and original XML/photo/domain records verified. Native regression fixtures now run in a fresh clone; the initial isolation failure and safe diagnostic preservation are retained in the [note](../reports/infrastructure-implementation/IF-4B.18-implementation-note.md). A fresh 386-file frontend preserves earlier captures; no backend/schema/dependency or development/production DB change. Proceed to IF-4B.19 assigned finite discovery-job controls. Policy/publication, collector/issuance administration, actual clients, IF-5 and operations remain open.

Latest IF-4B.17 delivers the assigned-work browser workspace: five actual API/PostGIS, five behavioral UI, 26 navigation regressions and five real shared-host browser journeys pass, with separate guard negative/restored and final visual/DB evidence. A role-1 collector captures/forwards, a separately assigned role-4 manager accepts/rejects, and an unassigned role-5 administrator sees no work. Retained photo bytes and paused-transfer review are verified. The provider transport is controlled and this does not close the physical-client pilot. Current evidence uses a preserved 435-file 0130 backend snapshot and a 384-file combined frontend; concurrent restructuring updates are recorded and preserved. See the [note](../reports/infrastructure-implementation/IF-4B.17-implementation-note.md). Proceed directly to IF-4B.18, approved collection-connection administration.

Latest IF-4B.16 verifies five disposable production-mode app/raw/system topology cases with zero skips/failures and deliberate core-check negative/restored proof. It corrects owner-run binding to grant only app SELECT(version_num) for actual-schema preflight; stamp mutations/raw access remain denied. A separate 432-file snapshot changes only install_roles.py and preserves earlier source/databases; the dedicated system login is retired. See the [note](../reports/infrastructure-implementation/IF-4B.16-implementation-note.md). Actual deployment, full system-role privilege catalog and remaining packages stay open. IF-4B.17 proceeds to the assigned workspace and saved real-backend browser journeys.

Latest IF-4B.15 adds a verified disposable logical restore: 144 tables / 1,704 rows match, four actual-host/restricted-role checks pass with zero skips, and deliberate RLS bypass/restored proof passes. Source data and the 432-file shared application capture remain unchanged. Changes in the other workstream's reports are recorded separately and left untouched. See the [recovery note](../reports/infrastructure-implementation/IF-4B.15-implementation-note.md). Production topology, new-host roles, external storage, WAL/PITR, retention and representative RPO/RTO stay open. IF-4B.16 proceeds next in disposable scope.

Latest IF-4B.14 evidence is **92 focused and four actual-host API/PostGIS checks passing, zero skips**, plus shared-hook negative/restored proof. Combined backend: **1621 passed, 4 skipped, 1 xfailed**, zero failures/errors; lint/default migrations/GIS preparation pass. Actual Java validation runs. Earlier suites remain separate evidence, not summed. The [execution index](../reports/infrastructure-implementation/WORKTREE_HANDOFF.md) links the implementation note, ledger, verification matrix and evidence.

Canonical implementation remains in `feat/infra-field-collection`, base `3bcafba9254b5d775ef232c75057883a439080a1`. IF-4B.14 synchronizes the owned module/tests to main and makes five explicit shared-file edits under the confirmed handover, preserving 1,166 pre-existing files outside the approved change set. Its 432-file combined source snapshot through `if_collection_0002` and clean backend CI input are reproducible; the earlier 385-file 0127 and 389-file 0129 snapshots and 13 frozen v0001 assets remain preserved. This verifies shared code integration, not a committed release baseline or environment deployment. Browser, actual Android device, production and full programme release gates remain open. Owned disposable services are stopped at the checkpoint with data retained. No commits, merges or pushes have been performed by this workstream.

Do not rebuild publication, issuance, discovery, checkpoint recovery or request-driven job leases/backoff as if they were missing. The remaining worker gap is unattended authorization and installation, not those already verified mechanisms.

### 11.2 Remaining collection and integration packages

All rows below retain unfinished work. IF-4B.10 verifies the migration candidate, IF-4B.11 managed startup, IF-4B.12 execution limits and IF-4B.13 approved-reference rotation against the preserved 0129 snapshot. Shared-file ownership handover is now explicitly confirmed by the user. IF-4B.14 integrates the current source and verifies preservation of existing uncommitted work; a committed combined baseline remains a review/release gate, not a reason to repeat isolated phases.

| Remaining package | Required work and responsible boundary | Verification needed before closing |
|---|---|---|
| A. Ownership and stable baseline | **Handover confirmed:** user reply on 13 November. Record the current graph/source hashes, narrow change list and reproducible combined test baseline; preserve existing restructuring changes. Do not reserve a numeric revision from this document. | Acknowledgement is recorded. Unchanged files outside the five shared edits, current graph compatibility and combined checks are verified in IF-4B.14. Retain provenance of uncommitted input and establish a reviewed committed release baseline before release. |
| B. Application installation | **Shared code verified in IF-4B.14:** default `if_collection_0001` after 0129 plus `if_collection_0002` core guard access, pinned assets, 21 FORCE-RLS tables, 16 actor tenant FKs, distinct narrow roles and empty-only removal. **Managed boundary verified:** trusted references, actual-session/schema/policy/guard/ACL preflight, 503 readiness gate and bounded owned-pool cleanup. **IF-4B.16 production-mode topology verified in disposable scope; explicit owner binding includes only the required app stamp read, preserving write/raw denial.** **Actual factory/operator binding verified:** conditional routes, real host lifecycle, mounted-file/environment references and combined checks. **Remaining:** configure and deploy the approved environment; inventory/reconcile existing staging/source markers rather than auto-adopt; implement any required backfill; bind approved production profiles/secrets/validator resources and verify the target installation. | Candidate round trips, refusal/rollback, actor-FK/RLS and selected current-0129 API/review/validator checks pass. Still require real-data adoption/backfill/downgrade review where applicable, environment-specific startup/role/secret installation and any applicable legacy-data reconciliation. Shared code wiring and combined backend regressions now pass. Actual shared-host pre-start/post-stop, drift/refusal, cancellation/restart and cleanup behavior is verified. No shared development or production database was migrated; environment installation remains a separate operational gate. |
| C. Publication, policy and form lifecycle | Form-builder/security/collection owners connect approved export policies to real published snapshots and existing field permissions. Finish trusted policy administration, **Owned execution limits verified:** cancellable children, admission/queue/artifact/output/Java heap bounds and managed shutdown. Finish production validator OS deployment/isolation, **Approved-reference token rotation verified:** next adapter resolves current credentials without stale fallback; raw DB credentials use restart. Finish production secret binding/rotation procedures, collector provisioning, old/closed/retired form rules and moved-reference reconciliation. | Unauthorized fields/customer lists never reach exported forms/devices; policy/version drift and revoked source access are handled; remote success/local failure remains recoverable; old-form and reference changes have explicit tested outcomes. |
| D. Unattended execution | Auth and worker owners define explicit durable delegation or service authority, expiry/revocation and tenant/audited session setup. Review access-token versus refresh-session-family revocation. Then coordinate scheduler/task registration and operational pause/reconciliation alerts around existing finite jobs. A remembered staff ID or job row is not authentication. | Real worker runs with least privilege, stops on revoked/expired authority, cannot cross tenants or approve work, resumes after restart and respects existing lease fencing, retry bounds and cancellation. Request-driven job tests alone do not establish this. |
| E. Supported field-client pilot | User-selected provisional Android pilot baseline (14 November): Android 12+, at least 4 GB RAM, preferably Samsung Galaxy A-series/equivalent, ODK Collect v2026.3.4 subject to compatibility verification; exact device remains unconfirmed. See the [separate Android milestone](../reports/infrastructure-implementation/ANDROID_PILOT_BASELINE_2026-11-14.md). This does not block server/API/compiler/artifact/browser implementation. Collection owner confirms production hosting, actual installed device/app versions, identifies GIC and validates each claimed client/server combination. Complete native prefill/import where selected, or explicitly document the supported manual-brief method. Verify collector setup, exact form/version/work reference, offline entry and queued media upload. | Actual ODK Collect/KoboCollect device evidence for every supported combination: offline capture → interrupted/retried upload → retained bytes → assigned Opsyn intake → separate review. Test stale forms, missing media and revocation. Do not infer GIC/KoboCollect compatibility from an ODK protocol pilot. |
| F. Administration and review UI | **Delivered:** IF-4B.17 assigned evidence/review; IF-4B.18 connections; IF-4B.19 finite scans; IF-4B.20A/B approved policy/history and prepare/status/explicit-publish UI. **Verified:** IF-4B.21 multi-package collection compatibility. **Delivered:** IF-4B.22 collector manual instructions UI. **Verified:** IF-4B.23A bounded coordinator choices. **Delivered:** IF-4B.23B retained issuance history and UI/browser integration (0130). **Next:** IF-4B.24 external 0131 compatibility. **Remaining:** collector provisioning, native prefill/client pilot and broader mappings. | Publication A: three native real ODK/API cases. B: 29 feature, 26 navigation and three actual browser journeys; denial guard negative/restored, final visuals and one-create/one-confirmation DB proof. Controlled provider; physical devices and operational acceptance remain open. |
| G. Remaining domain mappings and reconciliation | Deployment/customer/inventory owners agree the field evidence needed beyond the initial position slice, including connections/cables/equipment and required test evidence. Reuse existing validation/review/promotion services. Add manual customer/service import and box reconciliation where allocated by the main plan; do not add SmartOLT customer automation. | End-to-end tests prove unique service IDs, no duplicate occupancy/migration on replay, unknown occupancy preserved, approved actual scope tracked separately from estimates, and corrections/reversals retained. Enforce the confirmed one-customer/one-service relationship and unique service IDs. |
| H. Operational release gates | **IF-4B.15 verifies same-cluster disposable logical backup/restore and actual-host read/RLS recovery; standard production targets remain open.** Programme/operations owners complete production retention/export, attachment/secret protection, monitoring, recovery/rollback instructions and combined regression/pilot evidence. Apply the main plan's standard backup/recovery defaults and performance targets; profile actual/projected volumes rather than inventing a record count. | Demonstrated restore and recovery objectives, measured API/user latency and throughput at agreed concurrency and at least twice projected two-year volume, integrated backend/frontend/browser checks, representative pilot and final requirement-to-evidence review. Production release is a separate authorized action. |

### 11.3 IF-5 monitoring work still to implement

These are proposed subdivisions for coordinated planning, all **planned**. Confirm interfaces and ownership before coding; none is completed by the collection API tests.

| Slice | Behavior to deliver | Behavioral acceptance |
|---|---|---|
| IF-5.1 — Workflow definitions and portfolio | Reusable project-monitoring workflow definitions, version/publication rules and a portfolio grouping related projects. A project binds to a published definition; the dashboard selects that definition/portfolio. | Multiple PCC projects share one published workflow without sharing project records; a second workflow can coexist; selection scopes projects and aggregates correctly. Existing project bindings retain defined version behavior. |
| IF-5.2 — Department, role and assignment configuration | Admin configures department pipeline access, staff roles and workflow actions from the frontend using existing RBAC. Capability, role level, assignment, ownership and state jointly govern actions. | A technician can edit permitted items in their own design but cannot approve/reject or delete a whole design; a capable department member still needs the required project assignment. Frontend and direct API denials agree. |
| IF-5.3 — Street deployment verification | Street polygons, asset membership/counting and upstream/shared dependencies with the responsible verification department. Map status/color follows verified street evidence. | One approved deployed street changes status while another stays pending; incomplete boxes/dependencies prevent false completion. Shared whole assets count once under an explicit owning street; other streets use dependency links. Cable-length apportionment remains to be defined; totals reconcile without duplication. |
| IF-5.4 — PCC actual scope and migration confirmation | Initial approximate customer counts, post-deployment approved actual service scope, customer-to-box reconciliation and migration events/confirmation. | Estimates do not count as migrated customers. Corrected/replayed links do not duplicate occupancy/progress. A street/project completes migration only when all applicable actual services are connected and the responsible department confirms. |
| IF-5.5 — Expansion closure and controlled exceptions | Published workflow defines applicable closure conditions. Expansion can finish after verified deployment without customers. Authorized, sufficient-reason handover of incomplete scope records what responsibility transferred and what remains outstanding. | Expansion closes without fabricated customer targets. An exception is scoped, reasoned, approved and audited; outstanding work remains visible and is not relabelled completed. |
| IF-5.6 — Monitoring visibility and integrated pilot | Polygon-only monitoring maps/charts, workflow/portfolio filtering and role-appropriate detail. Other departments see permitted project counts/status; management sees authorized detail; GIS has authorized spatial/download access to field state before approval. | Saved browser/API/DB journeys reconcile counts to records, deny unauthorized edits/exports and distinguish field evidence from approved operational infrastructure. Pilot PCC and expansion through the complete integrated workflow. |

### 11.4 Order, decisions and completion gate


Provisional Android pilot baseline is now supplied: Android 12+, 4 GB RAM minimum, preferred Galaxy A-series/equivalent and Collect v2026.3.4; exact device and compatibility evidence remain a separate milestone. [Decision and physical journeys](../reports/infrastructure-implementation/ANDROID_PILOT_BASELINE_2026-11-14.md). Independent implementation continues.

1. Agree ownership and a current combined baseline (A), then install and verify the shared integration (B). Policy/lifecycle design (C), worker authorization design (D) and client compatibility preparation (E) may proceed independently where they do not edit another owner's files.
2. After the required interfaces are stable, finish the operational policy/worker/client/UI/domain packages (C–G). An unattended scheduler waits for its authorization model; real UI/client journeys wait for the integrated backend they exercise.
3. Implement IF-5 in the named coordinated slices above, respecting its collection, workflow/RBAC, customer-service and street-dependency prerequisites. It must not introduce another approval or inventory engine.
4. Close release gates (H), reconcile every IF-R requirement and produce the final report. Keep an implementation note, evidence, ledger/matrix and handoff after every future implementation slice. Verified isolated work becomes integrated only after combined verification; production rollout requires its own authorization.

Do not reopen settled choices: ODK Central, disposable local pilot, manual customer upload, street-by-street verification, separate departmental/individual authority, reusable monitoring workflows, PCC-versus-expansion completion and the main plan's backup/recovery defaults remain the established direction. On 14 November the user additionally confirmed one customer has exactly one service, uncertain capacity requires a survey before reservation, and shared whole assets count once under one owning street with other streets linked as dependants. See the [decision record](../reports/infrastructure-implementation/DECISIONS_2026-11-14.md).

Decisions/discovery still needed are listed in [main-plan section 13](INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#13-decision-register-and-remaining-discovery-choices): actual supported clients/GIC/production hosting; first equipment/color/optical catalog; local role/delegation and evidence/exception policies; street boundaries, shared-dependency acceptance and cable-length apportionment; approved actual scope/revision handling; and measured sizing/concurrency. Keep work outside this collection/monitoring stream with its programme owner, and record dependencies rather than silently expanding this workstream.