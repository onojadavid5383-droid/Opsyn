# IF-4B.13 implementation note

Date: 13 November 2026 (Africa/Lagos).
Status: verified in isolated owned runtime/API/PostGIS scope; shared installation pending.
Worktree: `feat/infra-field-collection` at
`C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection`.

Proceed directly after verified IF-4B.12 under the user's continuous execution
instruction. Advance package C's approved-reference token lifecycle under the
current [complementary plan](C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main/docs/plans/INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md)
and [main plan](C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main/docs/plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md), mapping IF-R1/R2/R3/R7/R8.
The [behavioral design](behavioural-test-plan.md) was recorded during IF-4B.12
before this slice's implementation. During this slice the user explicitly
confirmed **"Shared files have been handed over."** Shared integration is now
the next phase (IF-4B.14), preserving existing uncommitted restructuring work;
the [coordination review](SHARED_INTEGRATION_REVIEW.md) records the boundary.

## Implementation and proof design

Managed startup validates approved token references but retains no token in its
profile registry. A new adapter resolves only its approved profile's current
reference, bounded to five seconds by default, then rechecks current connection
identity/active state before constructing a source client. Missing/invalid,
failed or timed-out resolution refuses transfer without stale-token fallback;
task cancellation propagates. Tenant/origin/project and source identity remain
fixed. Token size is bounded and existing syntax validation still applies.
The raw database DSN remains restart-only. See the
[credential contract](../../../backend/app/modules/field_collection/CREDENTIALS.md),
[runtime](../../../backend/app/modules/field_collection/connections.py),
[managed binding](../../../backend/app/modules/field_collection/startup.py),
[unit journeys](../../../backend/tests/unit/test_field_collection_credentials.py)
and [native journeys](../../../backend/tests/integration/test_field_collection_credentials_db.py).

Use real JWT/RBAC/tenant PostGIS transactions and controlled source transport
that verifies the exact synthetic Authorization header. Rotate credentials
between assignment briefs without duplicating the audit record; refuse resolver
failure/injected settings/unassigned staff; deactivate while resolution waits;
reject an in-flight old provider credential and recover on a new operation.
Re-run owned validator cancellation/admission and actual-validator publication,
startup and policy regressions. The stale-credential negative bypasses only the
resolver in memory, must fail the new-adapter token assertion, then pass restored.
Reuse the preserved 0129 snapshot and unchanged candidate in a fresh DB.

## Limits and next work

No provider authentication replacement, stored staff token, unattended identity,
scheduler or secret-configuration endpoint is added. An already-started remote
request may retain its original credential; local rotation is not external
revocation or rollback. Production secret binding/procedures, collector setup,
form lifecycle policies and remaining shared/client/UI/domain/recovery gates
remain open. No fresh live Central, browser/device or full programme result.
After verification and this note, continue to the next independent remaining
package; do not request another routine phase confirmation.

## Verified results and resumption

Fresh DB `if_bridge_85873508c9fc4f85`: **8 API/PostGIS checks pass
in 463.671 seconds**, zero failures/errors/skips. Focused suite:
**88 pass**, zero skips, including actual pinned ODK and
compiler semantic negative/restored proof. Scoped Ruff passes. The intended
credentials negative fails once at its target assertion; the restored case passes.
These counts do not sum or rerun every historical migration/startup suite.

- [API log](evidence/IF-4B.13/tests.txt), [counts](evidence/IF-4B.13/test-counts.json),
  [source/scope/database](evidence/IF-4B.13/summary.json).
- [Negative](evidence/IF-4B.13/credentials-red.txt),
  [negative counts](evidence/IF-4B.13/credentials-red-counts.json),
  [restored](evidence/IF-4B.13/credentials-restored.txt),
  [restored counts](evidence/IF-4B.13/credentials-restored-counts.json).
- [Focused log](evidence/IF-4B.13/focused-tests.txt),
  [summary](evidence/IF-4B.13/focused-summary.json),
  [ODK result](evidence/IF-4B.13/odk-validation.json),
  [Ruff](evidence/IF-4B.13/ruff.txt), [actual runtime](evidence/IF-4B.13/runtime.json).
- [Before source hashes](evidence/IF-4B.13/source-before.json),
  [after](evidence/IF-4B.13/source-after.json),
  [owned source fingerprint](evidence/IF-4B.13/owned-source-final.json),
  [final static/service checks](evidence/IF-4B.13/static-checks.json).

Reproduce from the worktree with the existing ignored tools/credentials/unchanged
0129 snapshot and `compose.bridge.yml` plus `compose.credentials.yml`; the pilot README
contains the exact command. Run the focused pinned validator command and scoped
Ruff used by prior notes. Do not overwrite source captures or apply old staged
SQL to shared Opsyn. Native runtime is Python 3.12.16/FastAPI 0.115.14/
SQLAlchemy 2.1.6/asyncpg 0.29.0; actual Java 25.0.2 and the established ODK JAR
pin run in the captured dependency image. Host focused Python is 3.14.4.

At this checkpoint owned Redis/PostGIS are stopped with volumes retained;
Central stays stopped. Source snapshots and the frozen v0001 helper/revision/
assets are rehashed, with local links and Python syntax checked at finalization.
No shared lifecycle/auth/router/startup/migration/dependency source or dev/production
service was changed. No commit, merge or push. Continuous execution moves to the
next independent phase after this note without routine confirmation.
