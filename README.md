# OpSyn

**Operational Intelligence Platform · Powered by SlimTech**

OpSyn brings fibre network planning, construction, and live inventory together with the day-to-day work of running a network. Teams can design an FTTx rollout, review its bill of quantities (BOQ), issue field work, reconcile as-built evidence, and promote approved changes into the live network. The same application manages customer work, staff, shifts, outages, and operational reporting. Each organisation works in its own tenant.

## What you can do

| Workspace | Capabilities |
| --- | --- |
| Dashboard and reporting | See work queues and operational KPIs, review activity and audit history, and run reports and exports. |
| Tasks and projects | Manage internal and external tasks in list, Kanban, Gantt, and calendar views. Assign work, track deadlines, review departmental inboxes, and analyse assignments. Group work into task projects with configurable pipelines and a project timeline. Engineering projects hold network designs, BOQs, and deployment records. |
| Organisation and workforce | Configure departments, teams, regions, workflows, roles, permissions, and staff scopes. Invite and activate staff, process onboarding, and manage weekly rosters, shift comments, swaps, and reassignment requests. |
| Customers and integrations | Manage customer records and customer forms. Accept external task and payment-confirmation events through authenticated integration endpoints. |
| Outages and notifications | Track outages and their resolution, review availability and recovery metrics, and receive operational notifications. SmartOLT integration supports network event intake when configured. |
| Forms | Build and publish versioned form schemas, preview forms, review submissions, and manage schema changes and migrations. Manage customer-facing forms through the customer workspace. |
| Infrastructure and catalogue | Bulk-upload infrastructure, review import and deletion activity, configure classifications, and maintain equipment and BOQ catalogue data. |
| Network map and design | Browse the live GIS inventory or open a project design workspace to import survey layers, draw and edit plans, generate aerial layouts, validate versions, and prepare BOQs for review. |
| Construction and field collection | Issue construction packages, track construction progress and material movements, collect field evidence, review variations and defects, and approve as-built records. Configured installations can use ODK Central and ODK Collect for field capture. |

The [frontend route map](frontend/src/App.tsx) and [API registration](backend/main.py) show how these workspaces are exposed. Access depends on the user's tenant, role, permissions, and scope.

## Fibre planning through handover

### 1. Prepare a project design

Open a project in the **Network** map to work on its saved designs. Bring in survey or planning layers such as roads, homepasses, poles, buildings, and pickup points. The design workspace supports input classification, project boundaries, drafting and editing network features, snapping, route generation, reuse of live assets, and recorded operations with undo and redo. Design versions can be inspected, compared, and restored. Outputs include mapped features, validation results, design summaries, and KMZ exports. [Saved design API](backend/app/modules/design/router.py)

### 2. Generate or refine an aerial FTTx layout

Use **FTTx Designer** for a standalone run. Upload inputs, configure the run, queue execution, and review its status, logs, mapped results, and BOQ. Runs can be cancelled and failed runs can be retried. The wizard can produce a Detailed Engineering Design (DED) report, and eligible completed runs can be imported into a saved project design. Saved designs also support their own auto-generation workflow and manual refinement. Aerial routing includes pole-to-pole hopping. [Standalone run API](backend/app/modules/fttx_designer/router.py) · [Pole routing](backend/app/modules/fttx_designer/engine/pole_routing.py)

**Deployment mode availability.** Aerial is the active automated strategy. Underground, drainage, and hybrid options are disabled in the wizard and rejected by the engine. Saved designs can import handholes and manholes for manual work, and the live inventory can model ducts and containment. Underground automation has algorithm components and a phased implementation and acceptance plan. [Strategy selection](backend/app/modules/fttx_designer/engine/pipeline.py) · [Underground implementation plan](docs/plans/underground_implementation_plan.md) · [Underground end-to-end test plan](docs/plans/underground_e2e_test_plan.md)

### 3. Review quantities and approve work

