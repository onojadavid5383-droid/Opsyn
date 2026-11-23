# Chunk 6.3: Upgrade, backfill and downgrade rehearsal

Every migration added since the programme began has been rehearsed for real on a disposable database, with
representative data, including recovery. Never on the dev or production database. The rehearsal covers:
- 0110 to 0140;
- the virtual cabinet workstream's 0136, 0137 and 0139;
- field collection's if_collection_0001 to 0004;
- `0140_design_method`, added by another session during this chunk (U40). The rehearsal reads the head at run time, so
  the green run includes it.

The database is `opsyn_rehearse_gis_test`, on the test server, and is dropped at the end. The rehearsal is
`backend/tests/integration/test_migration_rehearsal_db.py` and runs in the gate.

No app code and no migration changed in this chunk.

## How the rehearsal runs

1. **Build as production got its data.** Migrate to 0086, run the seed, and load the uploaded GIS data (cabinets,
   OLTs and splitter boxes, mirrored into the live network by 0087). Then migrate to **0109**, the schema before the
   programme.
2. **Add legacy records**, as the old app wrote them:
   - a site named exactly after a live asset's code;
   - a site with no match;
   - two nodes;
   - a route between the nodes.
3. **Upgrade to 0138 and stop.** Write the network connection plan's mixed inventory ("Upgrade a mixed inventory"):
   - a live connection recorded without a cable;
   - an imported cable whose endpoints were never recorded.
4. **Upgrade to head**, then **downgrade to 0109**, then **upgrade to head** again. The database is fingerprinted
   at each point:
   - **Schema:** every column, constraint, index, policy, row-security flag, trigger, function, view and table
     grant, in every non-system schema. PostGIS's own objects are left out.
   - **Data:** the ids of the records that existed before the programme, the legacy registers as whole rows, and
     the mixed inventory as whole rows.
5. **Recovery:**
   - **A refused downgrade:** with an import keyword setting in place, `downgrade 0109` must be refused, because
     0135 would lose it.
   - **An interrupted upgrade:** a copy of the migration tree in which 0131 fails after its own DDL is run
     from 0109. Then the real upgrade is run.

The head is read from `alembic heads` each time, so the rehearsal follows the chain as it grows.

## What it proves (7 tests)

- **Every step runs with the data in place:** each upgrade and each downgrade, including the virtual cabinet and
  field-collection migrations.
