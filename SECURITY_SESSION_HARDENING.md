# Session hardening: verification checklist and rollout notes

## Root-cause report

- `frontend/src/store/auth.store.ts`: Zustand persisted `user` and `isAuth` as `opsyn-auth`; `frontend/src/api/client.ts` persisted the access JWT as `opsyn_access_token`. Those values were treated as proof of authentication before the API checked the refresh cookie.
- `frontend/src/App.tsx`: `RequireAuth` waited only for local hydration and mounted `AppShell`; shell and dashboard query hooks immediately fetched protected data. The response interceptor in `frontend/src/api/client.ts` refreshed only after a 401, causing the initial request burst.
- `backend/app/modules/auth/router.py`: refresh JWTs were stored as `refresh:<SHA256>` Redis entries, rotated by deleting the old key, and issued for seven days. No tombstone/family existed to revoke descendants after replay. Logout deleted only one token key.
- `backend/app/core/config.py` and `backend/app/core/security.py`: configured HS256 and 15 minute access expiry existed, but JWT issuer/audience were not validated. `backend/app/core/infrastructure.py` parsed bearer tokens but never denied a request; endpoint enforcement depended on each handler remembering a dependency.
- `docker-compose.yml`: development values included a committed signing key/password and published Redis and Postgres ports. Development uses Uvicorn reload and Vite; `docker-compose.prod.yml` replaces those with a four-worker API and static frontend behind Nginx.

The relevant router modules mounted by `backend/main.py` are auth, tenants, staff, organisation/workflows, roles/permissions, infrastructure, FTTx designer, network/GIS/design, approvals/deployment, form builder/submissions/migrations, tasks, projects, outages, onboarding, audit, notifications, reports, settings, activity, dashboard, customer forms/customers/external HMAC receivers, forms, webhooks, and shifts. The middleware now protects every `/api/*` path unless it is one of the explicit public endpoints. Handlers that lack `get_current_user` still require a domain pass for tenant, role, and object authorization.

## Implemented policy

- Access JWT: HS256, issuer `opsyn-api`, audience `opsyn-web`, 15 minute default lifetime. Keep `SECRET_KEY` stable and secret across API workers; rotate it only with a planned access-token invalidation.
- Refresh cookie: HttpOnly, Secure, SameSite=Lax, Path `/api/v1/auth`, seven day default cookie lifetime. Cookie name remains `opsyn_refresh` because `__Host-` requires `Path=/` and this app scopes it to the auth path.
- Server session records: Redis stores SHA-256 token hashes, JTI, family and user IDs, user agent, issue/use/expiry times, and active/used state. Lua scripts serialize token consumption/issuance; a consumed token replay marks the family revoked. Logout and password reset revoke the family; logout-all revokes all indexed families for a user.
- Idle policy: 30 minutes by default. The browser gets this value from `/auth/me`, warns at two minutes remaining, and rotates the refresh token every five minutes while the user is active. The backend enforces idle and absolute age on refresh. Absolute age defaults to seven days.
- Existing Redis entries containing only `token hash -> user ID` are accepted once and migrated when refreshed. They are not invalidated at deploy. Their original JWT `iat` is used as the absolute-age start.
- `/api/*` is default-deny at middleware level, with explicit public activation/reset endpoints, HMAC webhook receivers, and health/docs paths. Organisation registration is no longer public: since 2026-11-03 it requires a platform administrator (`PLATFORM_ADMIN_USER_IDS`). Authenticated handlers should still use `get_current_user` to check current account state and role.

Refresh state remains in Redis, so no Alembic migration is appropriate for this implementation. Redis persistence and backups are part of the session availability policy. If session storage moves to Postgres, add an Alembic migration for the session and family tables as part of that move.

## Manual verification

1. In a fresh incognito window, open `/dashboard`: expect the bootstrap refresh to fail, redirect to `/login`, and no protected API calls before authentication.
2. Sign in, reload `/dashboard`: expect one bootstrap refresh, `/auth/me`, then protected calls with no initial 401 burst.
3. Let an access token expire while the app is active: expect one refresh and one retry per request group.
4. With an active session, exceed the configured idle timeout: expect a warning, then logout, cache clear, refresh-family revocation, and `/login`.
5. Exceed the absolute lifetime or replay a captured prior refresh cookie: expect refresh 401 and family revocation. Verify the `auth.refresh_reuse` log entry contains no credential.
6. Logout, then replay the old cookie with valid CSRF headers: expect 401. Sign in in two tabs, logout in one, and verify the other tab redirects to `/login` and clears cached data.
7. Restart API and worker containers: sessions remain valid while Redis retains its volume and `SECRET_KEY` remains unchanged. Redis state loss or key rotation invalidates sessions by design.
8. Sweep every mounted `/api/v1` route: no token must yield 401 except named public routes; valid user with insufficient role must yield 403 for role-restricted operations.
9. Try external `https://attacker.example` as a login return value, omit `X-Opsyn-CSRF`, send an unapproved `Origin`, and exceed the login limit: redirect must remain same-origin, CSRF checks must fail, and login must return 429 after the configured threshold.
10. Confirm the deployed Compose config has no published Postgres/Redis ports, the backend uses `MPLCONFIGDIR=/tmp/matplotlib`, dev-only `--reload`/Vite are absent in production, and production Celery uses prefork with explicit concurrency.

## Decisions for deployment owner

- Confirm whether 30 minute idle and seven day absolute lifetimes fit operational workflows. Set `SESSION_IDLE_TIMEOUT_MINUTES`, `SESSION_ABSOLUTE_TIMEOUT_DAYS`, and `REFRESH_TOKEN_EXPIRE_DAYS` together.
- Confirm the configured production frontend origin list and `JWT_ISSUER`/`JWT_AUDIENCE` before deploy.
- Confirm Redis persistence/backup and restore behavior. Losing Redis sessions logs users out; restoring older Redis snapshots can restore sessions revoked after the snapshot.
- Confirm the local `.env` contains unique `POSTGRES_PASSWORD` and `SECRET_KEY`. Do not copy the sample values into shared environments.

## Remaining policy work

Authentication middleware blocks anonymous API requests globally, but it cannot supply endpoint-specific authorization. Review and add explicit role, tenant, and object ownership dependencies to approval, deployment, GIS, webhooks, infrastructure, settings, outages, tasks, and onboarding handlers. Add step-up re-authentication for role changes, invitations/approvals, exports, and SmartOLT writes. Those decisions require domain-specific policies and cannot safely be inferred from role level alone.
