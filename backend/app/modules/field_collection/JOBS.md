# Authenticated discovery jobs (IF-4B.9)

Candidate API/services and staged DDL, isolated worktree only. Every request uses
existing JWT/tenant dependencies and the **current assigned capturer's** active
`asbuilt.capture` authority. General manager/admin capability is not assignment.
Jobs do not store JWTs, refresh tokens, credentials or ongoing delegated identity.
Tokens must pass the existing application's access-token checks; job creation
does not extend token expiry. Current staff/capability is rechecked by the service.
The frozen auth dependency does not inspect Redis refresh-session families, so
immediate access-token invalidation after refresh-family revocation is not added
or claimed. Unattended session revocation remains an integration review item.
There is no scheduler, autonomous principal or shared startup registration.

All paths below are relative to `/work-items/{id}/discovery-jobs`:

| Request | Body | Meaning |
|---|---|---|
| `POST /` | `{idempotency_key: UUID}` | Create a finite cycle job; 201; same work/key replays original metadata |
| `GET /{job}` | none | Safe state/counters and latest ten immutable events |
| `POST /{job}/claim` | `{}` | Commit one five-minute lease; returns its nonce and expiry, with no-store caching |
| `POST /{job}/step` | `{lease_token: UUID}` | Prepare one page or capture one saved candidate; atomically record progress/outcome |
| `POST /{job}/cancel` | `{}` | Cancel nonterminal job and invalidate its lease; terminal replay is historical |

Submit the claim in one committed request before submitting a step in a new
request. Do not wrap claim plus step in one service transaction: that would hold
job locks during source I/O. A private executor may drive these requests using
its actual current assigned-user authentication. It cannot replace that with a
remembered user ID or assume a job row grants future login authority. This slice
adds no refresh-token or service-credential mechanism.

One active READY/RUNNING/RETRY job per tenant/work. Same-key creation replays even
after termination; a new explicit key starts another job when no active job
exists. It resumes the existing saved page/checkpoint if present. The job records
its starting cycle and succeeds when that cycle has ended, including completion
by another authorized request. It does not certify deployment, GPS, optical tests,
inventory or customer migration. Explicit forward and separately assigned review
remain required.

Initial bounded defaults, enforced by services/DDL:

- One-hour immutable job deadline; five-minute leases capped by that deadline.
- Fifty claims/steps maximum. Three consecutive retryable failures pause the job.
- First retry waits thirty seconds, second waits 120 seconds. No caller-supplied
  lifetime, attempt limit, actor, provider URL, cursor, filter or page identity.
- Source/local HTTP 503 uses coarse `SOURCE_UNAVAILABLE`; that code is a sanitized
  retry class, not a forensic assertion that a remote server caused the failure.
  Pending media/conflicted evidence uses `EVIDENCE_BLOCKED`. Both retain the saved
  page and raw evidence. Other known authority/scope errors pause as `SCOPE_CHANGED`.
- Success resets consecutive failures. An expired RUNNING lease counts as a failed
  attempt when reclaimed; after three it pauses as `LEASE_EXPIRED`. An exhausted
  claim/step budget pauses as `STEP_LIMIT`. A claim after deadline records EXPIRED.

States are READY, RUNNING, RETRY, PAUSED, SUCCEEDED, CANCELLED and EXPIRED. Claim
while leased/not due returns 409 without source I/O. Claim of a terminal job
returns historical metadata with no lease. Expiry is evaluated on claim/step;
GET does not mutate overdue jobs. PAUSED is terminal for this job: investigate
the retained evidence/scope and explicitly create a new key after reconciliation.
There is no silent skip/reset, remote acknowledgement or infinite retry loop.

Claim is a short row-lock transaction. Processing performs provider I/O through
existing discovery/intake before mutation locks, then follows design -> connection
-> work/target -> checkpoint/receipt -> job ordering. The final job lock rechecks
state, nonce and **current database time after lock acquisition**, lease expiry
and job deadline. Cancellation or replacement lease during I/O makes local
checkpoint/association/job changes roll back. Independent raw inbox evidence
remains durable and can be recovered by later authorized work. Duplicate step
requests can perform redundant reads, but only one valid lease outcome commits.
An unknown exception leaves the claimed job recoverable after expiry, with no
local checkpoint advancement from the failed transaction.

Every transition and event commit together. Events are SELECT/INSERT-only;
job identity, initial cycle and deadline have no app UPDATE grant. Tenant-safe
job/work/page FKs, unique active index and FORCE RLS protect stored scope. Public
status omits source IDs, raw values, page/cursor and lease nonce. The lease nonce
is not an authentication credential and cannot bypass current JWT/assignment.
Current staff/assignment are rechecked before final writes; revocation can leave
a claimed row waiting for expiry/reconciliation without allowing progress.

Installation/current-baseline migration/backfill/downgrade, user-FK hardening,
unattended durable delegation/session lifecycle, scheduler, operational alerting,
production retention/rate/load/restore and native client/UI remain pending. This
is a bounded job API, not an installed background worker or production error queue.
See [discovery](DISCOVERY.md) and the
[implementation note](../../../../docs/reports/infrastructure-implementation/IF-4B.9-implementation-note.md).
