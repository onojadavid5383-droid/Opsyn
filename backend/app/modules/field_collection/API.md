# Collection API candidate (IF-4B.3)

This is an explicitly registered backend API, tested in an isolated app. It is
not installed in the shared main application and has no frontend screen yet.
Importing the module creates no routes, credentials, database objects or workers.

An operator supplies `CollectionRuntime` with immutable `ServerProfile` values.
Each profile wraps an existing `CentralConfig`: an approved tenant, HTTPS origin,
Central project, scoped token and optional CA file. Load these from the approved
server secret source. This module adds no secret-file loader, credential database
or token-management UI. Profile configuration and adapter factories are trusted
server inputs and must never come from a request body.

After standard application exception registration, the integration owner calls
`register_collection_api(app, runtime)`. Default prefix is
`/api/v1/field-collection`. The hook also installs the existing narrow receipt
review error handler. Registration is single-use; requests refuse with 503 when
the connection table or enabled review guard is missing. This readiness check
does not replace the coordinated migration/role-grant review.

| Endpoint | Capability / assignment | Result |
|---|---|---|
| `GET /profiles` | `settings.admin` | Approved profiles for the authenticated tenant; no tokens/CA paths |
| `POST /connections` | `settings.admin` | `{profile_id}` selects an approved target; retry reuses the existing tenant/profile connection |
| `GET /connections` | `settings.admin` | Connection metadata, bounded UUID-cursor pagination |
| `PATCH /connections/{id}` | `settings.admin` | Strict `{active: boolean}` enables/disables transfer; immutable target/profile metadata |
| `POST /work-items` | Current `deployment.update` plus project owner or `settings.admin` | Atomic assignment/reference binding/audit with retry key; [issuance contract](ISSUANCE.md) |
| `POST /publications` | Current `forms.admin` | `{policy_id,idempotency_key}` prepares an approved export with actual pinned validation; [publication contract](PUBLICATION.md) |
| `GET /publications/{id}` | Current `forms.admin` plus preparer or `settings.admin` | Safe prepared/confirmed metadata |
| `POST /publications/{id}/publish` | Same publication assignment | Strict `{}`; publish/reconcile stored validated artifact, atomically confirm local registration |
| `POST /work-items/{id}/deliveries` | Current `asbuilt.capture` and assigned capturer | `{idempotency_key}` issues an audited manual-entry brief; [delivery contract](DELIVERY.md) |
| `GET /work-items/{id}/discovery` | Current `asbuilt.capture` and assigned capturer | Safe local checkpoint/page progress; [discovery contract](DISCOVERY.md) |
| `POST /work-items/{id}/discovery-pages` | Same capture assignment | `{checkpoint_version}` prepares one bounded source page |
| `POST /work-items/{id}/discovery-pages/{page}/capture` | Same capture assignment | Strict `{}` captures at most one saved candidate and atomically advances local progress when complete |
| `POST /work-items/{id}/discovery-jobs` | Current assigned capturer with `asbuilt.capture` | Finite retry job with UUID key; [job contract](JOBS.md) |
| `GET /work-items/{id}/discovery-jobs/{job}` | Same capture assignment | Safe job state/counters and latest ten events |
| `POST /work-items/{id}/discovery-jobs/{job}/claim` | Same capture assignment | Strict `{}`; commit a bounded lease before source I/O |
| `POST /work-items/{id}/discovery-jobs/{job}/step` | Same capture assignment and current lease | `{lease_token}` processes one existing discovery step with cancellation/expiry fencing |
| `POST /work-items/{id}/discovery-jobs/{job}/cancel` | Same capture assignment | Strict `{}`; invalidate a nonterminal job lease |
| `GET /work-items` | Current capture/review capability and corresponding assignment | Bounded assigned work metadata |
| `GET /work-items/{id}` | Current capability and capture/review assignment | Work metadata; unrelated callers receive 404, including unassigned admins |
| `GET /work-items/{id}/receipts` | Same assignment check | Dispatched receipts, plus intake-associated pending receipts when installed; no XML/media/answers |
| `POST /work-items/{id}/receipts/{receipt}/forward` | Assigned capturer with current `asbuilt.capture` | Strict empty `{}` body; server resolves the connection/adapter, then calls the existing bridge |
| `POST /work-items/{id}/receipts/{receipt}/review` | Separately assigned reviewer with current `deployment.update` | `{decision: ACCEPT\|REJECT, note?}` delegates to guarded existing review |
| `POST /work-items/{id}/intake-binding` | Assigned reviewer with current `deployment.update` | Configure the required published work-reference field; immutable/idempotent mapping |
| `GET /work-items/{id}/intake-binding` | Current capability and assignment | Safe binding metadata |
| `POST /work-items/{id}/capture` | Assigned capturer with current `asbuilt.capture` | `{instance_id}` fetches and retains scoped source bytes using the configured restricted inbox |

