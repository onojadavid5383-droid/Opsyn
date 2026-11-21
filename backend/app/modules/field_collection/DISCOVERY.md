# Checkpointed discovery (IF-4B.8)

Candidate API/services and schema in the isolated worktree. No scheduler,
background principal, shared startup, Celery registration or product migration.

| Request | Purpose |
|---|---|
| `GET /work-items/{id}/discovery` | Current local checkpoint version/cycle and last page progress |
| `POST /work-items/{id}/discovery-pages` with `{checkpoint_version: integer}` | Verify current source/local scope; retain one immutable page for that checkpoint; 201 |
| `POST /work-items/{id}/discovery-pages/{page}/capture` with `{}` | Process at most one candidate through existing intake, or finish an empty page; 200 |

All use existing JWT/tenant/current staff and `asbuilt.capture`, with actual
capturer assignment. Reviewers/unassigned administrators have no processing
bypass. Requests cannot supply actors, source URLs, filters, cursors, receipt
IDs or candidate identities. Old checkpoint versions conflict; refresh status.
The registration hook still requires a restricted inbox for capture.

Discovery requests a fixed five-row OData page, filtered to the bound source
collector, selecting only instance ID, work reference, box code and source
submitter ID. Current exact form/XML, open-form App User access, work, package,
artifact/binding and unchanged target are required. Matching work references
yield candidate IDs; unmatched row values are discarded rather than retained
as evidence or exposed to callers. Provider continuation tokens can encode source
position identifiers; these remain private paging metadata, never public API data.
Malformed references/identities,
wrong actor/box, unexpected row counts or an unverified continuation fail closed.
Discovery currently supports simple letter-leading ASCII reference/code field
keys; other XForm key shapes need a verified OData mapping before discovery use.

The response cap is 256 KiB, cursor cap 4096 printable ASCII characters. The
adapter inspects `@odata.nextLink` but never follows it as a URL: same origin,
path, collector filter, selected fields, page size and unique query keys are
required. It keeps only the opaque skip token and rebuilds the next request on
the configured endpoint. Repeated/self-looping continuations are refused.
Current Central source declares OData submitter IDs as `Edm.String`; discovery
requires their canonical decimal string. Submission-management REST IDs remain
integers. No unsupported `$orderby`/skip-token combination is requested.

Preparation commits the matching instance IDs and next cursor before processing.
Retrying preparation reuses that saved page while its checkpoint is unchanged;
changed live feed contents cannot replace its candidates. Tokens, candidates,
unmatched source data and provider response bodies are not returned by these APIs.
Page/progress responses expose only assigned counts, state and a blocked local
receipt ID/status when applicable.

Capture processes one saved instance ID per request using existing pinned
XML/media intake and its independently committed raw inbox, followed by the
request transaction's work association. Exactly one intake avoids network I/O
under locks retained from an earlier intake in the same transaction. Network
probes finish before the design/connection/work/target/checkpoint locks. Current
local authority and source mapping are rechecked before recording progress.

Attempts are append-only observations. A candidate progresses only with a
recorded ready attempt whose referenced receipt is currently RECEIVED with no
issues. Pending media/review/conflicts retain their receipts/associations and
return `blocked_receipt` without consuming the candidate or advancing the feed.
The next step selects the first unready index, including one that became
conflicted after earlier capture. A corrected current source revision can add a
new ready attempt; earlier conflicted evidence and attempts remain intact.

Before completion, lock referenced receipt rows in stable ID order and recheck
current readiness. Only a fully ready page gets an immutable completion and
checkpoint update together with the last association/attempt. A failure rolls
back local progress; already durable inbox bytes remain recoverable by retrying
the same page. There is no remote acknowledgement, deletion or automatic forward/
acceptance. RECEIVED is raw evidence state, not field validation or approval.

Concurrent retries reuse one page, canonical receipt association and completion.
They may repeat bounded provider reads; deduplication and checkpoint version
locking protect local effects. Different current source revisions remain separate
receipts, and discovery is not a distributed snapshot/latest-state guarantee.
Completed page replay returns historical progress without provider reads; current
active staff/capturer assignment is still required. Later source conflict does
not rewrite historical completion. Existing receipt status/review gates remain
authoritative for current evidence.

At end of feed, checkpoint version and cycle increase and cursor resets. The
next requested pass starts from the beginning to revisit edits/late media; this
is a conservative repeated full scan, not a timestamp watermark or an infinite
background poll. Source ref/collector changes can pause a prepared page for
manual reconciliation; no arbitrary skip/reset or quarantine-approval API exists.

Schema: mutable checkpoint columns have narrow UPDATE grants; immutable pages,
attempts and completions have SELECT/INSERT only. FORCE RLS and composite FKs
bind page/work and local receipts to the same tenant/assignment. Stage it only
in generated disposable test DBs; production migration/backfill/downgrade and
user-reference hardening require coordination.

Use these explicit services with authenticated request context. A future queued
worker needs a separately verified durable authorization/delegation model, tenant
session setup, bounded retries/backoff and startup ownership. Never run a generic
privileged daemon using a remembered staff ID or a client-supplied cursor.
Current rate/retention/load/restore, closed-form/retirement policies, operational
error queues, native client pilot/UI and combined baseline verification remain
pending. Single-page source problems return errors without checkpoint progress;
operator investigation can still use Central's authorized interface.

References: [official OData contract](https://docs.getodk.org/central-api-odata-endpoints/)
and the local pinned official Central source at commit
`de0d2a07fd7c9ff698cbc312e550dd40ff058340`, recorded in the implementation note.
