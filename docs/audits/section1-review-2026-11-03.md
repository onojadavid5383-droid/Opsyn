# Section 1 maintainer review — 2026-11-03

Status: ready for Section 1 review. Sections 2–6 were not undertaken.

## Recovery snapshot

- Original branch: `fix/audit-s1-tenant-auth`.
- Original HEAD: `a6005f3b10d07ba48d129ebb86474d2b1d462a94`.
- Snapshot branch: `snapshot/pre-section1-20261103-002302`.
- Snapshot commit: `5750e3475ab4f34aeb8f71ab96d96b329a2b9392`.
- The worktree was dirty. A temporary Git index captured tracked files and
  non-ignored untracked files in a separate commit without checking out a
  branch, stashing, or altering the real index. Worktree-to-snapshot comparison
  passed before implementation. Ignored local files, including `.env`, stayed
  untouched and are not included in this Git snapshot.
- Initial sandbox denial prevented Git object creation; the subsequent
  elevated snapshot operation succeeded. No code changed before confirmation.
- Inspect with `git show snapshot/pre-section1-20261103-002302:path/to/file`.
  Recover individual files to a separate destination for comparison; do not
  reset this worktree, which still contains the user's original changes.

## Existing implementation audited

- `0107_rls_deny_by_default.py`: public tenant-column tables and `tenants`
  receive ENABLE/FORCE RLS and matching USING/WITH CHECK predicates. Missing
  tenant context compares against NULL and admits no rows.
- `0108_restricted_app_role.py`: restricted `opsyn_app`, DML grants, explicit
  exclusions for migration metadata, and dynamic-table ownership for form DDL.
- `core/database.py`: role checks at startup; separate privileged sessions for
  pre-tenant authentication; transaction-begin hook restores tenant context
  after commits/rollbacks. Tests run the real restricted role, not only an owner.
- `fttx_designer/router.py`: list filters and run ownership checks precede
  by-run operations. Focused lookup regressions passed.
- `staff/service.py`: tenant-scoped staff/role lookups, lists and reference
  validation. Global email/staff-code uniqueness uses explicit system sessions.
- Invite/reset JWT types are separate; reset rejects invite tokens. Redemption
  rejects deleted accounts and validates password length before consumption.
- Seed entry points call the environment allowlist guard; placeholder signing
  secrets are rejected.

## Changes made after the snapshot

1. Clear inherited tenant context on public requests, including handler errors;
   preserve tenant context on authenticated logout. Added nine regressions.
2. Increment reset/activation counters and apply the initial expiry atomically
   in Redis. Added real-Redis checks for bounded, non-sliding windows.
3. Add restricted-role write tests: no-context/cross-tenant inserts and moving
   a row to another tenant must fail at the database boundary.
4. Reject the repository's two published test signing keys outside `testing`.
   Random secrets remain valid in development, staging, testing and production.
5. User decision: tenant registration requires a platform administrator.
   There was no distinct platform identity in the schema, so both routes now
   require a current authenticated Admin whose UUID is in the operator-managed
   `PLATFORM_ADMIN_USER_IDS` JSON array. Default `[]` denies all provisioning.
   Ordinary tenant RBAC cannot grant platform authority. Removed both public
   middleware exemptions. Added API checks and updated existing auth-flow
   tests to explicitly authorize their provisioning operator.
6. Pass that allowlist through development/production Compose and the Kubernetes
   ConfigMap template. These configuration edits only support Section 1 access
   control; deployment behavior was not otherwise changed or validated.
7. Add migration `0109_durable_token_redemption.py`. New redemption hashes are
   stored in PostgreSQL in the password-change transaction, with conflict-safe
   insertion. Redis checks remain compatible with previously consumed links.
   Successful new redemptions stay consumed after Redis loss. Ordinary app-role
   requests cannot read or delete the system-only registry. No token plaintext
   is stored. Expired registry entries are retained; no deletion job was added.

## Exact checks

