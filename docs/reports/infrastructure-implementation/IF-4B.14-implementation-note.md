# IF-4B.14 implementation note

Date: 13 November 2026 (Africa/Lagos).
Status: shared code integration verified; environment rollout and remaining packages pending.

The user explicitly confirmed **"Shared files have been handed over"** and
requires automatic progression after each verified phase. IF-4B.12 (82 focused,
seven native checks) and IF-4B.13 (88 focused, eight native checks) are complete
with their notes/evidence. This slice integrates package A/B boundaries under
the [current complementary plan](C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main/docs/plans/INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md)
and [main requirements](C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main/docs/plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md),
mapping IF-R1/R2/R3/R7/R8. [Acceptance design](behavioural-test-plan.md) precedes
this slice. Logical restore rehearsal follows as IF-4B.15.

## Baseline and change boundary

Capture **1,166 existing shared checkout files** before additive source edits:
[baseline](evidence/IF-4B.14/main-before.json). Input includes the earlier agent's
uncommitted restructuring work and is not represented as a committed combined
baseline. Keep the older 385/389-file test snapshots and immutable v0001 assets.
The [synchronizer](pilot/prepare_application_integration.py) first checks every
destination; it refuses unowned conflicts and records copied hashes. Initial
sync adds 95 owned library/unit/fixture/native-contract files, then newly owned
integration support. Shared entry points are patched, not replaced.

Explicit shared source edits: `backend/main.py`, `backend/app/core/config.py`,
`backend/alembic.ini`, `backend/alembic/env.py`, and `backend/app/events/bus.py`.
The fifth path is an explicit scope addition after baseline capture: existing
default event-handler registration appended duplicates on failed startup/retry.
It now registers defaults once per bus instance; real-host failure/restart tests
verify stable handler counts. The original baseline manifest is not overwritten.
Existing source outside these
and the owned plan/report namespace must retain its baseline hash. Native
field contract suites live in main's `backend/contract_tests/field_collection/`,
outside standard pytest's unit/integration/e2e fixtures; they retain a dedicated
real-PostGIS execution, not a skip-based verification claim.

The first baseline command hit Git's sandbox ownership check. A command-scoped
`safe.directory` fixes reads for this exact known checkout; global Git config
is unchanged. No copy occurred before baseline capture succeeded. A separate
Alembic parser probe initially imported the app directory's shadow package;
running it from `/tmp` inspected the actual installed parser and confirmed the
portable newline path separator. These were tooling corrections, not product
test passes.

The first read-only main bind could not create its missing `.if-tools` mountpoint;
creating only that ignored private-tooling directory fixed container startup.
The next bootstrap then refused installation before tests because the synchronizer
had copied Python/SQL/Markdown but omitted frozen v0001 `manifest.json`. Include
JSON in the owned-module copy and migration snapshot selection. The original
431-file capture `2780d4c93c1a4fc6` is preserved; recapture to a new directory.
This failure executed zero test cases and did not relax manifest verification.
Raw bootstrap logs remain private; seed output is not exported.

After bootstrap and the shared-hook negative/restored proof, the first actual
factory/publication workflow passed. The next case errored because shared
SQLAlchemy engines retained pooled connections from the prior unittest event
loop. Retain [the failure](evidence/IF-4B.14/host-loop-red.txt) and
[counts](evidence/IF-4B.14/host-loop-red-counts.json) (two run, one error).
The test host now disposes its externally owned engines between isolated loops;
production engine ownership is unchanged. Observe actual Redis disconnect calls
instead of pinging after close (a ping may reopen a connection). A diagnostic
retry uses only the latest validated generated `if_bridge_...` database before
the final fresh pipeline.

That retry passed configured publication and actual-host failure/restart/child
cleanup, then its core-role case used the publication fixture's newly prepared
form against the original work/receipt and correctly received a 409. Separate
the core-role case onto the unchanged original bridge fixture. Preserve
[failure](evidence/IF-4B.14/role-fixture-red.txt) and
[counts](evidence/IF-4B.14/role-fixture-red-counts.json). A targeted
[role probe](evidence/IF-4B.14/application-role-probe.txt) then passes (one test,
23.426 seconds), proving ordinary restricted-role insert, unlinked receipt
protection and unsafe binding denial. This is diagnostic proof, not the final
fresh batch. Explicit migration role arguments are also validated inside the
migration transaction before grants/DDL; default schema-only upgrade remains
supported.

## Implementation and compatibility findings

Wire a trusted bounded operator JSON file and mounted-file/allowlisted-environment
secret references into the real application factory, preserving existing
middleware, RBAC and handlers. Managed resources compose inside host Redis
setup/finally cleanup; startup never migrates or contacts the source provider.
Always register the narrow receipt-review error translator, even when collection
routes are disabled, so retained receipt review remains protected.

The immutable v0001 guard queries collection tables for ordinary deployment
submissions too. A schema-only upgrade without core-role access would break
ordinary restricted-role submissions. New namespaced `if_collection_0002`
grants only guard read/row-lock access to the existing core application role.
It creates no tables or alternate review engine. Parent remains v0001 after
0129; original helper/revision/SQL assets remain untouched. Downgrade of v0002
retains safe existing role grants; v0001's empty-only schema removal remains
the evidence protection gate.

