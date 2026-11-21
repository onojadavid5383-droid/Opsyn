# IF-4B.17 — Assigned collection workspace

Status: **verified in the scope below**, completed 14 November 2026 (Africa/Lagos). Authority:
[main-plan collection integration](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md#xform-and-collection-server-integration),
complementary package F and the [pre-implementation design](IF-4B.17-design.md).

## Implemented

The existing work-list/detail APIs now return authorized asset/design labels and
current action hints from the existing capability checks and exact assignment.
Mutation authorization remains in its original services. New receipt previews
expose only associated, retained evidence: current/reported position and expected
attachment metadata. Attachment reads require the same work/receipt association,
match the original XML observation and expected media, preserve exact bytes and
use attachment disposition/no-sniff/no-store. Arbitrary HTML is not served inline.

The frontend uses the existing layout, session/client, tables, forms and dialog.
It provides assigned-work URLs, capture/retry, explicit forward, retained
position/photo viewing and separate reviewer confirmation. Controls use server
action hints, not department membership or role level guesses. Denied refreshes
remove cached records from the rendered page; image object URLs are revoked.
Only App.tsx/navigation.ts receive additive shared registration edits; the
386-file frontend baseline preserves all other existing inputs.

## Current verification

- **Five real JWT/RBAC/PostGIS API cases pass, zero skips/failures**:
  [log](evidence/IF-4B.17/api-tests.txt), [counts](evidence/IF-4B.17/api-counts.json).
  They cover labels/action separation, unassigned and cross-tenant denial,
  capability revocation, exact attachment download, separate acceptance,
  unrelated receipt/media refusal, paused transfer review and actual readiness.
- **Five behavioral UI cases pass**:
  [log](evidence/IF-4B.17/frontend-unit.txt),
  [stage](evidence/IF-4B.17/frontend-unit.json). An isolated test-copy guard bypass
  causes one intended collector-control failure; restored source passes all five:
  [negative](evidence/IF-4B.17/frontend-guard-red.txt),
  [restored](evidence/IF-4B.17/frontend-guard-restored.txt),
  [proof](evidence/IF-4B.17/frontend-guard-proof.json).
- TypeScript, feature lint, 26 existing navigation/shell/project-scope regressions
  and the isolated application build pass against a separate 384-file combined
  frontend capture, preserving the earlier build copy and concurrent work.
  [Saved lint](evidence/IF-4B.17/frontend-lint.json),
  [build](evidence/IF-4B.17/frontend-build.json). The latest build explicitly uses
  `/api/v1`, excludes inherited Vite settings and loads no private dotenv file.
  Existing Vite chunk/config warnings remain recorded, not silently treated as
  warning-free output. [Navigation result](evidence/IF-4B.17/frontend-navigation.json).

## Combined source and integration

During implementation, the restructuring stream added multi-package work and
linear migration 0130 after if_collection_0002, including an explicit collection
readiness compatibility entry. Preserve that work, including its readiness
change copied into the canonical owned module; do not overwrite it with 0129-era
source. The new **435-file** combined snapshot captures all current app/migration/
script inputs and records owned versus external deltas. Only the new disposable
workspace clone is upgraded to 0130. This selected-snapshot verification does
not assert that restructuring chunk 4.4 is finished or that live shared source
is permanently frozen.

[Source](evidence/IF-4B.17/backend-source.json),
[reconciliation](evidence/IF-4B.17/source-reconciliation.json),
[migration](evidence/IF-4B.17/migration.json),
[frontend baseline](evidence/IF-4B.17/frontend-before.json),
[preservation](evidence/IF-4B.17/frontend-preservation.json).
Earlier phase source captures/databases remain separate evidence.

## Executed browser verification

The real shared host runs on isolated loopback 18091; a dedicated HTTP bridge
allows host-browser access while database/Redis remain on the internal network.
Use private synthetic accounts: technician level 1 with configured capture
capability, assigned manager level 4 with configured review capability, and
unassigned administrator level 5. The setup proves the issuing administrator
cannot configure intake for an unassigned work item; its assigned manager can:
[proof](evidence/IF-4B.17/browser-fixture-authorization.json).

Five saved Python Playwright journeys pass with zero failures/skips: missing and
retried attachments, duplicate capture, explicit forward, collector/admin denial,
exact retained photo bytes, paused-transfer review, acceptance/rejection persistence
and narrow layout. A read-only final browser pass verifies the solid evidence
panel, accurate Assigned work breadcrumb, retained-evidence label, photo decoding
and narrow layouts after visual corrections. The provider
transport is controlled; authentication, API, raw inbox and domain DB are real.
Raw traces and passwords stay under ignored private tooling; only redacted logs,
status observations and safe screenshots are exported. Actual DB checks prove one
receipt and one dispatch/submission per primary work despite duplicate capture;
the accepted position is applied and the rejected position is unchanged. Desktop
and narrow screenshots were visually inspected. No physical ODK/KoboCollect/GIC
journey is claimed.

- [Browser journeys](evidence/IF-4B.17/browser-results.json),
  [stage](evidence/IF-4B.17/browser-stage.json),
  [HTTP status observations](evidence/IF-4B.17/browser-http-statuses.json),
  [actual DB outcomes](evidence/IF-4B.17/browser-database-outcomes.json).
- [Final read-only pass](evidence/IF-4B.17/browser-visual-results.json),
  [origin restriction](evidence/IF-4B.17/browser-origin-control.json),
  [final evidence panel](evidence/IF-4B.17/screenshots/manager-retained-evidence-final.png),
  [narrow accepted work](evidence/IF-4B.17/screenshots/manager-narrow-accepted-final.png),
  [narrow rejected work](evidence/IF-4B.17/screenshots/manager-narrow-rejected-final.png).
- [Final checks](evidence/IF-4B.17/static-checks.json),
  [owned source](evidence/IF-4B.17/owned-source-final.json),
  [private trace hashes](evidence/IF-4B.17/private-traces.json),
  [external frontend updates preserved](evidence/IF-4B.17/frontend-external-reconciliation.json),
  [combined frontend](evidence/IF-4B.17/frontend-combined.json).

The final checks verify 435 backend inputs, 384 frontend inputs, all ten copied
owned/registration files and fifteen immutable migration assets/helpers. Known
password values and JWT patterns are absent from exported evidence; raw trace
archives remain private/ignored. The loopback preview and HTTP backend are stopped
at the checkpoint. Database/Redis and private synthetic fixtures remain retained
for the next continuously authorized phase; they are not production accounts.
No development or production DB migration, application dependency/lockfile change, commit,
merge, push or release is performed. Playwright Python 1.64.1 and dependencies
were installed only into ignored test tooling, matching the existing Chromium.

## Diagnostics retained

The first API run caught the existing domain state SUBMITTED being mistaken for
PENDING in a test/UI condition; align the UI to the real state. The next run
caught exact comparison of GeoJSON float serialization; use a 1e-9 degree
tolerance, preserving meaningful position equality. Keep
[initial API red](evidence/IF-4B.17/initial-api-red.txt),
[coordinate red](evidence/IF-4B.17/coordinate-test-red.txt) and
[targeted pass](evidence/IF-4B.17/api-target-tests.txt).
UI selector diagnostics were resolved using actual accessible names from the
existing controls: [retained result](evidence/IF-4B.17/frontend-unit-selectors-red.txt).

Initial browser attempts exposed test-harness trace cleanup, the app's default
API address and a URL-predicate type assumption. Preserve their redacted logs;
the harness now preserves failures, builds an explicit test-only API base and
blocks browser requests outside the test origin. Keep
[trace cleanup red](evidence/IF-4B.17/browser-trace-cleanup-red.txt),
[default-address red](evidence/IF-4B.17/browser-default-api-red.txt) and
[URL-predicate red](evidence/IF-4B.17/browser-url-predicate-red.txt), distinct from
the final passing results. A failed seed attempt used the unassigned issuer for intake setup;
correct setup uses the assigned reviewer and explicitly retains the denial proof.

Visual inspection identified background text bleeding through the glass evidence
dialog and a Form breadcrumb used for an assigned work record. Add a solid
evidence surface and optional navigation detail label; distinguish retained
evidence after forwarding from evidence ready to forward. Keep the initial images
as historical observations and link the corrected final screenshots above.
While doing this, preserve seven concurrent frontend changes in the other
workstream (including a generated report) and capture a fresh source copy that
excludes generated browser artifacts/private dotenv files. Never overwrite those
updates or silently claim the live main checkout is frozen. See the recorded
external-source observations for the exact tested scope.

Remaining broader policy/collector/connection/issuance/job administration, real
devices, domain mappings, monitoring IF-5 and production/operational release gates
are not completed by this initial workspace. The full 1,621-pass backend result
from IF-4B.14 remains historical and was not rerun or claimed here. This phase
verifies the selected combined snapshot and assigned workspace; it does not
declare the restructuring chunk or overall infrastructure programme complete.

Proceed directly to **IF-4B.18: approved collection-connection administration**.
Use the existing settings.admin checks and approved server profiles; expose no
credentials, arbitrary origins or secret references in the browser. Verify
authorized create/reuse/pause/enable, unassigned-admin separation from work review,
unauthorized denial and persistence in the same isolated environment. Further
policy/collector/issuance/job and monitoring packages remain explicit next work.
