# Opsyn — Operational Intelligence Platform

> **Powered by SlimTech**

Opsyn is a full-spectrum operational intelligence command platform — the single source of truth for workforce decisions, real-time network monitoring, incident command, and operational analytics. It is multi-tenant: each organisation's data is isolated from every other's at the database level.

---

## What Opsyn Is

| Capability | Description |
|---|---|
| **Command Center** | Real-time dashboard aggregating workforce, network, and task state |
| **Operational Intelligence** | Historical and live analytics, trend detection, exportable reports |
| **Real-Time Monitoring** | Live outage tracker, OLT node status, MTTR, uptime KPIs |
| **Decision System** | RBAC-controlled workflows: onboarding approval, role assignment, escalation |
| **Staff Management** | Full workforce lifecycle: provision, assign, scope, audit, deactivate |
| **Task Intelligence** | Deadline-grouped kanban, Gantt, list views with my-task panel |
| **Network GIS & FTTx design** | Infrastructure map, network assets, automated FTTx design runs, BOQ |

---

## Quick Start (development)

### Prerequisites
- Docker + Docker Compose
- Node.js 20.19+ (only for frontend work outside Docker)

Backend dependencies are locked for Python 3.12 on Linux, so run backend
tooling through Docker (`make test`, `make test-ci`) rather than a local venv.

### 1. Clone and configure
```bash
git clone https://github.com/onojadavid5383-droid/Opsyn.git
cd Opsyn
cp .env.example .env
```
Edit `.env` and set, at minimum:

| Variable | What it is |
|---|---|
| `POSTGRES_PASSWORD` | Password of the database owner role (`opsyn`) |
| `OPSYN_APP_DB_PASSWORD` | Password of the restricted application role (`opsyn_app`) the API connects as |
| `SECRET_KEY` | JWT signing key: `python -c "import secrets; print(secrets.token_hex(32))"` — template placeholders are refused at startup |