The optional [managed startup boundary](STARTUP.md) gates these routes on verified
installation and owns inbox-pool cleanup. Shared application registration remains
pending; direct registration remains available for explicit isolated integration.

All routes use existing JWT/user/tenant dependencies and request transactions.
The client cannot provide authenticated caller, tenant, URL, remote project,
credentials or adapter arguments. Issuance explicitly selects capturer/reviewer
and scoped collector assignments, with server-side authority checks. Unknown
body fields fail validation. General capability alone does
not grant a work-item assignment. Read projections never include raw source
payloads, reported answers, media or provider credentials. Review responses are
the existing authorized submission response, which includes the position being
reviewed; they are not unrestricted source exports.

Connection identity is `(tenant, profile_id)` and creation is retry-safe under a
unique constraint. Public target/project metadata is pinned at creation. Token
rotation may preserve a profile's target; changing its origin/project requires
reconciliation rather than silently rebinding existing evidence. Creation and
actual transfer-state changes append actor-stamped events in the same transaction.
Repeated creates/toggles do not duplicate those events. There is no delete API.

The candidate schema gives app code only SELECT/INSERT and UPDATE of `active`
on connections. Assignment/source links remain immutable under app grants.
Tenant/project FKs bind publications and work items to a registered connection.
The creation API verifies actor tenancy through existing authentication; shared
user-reference constraint hardening remains part of the coordinated migration.

Forwarding still checks current collector authority outside row locks. Where
the connection registry exists, it then follows the existing design-first lock,
checks the registered connection under FOR SHARE, and only then locks work and
receipt. Disabling transfer while provider authority is being checked is caught
before dispatch. If a forward already holds that share lock, deactivation waits
for its transaction to finish. No network request runs under the connection lock.

Disabling a connection stops transfer, not review of retained evidence. Existing
source status, reviewer assignment, variation and stale-base gates still govern
review. Disabling a work item itself is a different state and retains the existing
review-boundary rules. No connection action verifies installation, completes a
project or publishes infrastructure.

IF-4B.4 adds on-demand source fetching and pending receipt status for explicitly
referenced work. Supply the restricted inbox to the registration hook; see
[intake contract](INTAKE.md) for exact artifact/provenance, transaction and retry
rules. Without that schema/inbox, capture is unavailable and earlier routes retain
their existing behavior.

Not included: publication/configuration frontend,
discovery/assignment of arbitrary raw undispatched receipts, polling/worker,
actual mobile client, late-version/form-assignment revocation policy or shared
startup/migration registration. IF-4B.5 adds issuance against an already registered
publication; use `IF_COLLECTION_ISSUANCE=1` for its isolated behavioral suite.

IF-4B.6 adds explicit prepare/publish/status requests. Supply trusted export
policies and pinned local validator configuration through `publication_runtime`;
request bodies cannot supply artifacts, allowlists, validation claims or local
tool paths. See [publication recovery semantics](PUBLICATION.md) before enabling:
PREPARED survives remote success followed by local failure, and retry reconciles
the same remote identity. Use `IF_COLLECTION_PUBLICATION=1` for isolated real-
validator/API/DB verification; controlled Central transport is not a device pilot.

