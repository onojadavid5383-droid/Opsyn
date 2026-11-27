# Disposable ODK Central API/OpenRosa pilot

Purpose: verify real publication, scoped access, form download, locally queued synthetic XML/media upload, replay and revocation. This is not a production deployment or an Android/KoboCollect compatibility test. No Opsyn inventory, customer data or shared database is used.

## Source and isolation

Official [Central v2026.3.1](https://github.com/getodk/central/tree/v2026.3.1), root commit `7d6de621955c5bb6a68e098ca10c9cbb92285cdf`, backend submodule `de0d2a07fd7c9ff698cbc312e550dd40ff058340`. Source was cloned recursively into ignored `.if-tools/central`. GitHub release API lookup hit its anonymous rate limit; the exact official tag/commits were obtained by Git, not inferred from a latest-release claim.

The thin Dockerfile wraps unmodified official backend code and its npm lockfile. It starts migrations and the API directly, without Central frontend, Enketo, XLS conversion or cron. Enketo synchronization is unavailable and may be retried internally; no browser-form capability is claimed. Raw XML/OpenRosa capture is exercised against real Central and PostgreSQL 14.24. Caddy 2.10.2 provides local TLS with a private pilot CA, trusted explicitly by this runner/adapter only; TLS verification is never disabled.

Compose project `opsyn-if-central-pilot` owns its network and `central-db`/`central-tls` volumes. Only `127.0.0.1:8443` is published. CPU limits total 1.2 cores and memory limits total 1280 MiB. No existing Opsyn service is restarted. Credentials/configuration/queued instances and tools live under ignored `.if-tools`; do not commit or print them. Do not export raw container logs after account/collector creation: protocol URLs may contain collector access keys. Evidence JSON contains no tokens/passwords.

## Reproduce from worktree root

Prerequisites: pinned source, Docker, Python/httpx, isolated ODK validator/Java described in IF-2 note. Tools or Docker may require elevation in the managed environment.

```powershell
python docs/reports/infrastructure-implementation/pilot/prepare_local_pilot.py
$env:COMPOSE_PARALLEL_LIMIT = '1'
docker compose --env-file .if-tools/central-pilot/.env -f docs/reports/infrastructure-implementation/pilot/compose.yml build api
docker compose --env-file .if-tools/central-pilot/.env -f docs/reports/infrastructure-implementation/pilot/compose.yml up -d
docker compose --env-file .if-tools/central-pilot/.env -f docs/reports/infrastructure-implementation/pilot/compose.yml cp tls:/data/caddy/pki/authorities/local/root.crt .if-tools/central-pilot/root.crt
python docs/reports/infrastructure-implementation/pilot/run_central_pilot.py
```

The runner generates scoped synthetic publisher/collector accounts, checks actual persisted answers/media hashes, revokes collector access and ends its successful-run sessions. Each run uses new disposable project records. It records sanitized results in `../evidence/IF-3/central-api-pilot.json`. It does not expose Central administration UI at the root URL.

Readiness accepts an actual 200/401/403 response; the tested current Central requires authentication on the project endpoint. Permission checks are separate, performed with scoped identities.

## Stop and resume

```powershell
docker compose --env-file .if-tools/central-pilot/.env -f docs/reports/infrastructure-implementation/pilot/compose.yml stop
docker compose --env-file .if-tools/central-pilot/.env -f docs/reports/infrastructure-implementation/pilot/compose.yml start
```

Stopping preserves volumes/source/evidence for resumption. Destructive volume cleanup is not part of these commands; verify project/volume targets and authorization before any later deletion. Re-export the CA certificate if TLS volumes are ever recreated. The pilot does not change global certificate trust.

## Reproduced and corrected failures

1. Readiness incorrectly expected unauthenticated project listing to return 200; actual server returned 401. Corrected the probe after inspecting sanitized pre-account startup logs.
2. ODK parser accepted the original 71-character form ID, but Central rejected it with code 400.13. Central schema limits `xmlFormId` to 64. Added a failing unit regression, then switched to a deterministic 58-character full-SHA-256 Base32 identity. The original failure is preserved in `../evidence/IF-3/publication-diagnostic.json` and `../IF-3-central-id-red.txt`.

## IF-4A durable inbox verification

A second isolated Compose project, `opsyn-if-inbox-test`, exposes its PostGIS database only at `127.0.0.1:55438`. It does not reuse the Central or Opsyn database. Run from worktree root:

```powershell
python docs/reports/infrastructure-implementation/pilot/prepare_inbox.py
docker compose --env-file .if-tools/inbox-test/.env -f docs/reports/infrastructure-implementation/pilot/compose.inbox.yml up -d --wait --wait-timeout 40
docker compose --env-file .if-tools/central-pilot/.env -f docs/reports/infrastructure-implementation/pilot/compose.yml start
python docs/reports/infrastructure-implementation/pilot/verify_inbox.py --live-central
```

The runner creates a fresh `if_inbox_<hex>` database per run, applies only the staged owned-package schema, and grants a restricted role. It proves receipt replay/conflict/partial-media/rollback behavior and briefly disables/restores RLS in that generated test database to prove the denial test detects a broken policy. Actual Central XML/media are then fetched with version-pinned URLs and retained in the inbox. The Central account in this fixture is a disposable bootstrap administrator; actual Opsyn user/department authorization and deployment acceptance are separate IF-4B requirements, not established by the fixture.

Evidence is `../evidence/IF-4A/`. Private DB credentials and latest generated database name are ignored under `.if-tools/inbox-test`. Candidate SQL is never applied to an Opsyn database and no global migration ID is allocated. Receipt states describe raw capture only; none is deployment approval.

After verification:

```powershell
docker compose --env-file .if-tools/inbox-test/.env -f docs/reports/infrastructure-implementation/pilot/compose.inbox.yml stop
docker compose --env-file .if-tools/central-pilot/.env -f docs/reports/infrastructure-implementation/pilot/compose.yml stop
```

Volumes/databases remain for inspection. No automatic destructive cleanup is performed.

## IF-4B isolated lifecycle position bridge

The bridge tests reuse the isolated inbox PostGIS instance and restricted test
role from IF-4A, plus a separate `opsyn-if-bridge-test` Redis service. They do not
start, restart or migrate the shared Opsyn stack. The local
`opsyn-if-tests:pinned` image supplies the existing Python 3.12 backend
dependencies; a clean machine must build/provide equivalent dependencies first.
On 16 November 2026 it was tagged from the restructuring workstream's
`opsyn-mr-ci-tests:latest` (image ID
`sha256:d332429f71d192cdc0ae04e6c49132b6b6748d09c7375d440d087a938dbc69d0`,
built 8 November), at that workstream's request. Their rebuilds no longer change
IF runs. Evidence before that date ran on their moving `latest` tag. Re-tag only
deliberately, and record the new image ID with the evidence.

The concurrent main checkout is not a stable test mount. A one-time preparation
script freezes allowlisted backend Python/config/template/seed files into ignored
`.if-tools/lifecycle-source`, excluding environment/credential/generated files.
It records source hashes and refuses overwrite. The snapshot is test input only;
never add it to Git. Reuse that snapshot and manifest for reproduction. Refreshing
the integration baseline requires a separately coordinated new capture.

```powershell
python docs/reports/infrastructure-implementation/pilot/prepare_lifecycle_snapshot.py
docker compose --env-file .if-tools/inbox-test/.env -f docs/reports/infrastructure-implementation/pilot/compose.inbox.yml up -d --wait --wait-timeout 40
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml run --rm tests
```

Skip snapshot creation when it already exists. The runner validates it against
the captured manifest, creates only a fresh `if_bridge_<hex>` database, applies
the existing lifecycle migrations/seeds plus staged owned schemas, then executes
actual services under the restricted app role. The field-collection package is
overlaid from this worktree. Snapshot hashes must remain unchanged after the run.
Bootstrap output stays private; exported evidence contains no credentials.

Evidence: `../evidence/IF-4B/`. Read `../IF-4B-implementation-note.md` for all
scenarios and limitations. The source is uncommitted inspected main code, not a
committed integration baseline. Central authority is mocked in these domain
tests and separately verified against the real local Central pilot. No public
route/worker/migration or mobile journey is established by this harness.

After verification, stop only the owned runtimes and preserve their volumes:

```powershell
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml stop
docker compose --env-file .if-tools/inbox-test/.env -f docs/reports/infrastructure-implementation/pilot/compose.inbox.yml stop
docker compose --env-file .if-tools/central-pilot/.env -f docs/reports/infrastructure-implementation/pilot/compose.yml stop
```

## IF-4B.2 existing HTTP review boundary

With the same prerequisites and frozen snapshot, run:

```powershell
docker compose --env-file .if-tools/inbox-test/.env -f docs/reports/infrastructure-implementation/pilot/compose.inbox.yml up -d --wait --wait-timeout 40
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml run --rm -e IF_REVIEW_GUARD=1 tests
```

The flag applies the staged `review_guard.sql` only in the new generated DB and
explicitly grants its function to the restricted test app role. The runner
temporarily disables that trigger for one **intended** `200 != 409` regression,
restores it, verifies the same journey and runs all 23 lifecycle/HTTP/DB checks.
Only that generated DB is affected; the shared app/DB is never modified.

HTTP calls use the existing generic deployment router, real signed JWT checking,
tenant middleware, DB-backed RBAC/audited dependencies and review services, through
ASGITransport with an isolated request DB factory. This is not a browser, socket
server, login/refresh, mobile-client or shared-app registration test.

Evidence: `../evidence/IF-4B.2/`. The disabled-trigger test is deliberately marked
failed in its own red log; the restored and final suites must pass. A previous
concurrent-review deadlock is preserved separately in `lock-order-red.txt`; the
corrected design-first lock order passes, with those concurrency checks run first
and the suite stopping immediately on any new failure. Read
`../IF-4B.2-implementation-note.md` before coordinating installation or changing
lock order. The default command without this flag remains the earlier 13-case
position slice. Stop the owned bridge/inbox runtimes with the commands above;
volumes and test records remain.

## IF-4B.3 collection configuration and retained-receipt API

With the existing frozen snapshot, private inbox credentials and local test image:

```powershell
docker compose --env-file .if-tools/inbox-test/.env -f docs/reports/infrastructure-implementation/pilot/compose.inbox.yml up -d --wait --wait-timeout 40
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml run --rm -e IF_COLLECTION_API=1 tests
```

This mode installs the owned connection/events tables, RLS, target FKs, metadata
indexes and review guard only in a fresh generated test DB. It executes eight new
collection API journeys plus four affected lock/rollback/stale checks, rather
than repeating the earlier full 23-case suite. It does not repeat the old generic
guard mutation proof; its own missing-guard test disables/restores the guard only
in that generated DB and proves API refusal before provider I/O. Connections for
the four existing fixtures are registered before separate inbox writes to avoid
self-held FK waits.

Evidence is `../evidence/IF-4B.3/`. The final 12-case run passes after an initial
disposable database backend interruption/recovery; see the note for its limits.
Five indexes were applied and inspected after functional verification in that
same DB; future bootstrap includes them. Query-plan inspection is not a scale
benchmark. No source intake, worker, work-item issuance, frontend or actual mobile
client is exercised. Read `../IF-4B.3-implementation-note.md` and the module's
`API.md` before wiring shared migrations/startup/secrets. Normal owned bridge/inbox
stop commands above preserve all volumes and evidence.

## IF-4B.4 assigned on-demand intake

With the same credentials, frozen lifecycle snapshot and test image:

```powershell
docker compose --env-file .if-tools/inbox-test/.env -f docs/reports/infrastructure-implementation/pilot/compose.inbox.yml up -d --wait --wait-timeout 40
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml run --rm -e IF_COLLECTION_INTAKE=1 tests
```

This implies the connection/API mode and review guard, then installs owned
exact-artifact, reference-binding and receipt-association tables only in a fresh
generated database. It runs nine new intake cases plus four affected earlier
API/lock/rollback cases. The initial legacy fixture setup error is retained;
the corrected fresh 13-case batch passes. See `../IF-4B.4-implementation-note.md`
and `../evidence/IF-4B.4/`, including immutable test-image/library identity.

Actual JWT/RBAC, PostGIS, stored artifacts, independent inbox commits and existing
review are exercised; provider HTTP transport is controlled. One case intentionally
fails association after raw commit, then proves retry recovery without a
successful first response. This is no automatic poller/checkpoint or new live
Central/mobile run. Integration must supply the same restricted inbox to the API
hook, an explicit required text work-reference field, and coordinated migrations/
startup. Source fetching accepts known canonical instance IDs only. Use the
existing owned bridge/inbox stop commands; retain volumes/evidence.

## IF-4B.13 owned runtime verification

Reuse the unchanged 0129 snapshot and existing local tools. With only the owned
inbox service started, run from the isolated worktree:

```powershell
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml -f docs/reports/infrastructure-implementation/pilot/compose.credentials.yml run --rm tests
```

This mode creates a fresh generated DB, runs credentials negative/restored proof and
8 authenticated API/PostGIS cases. See the
[note](../IF-4B.13-implementation-note.md) for actual outcomes and scope. Do not
refresh source snapshots or install staged SQL in shared Opsyn. Stop owned
services after verification, retaining volumes. Migration round trips remain
separate IF-4B.10 evidence.

## IF-4B.12 owned runtime verification

Reuse the unchanged 0129 snapshot and existing local tools. With only the owned
inbox service started, run from the isolated worktree:

```powershell
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml -f docs/reports/infrastructure-implementation/pilot/compose.resources.yml run --rm tests
```

This mode creates a fresh generated DB, runs resources negative/restored proof and
7 authenticated API/PostGIS cases. See the
[note](../IF-4B.12-implementation-note.md) for actual outcomes and scope. Do not
refresh source snapshots or install staged SQL in shared Opsyn. Stop owned
services after verification, retaining volumes. Migration round trips remain
separate IF-4B.10 evidence.

## IF-4B.11 managed startup/readiness

Reuse the preserved 0129 snapshot and immutable owned candidate from IF-4B.10;
do not refresh the snapshot or register the candidate in the shared graph.
With the owned inbox service running and local tools provisioned:

```powershell
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml -f docs/reports/infrastructure-implementation/pilot/compose.startup.yml run --rm tests
```

The overlay installs the unchanged candidate in a fresh generated database,
performs policy-negative/restored proof, then 11 actual ASGI/API/PostGIS journeys.
They verify managed startup, ready/unavailable requests, current-authenticated
job capture/separate review, schema/policy/ACL/identity drift, startup cancellation,
restart, bounded shutdown and real-validator publication, plus two affected
regressions. Provider transport is controlled. It reuses IF-4B.10 migration
round-trip evidence rather than claiming those seven checks rerun. Read the
[note](../IF-4B.11-implementation-note.md) and
[host contract](../../../../backend/app/modules/field_collection/STARTUP.md).
Stop only the owned Redis/inbox services after verification and retain volumes.
Shared installation, production secrets, worker authorization and device/UI
journeys remain separate work.

## IF-4B.10 owned migration candidate/current snapshot

Keep the older `.if-tools/lifecycle-source` and IF-4B evidence unchanged. Capture
the separate current 0129 allowlisted source only once:

```powershell
python docs/reports/infrastructure-implementation/pilot/prepare_migration_snapshot.py
docker compose --env-file .if-tools/inbox-test/.env -f docs/reports/infrastructure-implementation/pilot/compose.inbox.yml up -d --wait --wait-timeout 40
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml -f docs/reports/infrastructure-implementation/pilot/compose.migration.yml run --rm tests
```

Skip capture if the recorded snapshot already exists; the helper refuses
overwrite. The overlay adds a read-only `/lifecycle-current` mount and explicitly
selects migration mode. Its graph includes the owned `if_collection_0001` location
after 0129 without editing a shared revision directory. Unknown heads/provenance
fail before tests. Use the existing ignored credentials/dependency image and
Linux Java prerequisites; do not substitute a live concurrent main mount.

This creates only a fresh generated database. Seven real Alembic/role/tenant
checks precede the actor-FK disable/restore proof, followed by ten affected
JWT/API/PostGIS/domain journeys, including actual pinned validation. Runtime
application and raw-inbox pools use different restricted roles. No shared schema,
startup/route registration, production secret loader or deployment is performed.
Read the IF-4B.10 note for retained initial failures and final results. Stop only
owned Redis/inbox PostGIS after verification and preserve volumes/data. Legacy
staging adoption and production backfill remain a separate reviewed operation.

Final recorded batch: DB `if_bridge_3f58d5139c89427f`; seven migration cases in
130.197 seconds and ten affected API cases in 558.870 seconds, zero skips. The
actor-FK negative/restored checks take 2.111/1.331 seconds. Source hashes match
for all 389 files; the older 385-file snapshot is unchanged. Initial failures
are retained separately in the note and do not replace the corrected full result.

## IF-4B.9 finite authenticated jobs

Use the same frozen snapshot, isolated inbox credentials and local dependency
image. Start only the owned inbox PostGIS service as above, then:

```powershell
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml run --rm -e IF_COLLECTION_JOBS=1 tests
```

This stages owned job/event DDL with narrow grants only in a new generated DB,
then selects eight new job journeys plus discovery rollback and generic review
regressions. The API uses actual JWT/RBAC/restricted PostGIS; provider transport
is controlled. The real pinned validator remains in the focused host suite.
No unattended identity, scheduler or shared startup/migration is installed.

After a successful full batch, target its recorded `if_bridge_<16hex>` DB with
`--job-red <db>` then `--job-restored <db>` after `tests` in that same command.
The negative patches only the in-memory lease fence and must fail at the intended
cancelled-step `200 != 409` assertion; the restored case must pass. Fresh fixture
identities isolate these proof runs. They are not another full batch. Stop only
owned Redis/PostGIS after verification and preserve volumes/evidence. Read the
IF-4B.9 note and job contract before integration.

Recorded run: `if_bridge_05af529cc7264e6b`, ten passes, zero skips, 565.285 seconds.
Targeted `--job-red` / `--job-restored` against that DB detect the intended fence
failure then pass restored (56.471/75.300 seconds). On a new full batch use its
new generated DB name. These results do not install a background worker.

## IF-4B.8 checkpointed discovery

With the same source snapshot, credentials and local dependency image:

```powershell
docker compose --env-file .if-tools/inbox-test/.env -f docs/reports/infrastructure-implementation/pilot/compose.inbox.yml up -d --wait --wait-timeout 40
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml run --rm -e IF_COLLECTION_DISCOVERY=1 tests
```

This stages owned page/checkpoint/attempt/completion DDL only in a fresh generated
DB. It selects eleven discovery cases plus delivery, raw-commit/link recovery
and generic review regressions. Discovery is request-authorized; no scheduler,
generic service principal or shared startup is registered. Captures are limited
to one saved candidate per call, and current complete/conflict-free receipt state
is rechecked under locks before checkpoint commit. Provider I/O lock inspection,
late-conflict repair, source continuation safety and saved-page recovery are tested.
Central transport is controlled; real validator checks remain in the focused
host suite. See IF-4B.8 note/evidence for exact outcomes and scope.

After a successful full generated DB run, the targeted in-memory negative and
restored modes use its recorded database name with fresh fixture identities:

```powershell
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml run --rm -e IF_COLLECTION_DISCOVERY=1 tests --discovery-red if_bridge_0d3d60198e9a40a8
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml run --rm -e IF_COLLECTION_DISCOVERY=1 tests --discovery-restored if_bridge_0d3d60198e9a40a8
```

The first requires the specific stale-count assertion failure; the second must
pass with current receipt checks restored. They do not modify source and are
separate proof runs, not another full batch. Keep volumes/evidence and stop only
owned bridge/inbox services after verification. The recorded full batch passed
14 tests in 1419.722 seconds; targeted negative/restored runs took 73.854/98.553
seconds. On a new full run use its new generated DB name instead of this one.

## IF-4B.7 manual assignment briefs

With the existing source/credentials/image and the Linux Java tool from IF-4B.6:

```powershell
docker compose --env-file .if-tools/inbox-test/.env -f docs/reports/infrastructure-implementation/pilot/compose.inbox.yml up -d --wait --wait-timeout 40
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml run --rm -e IF_COLLECTION_DELIVERY=1 tests
```

This stages owned delivery audit/RLS only in a fresh generated DB, selects eight
manual-delivery journeys and three affected publication/intake/review cases, and
keeps actual JWT/RBAC/PostGIS/domain services. The publication regression executes
real Java/ODK. Central transport and manual transcription are controlled; no
Android/automatic prefill/browser or new live Central result is claimed. Provider
role `app-user` is checked against pinned Central source and the prior live pilot.
See IF-4B.7 note/evidence for actual results and remaining shared integration.
Use the owned stop commands and retain volumes after verification.

## IF-4B.6 publication with a real validator

The existing dependency image has no Java. Install only the pinned Linux tool
under ignored worktree storage (no shared image/dependency changes):

```powershell
docker run --rm --name opsyn-if-publication-tools --cpus=0.5 --memory=512m --mount type=bind,source=C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection,target=/if_work --entrypoint python opsyn-if-tests:pinned -m pip install --no-deps --target /if_work/.if-tools/linux-validator jdk4py==25.0.2.1
docker compose --env-file .if-tools/inbox-test/.env -f docs/reports/infrastructure-implementation/pilot/compose.inbox.yml up -d --wait --wait-timeout 40
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml run --rm -e IF_COLLECTION_PUBLICATION=1 tests
```

The original pinned JAR remains under `.if-tools/python/pyxform/validators/`.
This mode stages only owned publication intent/confirmation schema in a fresh
generated DB and selects nine new publication cases plus three affected
issuance/intake/review concurrency cases. API tests execute actual Java/ODK;
Central HTTP transport is controlled. A prepared intent must commit before its
separate publish request; lost responses or remote success followed by local
failure remain recoverable through exact readback. See the IF-4B.6 note/evidence
for actual outcomes, the retained permission-error diagnosis, runtime and source
scope. Use the existing owned bridge/inbox stop commands afterward; retain
volumes. No live Central/device or shared Opsyn installation is claimed.

## IF-4B.5 authenticated issuance

With the same frozen source, credentials and local test image, start the owned
inbox PostGIS service as above, then run:

```powershell
docker compose -f docs/reports/infrastructure-implementation/pilot/compose.bridge.yml run --rm -e IF_COLLECTION_ISSUANCE=1 tests
```

This implies intake/API/guard modes and additionally stages issuance audit/RLS
and lookup indexes only in a fresh generated DB. It selects nine issuance
journeys plus four affected legacy-binding/intake/review/rollback cases. Runtime
and result evidence belong under `evidence/IF-4B.5/`; read the implementation
note for exact outcomes, retained fixture failure, and current integration limits.
The API is tested with actual JWT/RBAC/PostGIS and controlled provider transport;
the loopback Central pilot is not started or claimed rerun. A new issuance
requires a published exact artifact and active collector, while authorized retry
returns the original result without remote I/O. Stop only the owned bridge and
inbox services afterward, preserving volumes. No shared migrations/startup edits.

## IF-4B.14 actual shared factory and combined backend

Read the implementation note and capture/preservation scripts first. User handover
is recorded. Reproduce only against the owned disposable cluster/internal network;
never refresh old immutable source captures or point generated runners at dev/prod.

```powershell
python docs/reports/infrastructure-implementation/pilot/prepare_application_integration.py verify
python docs/reports/infrastructure-implementation/pilot/prepare_application_snapshot.py
docker compose --env-file .if-tools/application-source.env -f docs/reports/infrastructure-implementation/pilot/compose.application-contract.yml run --rm tests
python docs/reports/infrastructure-implementation/pilot/prepare_application_ci.py
docker compose --env-file .if-tools/application-ci.env -f docs/reports/infrastructure-implementation/pilot/compose.application-ci.yml run --rm tests
```

Start only owned PostGIS/Redis first and attach them as `if-db`/`if-redis` to
`opsyn-if-application-isolated`, verified internal-only. The main bind is read-only;
the dedicated contract directory is loaded explicitly. CI copies a clean backend
without private dotenv inputs. CI setup creates uniquely generated test databases;
the GIS helper intentionally recreates only its generated `_gis_test` target.
`--resume-pytest` is limited to previously passed setup gates and a verified test-only
fixture correction; ordinary reproduction runs every gate. Stop the owned services
and retain data after verification. Actual client/production rollout is separate.

## IF-4B.15 disposable recovery

Use the [recovery contract](../../../../backend/app/modules/field_collection/RECOVERY.md) and [implementation note](../IF-4B.15-implementation-note.md). `rehearse_recovery.py` creates a fresh generated database from the recorded IF-4B.14 synthetic source; `compose.recovery.yml` runs actual-host JWT/RLS/immutable-evidence checks against the restore. Private archives/credentials remain ignored under `.if-tools/`; do not substitute a production source or target. Same-cluster logical recovery does not implement WAL/PITR or production RPO/RTO.

## IF-4B.16 production-mode topology

[Note](../IF-4B.16-implementation-note.md) records the real 0108/stamp-grant incompatibility and narrow owner-run correction. `prepare_topology.py` clones only the verified disposable recovery and creates private test credentials; `prepare_topology_source.py` captures the single installer delta while preserving IF-4B.14. Run `compose.topology.yml` with `.if-tools/topology-source.env`. Five actual production-mode cases and core-check negative/restored proofs pass. The final check retires the dedicated login; deliberate reactivation requires an explicit owner action for any later disposable exercise. This is not production rollout.

## IF-4B.17 assigned workspace

Use [design](../IF-4B.17-design.md) and [completed note](../IF-4B.17-implementation-note.md). `prepare_workspace_baseline.py` records ownership; `integrate_workspace.py` makes additive registrations/owned copies; `prepare_workspace_backend.py` preserves a 435-file current 0130 candidate and creates one disposable clone. `compose.workspace-api.yml` runs the real-JWT API cases. `prepare_workspace_browser.py`/`compose.workspace-browser.yml` create private synthetic actors and a loopback HTTP host with only source-provider transport controlled. Saved Python Playwright journeys exercise the real app, with the explicit test API base and an origin allowlist. Traces/credentials stay private; safe screenshots and DB/status evidence are exported. Reuse only the recorded disposable environment. No physical-client or production release claim.

## IF-4B.18 approved connections

Read [design](../IF-4B.18-design.md) and [implementation note](../IF-4B.18-implementation-note.md).
`integrate_connections.py` checks ownership and captures a new combined frontend,
preserving earlier builds. `prepare_connections_browser.py` adds only private
trusted synthetic configuration and a retired mapping in the recorded disposable
DB. Do not rerun its setup over existing fixtures. `browser_connections.py` saves
real login/API/DB journeys; `--visual-check` is read-only for domain state.
Always wait for backend readiness before login, and stop verified leftover preview
listeners after helper exit. `prepare_connections_regressions.py` creates a fresh
`if_bridge_*` clone, with the browser backend stopped during cloning;
`verify_connections.py` runs native fixtures only there. Do not run committing
native fixtures in a browser DB or overlap comparisons against mutable fixtures.
All source and credential boundaries/retained diagnostics are in the note.

## IF-4B.19 assigned submission scans

Read [design](../IF-4B.19-design.md) and [verified note](../IF-4B.19-implementation-note.md).
`prepare_discovery_ui.py` checks ownership, integrates the owned UI/list API and
creates independent `if_discovery_*` browser and `if_bridge_*` regression clones.
Existing API snapshots stay immutable; changed API code requires a fresh capture,
not editing an earlier tested source. `verify_discovery_ui.py` runs only in the
regression clone through `compose.discovery-ui.yml`'s seed test service.
`serve_discovery_browser.py` uses the actual shared factory with controlled
published-form/feed/evidence transport. `browser_discovery_ui.py` exercises real
login/steps/retry/cancellation; `--visual-check` only reads completed domain work.
Wait for API readiness, use the explicit relative API base and origin allowlist,
keep auth/lease-bearing traces private, and stop the verified preview/backend.
The repository Ruff config is mounted at `/if_work/backend/pyproject.toml`, outside
the app-only historical capture. No scheduler, mobile or production claim.

## IF-4B.20A publication metadata / 20B UI continuation

Read [design](../IF-4B.20-design.md), [verified A note](../IF-4B.20A-implementation-note.md)
and [B progress](../IF-4B.20B-implementation-note.md).
`prepare_publication_workspace.py` captures 436 app inputs, synchronizes only four
owned backend files plus one contract test and clones a stopped disposable browser
DB. `compose.publication-api.yml` / `verify_publication_workspace.py` run actual
restricted-role JWT/ODK native checks. A recorded regression-retry-database.json
selects the fresh corrected-fixture clone while retaining the initial failed one.
Existing local validator Java/JAR are reused and hash-pinned; tool access on the
host may require elevation. No validator binary is tracked or downloaded.
B is integrated and verified; [completed note](../IF-4B.20B-implementation-note.md)
records exact sources and failure recovery. prepare_publication_browser.py preserves
the existing browser fixture on recapture. compose.publication-browser.yml runs
the actual shared host with controlled durable Central transport. Default browser
publication is a write journey and must not be repeated against an already-published
version; --resume-authority explicitly reuses the confirmed intent after the retained
peer-login fixture failure, and --visual-check is read-only. Keep native/browser
clones separate, raw traces private, and stop owned preview/backend after use.
The final integrated frontend capture contains 394 files; prior captures remain.
Next: [IF-4B.21 package compatibility](../IF-4B.21-design.md).

## IF-4B.21 package compatibility

Read [design](../IF-4B.21-design.md) and [verified note](../IF-4B.21-implementation-note.md).
prepare_package_compatibility.py adopts only the hash-reviewed main patch and
creates a new disposable clone/source; it refuses to replace an existing capture.
compose.package-compatibility.yml / verify_package_compatibility.py exercise
actual restricted-role JWT/domain services. The corrected source is separately
recorded in corrected-source.json after the retained two-failure run. Modes
negative, restored and regressions use it; initial uses the original capture.
The negative changes a lookup only in memory. Final source/migration/privacy
checks pass. No development/production schema changes. Continue IF-4B.22.

## IF-4B.22 assigned collection instructions

Read [design](../IF-4B.22-design.md) and [verified note](../IF-4B.22-implementation-note.md).
prepare_brief_browser.py reuses the verified 437-file source and creates a fresh
if_brief_* clone with private synthetic accounts. It verifies the existing
target's package/timestamp rather than rewriting its baseline. The source DB is
unchanged. compose.brief-browser.yml / serve_brief_browser.py run the actual
shared factory with only Central form/collector transport controlled.
browser_brief.py demonstrates actual delivery commit followed by a simulated
lost response, same-key retry, grant denial and separate reviewer refusal. It is
a write journey: do not rerun over an existing proof and claim another fresh
single audit. Traces stay private. Stop verified preview/backend after use.

## IF-4B.23A coordinator choices

Read [design](../IF-4B.23-design.md) and [verified note](../IF-4B.23A-implementation-note.md).
prepare_assignment_options.py preserves a 438-file input over IF-4B.21 and adds
only three owned backend files/one native contract. compose.assignment-options.yml
and verify_assignment_options.py exercise real roles and existing issuance.
negative uses the original clone; restored selects regression-retry-database.json
after both retained fixture errors. Owner bypass is in memory only. No product
rule/schema change fixed either fixture. Retired profiles are modeled with a new
trusted runtime, never by mutating its mappingproxy. Final seven-case batch passes.

## IF-4B.23B coordinator assignment workspace

Read the [verified note](../IF-4B.23B-implementation-note.md) and
[design](../IF-4B.23-design.md). prepare_issuance_workspace.py preserves the
439-file source; compose.issuance-workspace.yml and verify_issuance_workspace.py
exercise native history and owner controls. prepare_assignment_browser.py,
compose.assignment-browser.yml and serve_assignment_browser.py run the actual
shared host over an isolated clone. browser_assignments.py performs a write
journey: do not blindly rerun over its existing issuance checkpoint. Inspect DB
outcomes and keep authenticated traces private. Only Central transport is
controlled. Native/Android proof remains separate. Stop the test HTTP services.
