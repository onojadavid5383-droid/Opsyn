# Assigned intake candidate (IF-4B.4)

This extends the explicitly registered collection API for already-issued work
items and **known Central instance IDs**. It does not discover submissions, poll,
schedule workers, publish forms, issue work, operate a mobile device or install
anything in the shared application.

The integration owner supplies the same restricted `ReceiptInbox` to
`register_collection_api(app, runtime, inbox=inbox)`. The owner manages its pool
lifetime. Capture checks that its effective DB role is neither superuser nor
BYPASSRLS. A missing inbox/schema refuses capture. Credentials, URLs, projects,
actors, raw XML and media remain server inputs, not request-body choices.

## Required form and binding

A workflow form reused across projects needs an explicit work-item reference.
Box codes and collector identity alone can be shared across projects/work items.
Use an existing **published, required string/text field**, distinct from box-code
and position fields. The collected value must equal the canonical work-item UUID.
The exact field key is configurable; it is not hardcoded into the compiler.

The assigned reviewer with current `deployment.update` configures the binding:

```text
POST /api/v1/field-collection/work-items/{work}/intake-binding
{"reference_field": "work_item_ref"}
```

Repeating the same binding is safe. Bindings are immutable and actor-stamped;
changing the mapping requires new work, not rewriting evidence history.
`GET` at that path returns safe binding metadata to an assigned, currently
permitted capturer or reviewer. No form XML or answers are returned.

When the intake schema is installed, the controlled publication-registration
library stores exact artifact XML and manifest with the existing immutable
publication mapping. It checks both bytes on retry, including policy provenance.
Intake loads that stored artifact and checks it against the published snapshot,
work item and publication digest. It never rebuilds an export from mutable form
display metadata or treats an integrity hash as an authorization signature.
Older mappings lacking an artifact require controlled registration/backfill.

## Capture, persistence and status

The assigned capturer with current `asbuilt.capture` requests:

```text
POST /api/v1/field-collection/work-items/{work}/capture
{"instance_id": "uuid:00000000-0000-0000-0000-000000000011"}
```

The server resolves the registered connection, downloads one revision through
the existing version-pinned adapter and rechecks collector authority. HTTP occurs
before row locks. It then follows the existing design → connection-share → work
lock order, rechecks current staff/assignment/package/form/connection state, and
compares the submission's work UUID, source submitter and assigned box code.
Wrong or unresolvable assignment evidence is refused without retaining it through
this endpoint. Central retains that source for a separately authorized recovery
process; this API does not acknowledge or delete it remotely.

Raw inbox storage commits first, using existing append-only XML/media observation,
replay, partial-media and sticky-conflict rules. A second association is written
in the caller's request transaction. The result is exposed only through the
existing request transaction boundary. If linking fails, the request fails while
raw evidence remains durable; repeating the same instance recovers its canonical
receipt and links it. Do not wrap intake in a caller that acknowledges its result
without committing that transaction. No remote watermark is advanced here.

Concurrent retries serialize through the existing design lock and receipt
uniqueness. A receipt may bind to only one work item; an earlier dispatch to other
work requires reconciliation. Configured work cannot forward a receipt without
the matching intake association, and a receipt associated with other work is
refused even through a legacy unconfigured work item.

`GET /work-items/{work}/receipts` now returns safe status for captured **and**
dispatched receipts, deduplicated and bounded with the existing UUID cursor.
Before forwarding, `submission_id` and `review_status` are null. Raw XML, answers,
source metadata and media are not returned. The canonical receipt's source state
may be RECEIVED, PENDING_MEDIA, REVIEW_REQUIRED or CONFLICT. None means business
validation, approved deployment, installation verification or project completion.

Complete matching receipts still use the existing explicit forward/review APIs.
Missing media can complete on another capture; contradictory bytes remain a
conflict. Changing remote revisions produces distinct retained receipts and still
uses existing correction/review rules. This is one pinned revision per request,
not a guarantee of the latest remote state across concurrent server edits. Late
version and automatic discovery policies remain future coordinated work.

## Installation and recovery boundary

`intake_schema.sql` is a disposable-test candidate, not a global migration.
It adds exact publication artifacts, immutable intake bindings and receipt-work
associations with tenant-safe FKs, FORCE RLS and FK/status-list indexes. App code
receives SELECT/INSERT, with no update/delete grant on these records. Shared
migration/backfill/downgrade and user-reference hardening still need coordination.

The test mode is `IF_COLLECTION_INTAKE=1`. It uses actual JWT/RBAC, PostGIS,
artifact storage, inbox commits and existing domain review, with controlled
provider HTTP transport. Earlier real Central protocol/intake evidence remains
separate; this suite is not a new live Central, socket/browser or mobile run.
Automatic worker/checkpoint recovery and a frontend are not provided by this
on-demand slice.
