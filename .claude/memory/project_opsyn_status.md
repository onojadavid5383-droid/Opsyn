---
name: project-opsyn-status
description: Opsyn current state (Nov 2026) — migration head, tenant-isolation model, auth model, how to test/deploy; replaces the May 2026 phase-gate notes
metadata:
  type: project
---

Status as of 2026-11-03. Migration head: **0109** (`0109_durable_token_redemption`).
The May 2026 corrective-plan notes that used to be here (head 0034, "do not start
Phase 2 Stage 2 until approved") are long superseded — that work shipped.

Audit fixes (2026-11-02/03, branch `fix/audit-s1-tenant-auth`, snapshot
`snapshot/pre-audit-fixes-20261102-1158`) changed how the system works:

- **Tenant isolation:** the API connects as `opsyn_app` (no superuser/BYPASSRLS);
  every tenant table has one deny-by-default RLS policy (0107); the tenant GUC is set
  per transaction from the JWT. Cross-tenant work uses `SYSTEM_DATABASE_URL`
  (`SystemSessionLocal` / `get_system_db`) — login, refresh, activation, reset,
  provisioning, Celery (`app/tasks/_db.task_session`), seeds. The app refuses to start
  with the wrong role split (except ENVIRONMENT=testing).
- **Auth:** PyJWT; invite and reset tokens are distinct types, single use, recorded in
  `auth_token_redemptions` (0109); organisation provisioning is platform-admin only
  (`PLATFORM_ADMIN_USER_IDS`); first admin via `scripts/create_platform_admin.py`.
- **Deps:** `backend/requirements.in` → hashed `requirements.txt` (`make lock`, py3.12 linux).
- **Checks:** `make test-ci` = CI (ruff, migrate, unit/integration/e2e on PostGIS+Redis).
  Unit tests need no DB. T-junction topology test is xfail(strict): the feature was
  never committed.
- **Deploy:** standalone `docker-compose.prod.yml` + `infrastructure/deploy/deploy.sh`.

**Why:** older notes in this file described a plan state that no longer exists and
told future sessions to wait for an approval that already happened.

**How to apply:** start from the README (architecture, security, deployment); never
connect the API as a superuser; any new tenant table gets the 0107-style policy
(the catalog test in tests/integration/test_dynamic_table_rls.py enforces it).
