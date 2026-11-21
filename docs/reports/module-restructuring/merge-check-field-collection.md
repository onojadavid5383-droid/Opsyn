# Check of the merged infrastructure field-collection work

Date: 2026-11-13. Requested by the user: "there is a branch that was merged; if there is any error in it, fix it along
with yours and give a report".

## What was merged

The independent infrastructure workstream (`feat/infra-field-collection`, worktree
`Devop/gis/.worktrees/opsyn-infra-field-collection`, its step IF-4B.14) copied its work into this checkout as
uncommitted files on 2026-11-13 (see `docs/reports/infrastructure-implementation/WORKTREE_HANDOFF.md`):

- new module `backend/app/modules/field_collection/` (68 files), its unit tests (`backend/tests/unit/test_field_collection_*`,
  18 files), fixtures, and contract suites under `backend/contract_tests/field_collection/` (15 files);
- five shared files: `backend/main.py` (application factory and lifespan), `backend/app/core/config.py`
  (`FIELD_COLLECTION_CONFIG_FILE`, empty = collection routes off), `backend/app/events/bus.py` (handlers registered
  once), `backend/alembic/env.py` and `backend/alembic.ini` (a second migration folder);
- two migrations, `if_collection_0001` and `if_collection_0002`, chained after this programme's `0129`.

## What was checked, and the result

| Check | Result |
|---|---|
| Migration graph | One line: `0129 -> if_collection_0001 -> if_collection_0002` (single head). No fork with this programme's migrations |
| Full backend CI on the combined code (`evidence/chunk-4.3/backend-full-after-merge.txt`) | **1617 passed, 8 skipped, 1 xfailed, 0 failed**; Ruff passes on `app/`; `alembic upgrade head` (through `if_collection_0002`) and the GIS test-database setup succeed |
| Field-collection unit tests alone | 88 passed, 4 skipped. The 4 skips need ODK's Java validator (`IF_ODK_JAVA`, `IF_ODK_JAR`, `IF_ODK_JAR_SHA256`), which the standard test image doesn't have. Their own record (1621 passed, 4 skipped) had that tooling: the 4-test difference is exactly these |
| This programme's suites on the combined code | All pass (included in the 1617) |
| Dev backend with the merged startup code | Healthy; collection routes are off (no config file set) |
| Frontend | Not touched by the merge |
| Full browser suite on the combined code | see `chunk-4.3.md` (final runs) |

**No error was found in the merged work, so nothing in it needed fixing.**

## Not verified here

- The contract suites in `backend/contract_tests/field_collection/` are not part of the standard CI command and can't be
  collected by it (they import the unit-test modules and need the workstream's own restricted-role PostGIS harness
  under `docs/reports/infrastructure-implementation/pilot/`). They were not run here; their workstream reports them
  passing in its own harness.
- The 4 ODK-validator tests (skipped without the Java tooling).
- The dev database is still at `0129`: the workstream states it made "no development DB migration". It will be
  upgraded through `if_collection_0002` when this programme's next migration (chunk 4.4) is applied, since that
  migration has to follow the new head.

## For whoever continues

- New migrations in this programme now follow `if_collection_0002`, not `0129`.
- Other work shares this machine (see `unfixed-issues.md` U20): the workstream's Docker test stacks (`opsyn-if-*`)
  ran during some browser runs.

## Follow-up for the field-collection workstream (2026-11-13, from GIS lifecycle chunk 4.4)

1. **`readiness.py` now lists `'0130'`.** Chunk 4.4 added migration `0130` after `if_collection_0002` (several
   packages per design). The module's startup preflight accepts only listed revisions, so without this it would refuse
   to start once collection is enabled. `0130` was reviewed against the module (it adds `deployment_id` to
   `net_assets`, `net_cables`, `design_asset_refs`, a `label` on `deployments`, `deployment_dependencies` and
   approval-request indexes; nothing in `fc_inbox`, nothing under the module's grants or policies) and added to
   `SUPPORTED_REVISIONS` in **this** checkout. The isolated worktree is that module's master copy: **carry this
   one-line change there, or the next copy-over will undo it.** Every later migration in main needs the same step:
   so far **`'0131'`** (chunk 5.2: ducts, cable-in-duct, mountings; widens `field_tests` / `field_evidence` /
   `field_defects` target kinds to include 'duct' -- the module's own rows are unaffected) and **`'0132'`** (chunk
   5.3: fibre terminations and splices; new tables only) **`'0133'`** (chunk 5.4: capacity claims and observations; new tables only) and **`'0134'`** (chunk 5.5: maintenance change sets; new tables and a UNIQUE (tenant_id, id) on `tasks`). All were reviewed against the module the same way.
2. **Designs with several packages.** `deployment_bridge.py`, `delivery.py`, `discovery.py` and `intake.py` call
   `_require_open(db, design)` / `open_deployment(db, design.id)` without a package. On a design with one package
   nothing changes. On a design with several packages in construction `_require_open` now answers 409 "say which
   one": the bridge needs to pass the package (`_require_open(db, design, package_id=…)`), which it can take from the
   assigned asset's `deployment_id`.
3. **Done in this checkout (chunk 4.5, 2026-11-14) -- carry to the worktree:** the bridge now names the package.
   `deployment_bridge.py` (work-item creation takes the assigned asset's `deployment_id`; forwarding uses the work
   item's package), `delivery.py` (`_package` and `deliver_assignment`), `discovery.py` and `intake.py` call
   `_require_open(db, design, package_id=item['deployment_id'])` / `open_deployment(db, design_id, item['deployment_id'])`.
   Single-package designs behave as before.