IF-4B.7 adds minimal manual assignment briefs, not native form import/prefill.
It checks an exact open Central form and explicit App User form access before
issuing reference/box values, then rechecks local authority/state under locks.
No GPS/evidence or tokens are prefilled/exported. Retried briefs still require
current authority; issuance records do not prove device receipt or field completion.
Use `IF_COLLECTION_DELIVERY=1` for the isolated delivery/affected behavioral batch.

IF-4B.8 adds request-authorized bounded discovery and recovery. A committed page
precedes processing, current receipt readiness governs progress, and partial/
conflicting media cannot consume a candidate. End-of-feed resets for a future
full pass. No source URL/cursor/actor comes from request bodies, and no scheduler
or unattended service identity is installed. Use `IF_COLLECTION_DISCOVERY=1`;
see the discovery contract for source continuation, replay and transaction limits.

Use `IF_COLLECTION_API=1` with the disposable bridge harness. It installs the
staged connection schema only in a new generated test DB and exercises eight
new API journeys plus four affected concurrency/rollback/stale checks. The
earlier 23-case suite remains separately reproducible with `IF_REVIEW_GUARD=1`;
this focused slice does not relabel that earlier result as a new full run.

### Deployment package compatibility (IF-4B.21)

Since core 0130 a design may contain several released packages. New position
work records the assigned asset's explicit deployment_id, after the existing
design lock and before any immutable assignment is written. Delivery, intake,
discovery and forwarding check that pinned package, rather than selecting
whichever package is currently open. New side effects are refused once that
package closes, even while another package remains open. Existing successful
issuance/forward replays retain their original identity and do not create work.

An asset moving to another package requires reconciliation. Delivery/discovery
check package membership both before source I/O and under the final locks;
intake/forwarding refuse mismatched membership before association/dispatch.
Source reads remain outside mutation locks. This does not add a package engine,
change schema/grants or complete installation/physical-client acceptance.
Verification and any retained failures are recorded in the workstream's
IF-4B.21 implementation note; a design alone is not completion evidence.

### Coordinator choices and retained issuance (IF-4B.23)

`GET /issuance-options/designs`, `/connections`, `/targets`, `/staff` and
`/publications` support the existing issuance request. They use current
deployment.update plus project ownership or settings.admin, expose bounded
UUID-cursor pages (default 25, maximum 50), and perform no provider I/O or writes.
Connection/target/staff reads require design_id; publication reads also require
connection_id. Staff/publication filtering may produce an empty page with more
scanned rows available: use next_cursor, not the last visible row.

Staff choices expose username and canonical can_capture/can_review flags, not
emails or source identities. Form choices expose only registered/exported mapping
field names/types/required flags, not raw snapshots/XML or customer answers.
Selecting a choice does not grant a permission. POST /work-items still checks
current project/source/local authority and the distinct capturer/reviewer.

`GET /issued-assignments` and `/issued-assignments/{work_item_id}` retain minimal
coordination metadata for current owners/administrators with deployment.update.
Closed packages/forms do not delete issuance identity. Source actor IDs, request
hashes, retry keys, credentials and evidence are omitted. can_open_work is true
only when the current caller has the actual capture/review assignment and its
capability. An unassigned issuer/owner can read coordination metadata while the
ordinary assigned-work/evidence API still denies them. Current owner loss or
capability revocation removes coordination visibility.

The coordinator UI lives under /field-collection/assignments. Creation requires
separate confirmation; an uncertain result freezes the exact body/key for retry.
Retained detail URLs recover confirmed identity after reload. Manual collector
instructions and separate evidence review remain distinct. Source-controlled
browser proof is not Android/physical-client compatibility evidence.
