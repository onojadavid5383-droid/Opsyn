# FTTx Designer Implementation Gates

**Purpose:** Turn `FTTx_Designer_Web_Integration_Plan.md` into a controlled, reviewable delivery sequence. The coding agent implements one gate at a time; the project owner reviews the evidence and explicitly approves the next gate. The integration plan remains the source of detailed requirements.

## Operating rules

1. Before the first implementation change, record `git status`, current commit, and create a recoverable snapshot of tracked and untracked work. The worktree is currently dirty, so do not use a commit or branch operation that would capture unrelated Section 1 work as if it were part of FTTx. Make and verify a separate filesystem/archive snapshot or obtain an explicitly scoped snapshot mechanism. Record its location and verify it can be read before editing.
2. Preserve pre-existing edits. At the start and end of each gate, record changed paths and inspect the diff. No broad resets, cleanups, or unrelated fixes.
3. One gate per review. Before coding, state its scope, files, behavior, tests, and risks. After coding, provide the diff summary, exact checks and results, unresolved items, and a pass/fail against the exit criteria. Stop for review; do not start the next gate without explicit approval.
4. Tests are required for implementation gates, but run only relevant checks plus the agreed regression suite. Record environmental blockers separately; never describe a test as passing if it did not run.
5. No QGIS, PyQt, or `processing` in shipped code, images, or user-facing flows. Keep the source desktop script only as an offline golden-fixture reference. No production tenant data in fixtures.
6. Treat security, tenant isolation, data loss, credentials, exports, and production configuration as release-blocking. Do not weaken controls to make a test pass.

## Gate 0 — Baseline, scope, and decisions

**Behavior:** Establish a recoverable baseline; verify the source script and target repository facts; resolve scope-changing decisions before dependent implementation.

**Work:** Confirm the authoritative FTTx script, inspect actual migration head and existing FTTx implementation, reconcile the optical-engine discrepancy, inventory existing document exporters, identify official OpSyn version/logo source, choose tile source and network policy, confirm target run scale, confirm polling, verify exact route symbols, and confirm attribution scope/tenant-logo policy.

**Exit evidence:** Snapshot is verified; decision log answers all six questions in the integration plan; actual source symbols and migration head are recorded; implementation inventory labels each planned deliverable as absent, partial, or present with evidence.

**Stop condition:** Do not begin a dependent design decision or port while the source-of-truth or unresolved decision could change its architecture. Continue independent inventory only.

## Gate 1 — Engine foundation and compatibility layer

**Behavior:** Load the engine outside QGIS with stable, tested geometry, CRS, graph, spatial-index, config, and domain behavior.

**Work:** Implement `geometry_compat`, config/domain modules and narrow adapter tests. Keep the engine free of FastAPI, Celery, and ORM imports. Validate CRS units and distance semantics against the source behavior.

**Exit evidence:** Python 3.12 import/compile checks and focused unit tests pass; adapter edge cases are covered; dependency declarations are reproducible; acceptance scan finds no QGIS/PyQt/processing references in shipped FTTx paths.

## Gate 2 — Pipeline port in dependency order

**Behavior:** Preserve source design outputs and deterministic relationships while moving the pipeline into focused modules.

**Work:** Port one logical module per sub-gate: topology/homepass assignment; FAT/cascade; FDT/wing assignment; repair passes; structures/routing; closures/BOQ/validation; strategies/orchestrator. Keep repair functions grouped and review them with their callers and invariants.

**Exit evidence per sub-gate:** focused tests and source-to-port golden comparison on approved synthetic fixtures. Before the full pipeline is declared complete, compare final FDT/FAT/cable/structure/BOQ outputs and findings, not just intermediate counts. Differences must be explained and approved.

## Gate 3 — Persistence, tenant security, and API/task lifecycle

**Behavior:** A tenant can upload inputs, launch and monitor/cancel a run, and read only its own datasets, runs, results, logs, and documents, including through Celery.

**Work:** Add migrations/models/RLS, input validation/storage, permission checks, API routes, audit records, task tenant context, explicit tenant-scoped queries, status transitions, cancellation, per-tenant backpressure, and bounded/bulk result persistence.

**Exit evidence:** migration upgrade/downgrade checks; PostGIS integration tests; cross-tenant deny tests for every route and task path; state-transition and cancellation tests; upload size/type/CRS tests; no unscoped tenant-owned query; task failures leave a consistent run state.

## Gate 4 — Export provenance service and existing exporters

**Behavior:** Every generated artifact identifies OpSyn for people and software, is tenant-scoped, and can be verified against a registered hash.

**Work:** Implement shared provenance and document registry first. Inventory every existing export endpoint, then migrate exporters in small batches. Do not claim app-wide coverage until the inventory is complete.

**Exit evidence:** format-specific tests verify human-visible and machine-readable provenance, hash, registry row, tenant access, and filenames for each format; endpoint inventory has no unreviewed exporter; tampering is detectable.

## Gate 5 — Frontend upload, run, and results

**Behavior:** Users can complete the four-step flow with clear validation, permission-aware actions, live status, useful errors, map/results, and working downloads.

**Work:** Deliver upload/validation, configuration, run monitor, then results/exports as separate reviewable sub-gates. Reuse existing API/query/component conventions and the shared map style specification.

**Exit evidence:** typecheck/lint and focused UI tests pass; manual walkthrough covers success, invalid input, permission denial, task failure, cancellation, empty results, and download; no QGIS wording or imports appear in the user flow.

## Gate 6 — QGIS-free DED reports and map rendering

**Behavior:** Produce a correct DED report and consistent map images without QGIS, with provenance on every artifact.

**Work:** Port narrative/data functions; build the standalone Leaflet print page and shared style/legend; render with Playwright on the report queue; assemble and stamp DOCX, warnings, and map outputs.

**Exit evidence:** report content tests pass; side-by-side golden-dataset map review is approved; tile timeout/fallback and attribution behavior are verified; every artifact has provenance and a registry entry; report worker runs without QGIS installed.

## Gate 7 — Production readiness and scale

**Behavior:** Deploy reproducibly and run within measured resource limits without starving other Celery work or leaking tenant data.

**Work:** Add dedicated queue/worker configuration, dependency/image changes, operational limits, monitoring, and load tests. Do not select concurrency based on guesses.

**Exit evidence:** clean deployment walkthrough; worker routing and failure recovery demonstrated; synthetic target-scale run reports runtime and peak memory; limits/concurrency are justified by measurements; security, migration, export, frontend, and engine suites pass or have explicitly accepted known baseline failures.

## Review record template

```text
Gate / sub-gate:
Scope and intended behavior:
Files changed:
Snapshot/baseline reference:
Checks run (exact command and result):
Golden or integration evidence:
Diff reviewed:
Open risks / decisions:
Exit criteria: PASS / FAIL (with reasons)
Owner decision: APPROVE NEXT GATE / REVISE / HOLD
```

## Current repository checkpoint

At drafting time the worktree is already dirty, including broad Section 1 security changes and edits to the FTTx plan/router/models/engine. Those edits predate this gate document and must be treated as existing work. The next implementation agent must first map the current FTTx diff to Gate 0's inventory and preserve the unrelated Section 1 work. Do not infer that a file's presence means its gate is complete: completion requires the gate's evidence and exit criteria.
