# Collection recovery contract

Authority: [main-plan recovery defaults](../../../../docs/plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#54-backup-and-recovery)
and [complementary remaining packages](../../../../docs/plans/INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md#112-remaining-collection-and-integration-packages).

The disposable rehearsal in [IF-4B.15](../../../../docs/reports/infrastructure-implementation/IF-4B.15-implementation-note.md)
uses a trusted PostgreSQL custom archive from the verified synthetic application
database. It restores into a fresh generated database, retaining ACLs and using
the existing same-cluster restricted roles. Original XML, media bytes, exact
published artifacts, receipt associations, application/domain rows and audit
records are in the database and participate in table-data hashes. This does not
cover external object storage or provider-side attachments that Opsyn has not
retained.

Run from the canonical worktree only, with the retained disposable PostgreSQL
service running:

```powershell
python docs/reports/infrastructure-implementation/pilot/rehearse_recovery.py
docker compose --env-file .if-tools/application-source.env -f docs/reports/infrastructure-implementation/pilot/compose.recovery.yml run --rm tests
```

The first command selects the source from IF-4B.14's recorded test result and
generates a new target. It accepts no production/source/target arguments. It
refuses existing or incorrectly named targets and checksum mismatch; it never
uses restore `--clean` or `--create`. The archive remains private under ignored
`.if-tools/recovery/`. Checksums detect accidental archive changes; the local
manifest is not a cryptographic authenticity or immutable-storage guarantee.
Readiness and JWT tests use the actual frozen shared factory, testing-mode role
topology, separate application/raw identities and the existing role catalog.
They make no provider request and do not approve field work.

The [PostgreSQL pg_dump contract](https://www.postgresql.org/docs/16/app-pgdump.html)
excludes cluster-global roles. A new-cluster restore must separately provision
reviewed role identities/attributes/memberships, deployment secrets and ACL
bindings; never assume a database archive restores those. The rehearsal reuses
existing same-cluster roles. Use only trusted archives: restoring can execute SQL
from the archive. [pg_restore](https://www.postgresql.org/docs/16/app-pgrestore.html)
runs here with `--single-transaction --exit-on-error --no-owner`, so all restored
objects remain migration-owner controlled rather than owned by either runtime
identity. This is a controlled-test contract, not a production operator CLI.

Keep the main plan's standard operational targets: three copies across two
storage types including an off-site immutable copy; encrypted base backups and
WAL/PITR with 30-day recovery window; daily backups for 30 days and monthly for
12 months; RPO at most 15 minutes and RTO at most four hours. Perform daily backup
checks, monthly sample restores and quarterly full isolated recovery exercises.
Coordinate database, retained objects, workflow/templates and deployment-secret
recovery points. Production storage, key recovery, retention jobs, WAL/PITR,
cross-host role/bootstrap, representative load and measured RPO/RTO remain
release gates. A small same-host logical restore does not satisfy them.
