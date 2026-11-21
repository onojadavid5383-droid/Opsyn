# IF-4B.22 — Assigned collection instructions: implementation note

Date: 14 November 2026, Africa/Lagos. Status: **integrated and verified in
disposable shared-host/browser scope**. Requirements:
[main plan](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md),
[complementary package F](../../plans/INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md),
[behavioral design](IF-4B.22-design.md). Worktree/base: [handoff](HANDOFF.md).

## Delivered behavior

The assigned capturer can explicitly request collection instructions from the
existing work detail page. CollectionBriefPanel displays the published form
title/ID/version, exact named reference and box values, and position accuracy
requirement. The UI tells staff to enter those values in the matching downloaded
form, finish uploading media, and retrieve evidence for separate review.
The existing audited delivery API remains authoritative; no backend product code
or schema changes in this increment. Permission comes from the server's assigned
capture action, not a frontend role-level assumption. Reviewers and paused work
do not expose this control.

One mounted UI attempt retains a delivery retry key. Interrupted-response retry
returns the same persisted audit. A failed request removes previously displayed
instructions; a denied parent refresh/account change unmounts the panel. Reload
shows no cached brief and makes no automatic delivery request. A later explicit
request after reload is a new attempt, not a persisted retry session.

## Verification

- **33 feature tests pass**: four new manual-instructions journeys plus existing
  field-collection UI/transport/navigation cases. Parent workspace tests also
  assert no instructions control for reviewer, paused and denied states.
  [Unit result](evidence/IF-4B.22/frontend-unit.json).
- Retry-key negative control replaces reuse with a new UUID only in an ignored
  copy: one intended failure, three passes. Exact bytes restored, all **33** pass.
  [Proof](evidence/IF-4B.22/retry-guard-proof.json).
- ESLint and full typecheck/Vite build pass against the **396-file** integrated
  frontend capture. Five owned frontend files are copied with hash checks;
  App.tsx/navigation.ts and dependency locks are unchanged by this phase.
  [Build](evidence/IF-4B.22/frontend-build.json),
  [manifest](evidence/IF-4B.22/frontend-combined.json).
- **Three actual browser journeys pass**: audited manual instructions with
  simulated lost response and same-key retry; current source-grant refusal clears
  instructions and reload does not auto-deliver; separate reviewer has no control
  and direct delivery API returns 403.
  [Results](evidence/IF-4B.22/browser-results.json).
- Actual shared application factory/lifespan, JWT/RBAC and restricted PostGIS use
  the unchanged verified **437-file IF-4B.21 backend**. Central transport alone is
  controlled. No new native API run is claimed here; IF-4B.21's seven multi-package
  and six single-package results remain separately linked evidence.
- Database proof: **one new delivery audit**, one row for the retry key, matching
  browser/audit ID and packet SHA-256; all **nine** whole-table domain/raw evidence
  fingerprints match the baseline. Source grant is restored. No submission,
  acceptance or infrastructure write occurs.
  [Outcomes](evidence/IF-4B.22/browser-database-outcomes.json).
- Desktop and 390px phone screenshots were inspected; the narrow layout has no
  horizontal overflow. The phone view scrolls through the instructions.
  [Desktop](evidence/IF-4B.22/screenshots/collector-instructions-desktop.png),
  [phone](evidence/IF-4B.22/screenshots/collector-instructions-phone.png).
  Raw authenticated traces stay private; exported hashes and privacy checks are
  in [final summary](evidence/IF-4B.22/static-checks.json).

## Diagnostics and boundaries

Two Windows-only negative-test harness failures are retained. First, Python's
cp1252 default could not decode Vitest's UTF-8 output; the subprocess now selects
UTF-8 explicitly. Then text-mode scratch restoration normalized LF to CRLF and
failed the byte-hash gate despite passing tests. Mutation/restoration now uses
bytes; the complete control passes. Main and original source snapshots were
unchanged in both failures. Prior logs/diagnostic records are preserved.

Browser DB: **if_brief_89a853560b204b53**, cloned from the stopped IF-4B.19 browser
DB. Its unchanged eligible target was checked before use; only the clone's paused
connection was enabled during trusted setup. The preview and owned backend are
stopped. Disposable clones/DB/Redis remain. No dependency/schema change,
development/production migration, commit, merge, push or rollout.

This is manual instructions, not native import/prefill, collector provisioning,
physical ODK Collect/KoboCollect testing or production acceptance. Existing
frontend-design, webapp-testing and verification/debugging guidance applies;
no unrelated skill/plugin installation or subagents.

Next: IF-4B.23 coordinator assignment issuance administration, beginning with
bounded authorized choices using the existing issuance/RBAC services. Collector
provisioning, policy/form lifecycle, unattended authority, broader mappings,
IF-5 monitoring and operational gates remain open.
