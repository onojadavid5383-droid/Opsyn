# IF-4A implementation note — durable evidence inbox

Date: 11 November 2026 (Africa/Lagos). Status: verified as an isolated capture/inbox slice; application integration pending.

## Scope and criteria before implementation

User authorized the next phase. IF-R1/R2/R3/R4/R7/R8; main-plan §§5.1–5.3, 8.7, 9, 11. Split IF-4 into independent **A: source capture and durable receipt**, and dependent **B: authorized handoff into existing deployment services**. Actual mobile-client testing remains outstanding in IF-3; it is not required to test server-side receipt of the already verified Central/OpenRosa protocol. No mobile or full IF-4 completion claim follows from this slice.

Acceptance: version-pinned Central XML/media download; original bytes retained in PostgreSQL; missing media stays pending; complete media may arrive on retry; exact replay and concurrent retries do not duplicate receipts/observations; different revisions stay distinct; conflicting XML/media cannot overwrite earlier evidence; observed conflicts are retained; writes are atomic and recover after interruption; missing/cross-tenant database context is denied; no acceptance/inventory transition exists in this inbox.

## Ownership and schema boundary

Work remains in `field_collection`, field_collection-named tests and this report namespace. Other agent acknowledgement remains unconfirmed; main deployment work is uncommitted beyond this worktree's baseline. Read-only source review confirmed existing `deployment.submissions.submit/accept`, stale-base and quality/evidence gates. Do not copy or modify these services. IF-4B must reuse them after interface/baseline agreement.

An additive schema contract will be stored inside the owned module and applied only to a disposable isolated test database. It is not an application Alembic migration, must not auto-install at application startup and must not run against existing Opsyn/Central databases. Production migration allocation, tenant/form foreign-key integration and app route/worker registration remain integration work. This avoids claiming a free migration ID while 0127 exists in the other checkout.

Use PostgreSQL/RLS and local lifecycle guidance plus verification/debugging skills. Record actual results, commands, schema limits, test data and operational limitations after verification. No shared source or dependency edits, commits or deployment authorized by implication.

## Implemented

- `receipts.py`: explicit trusted scope/source contracts, bounded UTF-8 XML/metadata/media handling, raw-byte preservation, structured review reasons, reported strings and stable observation fingerprints. Invalid XML/version/identity is retained for review; unsafe/oversize envelopes fail without acknowledgement.
- `central.py`: bounded streamed reads of one submission's version-pinned XML and attachments, preserving logical instance versus revision and explicitly missing media. No polling cursor, acknowledgement or workflow change.
- `inbox_schema.sql`: staged private schema with immutable publication mappings, canonical receipts, append-only source observations and media. Generated hashes derive from actual bytes. Composite tenant keys and FORCE RLS follow the current application context pattern.
- `inbox.py`: transactional registration/capture; exact replay reuses existing records; row locking serializes concurrent attempts; partial media can complete; original/conflicting observations remain retained; capture returns only after commit. No inbox `ACCEPTED` state or operational write.
- Unit/HTTP contract tests, nine real-database journeys, isolated PostGIS Compose/configuration and a repeatable runner. [Module contract and limits](../../../backend/app/modules/field_collection/INBOX.md).

## Skills and working pattern

Applied local lifecycle and verification guidance; read PostgreSQL RLS, policy-performance and short-transaction references. HTTP calls occur before database transactions. No frontend chunk, new dependency or subagent was needed. Schema changes stay in the owned package/test environment; no occupied Alembic revision or shared ledger/handoff was edited.

## Verification and evidence

Executed in `C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection` on branch `feat/infra-field-collection`, base `3bcafba9254b5d775ef232c75057883a439080a1`.

```powershell
python docs/reports/infrastructure-implementation/pilot/prepare_inbox.py
docker compose --env-file .if-tools/inbox-test/.env -f docs/reports/infrastructure-implementation/pilot/compose.inbox.yml up -d --wait --wait-timeout 40
docker compose --env-file .if-tools/central-pilot/.env -f docs/reports/infrastructure-implementation/pilot/compose.yml start
python docs/reports/infrastructure-implementation/pilot/verify_inbox.py --live-central
python docs/reports/infrastructure-implementation/verify_field_collection.py --java .if-tools/python/jdk4py/java-runtime/bin/java.exe --jar .if-tools/python/pyxform/validators/odk_validate/bin/ODK_Validate.jar --jar-sha256 92756ea4aed195355a07e5572f025f0921a31282387a870ae63e1f5cdf37e0c3
& .if-tools/python/bin/ruff.exe check backend/app/modules/field_collection backend/tests/unit/test_field_collection_*.py backend/tests/integration/test_field_collection_inbox_db.py docs/reports/infrastructure-implementation/verify_field_collection.py docs/reports/infrastructure-implementation/pilot --config backend/pyproject.toml
```

Results: **34 focused tests, 9 database tests, zero skips; lint passed.** Real ODK parser regression and in-memory wrong-mapping negative/restoration remain green. Original missing-module red check: IF-4A-red.txt. [Database test results](evidence/IF-4A/database-tests.txt), [summary and real Central capture](evidence/IF-4A/summary.json), [full focused suite](evidence/IF-2/tests.txt).

Real database role `if_inbox_app` is neither superuser nor BYPASSRLS. Tests prove absent/cross-tenant context denial, tenant-safe foreign keys, immutable evidence privileges, concurrent replay, pending-media completion, conflict preservation, distinct revisions, malformed XML review and rollback after actual media INSERT followed by injected failure. Disabling RLS on the generated test database made the isolation test fail; restoring it made the same test pass: [red proof](evidence/IF-4A/rls-red.txt), [restored proof](evidence/IF-4A/rls-restored.txt). Policies were restored in a `finally` block.

Real source-to-database journey reused the retained Central pilot submission. Version-pinned XML and two media attachments were downloaded, retained byte-for-byte in the separate inbox database and replayed without a new receipt/observation. No Opsyn deployment/inventory state changed. This is actual Central + PostgreSQL, not a mock-only integrity test; the source client remains the earlier Python OpenRosa pilot, not Android/KoboCollect.

## Fixed

No unrelated application defects. New SQL filename checks use explicit slash/backslash rejection instead of ambiguous regex escaping. No pre-existing test failures were hidden; isolated runs emit Windows asyncio slow-callback diagnostics under load but completed successfully.

## Recovery, scope and remaining work

Test database uses independent project `opsyn-if-inbox-test`, loopback port 55438 and generated `if_inbox_<hex>` databases. Private credentials stay in ignored `.if-tools/inbox-test`. New databases are retained for reproducibility; no existing app/Central schema or data was reset. The runner never auto-applies candidate DDL to Opsyn. Runtime is stopped after verification with volumes retained. See [pilot README](pilot/README.md) for start/stop commands.

Receipt/review values are not domain validation: actual staff/department assignment, revoked-collector policy, stale asset/package checks, typed/geometry mapping and installer/reviewer separation must be enforced in IF-4B through existing services. The inbox neither overrides nor duplicates these engines. Publication/connection registration requires a trusted authorized caller. No API/worker/UI, automated paging/checkpoint, production migration/FKs, retention scheduler, full app CI, production Python 3.12 runtime or recovery/load certification is claimed. Production integration remains gated by shared ownership/baseline agreement; existing source still has uncommitted deployment work absent from this worktree.

Next: IF-4B receipt-to-existing-domain review adapter after interface/baseline agreement; actual field-client validation remains tracked in IF-3. Keep main-plan requirements open until integrated behavior is directly verified.