### 2. Start the stack
```bash
make dev
```
Starts postgres (PostGIS), redis, a one-shot **migrate** job, backend (FastAPI, http://localhost:8000),
celery worker, celery-beat and the frontend (Vite, http://localhost:5173). Migrations run automatically
before the API starts.

### 3. Seed development data
```bash
make seed
```
Creates a dev organisation with an Admin (`admin@opsyn.ng` / `opsyn_admin_2026`) and a Manager.
These are **published development credentials**: the seed scripts refuse to run unless
`ENVIRONMENT` is `development` or `testing`, and re-running them never resets an existing password.

### 4. Open Opsyn
Visit http://localhost:5173 and sign in.

---

## Architecture

```
Opsyn/
├── backend/                  # FastAPI + SQLAlchemy (async) + Celery
│   ├── app/core/             #   config, database (roles, RLS context), security
│   ├── app/modules/          #   one package per domain (see below)
│   ├── alembic/versions/     #   migrations 0001 … 0109
│   ├── scripts/              #   seeds (dev only), create_platform_admin, lock-deps
│   ├── tests/                #   unit/ (no database needed), integration/, e2e/
│   ├── requirements.in       #   runtime dependencies (source of truth)
│   └── requirements.txt      #   generated lock with hashes — `make lock`
├── frontend/                 # React 18 + TypeScript + Vite
│   └── shared-types/         #   shared TypeScript types
├── infrastructure/
│   ├── docker/               #   Dockerfile.backend, Dockerfile.frontend
│   ├── nginx/                #   production reverse proxy + security headers
│   ├── deploy/deploy.sh      #   production deploy (what CI runs over SSH)
│   └── k8s/                  #   example Kubernetes manifest (not used by CI)
├── docker-compose.yml        # development stack
├── docker-compose.prod.yml   # production stack (standalone)
├── docker-compose.test.yml   # CI-equivalent test run — `make test-ci`
└── .github/workflows/ci.yml  # lint → test → build images → deploy
```

### Data access and tenant isolation

```
React (Vite / nginx)  →  FastAPI  →  PostgreSQL 16 + PostGIS   (+ Redis, Celery)
```

- The API connects as **`opsyn_app`**: no superuser, no `BYPASSRLS`. Every tenant table has one
  row-level-security policy that is **deny by default** — with no tenant context, no rows are visible
  or writable — and the tenant is applied to every transaction from the caller's JWT.
- Work that crosses tenants on purpose (login lookup, migrations, Celery sweeps, seeding) uses the
  owner role through `SYSTEM_DATABASE_URL`, explicitly.
- The API refuses to start if `DATABASE_URL` can bypass RLS or `SYSTEM_DATABASE_URL` cannot
  (except `ENVIRONMENT=testing`).

**Rules:** no business logic in the frontend; no DB queries outside service classes; no cross-domain imports between modules.

---

## Domain Modules

All under `backend/app/modules/`.

| Area | Modules |
|---|---|
| Identity & access | `auth`, `tenants`, `staff`, `roles`, `permissions`, `organisation`, `onboarding` |
| Work | `tasks`, `projects`, `approval`, `shifts`, `forms`, `form_builder`, `customers` |
| Network operations | `outage`, `smartolt`, `infrastructure`, `network`, `gis`, `design`, `fttx_designer`, `deployment` |
| Insight & record | `dashboard`, `reports`, `activity`, `audit`, `notifications`, `settings` |
| Integration | `webhooks` (signed inbound events), external task/payment endpoints in `customers` |

---

## Role Levels

| Role | Level | Can Create Staff? | Scope |
|---|---|---|---|
| Admin | 5 | Yes — any dept, any role | Whole organisation (tenant) |
| Manager | 4 | Yes — own dept only | Own dept + teams |
| Team Lead | 3 | Submit request only | Own team |
| NOC Operator | 2 | No | Assigned NOC region |
| MEC Reviewer | 2 | No | Assigned MEC domain |
| Executive Viewer | 2 | No | Read-only dashboards |
| Staff | 1 | No | Own profile only |

Creating a new **organisation** is not a tenant role: only users listed in `PLATFORM_ADMIN_USER_IDS`
can provision one (see *Production deployment*).

---

## Common Commands

```bash
make dev              # Start the development stack
make stop             # Stop it
make logs             # Follow container logs
make migrate          # Run Alembic migrations (also run automatically on start)
make migration MSG="add xyz"  # Create a new migration
make seed             # Seed dev data (development/testing only)
make test             # Backend tests inside the running dev stack
make test-ci          # Exactly what CI runs: lint, migrate, all suites (Python 3.12, PostGIS, Redis)
make lint             # ruff + eslint
make typecheck        # mypy + tsc
make lock             # Re-lock backend dependencies after editing requirements*.in
make build            # Build production Docker images
make prod-deploy TAG=<image tag>   # Deploy that tag (same script CI runs)
make prod-down        # Stop the production stack
make clean            # Remove dev containers and volumes
```

---

## RBAC — Staff Creation Pipeline

Every `POST /api/v1/staff` request passes through these steps:

1. **JWT auth** — valid, non-expired token; tenant taken from its claims
2. **User load** — active user with role loaded from DB
3. **Role gate** — caller must be Manager (level 4) or Admin (level 5)
4. **Pydantic validation** — all fields typed, formatted, enum-checked
5. **Tenant check** — role, department, team, region and manager must belong to the caller's organisation
6. **Scope check** — target department must be in caller's user_scopes
7. **Hierarchy rule** — target role level must be < caller role level
8. **Uniqueness** — email and staff code across all organisations, username within the organisation (409)
9. **DB transaction** — INSERT users + staff_profiles atomically
10. **Audit log** — immutable row written to audit_logs
11. **Event emit** — staff.created domain event fired → Celery sends the invite email

Any step failure → HTTP error, no partial DB write.

---

## Security

- **Tenant isolation** enforced by PostgreSQL row-level security (deny by default) for a restricted
  application role, plus tenant filters in application queries.
- **Passwords:** bcrypt, cost factor 12; never stored or logged in plaintext.
- **Access tokens:** HS256 (PyJWT), 15-minute expiry, issuer and audience pinned.
- **Refresh tokens:** 7-day sessions in an `httpOnly` cookie, stored in Redis by SHA-256 hash, rotated on
  every use with reuse detection (a replayed token revokes the whole session family); 30-minute idle
  and 7-day absolute timeouts. Refresh and logout require a CSRF header and an allowed `Origin`.
- **Invite and password-reset links:** separate token types, single use (recorded in the same
  transaction as the password change), per-IP rate limited.
- **Login rate limiting:** 5 attempts / 15 minutes per IP + email in the API; nginx adds per-IP limits
  in production.
- **Organisation provisioning:** platform administrators only (`PLATFORM_ADMIN_USER_IDS`); there is no
  public sign-up.
- **Webhooks:** HMAC-SHA256 signatures are mandatory (SmartOLT and external integrations).
- **Secrets:** template placeholder `SECRET_KEY` values are refused; the published test keys only work
  with `ENVIRONMENT=testing`.
- **Production edge:** nginx with TLS, HSTS, a Content-Security-Policy without inline scripts, and
  security headers on every response.
- **Audit log:** append-only; RBAC enforced server-side only — the frontend is untrusted.

---

## Testing

```bash
make test-ci     # CI-equivalent: ruff, alembic upgrade head, unit + integration + e2e
                 # on Python 3.12 with PostGIS and Redis — needs only Docker
make test        # same suites inside the running dev stack
cd frontend && npm test    # Vitest
```

- Unit tests need **no database**. Integration tests fail loudly if the database is unusable — they
  never skip silently.
- `tests/integration/test_app_role_isolation.py` runs as the restricted `opsyn_app` role to prove
  tenant isolation holds at the database level.
- The `*_db.py` network-GIS suites need their own database and run only when `NETWORK_GIS_DB_URL` is set.

---

## Production deployment

Production uses the standalone `docker-compose.prod.yml` (nginx + TLS, backend, celery, celery-beat,
PostGIS, Redis), deployed by `infrastructure/deploy/deploy.sh`. CI runs that script over SSH on every push
to `main` once the repository variable `DEPLOY_ENABLED` is `true`.

1. **On the server**, in the deploy directory: a `.env` (see `.env.example` — passwords, `SECRET_KEY`,
   `ALLOWED_ORIGINS_STR`, `FRONTEND_URL`, `OPSYN_IMAGE_PREFIX`) and `ssl/opsyn.crt` + `ssl/opsyn.key`.
2. **In GitHub:** variables `DEPLOY_ENABLED`, `DEPLOY_HOST`, `DEPLOY_USER`, `DEPLOY_PATH`, `DEPLOY_URL`;
   secrets `DEPLOY_SSH_KEY` and `DEPLOY_KNOWN_HOSTS` (`ssh-keyscan <host>`).
3. **First install** — the database starts empty and seeds refuse to run in production, so create the
   first organisation and admin on the server:
   ```bash
   export OPSYN_TAG=$(cat .deployed_tag)   # every manual compose command needs the deployed tag
   docker compose -f docker-compose.prod.yml run --rm -it backend \
     python -m scripts.create_platform_admin --org-name "Your Org" --slug your-org \
     --email you@example.com --first-name First --last-name Last
   ```
   It asks for the password at a hidden prompt. Put the printed user id in `PLATFORM_ADMIN_USER_IDS`
   (a JSON array) and redeploy; that admin can then provision further organisations.

A deploy reports success only after `/health` answers `healthy` through nginx; `/health` returns 503
when the database or Redis is down.

---

## Powered by SlimTech

Opsyn v2.0 — Operational Intelligence Platform
© 2026 SlimTech Engineering
