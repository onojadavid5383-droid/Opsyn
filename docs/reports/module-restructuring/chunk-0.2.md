# Chunk 0.2 — Current-state trace and capability matrix (read-only)

**Status:** complete (read-only assessment), awaiting approval.

## User-visible behaviour implemented

None, by design. The deliverable is [capability-matrix.md](capability-matrix.md): 32 capabilities classified
with source references, existing tests, gaps, proposed changes, dependencies and migration impact. It also includes a
relationship sketch of the live schema.

Also recorded: in chunk 0.1's manifest, Skill-tool activation of all six skills is now **verified**. After the
session restart they are listed by the Skill tool, and `opsyn-gis-lifecycle` was invoked successfully.

## Acceptance criteria and evidence

| Criterion | Evidence |
|---|---|
| Matrix with the review-plan §3 columns and 4-way classification | `capability-matrix.md` §B (32 rows) |
| Covers design, revisions, BOQ, deployment, both inventory families, connectivity, projects, tasks, approval, tenancy, frontend | Rows D1–D9, G1–G5, B1–B4, C1–C4, H1–H2, L1, P1–P2, T1–T2, F1–F2, X1; §A.3 for the legacy family |
| Schema sketch from the live catalogue | §C, from `information_schema.columns`, `pg_constraint`, `pg_indexes`, `pg_trigger`, `pg_policies` |
| Read-only | DB sessions used `default_transaction_read_only=on` with catalogue and `SELECT` only. `git status` after the chunk shows only docs and 0.1 tooling. No code or migration edits |
| "Verified" only with executed evidence | Only schema facts (RLS 18/18, triggers, indexes, constraints) are marked verified. All behaviour backed by tests is "unverified (impl.)" until chunk 0.3 runs it |

## Principal findings

1. **The existing implementation is substantial.** The design workspace (auto, manual and import into one `net_*`
   working set with shared validation), frozen versions, two-step design and BOQ approval with separation of duties,
   a release gate requiring both approvals for the same version, field lifecycle steps, as-built variance, promotion,
   explicit topology, trace and utilisation, and frontend drawers for all of them already exist. The historical plans'
   proposals to build these from scratch are superseded (to be formalised in 0.5).
2. **Existing-asset reuse is structurally broken (D6).** A reused live pole becomes a *new* design POLE row
   linked by a text code. Promotion turns it ACTIVE, so the result is a duplicate or a code-clash 409 (`uq_net_assets_live_code`).
   This is not yet shown behaviourally; it's the first thing the 0.4 fixture should demonstrate.
3. **Publication (H1) isn't idempotent or batch-recorded.** A repeat promote returns 409 rather than the prior result.
   It overwrites per-row `lineage_id` with the design id, and there's no failure-injection proof of atomicity.
4. **As-built (C3) writes straight onto the working rows** without variation review. There's no substitution or
   connectivity change, and no evidence or attachments.
5. **Commercial (B2, B3):** the approved BOQ is frozen JSON in `approval_requests.payload`, quantities are floats, and
   there are no prices. `project_boq`, `boq_items` and `products` (0099) are unused, with 0 rows.
6. **Test gap:** the lifecycle `*_db.py` suites skip without `NETWORK_GIS_DB_URL`, which neither CI nor
   `docker-compose.test.yml` sets.
7. **Tenancy:** every lifecycle table has the 0107 FORCEd policy, but FKs aren't tenant-composite and no app-role
   test touches the lifecycle tables.
8. **State machine drift (L1):** reject and withdraw bulk-set `UNDER_REVIEW → DESIGNED`, which `TRANSITIONS` doesn't allow.
9. **Projects (P1)** double as departmental pipelines. Design, approval and deployment have no task or work-order link.
10. **Dev DB** has no designs, projects or inventory, so every journey needs the deterministic fixture.

## Files changed

- `docs/reports/module-restructuring/capability-matrix.md` (new)
- `docs/reports/module-restructuring/chunk-0.2.md` (new)
- `docs/reports/module-restructuring/implementation-ledger.md` (0.1 → complete; 0.2 status)
- `docs/reports/module-restructuring/skill-manifest.md` (activation now verified)

No application code, migrations or database data changed.

## Skills used

`opsyn-gis-lifecycle` (loaded via the Skill tool; checklist for what to trace), `supabase-postgres-best-practices`
(guidance for the RLS, FK-index and constraint review; the FK tenant-composite observation), and `verification-before-completion`
(claims re-checked: FORCE RLS 18/18 re-queried after an initial 11-table check; app-role test table coverage grepped).

## Exact verification commands (read-only)

- `docker exec opsyn-v11-main-postgres-1 psql … -f mr_schema.sql`: columns, constraints, policy shape, RLS flags, row counts for 18+ tables
- `psql -c "SELECT current_user, rolsuper …"` → `opsyn | t | t`, so counts are not RLS-filtered
- `psql -c "SELECT count(*) FROM tenants|users|fttx_design_runs …"` → 3 | 5 | 10; `alembic_version` = `0109`
- `psql … pg_trigger / pg_indexes` → `net_cables_length`, audit triggers, GiST on geom, partial unique code indexes
- `psql … pg_class relrowsecurity/relforcerowsecurity` on 18 tables → `18|t|t`
- Source greps: the router endpoint inventory, the `project_boq|boq_items|products` references (none), and the `NETWORK_GIS_DB_URL` provision (README only)

## Playwright

Not applicable: no frontend change. The UI surfaces are inventoried in matrix row F2.

## Limitations

- Behaviour isn't executed in this chunk, so test-backed rows remain "unverified (impl.)".
- Not traced in depth: Celery design-run tenancy, exports, the `infrastructure_*` Celery tasks, and individual frontend components.
- The historical plans are not yet reconciled line by line (chunk 0.5).

## Next dependent chunk

0.3 is the baseline test run. It covers:
- the backend unit, integration and e2e suites in the isolated test compose stack;
- the lifecycle `*_db.py` suites with `NETWORK_GIS_DB_URL` pointed at an isolated, migrated test database (never dev);
- frontend typecheck, unit tests, lint and the Playwright smoke test.

It records pass, fail and skip counts and separates pre-existing failures. It doesn't fix anything.