Review design validation and the associated BOQ. Catalogue choices, pricing, allowances, templates, and adjustments support estimating and commercial review. The BOQ workspace tracks review requests and supports PDF output. Deployment uses the reviewed design as a baseline for proposals, dependencies, work packages, and progress quantities. [Design BOQ and versions](backend/app/modules/design) · [Approval](backend/app/modules/approval) · [Catalogue](backend/app/modules/catalogue)

### 4. Build, capture, and reconcile

Track packages and assignments, planned versus installed quantities, material movement, inspections, test results, defects, and supporting files. Review field submissions against the design and accept, reject, or record a variation. Field capture review supports locating and correcting captured geometry. As-built approval and BOQ workflows support handover and promotion into the live network. [Deployment API](backend/app/modules/deployment/router.py)

**ODK field collection.** The Field Collection workspace manages connections, form publications, collector setup, assignments, packages, discovery, intake, and progress. With the integration configured, teams can publish approved forms to ODK Central, set up ODK Collect, and review the resulting submissions in OpSyn. Set `FIELD_COLLECTION_CONFIG_FILE` to the mounted operator configuration and follow the host guide for database roles, ODK credentials, and publication validation. With the setting empty, collection endpoints return setup guidance with HTTP 503. [Host setup](backend/app/modules/field_collection/HOST.md) · [Collection API](backend/app/modules/field_collection/API.md)

### 5. Operate the live network

Search assets and cables on the map, inspect asset timelines and observations, and track lifecycle changes through change sets. Model equipment mounted on supports, cables in ducts, fibre cores, ports, patching, splice trays, and splices. Use connection previews and confirmations, capacity views and claims, fibre tracing, and virtual cabinet layouts to see how the physical and logical network fit together. [Network API](backend/app/modules/network/router.py) · [Network map components](frontend/src/features/network-map)

## Run locally

Use Docker with Docker Compose v2. The backend image uses Python 3.12 and hash-locked dependencies. For frontend tooling on the host, use Node.js 20.19+ on the Node 20 line or a compatible newer release. GNU Make targets are available for Bash or WSL users.

1. Open the repository root and copy `.env.example` to `.env`. In PowerShell, use `Copy-Item .env.example .env`.
2. Set `POSTGRES_PASSWORD` for the database owner and `OPSYN_APP_DB_PASSWORD` for the restricted application role. Set `SECRET_KEY` to a unique value, for example the output of `python -c "import secrets; print(secrets.token_hex(32))"`. Startup rejects template signing keys.
3. Start the stack and seed it after the API is up.

   ```sh
   docker compose up --build -d
   docker compose exec backend python -m scripts.seed
   ```

4. Open <http://localhost:5173> and sign in with the published development account `admin@opsyn.ng` and password `opsyn_admin_2026`. The seed is restricted to development and testing and preserves existing passwords.

Compose starts PostGIS, Redis, a one-shot Alembic migration service, FastAPI, general and design Celery workers, Celery Beat, and Vite. The API waits for migrations to finish. The API base is `/api/v1`, with local Swagger UI at <http://localhost:8000/api/docs> in development. <http://localhost:8000/health> checks PostgreSQL and Redis and returns HTTP 503 when either is unavailable. [Development Compose](docker-compose.yml) · [Environment template](.env.example)

### Temporary public URL with Cloudflare

For a short-lived demo, start the optional Cloudflare Quick Tunnel after the development stack is up:

```powershell
docker compose --profile cloudflare-tunnel up -d cloudflared
docker compose logs -f cloudflared
```

Open the random `https://....trycloudflare.com` URL printed in the logs. Stop the tunnel with `docker compose stop cloudflared`. The URL is temporary and may change if the tunnel restarts. No Cloudflare account or owned domain is needed. This exposes the development app and API to the public internet; Quick Tunnel does not add authentication. Change the published development account password before enabling it, and do not use this for sensitive or production data.

| Command | Use |
| --- | --- |
| `make dev`, `make logs`, `make stop` | Start in the foreground, follow logs, or stop the development stack. |
| `make seed`, `make migrate` | Seed development data or apply pending migrations in the running stack. |
| `make migration MSG="describe change"` | Generate an Alembic migration. |
| `make typecheck`, `make lint` | Run backend and frontend checks. Backend lint applies automatic fixes. |
| `make lock` | Regenerate Python dependency locks after editing the requirements input files. |

