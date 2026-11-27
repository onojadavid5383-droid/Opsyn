# Chunk 6.6: Release and rollback runbook, risk list

**The acceptance:** a runbook plus an unresolved-risk list. Production release remains a separate authorised action.

## Delivered

- **`release-runbook.md`:**
  - **Before the window:** freeze the commit, with one `alembic heads`. Run the gates on that commit (the backend gate
    including the migration rehearsal; frontend; three browser runs). Check field-collection readiness. Measure at the
    target scale and hardware with `scripts/perf/`. Take a backup and prove it restores.
  - **Configuration changed by this programme:** `celery-design`, `OPSYN_DESIGN_WORKERS`, `FTTX_MAX_RUN_HOMEPASSES`,
    the superuser `migrate`, the tile zoom limits.
  - **The release:**
    1. Stop the writers.
    2. Take a final backup.
    3. Migrate in one transaction.
    4. Check 0142's `proleakproof`; the DBA statement is there if needed.
    5. Install and check field collection.
    6. Start, then run the health checks and smoke tests.
    7. Watch for an hour: 5xx, the outbox backlog, the queues.
  - **Rollback:**
    - Prefer roll-forward once data is written.
    - The 14 downgrades that refuse to lose data are named. A refused downgrade leaves head unchanged (6.3).
    - Otherwise restore the pre-migration dump.
    - Partial rollbacks per change.
  - States that it prepares a release and does not authorise one.
- **`risk-register.md`:** 18 open risks.
  - **High:** R1 engine scaling to 100k homepasses; R2 concurrent map capacity; R3 10 runs in 15 min; R4 the 0142
    DBA step; R5 several sessions and tools in one checkout.
  - **Medium:** wide-zoom cold tiles, per-request overhead, list totals, contract suites outside CI, stale tests,
    engine bridge items, browser-suite environment, test-DB volume.
  - **Low:** timeline, two missing tests, UI gaps, code quality, the changed wide-zoom map content.
  - **Decisions for the user to confirm**, gathered from 6.3–6.5 and C.9.
- **`unfixed-issues.md`:**
  - U30, U32 and U40 confirmed closed (status normalised);
  - U43 opened and closed (an intended pole-routing change; the test updated);
  - U44 opened (a field-collection e2e on a configured dev stack, that session's).

No code change and no migration; the runbook's checks were run against the dev stack: `alembic heads` = 0142 (one
head), the `migrate` service's `alembic upgrade head` uses `SYSTEM_DB_URL` (the superuser), and
`docker compose config` is valid (dev) and needs only its deployment variables (prod).