Core migration 0108 deliberately grants public CREATE for dynamic form-builder
tables. Preserve that existing application permission; readiness continues to
deny CREATE in `fc_inbox` to both runtime roles and public CREATE to the raw role.
It grants no new public CREATE right. The core role may be provisioned NOLOGIN
before credentials are installed; narrow migration-time grants allow that,
while actual runtime readiness still verifies a restricted LOGIN identity.
Readiness explicitly recognizes only reviewed v0001/v0002 heads, never arbitrary
future head comparisons. Explicit owner role binding after schema-only upgrade
uses the frozen narrow role bundle; actual startup readiness remains mandatory.

## Pending verification and limits

Run focused operator-file/secret tests, real configured/disabled host lifespan
and JWT/API/PostGIS journeys, schema-only/core-review/explicit role-binding
migration checks and combined programme backend checks. Save failures and fixes
as well as final results. Verify every unrelated baseline file before completion.
Do not migrate or restart the development stack, write production credentials,
commit/merge/push, or call the entire infrastructure plan complete. Frontend,
unattended authority, actual clients, remaining domain and production recovery
targets retain their own acceptance gates.

## Final verification and next phase

Fresh real-host DB `if_bridge_e7e0e0db03234d04`: four checks pass in 145.457 seconds,
zero failures/errors/skips. The shared-hook negative fails at intended
`500 != 409`; restored case passes. Secure schema-only/default-role behavior,
explicit restricted-role activation, ordinary submission compatibility, actual
factory CORS/JWT/publication/capture/separate review, failed startup/restart,
event-handler stability, child/pool and host cleanup are exercised. Provider
transport is controlled; Java/ODK runs for publication.

The combined backend gates pass: 1621 tests passed, 4
skipped, 1 xfailed, 0 xpassed, zero failed/errors.
Lint/default migrations/GIS setup pass. The first CI target name was refused by
the existing `_gis_test` guard; change only generated naming, preserving
[stages](evidence/IF-4B.14/ci-name-red-stages.json) and
[source](evidence/IF-4B.14/ci-name-red-source.json). Then pytest collection found
eight bare peer-fixture imports. Qualify them for both pytest/unittest and add
the actual tests-package root to the dedicated contract loader. Preserve
[collection errors](evidence/IF-4B.14/ci-import-red.txt) and
[stages](evidence/IF-4B.14/ci-import-red-stages.json). The
[hash-verified adjustment](evidence/IF-4B.14/ci-fixture-import-adjustment.json)
changes only those eight test files, with app/migration source unchanged.
Reuse the already passed setup gates and still-untouched generated databases
for the pytest retry; do not claim setup was rerun after that test-only fix.
The refreshed focused suite remains 92 pass, zero skips, with actual pinned
validation and compiler semantic negative/restored proof.

- [Native log](evidence/IF-4B.14/tests.txt), [counts](evidence/IF-4B.14/test-counts.json),
  [scope/database](evidence/IF-4B.14/summary.json), [installation](evidence/IF-4B.14/installation.json).
- [Shared-hook negative](evidence/IF-4B.14/application-red.txt),
  [restored](evidence/IF-4B.14/application-restored.txt).
- [Combined stages](evidence/IF-4B.14/combined-ci-stages.json),
  [counts](evidence/IF-4B.14/combined-ci-counts.json),
  [pytest log](evidence/IF-4B.14/combined-pytest.txt),
  [lint](evidence/IF-4B.14/combined-ruff.txt),
  [clean CI input](evidence/IF-4B.14/ci-source.json).
- [Focused summary](evidence/IF-4B.14/focused-summary.json),
  [log](evidence/IF-4B.14/focused-tests.txt), [runtime](evidence/IF-4B.14/runtime.json).
- [Combined capture](evidence/IF-4B.14/source-snapshot.json),
  [before](evidence/IF-4B.14/source-before.json), [after](evidence/IF-4B.14/source-after.json),
  [main baseline](evidence/IF-4B.14/main-before.json),
  [preservation](evidence/IF-4B.14/preservation.json),
  [copied files](evidence/IF-4B.14/copied-files.json),
  [final static/service checks](evidence/IF-4B.14/static-checks.json).

Native and combined CI run on the owned internal-only Docker network. Native
main source is read-only and runs from `/tmp`; CI uses a clean backend copy
excluding private dotenv files. Public output is password-redacted; seed and
raw bootstrap output stay private. All unrelated existing main files retain
their baseline hash. Production credentials/client versions, legacy adoption
where applicable, committed release baseline, OS deployment, actual client/UI,
unattended authority and remaining domain/monitoring work remain explicit gates.
At finalization owned Redis/PostGIS are stopped with data retained; no dev stack
migration/restart, Git commit/merge/push or production action was performed.
Proceed directly to IF-4B.15 after this note and final checks.

Final contract-loader verification after qualified peer imports: one restored actual-host case passed in 28.352 seconds, zero skips. Combined pytest emitted 2,021 warnings, including existing deprecations and legacy pooled-connection warnings; the result is not warning-free. Setup gates were reused only after the test-only collection fix described above.

Final scoped lint passes. The first helper lint attempt found missing shebangs, import ordering and explicit subprocess-check/style issues; preserve `ruff-red.txt`. Corrections affect only owned pilot helpers (safe import/style changes and explicit existing check=False behavior), not the frozen combined application or migration input. Host Python lacks Ruff, so the existing isolated image supplies it.
