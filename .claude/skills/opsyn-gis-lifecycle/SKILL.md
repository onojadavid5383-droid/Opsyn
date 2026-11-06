---
name: opsyn-gis-lifecycle
description: Locally authored OpSyn project skill (NOT an externally audited skill). Use when changing or reviewing OpSyn design revisions, BOQ quantities/baselines, construction/as-built capture, handover publication, network inventory/connectivity/capacity, Alembic migrations or tenant isolation for the GIS infrastructure lifecycle (FTTx first). Encodes the review plan's invariants and the behavioural checks every chunk must prove.
---

# OpSyn GIS lifecycle (locally authored)

Provenance: written for this repository on 2026-11-04 from `docs/plans/Module_Restructuring_Review_Plan.md`
and code inspected at commit `14dfd23`. It is project guidance, not an audited external skill. Facts
labelled **observed** were true at that commit — re-verify before relying on them. The review plan and
the user's instructions win over this file.

Specialist references: PostGIS docs (https://postgis.net/docs/), PostgreSQL docs, SQLAlchemy 2.x asyncio
docs, Alembic docs, Playwright docs. Pair with `supabase-postgres-best-practices` for SQL/index/RLS review
(applied to SQLAlchemy/Alembic/PostGIS — never migrate to Supabase).

## 1. Observed starting point (verify, do not assume)

- Stack: FastAPI + SQLAlchemy async (asyncpg) + Alembic + PostGIS 16-3.4; React 18 + Vite frontend.
- Alembic is linear, head **0109** → allocate new revisions from the real graph (`alembic heads`), never
  from historical plans (plan's "0084" is occupied).
- Design: `backend/app/modules/design/` — `designs`, `design_inputs`, `design_versions` (frozen snapshot
  bytes, `frozen_at`), `design_validation_issues`, `design_operations`; services `auto_design`, `operations`,
  `routing_service`, `validation_service`, `versions`, `boq_service`, `engine_bridge`.
- Inventory: TWO families exist — `net_assets/net_cables/net_ports/net_connections/net_fibers`
  (`app/modules/network`) and `infrastructure_*`/`olts`/`cabinets`/`splitter_boxes`
  (`app/modules/infrastructure`). Determine which is authoritative before adding lineage; never build a third.
- Deployment: `app/modules/deployment/{router,service}.py` — inspect before adding construction records.
- Tenancy: `app/core/database.py` sets `set_config('app.tenant_id', tid, true)` per transaction; migration
  0107 makes every tenant table RLS FORCEd deny-by-default with one policy
  `tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid`. Cross-tenant system work uses the
  BYPASSRLS system connection (`get_system_db`), never an unset GUC.
- Tests: `backend/tests/conftest.py` builds schema with `Base.metadata.create_all` (not Alembic);
  migrations are tested by `tests/test_migrations.py`. Superuser connections bypass RLS — tenancy tests
  must use `OPSYN_TEST_APP_DATABASE_URL` (restricted `opsyn_app` role, see `test_app_role_isolation.py`).
- Run backend tests via `docker compose -f docker-compose.test.yml run --rm tests pytest <path>`.
  Dev stack: frontend :5173, API :8000; restart `celery` after engine edits.
- Browser tests: `frontend/playwright.config.ts`, specs `frontend/e2e/*.e2e.ts` (Vitest ignores them).

## 2. GIS measurement and topology rules

- Storage SRID is 4326 (degrees). Never call `ST_Length/ST_Area/ST_Distance` on raw 4326 geometry and
  treat the result as metres. Use `::geography` (observed pattern) or `ST_Transform` to a stated projected
  CRS; record which method a quantity used.
- Keep three lengths distinct: route length (geodesic), engineering cable requirement (route + slack/
  sag/loops/vertical), installed measured length (field). Each allowance is applied exactly once and is
  recorded as its own lineage component so regeneration cannot double it.
- Validate geometry (`ST_IsValid`, non-empty, expected type) at every entry path: auto, manual, import, field.
- Crossing or touching geometry never implies a connection. Connectivity is explicit
  (port↔port/fibre↔fibre/splice records). Containment/support (cable-in-duct, box-on-pole, equipment-at-
  site) is explicit too.
- Snapping tolerances are in metres via geography; state them in validation findings.
- Bounded map queries: always filter by bbox/tenant with a GiST-indexed column; check `EXPLAIN`.

## 3. Design identity and revisions

- One design representation for automatic, manual and imported creation; one validation service for all.
  A test proving shared rules must feed the same invalid input through each path and get the same finding.
- Stable feature identity (lineage id) survives edits and revisions; a revision snapshot references it.
- Existing assets are *referenced* (by inventory id) — reuse never inserts a new inventory row and never
  becomes a purchased BOQ line by default. Proposed change kind: add / modify / reuse / remove.
- Approved revisions are immutable. Approval requests carry the revision id + concurrency token
  (version no./row version); approval of a revision that is no longer current or was edited after
  submission is rejected (409), not silently applied.
- Later edits create a new revision; restore creates a new revision.

## 4. BOQ lineage and commercial baselines

- Quantities and money use `Decimal`/`NUMERIC` — never float. Store unit, unit conversion, rounding rule,
  currency, rate source and date.
- Each line keeps: design revision id, source feature lineage ids (many-to-many), measurement rule +
  version, origin (`derived` | `allowance` | `manual`), catalogue mapping.
- Regeneration is idempotent: same revision + rules ⇒ same lines (upsert by deterministic key), and manual
  overrides with a reason survive.
- Estimates allowed before approval; construction release requires an approved design revision AND an
  approved BOQ baseline bound to that same revision. Approved baselines are frozen; rate changes never
  rewrite them.
- Track estimated / approved / committed / issued / returned / verified-installed / accepted separately.

## 5. Transitions, transactions, migrations

- Every lifecycle transition is an explicit service function: check permission (role + separation of
  duties), check current state with `SELECT … FOR UPDATE` or an optimistic version check, write state +
  audit row in one transaction. Task completion never performs a domain transition.
- Migrations: additive first, explicit backfill step, validation query, then constraints. Every new tenant
  table gets `tenant_id` + the 0107-shape FORCEd policy + FK/bbox indexes. Verify `upgrade` → backfill →
  `downgrade` → `upgrade` in a disposable database (test compose stack), never the dev/prod DB.
- Composite FKs or service checks must keep references inside one tenant.

## 6. Field sync, handover, operations

- Field submissions carry a client operation id; the server dedupes on (tenant, op id). Retries return
  the original result. Concurrent edits on a stale base version produce a visible conflict record.
- Attachments are part of completeness: an evidence requirement is satisfied only by an attachment whose
  upload is complete and verified (size/hash), never by a pending placeholder.
- Raw field data never writes operational inventory; only accepted as-built publication does.
- Publication: one transaction — verify approval, dependencies, tenancy, target asset versions; validate
  geometry/connections/capacity; apply adds/updates/retirements with provenance; write handover batch +
  proposed→operational id map; enqueue outbox events. Idempotency key = handover batch; repeat returns
  the prior batch. Any failure ⇒ full rollback (prove with injected failure mid-apply).
- Concurrent change to the same asset ⇒ reconciliation, not overwrite. Post-handover corrections are
  compensating changes; history is never deleted.
- Capacity: design / installed / reserved / allocated / observed-utilisation are distinct fields with a
  named source. Reservations have owner + expiry; allocation uses row locks or a unique constraint so
  double allocation fails. Never infer utilisation from geometry.

## 7. Reference fixture and behavioural checks

Fixture (deterministic, small, its own tenant + a second tenant for negatives): existing pole, OLT with
port, closure, proposed distribution/access equipment (FDT/FAT/splitter), cable routes with known
geodesic lengths, a handful of premises. Keep expected quantities computed independently (hand/geodesic
formula in the test), not by calling the code under test.

Journey: survey context → auto design → manual adjustment → approve A → approve BOQ → release package →
field route change + substitution → authorised variation → tests → accept as-built B → publish (twice)
→ maintenance change.

Negative checks: unauthorised transition, cross-tenant reference (via `opsyn_app` role), stale revision
approval, incompatible BOQ revision at release, occupied capacity, invalid connection, concurrent
inventory change, incomplete attachment, interrupted publication.

Evidence rules: assert persisted DB state or API output, not toasts or log lines; geometry/constraint/
tenancy/migration behaviour needs real PostGIS, not mocks; frontend chunks need a saved Playwright spec
that clicks through and re-reads persisted state after reload.