- **Downgrade restores the old schema exactly.** After head → 0109, the schema equals the original 0109.
- **Upgrade gives the same head:**
  - The second head equals the first.
  - The first head equals a database upgraded in one go (the suites' own `opsyn_gis_test`). So stopping at 0138 and
    writing data on the way changes nothing.
- **Existing records keep their ids and content through the round trip:**
  - Tenants, users, roles, live assets, cables, connections, OLTs, cabinets and splitter boxes keep their ids.
  - The legacy registers keep every byte.
- **Legacy provenance is recorded the same both times.** The exact-code site is `code`, with the right live asset.
  The unmatched site and the route are `none`.
- **Nothing is inferred for the mixed inventory:**
  - the cableless connection stays cableless;
  - the imported cable keeps no endpoints;
  - 0139 leaves its link type empty;
  - both survive the round trip unchanged.
- **Recovery holds:**
  - **A downgrade that would lose data is refused as a whole.** 0135 refused, naming what would be lost. The steps
    the same command had already undone (if_collection_0004, 0139, 0138, 0137, 0136) were rolled back too. The
    database is still at head, with the same schema and data.
  - **An interrupted upgrade leaves the database exactly at 0109**, with no part of 0110–0131 left behind. The real
    upgrade then completes.
  - Both rely on Alembic running a whole command in one transaction (`env.py`; no per-migration transactions).
    Red check 4 shows this matters.

## Findings

- **Field collection's downgrades:** if_collection_0001, 0003 and 0004 refuse only in offline (SQL script) mode,
  which needs an online evidence preflight. Online, they remove their tables like the others.
- **Downgrades that refuse to lose data:** 13 of them do (0127, 0130–0137, 0139 and field collection's 0001, 0003
  and 0004). On the representative data none of them fired, because none of their conditions was met: no new
  records of their kind, and no design with several packages, BOQs in review or pending variations.
- **Test image (U39):**
  - `segno` is now in `requirements-dev.txt` (field collection, user-approved), and the test image is rebuilt with
    it.
  - Docker Compose v5 now refuses `compose build` for this image (its Dockerfile is outside the build context and
    needs a bake read permission). The image was built with the same Dockerfile, build argument and tag using
    `docker buildx build`.

## Evidence (`evidence/chunk-6.3/`)

- **Baseline gate after field collection's copy** (head if_collection_0004): 1708 passed, 8 skipped, 1 xfailed
  (`gate-baseline-if0004.txt`).
- **Red checks (`red-green.txt`).** Each mutation is applied to a copy of the code, and the rehearsal must fail:

  | Mutation | Result |
  |---|---|
  | A downgrade leaves an object behind (0138 keeps its guard function) | 4 failed |
  | A downgrade loses existing records (0138 empties the legacy sites) | 2 failed |
  | An upgrade infers what was never recorded (0139 gives every cable a link type) | 1 failed |
  | Each migration committed on its own (`transaction_per_migration=True`) | 2 failed |
  | A downgrade no longer refuses to lose data (0135) | 1 failed |
  | A fresh install's seed writes the retired registers (U41) | caught (seeding fails) |
  | **Green** | **8 passed** |

  In the first round, two of the mutations made the fixture error out, not a test fail. Snapshots after each step now
  record a database left in the wrong state, so each test fails on its own assertion.
- **Backend gate (CI command):** **1722 passed**, 8 skipped, 1 xfailed, 0 failed (`gate-full-2.txt`). This was
  run on a freshly migrated `opsyn_test`, with the rebuilt test image (segno), at head **0140**. It includes:
  - field collection's new tenant check, `test_tenant_sweep_field_collection.py` (U32);
  - the cable-reroute session's core-plan test.
  - **Earlier runs:**
    - **1719 passed** (`gate-full.txt`), before `opsyn_test` was recreated.
    - **Invalid:** 0140 was written mid-run (U40, `gate-full-invalid-u40.txt`).
    - **Errored:** `opsyn_test` was found half torn down (91 tables, no `alembic_version`, cause unknown). After it
      was recreated empty, the seed failed on the retired registers (U41: 856 errors). Separately, one run hung for
      hours after the machine slept.
- **Browser:** three clean full runs, **28 passed, 1 skipped** each (29 tests), each on a fresh build. No backend
  reload and no 500 during any run. The machine was held awake for the duration (`keep-awake.ps1`, which changes no
  power settings). Earlier batches are kept and don't count:
  - **`interrupted-sleep/`:** the machine slept mid-run.
  - **`batch1/`:**
    - Run 1's app server stopped answering mid-run (no error logged).
    - Runs 2 and 3 failed only on `construction-package` (the package number moved, below), and run 2 also on U34.
  - **`batch2-slept/`:** the machine slept again.

## Also fixed in this chunk

- **U41, a seed defect from 6.2:**
  - `scripts/seed.py` still wrote demo rows into the legacy registers, so a fresh install (head, then seed) failed
    on 0138's guard.
  - The seed now skips them once the registers are retired.
  - The rehearsal gained a test, **a fresh install seeds at head without touching the retired registers**, so the
    rehearsal is now 8 tests. Its red check, the seed writing the retired registers again, is caught.
- **Design list (user, 2026-11-21):** each design shows the method that made it as a plain label, **Hybrid** or
  **Manual**, not a control (`ProjectDesigns.tsx`). `design-runs.e2e.ts` checks the label and that it isn't a
  button. The Codex session's design-method change had dropped the old label.
- **`construction-package.e2e.ts`:** the package number now heads the Deployment drawer, a layout change by another
  session. The test reads it there, and reads the BOQ from the package section (exact label).
- **Test infrastructure:**
  - `opsyn_test` was recreated.
  - The test image is rebuilt with `docker buildx build` (Compose v5 needs a bake permission for this Dockerfile).