## Architecture and access control

| Layer | Source |
| --- | --- |
| React and TypeScript SPA, Vite, TanStack Query, Zustand, MapLibre | [frontend/src](frontend/src) |
| FastAPI entry point and domain services | [backend/main.py](backend/main.py) · [backend/app/modules](backend/app/modules) |
| SQLAlchemy async sessions, tenant context, Redis, and Celery | [backend/app/core](backend/app/core) |
| PostgreSQL 16 with PostGIS and Alembic migrations | [backend/alembic/versions](backend/alembic/versions) |
| Docker images, nginx, CI, and deployment scripts | [infrastructure](infrastructure) · [CI workflow](.github/workflows/ci.yml) |

Regular requests use the restricted `opsyn_app` database role. PostgreSQL row-level security applies tenant context to transactions and denies tenant data access when that context is absent. Explicit system operations such as migrations and cross-tenant jobs use `SYSTEM_DATABASE_URL`. OpSyn also enforces role and resource scope on the server. Staff creation checks organisational references and role hierarchy before provisioning and auditing the account.

Access tokens use JWTs, and refresh sessions use HTTP-only cookies with server-side session controls. OpSyn records audit activity and supports signed webhook intake. Provisioning additional organisations requires a platform administrator listed in `PLATFORM_ADMIN_USER_IDS`. [Session controls](SECURITY_SESSION_HARDENING.md) · [API dependencies and database code](backend/app/core)

## Testing

- `make test-ci` runs backend lint, migrations, GIS test database preparation, and the backend unit, integration, and API end-to-end suites in an isolated Compose stack. PowerShell users can run `docker compose -f docker-compose.test.yml run --rm --build tests` and then `docker compose -f docker-compose.test.yml down -v`. [Test Compose](docker-compose.test.yml)
- `make test-unit`, `make test-int`, and `make test-e2e` target backend suites inside the running development stack. Some database suites require a dedicated database configured by `NETWORK_GIS_DB_URL`. Field Collection has additional database contract tests under [backend/contract_tests/field_collection](backend/contract_tests/field_collection).
- From `frontend/`, run `npm ci --legacy-peer-deps` and `npm test` for Vitest. For browser journeys, install Chromium with `npx playwright install chromium` and run `npx playwright test` against a seeded development stack with the fixtures required by the selected specs. Playwright serves a production build on port 4173 by default. `OPSYN_E2E_BASE_URL` selects an existing frontend. [Playwright configuration](frontend/playwright.config.ts) · [Browser specs](frontend/e2e)

## Production deployment

Production uses the standalone [Compose file](docker-compose.prod.yml) and the [deployment script](infrastructure/deploy/deploy.sh). nginx serves the frontend over TLS and proxies API traffic. Compose runs migrations before bringing up the API and workers. The deploy script checks health through nginx.

1. Prepare the server deploy directory with its `.env`, including database passwords, signing key, frontend URL, allowed origins, and registry image prefix. Install `ssl/opsyn.crt` and `ssl/opsyn.key`.
2. For GitHub Actions deployment on pushes to `main`, configure `DEPLOY_HOST`, `DEPLOY_USER`, `DEPLOY_PATH`, `DEPLOY_URL`, `DEPLOY_SSH_KEY`, and `DEPLOY_KNOWN_HOSTS` as documented in the workflow, and set `DEPLOY_ENABLED=true`. For a manual deployment, run `make prod-deploy TAG=<image-tag>`. [CI workflow](.github/workflows/ci.yml)
3. After the first deployment, create the initial organisation and administrator on the server. The script prompts for the password. Add the returned user ID to the JSON array in `PLATFORM_ADMIN_USER_IDS` and redeploy.

   ```sh
   export OPSYN_TAG=$(cat .deployed_tag)
   docker compose -f docker-compose.prod.yml run --rm -it backend \
     python -m scripts.create_platform_admin --org-name "Your Org" --slug your-org \
     --email you@example.com --first-name First --last-name Last
   ```
