# Versioned collection migrations

Revision `if_collection_0001`, parent `0129`, lives in this module's
`migrations/versions/`. IF-4B.14 registers that location in main's default graph,
followed by `if_collection_0002` for narrow core-role guard access. User handover
is confirmed; the main factory and operator bindings are integrated. No numeric
revision after 0129 is reserved and no development/production DB is upgraded by
the tests. See [host installation](HOST.md) for schema-only upgrade, explicit
restricted-role binding and configured activation. The original IF-4B.10
candidate's frozen implementation below remains unchanged.

The revision freezes the ten earlier owned SQL scripts under `migrations/sql/v0001`
and pins their ordered manifest and individual SHA-256 hashes. Every asset is
verified and parsed before installation. The statement reader preserves quoted
semicolons, comments and PL/pgSQL bodies. These assets and `migration_support.py`
form the versioned implementation; future changes require a new migration.
Do not edit an applied revision or execute these SQL assets directly.

The online migration owner must inspect all tenants. `row_security=off` makes
preflight fail for an owner whose role cannot see through FORCE RLS, instead of
treating hidden evidence as absent. Application/inbox roles remain non-owner,
non-superuser and non-BYPASSRLS. A transaction advisory lock serializes this
candidate's maintenance operations. Offline SQL export cannot skip online
source-marker/schema/evidence checks.

The worktree's committed lifecycle history ends at 0118. The test overlay supplies
the inspected uncommitted parent history through 0129; do not add this version
location to that older default history and assume its parents are available.
The integration owner must first supply the approved parent lineage.

Upgrade refuses an existing `fc_inbox` namespace rather than adopting unknown or
staged data. It also refuses existing `if:` source markers requiring reconciliation.
The new installation contains 21 FORCE-RLS tables, the receipt-review trigger and
tenant-safe references to public domain records. Composite tenant/user FKs cover
all actor fields; publication mappings also reference the matching tenant/form
version. Identity/evidence and actor/event history remain immutable to runtime
roles. Existing public records are not rewritten or silently backfilled.

If an existing staging namespace or legacy source markers are present, inventory
and reconcile them with the owning team first. There is no generic adoption,
destructive cleanup or production backfill in this candidate. Validate any later
adoption/backfill separately against realistic data and an agreed integration head.

The operator may provide `Config.attributes['field_collection_roles']` as an exact
mapping with `application` and `inbox` role names. Roles must already exist, be
distinct and pass restricted-role checks; identifiers are validated/quoted.
Omitting that mapping installs schema only with no runtime/PUBLIC grant. The
migration does not create accounts, set passwords, load secrets, grant public
domain access or register routes. Audit inherited memberships and existing domain
privileges separately before production use.

The application role reads retained evidence and inserts domain-integration
metadata. It cannot insert original receipts/observations/media or change original
bytes. Its receipt `UPDATE(status)` privilege is needed by PostgreSQL row locking
for review/readiness; no original XML/media or issues update is granted. Other
UPDATE grants name only existing mutable state/checkpoint/job columns. Events and
identity/deadline columns have no UPDATE/DELETE grant.

The separate inbox role can select/insert publication mappings/exact artifacts, receipts,
observations and media and update receipt status/issues/timestamp. It has no
deployment, user, work assignment, job or review-write grants. Trusted services
must still authenticate and authorize source/tenant scope before calling the raw
inbox. A restricted role and a tenant UUID are not user authentication.

Downgrade is permitted only while all owned tables are empty. Any retained row
refuses removal with the schema, trigger and Alembic stamp unchanged. This is a
safety boundary, not a production evidence-retention or archival implementation.
After separately authorized archival/reconciliation, removal uses explicit
dependency order and `RESTRICT`, never CASCADE or row deletion. Unknown external
dependencies make the transaction fail rather than deleting foreign objects.
Only this revision's public uniqueness constraints are removed.

Tests use a new, allowlisted, hash-recorded **uncommitted** source snapshot through
0129; earlier 0127 evidence remains untouched. The isolated Alembic config alone
adds the candidate version directory. Distinct application/raw-inbox fixture
pools exercise real privileges and durable intake; test fixtures commit parent
form/version records before a separate inbox transaction references them.
Current main, production migration, full application startup/browser/device and
unattended-worker installation remain separate gates. See the
[implementation note](../../../../docs/reports/infrastructure-implementation/IF-4B.10-implementation-note.md).

## Readiness stamp access after explicit binding

IF-4B.16's production-mode check identifies a core-role compatibility requirement:
core 0108 deliberately revokes `opsyn_app` access to `public.alembic_version`.
The explicit owner-run `install_roles` command now grants the validated collection
application **SELECT(version_num)** only, for the managed startup's actual-schema
preflight. It grants no migration-table mutation permission and no stamp access
to the raw inbox identity. Core's reserved `_rls_policy_backup_0107` access stays
denied. Startup still performs no grants or migrations. Existing environments
must run the reviewed explicit binding step before enabling collection routes;
never work around refusal with owner credentials. No schema/revision change is
needed; immutable v0001/v0002 migrations remain unchanged.

