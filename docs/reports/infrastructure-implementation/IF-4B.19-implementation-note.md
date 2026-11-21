# IF-4B.19 — Assigned finite submission scans

Date: 14 November 2026, Africa/Lagos. Status: **verified in the scope below**.
Branch `feat/infra-field-collection`, worktree
`C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection`, base
`3bcafba9254b5d775ef232c75057883a439080a1`. Planning-snapshot hashes remain in
planning-snapshots.json; canonical plans are frozen and current main plans carry
progress. Continuous execution and shared-file handover remain authorized.

## Scope and requirements

Follow [design and acceptance stated before code](IF-4B.19-design.md),
complementary package F, IF-R1/R2/R4/R7/R8 and main-plan
[access](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#51-access-model),
[collection](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#xform-and-collection-server-integration)
and [validation](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#11-validation-strategy).
This package exposes existing finite authenticated discovery, keeping collection
progress separate from domain approval. Policy/publication, collector provisioning,
issuance/delivery, actual devices, IF-5 and operational release remain open.

## Implemented

Add a bounded GET job list under each assigned work item. It reuses jobs._base
for current staff/capability/exact-capturer checks, filters tenant/work/requester,
uses the existing UUID cursor, limits requests to 100 and exposes public metadata
without stored lease tokens, cursors, raw evidence or source credentials. Existing
job creation, claim, step, cancellation and status services retain authority.
Retained listing/status/cancellation remain available when transfer is paused.

The assigned collector opens **Find field submissions** from received evidence,
starts a finite scan, opens a stable work/job URL, explicitly runs one retrieval
step, refreshes progress or confirms cancellation. One click awaits a committed
claim then sends one fenced step; there is no automatic repetition. The lease
stays inside that API call, outside route/query cache/browser storage. Unknown
responses advise refreshing rather than claiming success. Creation retries retain
their key while the page remains mounted; after reload the active-job list lets
the collector resume without starting a duplicate job.

The page distinguishes ready/running/retry/paused/completed/cancelled/expired,
sanitized reasons, counters, expiry, retry-after and ten recent server events.
It explicitly states that a completed scan has not approved its evidence.
Current server state controls transfer availability. Reviewer/unassigned-admin
permissions do not grant scan operation. Denied reads/mutations hide cached
assignment/job details. Cancel uses explicit confirmation and preserves receipts.

Product edits: owned jobs.py/router.py; typed API, new discovery page and tests,
an assigned-work link, protected lazy route and readable breadcrumb. The shared
navigation change is one label; subpages/auth/dependencies remain unchanged.
[Ten-file copy manifest](evidence/IF-4B.19/copied-files.json).
Five saved pilot assets provide isolated integration/cloning, native checks,
controlled HTTP hosting, compose and browser journeys. No migration, new schema,
scheduler, stored identity or application dependency is added.

Skills used: Opsyn lifecycle and PostgreSQL guidance for assignment/tenant/audit
invariants; verification-before-completion, systematic-debugging, frontend-design
and webapp-testing with the existing Python Playwright/with_server.py tooling.

## Fixed

Screenshot review found the internal route name `discovery` in the breadcrumb.
Add **Submission scans** to existing readable route labels. Preserve the first
tested frontend capture and full browser screenshots; capture/build again and
run the affected navigation checks plus a read-only final visual pass. Only
navigation.ts differs between those two frontend captures. No incidental product
correction outside this scope was made. The negative guard experiment below
changed only an ignored test copy and was restored.

## Verification

- **Four real JWT/RBAC/PostGIS API cases pass, zero failures/errors/skips**:
  three new list/privacy/pagination/permission/paused-transfer checks and the
  existing prepare/capture/separate-review journey.
  [Counts](evidence/IF-4B.19/api-counts.json),
  [log](evidence/IF-4B.19/api-tests.txt). The recorded fixture run took 491.652s;
  it is not a throughput or production-latency benchmark.
- **21 UI/transport cases pass**: seven discovery-page and two claim/step
  transport cases, plus twelve connection/workspace regressions.
  [Log](evidence/IF-4B.19/frontend-unit.txt).
  Bypass denied-mutation display only in an ignored copy: one intended failure,
  twenty passes; restore: all twenty-one pass.
  [Proof](evidence/IF-4B.19/frontend-guard-proof.json).
- **26 affected navigation/shell/task-scope regressions pass** after the label
  correction. [Log](evidence/IF-4B.19/frontend-navigation.txt).
  ESLint and full `tsc && vite build` pass in the final isolated capture;
  [build](evidence/IF-4B.19/frontend-build.json),
  [frontend lint](evidence/IF-4B.19/frontend-lint.json).
  Backend/native/pilot Ruff passes with the actual repository config mounted at
  `/if_work/backend/pyproject.toml`; it is not included in the older app-only
  source capture. [Ruff](evidence/IF-4B.19/pilot-lint.txt).
- **Three real shared-host browser journeys pass**, including reload, explicit
  step boundaries, separate reviewer/unassigned-admin denial, paused cancellation,
  source failure/early retry denial, and absence of lease tokens from DOM, URL,
  local/session storage. [Journeys](evidence/IF-4B.19/browser-results.json),
  [HTTP statuses](evidence/IF-4B.19/browser-http-statuses.json),
  [final visual](evidence/IF-4B.19/browser-visual-results.json).
  Real UI login/backend/DB are used; source transport is controlled.
- Persisted jobs are SUCCEEDED after two recorded steps; CANCELLED before any
  step; and CANCELLED after one sanitized source-failure retry. Their exact audit
  sequences match. Both earlier browser work items retain original review state,
  coordinates, XML/photo hashes and one receipt/dispatch each. The scan did not
  approve or reject domain evidence.
  [DB outcomes](evidence/IF-4B.19/browser-database-outcomes.json).
- Inspect corrected [desktop](evidence/IF-4B.19/screenshots/collector-completed-scan-final.png),
  [390px phone](evidence/IF-4B.19/screenshots/collector-phone-scan-final.png),
  [paused cancellation](evidence/IF-4B.19/screenshots/collector-paused-cancel-confirmation.png)
  and [retry denial](evidence/IF-4B.19/screenshots/collector-retry-not-due.png).
  No horizontal overflow. Browser Chromium 156.0.8078.4/Python Playwright 1.64.1;
  host Python 3.14, container Python 3.12. Existing Vite warnings remain recorded.

Commands: run native tests with
`docker compose --env-file .if-tools/discovery-ui.env -f docs/reports/infrastructure-implementation/pilot/compose.discovery-ui.yml run --rm --entrypoint python seed /if-reports/pilot/verify_discovery_ui.py`.
Saved native Python browser journeys run through the already-read webapp-testing
server helper with explicit `/api/v1` and loopback proxy; inherited VITE settings
and private dotenv are excluded. No identity/permission response is mocked.

## Integration and recovery

The 435-file preserved backend gains only the owned jobs/router changes:
[source](evidence/IF-4B.19/backend-source.json).
The main application's unrelated later source drift is recorded and preserved,
not silently declared tested. A 389-file combined frontend includes current
restructuring work; preserve the initial tested
[capture](evidence/IF-4B.19/frontend-combined-before-label.json) and
[final capture](evidence/IF-4B.19/frontend-combined.json).
No old source copy is updated. All fifteen immutable migration assets retain
their hashes. [Preservation](evidence/IF-4B.19/preservation.json),
[final checks](evidence/IF-4B.19/static-checks.json).

Independent clones: HTTP/browser **if_discovery_c4a163563de847ce**, native
**if_bridge_c4a163563de847ce**, both head 0130. Earlier workspace/recovery/topology
DBs and their evidence remain separate. The test HTTP backend and verified
preview are stopped at the checkpoint; DB/Redis, clones and synthetic private
fixtures remain for continuation. Do not run committing native fixtures in a
browser database or overlap its fingerprint comparisons with mutation fixtures.

Known passwords/JWTs are absent from public evidence; raw auth/lease-bearing
traces stay private and ignored, with [hashes only](evidence/IF-4B.19/private-traces.json)
exported. No physical client, live Central browser session, production topology,
performance guarantee, migration, commit, merge, push or release is claimed.
Rollback removes owned list/UI additions and the two shared registrations only
after live ownership review; existing scan history/evidence must be retained.

## Remaining work and resumption

Proceed directly to **IF-4B.20: approved form-publication administration**. Expose
safe trusted export-policy and current-user publication-intent metadata, then
prepare/status/explicit publish through existing forms.admin, operator policies,
pinned validator and durable publication services. No arbitrary field export,
XML, origin or credential inputs. Collector provisioning and issuance/delivery
administration, actual supported device pilot, broader mappings, IF-5 and
operational release remain open. No new user decision is required for this
independent next package; production policies remain explicit operator approvals.