All test commands used the existing `docker-compose.test.yml` harness, Python
3.12, PostGIS `16-3.4`, Redis 7, and the mounted current backend source.
Run prefixes: `docker compose -f docker-compose.test.yml run --rm --no-deps tests`.
Initial migration setup used `run --rm tests` to start the isolated data services.

| Check | Result |
| --- | --- |
| Test image build | Passed |
| Fresh isolated DB: `alembic upgrade head`, through 0108 | Passed |
| `pytest tests/unit/test_tenant_middleware_context.py -q --tb=short -p no:cacheprovider` | 9 passed, 6 warnings |
| Initial token tests: `test_one_time_tokens.py` + `test_token_rate_limit_redis.py` | 10 passed, 69 warnings |
| Isolation/context/staff/dynamic-RLS + FTTx/secret/seed unit checks | 56 passed, 226 warnings |
| `pytest tests/unit/test_secret_key_validation.py -q --tb=short -p no:cacheprovider` | 27 passed, 6 warnings |
| `test_platform_registration_access.py` + `test_s44.py::TestAuthFlows` | 19 passed, 44 warnings |
| `test_platform_registration.py` | 4 passed, 20 warnings |
| Both Compose files, synthetic allowlist and `.env.example` | Parsed successfully; backend receives the configured allowlist |
| `alembic upgrade head`, 0108 → 0109 | Passed |
| Token tests after durable registry change | 12 passed, 46 warnings |
| `test_app_role_isolation.py -k token_registry` | 2 passed, 10 deselected, 6 warnings |
| Ruff on touched Python application/test files and migration 0109 | Passed, including final registry permission tests |

The 56-test command selected:
`tests/integration/test_app_role_isolation.py`, `test_tenant_context.py`,
`test_staff_tenant_scoping.py`, `test_dynamic_table_rls.py`, and
`tests/unit/test_tenant_scoping.py`, `test_secret_key_validation.py`,
`test_seed_guard.py`. Test commands used `-q --tb=short -p no:cacheprovider`.
Counts overlap between runs; they are not a combined suite total.

Warnings include existing Pydantic/UTC deprecations and two SQLAlchemy
non-checked-in-connection cleanup warnings in the isolation run. These were
not hidden and are not claimed fixed. No frontend or unrelated backend suite ran.

## Configuration and remaining limits

- Set `PLATFORM_ADMIN_USER_IDS` to a JSON array of the intended existing Admin
  UUIDs. No real user was promoted, no allowlist populated, and no `.env` edited.
  Operator bootstrap of the first production account remains an operational
  step; production seeding with published passwords stays forbidden.
- Apply migrations through 0109 before running the new redemption code.
  The runtime restricted role and separate system/migration role must be
  configured in production. Actual production roles were not inspected.
- Preserve existing Redis redemption markers for at least the outstanding
  legacy token lifetime (invites: 24 hours; reset tokens: 60 minutes) during
  rollout. Hashes for links consumed before 0109 cannot be reconstructed if
  their old cache markers were already lost. Downgrading 0109 discards durable
  replay records, so do not downgrade while affected links remain valid.
- Kubernetes currently configures Redis with `allkeys-lru`; migration 0109
  protects newly redeemed links from marker eviction. Rate-limit counters and
  other Redis security/session state still depend on Redis availability and
  retention. Production Redis topology/retention belongs in the deployment
  review; this section makes no deployment-success claim.
- `create_reset_token` has no production caller in this repository. Decision
  needed: who may issue reset links, and how are they delivered? No new public
  issuance endpoint or delivery mechanism was invented during this review.
- Existing `/auth/register-tenant` response behavior still returns the new
  tenant's tokens and sets its refresh cookie. The access restriction is fixed;
  a separate product decision can change whether operators should switch into
  the newly provisioned account.
- No unrelated cleanup, credentials reset, production deployment, or removal
  of potentially meaningful data was performed. Disposable test services were
  created under the separate `opsyn-test` Compose project.

Stop here for review. Section 2 requires explicit user approval.
