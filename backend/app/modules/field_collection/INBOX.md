# Raw evidence inbox contract (IF-4A)

This module captures source evidence. It does not authorize users, validate engineering/customer facts, approve deployment, or publish inventory. `RECEIVED` means bytes are locally retained, not that business validation passed.

## Flow

1. A trusted caller authorizes a tenant-owned Central connection/project and selects the exact published artifact. Register its immutable schema/version/XML fingerprint using `ReceiptInbox.register_publication`.
2. `CentralAdapter.capture_submission` reads one named submission's metadata, then version-specific XML/attachments. Filenames are quoted as path components, responses are streamed under limits, and missing media stays explicit. No remote acknowledgement or polling cursor is advanced.
3. `prepare_receipt` checks the envelope and preserves malformed/mismatched raw XML as review evidence. Reported values remain strings. Later domain validation must handle types, GeoJSON coordinate conversion, current permissions, assignments, package state and stale-base checks.
4. `ReceiptInbox.capture` atomically stores the canonical receipt, immutable observation and actual media bytes. Return occurs only after commit. A worker may advance its own durable checkpoint only after that result; no worker/checkpoint infrastructure is registered in this slice.

## Identity and states

Receipt identity: tenant + connection + Central project + form + logical instance + revision. Revision ID is separate from form version and logical instance ID. Each exact source observation (XML, metadata and media fingerprints) is unique within its receipt. Different revisions remain separate and must not become separate migration completions without domain reconciliation.

| State | Meaning |
|---|---|
| PENDING_MEDIA | A declared filename has no retained content yet |
| RECEIVED | Structurally consistent source and all declared media bytes retained; business validation still pending |
| REVIEW_REQUIRED | Invalid XML, mismatched form/version/instance, missing fields or unsupported source shape |
| CONFLICT | Different XML or media bytes were observed for the same source revision; prior and conflicting observations remain retained |

Completion is monotonic for identical XML: replaying an older partial observation does not discard retained media. Source deletion/revocation/current-authority decisions belong to the later review/retirement policy; this is not automatic approval. Conflicts are sticky in the capture service. The database offers no `ACCEPTED` inbox state.

Scope errors, unsafe filenames, duplicate attachment names, unsupported source IDs and oversize envelopes fail without acknowledgement. XML up to 2 MiB, each attachment up to 10 MiB, total attached bytes per observation up to 25 MiB, at most 100 attachments and 64 KiB source metadata. Database hashes are generated from actual bytes. All data, including device/submitter metadata, is private evidence: no raw payloads in logs or summary reports.

## Staged database integration

`inbox_schema.sql` is a reviewable schema contract used only in generated disposable databases inside `opsyn-if-inbox-test`. No application code runs it on startup and no global Alembic revision is allocated. Coordinate the production migration, tenant/connection/form foreign keys, API/worker registration, role grants, retention/backups and restore checks before application use.

All four tables FORCE row-level security using the established `app.tenant_id` transaction context. Restricted test role has select/insert plus receipt status-column updates only; observations/media cannot be edited/deleted. Composite tenant keys prevent cross-tenant evidence links. Pools must not use a superuser/BYPASSRLS role. Only a trusted service may establish tenant context; the ability to pass a UUID is not authentication or departmental permission.

## Verification and remaining boundary

See `docs/reports/infrastructure-implementation/IF-4A-implementation-note.md` for real database/negative-policy and live Central evidence. This slice has no design/deployment dependencies in its runtime imports. IF-4B must use existing form/deployment/quality services, preserve installer/reviewer separation and stale-version checks, and record any receipt-to-domain link transactionally. Actual Android/KoboCollect compatibility and full application integration remain unverified.
