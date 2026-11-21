# IF-4B.16 — Production-mode role binding and startup

Date: 13 November 2026 (Africa/Lagos). Scope: complementary package B,
[main-plan collection lifecycle](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#xform-and-collection-server-integration)
and [acceptance design](behavioural-test-plan.md). Verification uses a disposable
clone, not a production deployment.

## Problem and implementation

Production-mode startup with the existing `opsyn_app` role exposed SQLSTATE
42501 on `alembic_version`. Core 0108 intentionally revokes migration-table
rights; collection readiness reads its actual version stamp. The earlier
dedicated application test role had broader core-table fixture grants, so those
tests did not reveal this installation incompatibility.

The explicit owner-run [role binder](../../../backend/app/modules/field_collection/install_roles.py)
now grants the already-validated application **SELECT(version_num)** on
`public.alembic_version`. It grants no stamp mutation rights, no stamp access to
the raw role and no access to core's reserved `_rls_policy_backup_0107` table.
Role validation still occurs before the first grant. Runtime startup still
performs no migration or grant repair and never falls back to owner credentials.
No new revision or schema change is needed; frozen v0001/v0002 migrations and
other application code stay unchanged. Existing environments enabling collection
must run the reviewed explicit owner binding, as documented in
[migration guidance](../../../backend/app/modules/field_collection/MIGRATIONS.md)
and the [host contract](../../../backend/app/modules/field_collection/HOST.md).

[Preparation](pilot/prepare_topology.py) clones the verified recovery into
`if_topology_671c6c4f2e6e4e33`, leaving both earlier databases intact. A dedicated
synthetic system login has BYPASSRLS, four named core SELECT grants and no
superuser/create-role/create-database/replication/membership authority or inbox
access. Its credentials/signing key stay private. The final check retires its
login with NOLOGIN while retaining reviewable role and database state.

[Source capture](pilot/prepare_topology_source.py) preserves IF-4B.14's immutable
432-file snapshot and creates a separate 432-file capture with **one application
source delta**, `install_roles.py`. Main and canonical owned source match the
new capture; unrelated shared Python and both migration implementations remain
unchanged. This remains uncommitted input, not a release baseline.

## Behavioral verification

[Verifier](pilot/verify_topology.py) runs isolated fresh processes using the real
shared ASGI factory, `ENVIRONMENT=production`, fresh private signing key,
DEBUG=false, real JWT, mounted-secret configuration and actual role checks:

1. Correct app/raw/system topology starts and serves assigned work; app reads
   with absent tenant see no users, while the explicit system read crosses
   tenant RLS as intended. The system identity cannot read inbox evidence.
   Public API docs are disabled and owned resources close on shutdown.
2. Owner/BYPASSRLS credentials as the HTTP application are refused.
3. Restricted credentials as the system identity are refused.
4. Owner credentials as the raw inbox identity are refused.
5. Missing application media SELECT is refused; restoring the grant recovers.

**All five cases pass, zero skips/failures.** Deliberately bypassing only the
core role check makes the unsafe-system case fail with `Unsafe topology admitted:
unsafe-system`. Restored core check passes; a final good-startup case also passes
after restoring the media grant. These additional proofs are recorded separately,
not summed with the five cases or prior suites. Provider requests: zero.

- [Cases and durations](evidence/IF-4B.16/cases.json),
  [summary](evidence/IF-4B.16/summary.json),
  [good startup/read](evidence/IF-4B.16/good.txt).
- [Unsafe app](evidence/IF-4B.16/unsafe-app.txt),
  [unsafe system](evidence/IF-4B.16/unsafe-system.txt),
  [unsafe raw](evidence/IF-4B.16/unsafe-raw.txt),
  [missing binding](evidence/IF-4B.16/missing-binding.txt).
- [Core negative](evidence/IF-4B.16/core-role-red.txt),
  [restored](evidence/IF-4B.16/core-role-restored.txt),
  [binding restored](evidence/IF-4B.16/binding-restored.txt),
  [exact stamp privileges](evidence/IF-4B.16/stamp-privileges.json).
- [Explicit binding](evidence/IF-4B.16/binding.json),
  [source](evidence/IF-4B.16/source-snapshot.json),
  [final source/data/private checks](evidence/IF-4B.16/static-checks.json),
  [owned source](evidence/IF-4B.16/owned-source-final.json),
  [lint](evidence/IF-4B.16/ruff.txt).

Commands: `python .../pilot/prepare_topology.py`,
`python .../pilot/prepare_topology_source.py`, then
`docker compose --env-file .if-tools/topology-source.env -f docs/reports/infrastructure-implementation/pilot/compose.topology.yml run --rm tests`.
Use the existing isolated Ruff image for the changed binder and three pilot
Python files. Final fingerprint/evidence checks compare both earlier databases
to IF-4B.15 and clone table data to that baseline. The prior full 1,621-pass
backend CI result is historical; it was not rerun or claimed for this correction.
The changed owner-run privilege path is exercised directly in real PostgreSQL.

## Failed attempts retained

[Initial production failure](evidence/IF-4B.16/initial-production-red.txt),
[counts](evidence/IF-4B.16/initial-production-red-cases.json) and
[sanitized diagnosis](evidence/IF-4B.16/diagnosed-production-red.txt),
[counts](evidence/IF-4B.16/diagnosed-production-red-cases.json) record the actual
missing stamp grant. Diagnosis observes and rethrows the original preflight;
it logs only exception type, SQLSTATE and object name, never secrets.

After correcting binding, startup passed but a test attempted a name-based
privilege lookup in a schema the limited system role cannot access:
[fixture error](evidence/IF-4B.16/system-probe-fixture-red.txt),
[counts](evidence/IF-4B.16/system-probe-fixture-red-cases.json). Correct the probe
to assert absent schema usage and actual SELECT denial in a savepoint. Keep
the real isolation intact. The per-process test timeout is 180 seconds to bound
cold local source imports; these timings do not measure production request SLAs.

## Remaining and next

This proves production-mode application settings and the selected topology in a
disposable environment. It does not provision production secrets, TLS/ingress,
the complete cross-tenant system-role privilege catalog, authentication-session
operations, OS isolation, unattended worker delegation or an actual deployment.
WAL/PITR, external-storage retention/recovery, scale, actual client/device and
remaining policy/UI/domain/monitoring gates remain open. No production/development
database upgrade, dependency/lockfile change, commit/merge/push or release occurs.

Proceed directly to **IF-4B.17: assigned collection workspace**. Apply the local
frontend-design and webapp-testing guidance, reuse existing app layout/session
and backend authorization, resolve useful work labels and action availability
from authorized server reads, and verify saved browser journeys against an
isolated real backend. Do not infer review authority from department membership
or role level alone. Broader policy/collector administration remains a named
subsequent package rather than being claimed by the first workspace.
