# IF-4B.15 — Disposable logical recovery rehearsal

Date: 13 November 2026 (Africa/Lagos). Scope: complementary package H and
[main-plan §5.4](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#54-backup-and-recovery),
with the [existing acceptance design](behavioural-test-plan.md). This is a
verified logical recovery prototype, not completion of operational release.

## Implemented

- [Rehearsal](pilot/rehearse_recovery.py): select the recorded synthetic IF-4B.14
  database; generate a new recovery target; fingerprint all 144 non-extension
  application tables; dump with PostgreSQL custom format; checksum and inspect
  the trusted archive; restore transactionally without overwriting any database.
- Refuse source/development/system/malformed and existing targets, and refuse
  an archive with a changed checksum before starting restore. No command accepts
  an operator-supplied production source/target, `--clean` or `--create`.
- Compare table-data hashes, selected table ownership/ACL/RLS metadata, tenant
  policies, constraints, review trigger and existing restricted-role attributes.
  Exact XML/media/artifact bytes participate in row hashes. PostgreSQL reparses
  trusted CHECK definitions in empty transaction-local tables before comparison;
  temporary objects are rolled back and business rows are never changed by that
  comparison. It does not discard expression differences with regex rules.
- [Actual-host verifier](pilot/verify_recovery.py) and
  [isolated Compose](pilot/compose.recovery.yml): restored schema readiness;
  absent-tenant isolation; actual factory ASGI startup/shutdown; real JWT assigned
  work/receipt reads; unauthenticated and capable-unassigned denial; raw evidence
  tenant scoping and immutability; disabled RLS refusal and recovery. No provider
  request or field approval occurs. A third capable test user is added only to
  the restore and deleted during cleanup; final fingerprints verify its removal.
- [Recovery contract](../../../backend/app/modules/field_collection/RECOVERY.md)
  keeps private archive location, role/bootstrap requirements, trusted-archive
  handling, main-plan defaults and outstanding production gates explicit.

## Verification and evidence

The successful rehearsal restores `if_bridge_e7e0e0db03234d04` into fresh
`if_recovery_d77124c7d83a484a`: **144 tables and 1,704 rows match**. Populated
collection evidence includes eight receipts, 24 media records, ten publication
artifacts, twelve observations and connection audit events. Empty discovery/job
tables retain schema/security but do not prove populated-job recovery/replay.

The private archive is 919,557 bytes. Backup took 2.573 seconds;
restore plus comparison 24.113 seconds; preparation 43.877 seconds. These are
small synthetic same-host timings, not production sizing or RPO/RTO evidence.
Four actual-host/restricted-role checks pass with zero skips. The deliberate
preflight bypass produces exactly one intended `InstallationError not raised`
failure; restored preflight passes. Suites are separate scopes, not summed.

- [Restore summary](evidence/IF-4B.15/restore-summary.json),
  [source before](evidence/IF-4B.15/source-before.json),
  [initial restored](evidence/IF-4B.15/restored-before-probe.json).
- [Behavioral log](evidence/IF-4B.15/tests.txt),
  [counts](evidence/IF-4B.15/tests-counts.json),
  [RLS negative](evidence/IF-4B.15/rls-red.txt),
  [restored](evidence/IF-4B.15/rls-restored.txt),
  [actual runtime](evidence/IF-4B.15/runtime.json).
- [Final source](evidence/IF-4B.15/source-final.json),
  [final restored](evidence/IF-4B.15/restored-final.json),
  [static/preservation checks](evidence/IF-4B.15/static-checks.json),
  [lint](evidence/IF-4B.15/ruff.txt),
  [owned verification source](evidence/IF-4B.15/owned-source-final.json).

Commands: run the two commands in the recovery contract; run the existing
isolated Ruff image against the two new Python scripts; finalize recorded
fingerprints and preservation checks. IF-4B.14's 1,621-test combined backend result
is retained separately, not rerun or represented as a phase-15 test result.
Application/migration Python remains the same verified 432-file snapshot.

The strict IF-4B.14 whole-main baseline check detected subsequent changes in
the other workstream's reports, including removal of three browser-run logs and
an updated unfixed-issues report. Preserve the observed
[report drift](evidence/IF-4B.15/main-report-drift.json); do not overwrite or
recreate those files or attribute an author without evidence. Rehash all 432
shared application inputs and all other baseline paths. IF-4B.14's preservation
result remains its historical checkpoint; it is not a claim that another
workstream's reports remain frozen forever.

## Failed attempts retained

The first fresh target, `if_recovery_67733adc9a404fbf`, matched all table data but
failed raw security-text comparison because PostgreSQL expands certain varchar
array casts when reparsing CHECK constraints. Preserve
[first source](evidence/IF-4B.15/first-source-before.json) and
[first restore](evidence/IF-4B.15/first-restored-before-probe.json), plus the private
archive/database. Correct the comparator with PostgreSQL's parser and repeat
into a second fresh target; no existing database is overwritten.

The first native fixture ordered by a nonexistent work-item `created_at` and
errored four checks: [diagnostic](evidence/IF-4B.15/fixture-red.txt),
[counts](evidence/IF-4B.15/fixture-red-counts.json). Order by existing ID and
register cleanup immediately on resource acquisition. The next run exposed
that the recovered tenant contains only its assigned collector/reviewer:
[diagnostic](evidence/IF-4B.15/outsider-fixture-red.txt),
[counts](evidence/IF-4B.15/outsider-fixture-red-counts.json). Add the explicit
cleaned-up third-user fixture rather than assuming one exists. Both are test
fixture failures, separate from the intentional RLS negative proof. A local
syntax error was caught by compilation before native execution and corrected.

Automatic approval review initially could not execute the owned-service restart
because of a usage-limit review-service failure. No action was executed or
bypassed. After its reset and the user's continuation, the same reviewed restart
was approved and performed. This is resolved, not an outstanding permission gate.

## Remaining and next phase

This same-cluster restore reuses existing roles; no global-role/password restore,
new-host provisioning, external object-store recovery, encrypted/off-site immutable
retention, WAL/PITR, daily scheduling or representative-volume RPO/RTO is proven.
Native application checks use testing-mode role topology, as prior API tests did.
Production startup's distinct system authority remains to verify. The archive
and credentials stay ignored/private; exported reports contain only synthetic
metadata/hashes and redacted logs. No development or production database is
migrated, no dependencies/lockfiles or shared Python source change in this phase,
and no commit/merge/push or release is performed.

Proceed directly to **IF-4B.16**, disposable production-mode startup/role-topology
verification, under the user's continuous implementation instruction. It must
use the actual shared factory and explicit app/raw grants with a distinct trusted
system identity, retain startup refusal tests and source preservation, and avoid
claiming an actual production deployment. Remaining policy/client/UI/domain and
operational packages remain open.
