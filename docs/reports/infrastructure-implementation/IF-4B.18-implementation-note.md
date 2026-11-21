# IF-4B.18 — Approved collection-connection administration

Date: 14 November 2026, Africa/Lagos. Status: **verified in the scope below**.
Branch `feat/infra-field-collection`, worktree
`C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection`, base
`3bcafba9254b5d775ef232c75057883a439080a1`. IF-0 planning snapshots remain frozen;
current main-checkout plans carry progress. Authority: continuous implementation
and the user's explicit shared-file handover.

## Scope and requirements

Follow the [pre-implementation acceptance design](IF-4B.18-design.md),
complementary package F and main-plan [access model](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#51-access-model),
[collection integration](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#xform-and-collection-server-integration)
and [validation](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#11-validation-strategy).
IF-R1/R2/R4/R7/R8 receive the limited evidence below; physical clients, workflow
monitoring, broader domains and operational release are not completed here.

Own the field-collection feature and reports. Under the handed-over shared scope,
add the lazy protected `/field-collection/connections` route to App.tsx and two
subpages to navigation.ts. Preserve the existing auth client/store, lockfiles,
other features and concurrent restructuring work. There is no backend product,
permission-engine, schema or migration change in this phase.

## Implemented

The connection page lists tenant connections, selects an operator-approved server
profile and creates or reuses that mapping. It displays safe server/project
metadata and current transfer state; there are no origin, credential, password,
secret-reference or database-connection inputs. The existing settings.admin
checks authorize every read and mutation; the frontend makes no role-level guess.

Pause and enable require an explicit confirmation and await the server. Reusing
a paused connection preserves its paused state. An orphan/changed mapping can
be paused, but cannot be enabled from the UI; the backend independently checks
the current approved profile. Errors do not produce optimistic success.
Pagination uses the existing bounded cursor API. Query keys include tenant and
actor; identity changes remount local state. Read or mutation denials hide stale
metadata and open confirmation controls. Transfer changes invalidate assigned
work so capture/forward reflect the server while retained review remains separate.

Files: CollectionConnectionsPage.tsx and its tests; typed connection calls in
collection.api.ts; scoped text/action wrapping in CollectionWorkspace.module.css;
the two shared registrations. Six copied files are hashed in
[copy manifest](evidence/IF-4B.18/copied-files.json). Five saved pilot scripts
record integration, trusted fixture setup, fresh regression cloning, real browser
journeys and native API verification. No application dependency was added.

Skills actually applied: Opsyn lifecycle, verification-before-completion,
systematic-debugging, frontend-design and webapp-testing; existing PostgreSQL
guidance informed restricted-role and audit verification. Python Playwright and
the already-read with_server.py helper remain isolated test tooling.

## Fixed and retained diagnostics

The first build found an unsupported `exact` option on a Testing Library
getByRole call. Remove that option; retain the
[type-check failure](evidence/IF-4B.18/frontend-build-types-red.txt).
Screenshot review found long legacy profile IDs and action explanations forcing
wide cells. Scope wrapping to this feature; inspect the corrected desktop/phone
screenshots below. Existing shared UI styles are untouched.

An initial regression run incorrectly targeted the browser pilot database. Its
fixtures commit new unrelated test rows, invalidating a later whole-table
comparison. It passed twelve cases and stopped one at the test's required
`if_bridge_*` database-name safeguard:
[retained log](evidence/IF-4B.18/api-database-prefix-red.txt),
[counts](evidence/IF-4B.18/api-database-prefix-red.json),
[overlapping visual comparison](evidence/IF-4B.18/browser-visual-overlap-red.txt).
Do not remove those rows or claim that every table was restored. The original
four browser journeys and their whole-table comparison passed **before** the
regression fixtures ran. Subsequently create a fresh regression clone and run
all thirteen cases there. Independently recheck the two original browser records,
including status, geometry, original XML and retained photo hashes; they match.

After restarting the backend, one visual attempt got HTTP 502 before readiness:
[diagnostic](evidence/IF-4B.18/browser-visual-startup-red.txt).
The launcher now waits, bounded to 45 seconds, for the unauthenticated API to
respond before starting login. No login, token or source transport is mocked.

An inherited diagnostic helper also refreshed the canonical worktree's IF-4B.17
startup diagnostic with current sanitized logs. Automatic approval review refused
replacing that nonempty diagnostic with the empty historical main-checkout copy.
Preserve both; duplicate the current log under
[this phase](evidence/IF-4B.18/backend-startup-diagnostic.txt) and exclude that one
historical diagnostic from report synchronization. No diagnostic is discarded.

## Verification

- Native restricted-role/JWT/PostGIS regressions: **13 passed, zero failures,
  errors or skips**, consisting of eight connection API and five assigned
  workspace cases. [Counts](evidence/IF-4B.18/api-counts.json),
  [log](evidence/IF-4B.18/api-tests.txt). Run with
  `docker compose --env-file .if-tools/workspace-backend.env -f docs/reports/infrastructure-implementation/pilot/compose.workspace-api.yml run --rm --entrypoint python tests /if-reports/pilot/verify_connections.py`.
- UI: **12 passed** (seven connection cases plus five workspace regressions).
  Deliberately remove the mutation-denial display guard only in the private test
  copy: one intended failure, eleven passes; restore: all twelve pass.
  [Unit log](evidence/IF-4B.18/frontend-unit.txt),
  [negative/restored proof](evidence/IF-4B.18/frontend-guard-proof.json).
- **26 affected shell/navigation/task-scope regressions passed**;
  [log](evidence/IF-4B.18/frontend-navigation.txt). ESLint and full `tsc && vite
  build` pass in the isolated source copy, using `/api/v1` and the explicit
  loopback proxy with inherited VITE settings/private dotenv excluded.
  [Build](evidence/IF-4B.18/frontend-build.json),
  [frontend lint](evidence/IF-4B.18/frontend-lint.json),
  [saved-script Ruff](evidence/IF-4B.18/pilot-lint.txt).
  Existing Vite native-loader, chunk-size and ineffective-import warnings remain.
- **Four real browser journeys passed**, plus the final read-only visual check:
  [journeys](evidence/IF-4B.18/browser-results.json),
  [visual](evidence/IF-4B.18/browser-visual-results.json),
  [HTTP statuses](evidence/IF-4B.18/browser-http-statuses.json).
  They prove persisted create/reuse/pause/enable, denied unknown/arbitrary
  mappings, unassigned-admin separation, unauthorized direct API calls, actual
  staff-level RBAC grant and revocation without stale rendered metadata.
- DB: one new connection and exactly CREATED, TRANSFER_DISABLED and
  TRANSFER_ENABLED; reuse causes no duplicate connection/event. Permission is
  restored. [Pre-regression comparison](evidence/IF-4B.18/browser-database-outcomes.json),
  [original records rechecked](evidence/IF-4B.18/browser-original-records-rechecked.json),
  [post-regression outcomes](evidence/IF-4B.18/browser-post-regression-outcomes.json).
- Visually inspected corrected [desktop](evidence/IF-4B.18/screenshots/admin-connections-desktop-final.png),
  [phone](evidence/IF-4B.18/screenshots/admin-connections-phone-final.png) and
  [confirmation](evidence/IF-4B.18/screenshots/admin-pause-confirmation-final.png).
  The 390px layout has no horizontal overflow. Browser Chromium
  156.0.8078.4, Python Playwright 1.64.1, host Python 3.14; container Python 3.12.

## Integration and recovery

Use a fresh **386-file frontend capture**; preserve the earlier verified copies:
[source](evidence/IF-4B.18/frontend-combined.json),
[preservation](evidence/IF-4B.18/preservation.json).
The unchanged 435-file IF-4B.17 backend serves the real HTTP pilot. Native
regressions now use **if_bridge_2734ee8c2a084a85**, cloned from the disposable
browser DB **if_workspace_7c97411a1160491f**, with head 0130. No migration is
applied this phase. [Regression clone](evidence/IF-4B.18/regression-database.json),
[backend reuse](evidence/IF-4B.18/backend-source-reused.json).
Concurrent live backend drift is recorded, not overwritten or declared tested.
All fifteen frozen migration assets/helpers retain their hashes.

[Final checks](evidence/IF-4B.18/static-checks.json) verify copies, immutable
source, negative/restored proof and absence of known passwords/JWTs in exported
evidence. Raw traces remain private/ignored; export
[hashes only](evidence/IF-4B.18/private-traces.json). No production/device claim,
development DB migration, commit, merge, push or release is performed.
Stop the loopback preview/backend at the checkpoint; retain DB/Redis, both clones
and private synthetic fixtures for the next authorized phase. To roll back this
UI, remove its two shared registrations and owned additions after checking live
ownership; transfer/retained evidence is not deleted. Existing APIs remain usable.

## Remaining work and resumption

Proceed directly to **IF-4B.19: assigned finite discovery-job controls**. This
extends the existing authenticated, bounded job services so a collector can find
submissions, perform an explicit bounded step, refresh/recover and cancel without
an unattended scheduler or persisted browser lease token. Policy/publication,
collector provisioning and issuance/delivery administration remain separate open
packages, alongside real devices, broader domain mappings, IF-5 and operations.
No new user decision is required for this next independent package.
