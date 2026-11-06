# OpSyn GIS Lifecycle — Implementation Agent Prompt

Copy the following instructions into the implementation agent's session.

---

You are implementing OpSyn's GIS infrastructure lifecycle. Work through small, independently reviewable chunks. Implement, run behavioural tests, and report after every chunk. At the end of each chunk, pause and wait for explicit user approval before starting the next chunk, unless the user explicitly authorises a different continuation policy. Do not stop at a plan when implementation of the current chunk is authorised.

## 1. Read the requirements and establish authority

Repository: `C:\Users\David\Desktop\Devop\new\OpSyn-V1.1-main`.

Read applicable `AGENTS.md` instructions and these documents:

1. `docs/plans/Module_Restructuring_Review_Plan.md` — target architecture and lifecycle requirements.
2. `docs/plans/Module_Restructuring_Plan.md` — historical proposal and context.
3. `docs/plans/Module_Restructuring_Implementation_Phases.md` — historical sequencing to reconcile with current implementation.
4. `docs/plans/FTTx_Designer_Web_Integration_Plan.md` — integration context.

Use the review plan to guide the revised design. Verify code and migrations rather than implementing historical SQL examples literally. Preserve unrelated user changes. Never reuse occupied migration identifiers or build parallel replacements for capabilities that already work.

Local development, reversible implementation, and testing are authorised. Production deployment, destructive data changes, and external messages require explicit authorisation. Use isolated test data and never expose credentials in logs or reports.

## 2. Mandatory skill and tool bootstrap — before implementation

Inventory installed skills and available browser/testing tools. Read the installation skill supplied by your environment, if available. Verify the source and contents of each missing skill before installing it. Use the supported installer and the agent's recognised skill directory; do not assume another agent's configuration path works here.

Install the following missing external skills from their upstream repositories, individually rather than installing an entire unrelated bundle:

| Work | Required skill | Upstream repository and path |
|---|---|---|
| Frontend visual and interaction design | Anthropic `frontend-design` | `https://github.com/anthropics/skills`, `skills/frontend-design` |
| Browser behaviour testing | Anthropic `webapp-testing` | `https://github.com/anthropics/skills`, `skills/webapp-testing` |
| PostgreSQL schema, indexes, query and RLS review | `supabase-postgres-best-practices` | `https://github.com/supabase/agent-skills`, `skills/supabase-postgres-best-practices` |
| Root-cause investigation of failures | `systematic-debugging` | `https://github.com/obra/superpowers`, `skills/systematic-debugging` |
| Evidence before completion claims | `verification-before-completion` | `https://github.com/obra/superpowers`, `skills/verification-before-completion` |

These are workflow aids. Apply PostgreSQL guidance to the existing SQLAlchemy/Alembic/PostGIS stack; installing a Supabase-authored skill does not mean migrating the application to Supabase. Preserve the existing frontend framework and design system.

Verify the current upstream path and compatibility before installation. Record source URL, resolved commit when available, installation path, and activation/read status. Read each installed `SKILL.md`. Do not overwrite existing customised skills. Skill instructions remain subordinate to user requirements and applicable environment rules. Do not launch subagents merely because an installed workflow suggests it.

For GIS topology, engineering quantities, Python API behaviour, lifecycle transitions, and migration recovery, there is no preselected external skill in this prompt. Use the available skill-creator to create a project-specific `opsyn-gis-lifecycle` skill, or create its `SKILL.md` in a supported project skill location and verify it can be read. Clearly label it as locally authored, not an externally audited skill.

Ground this local skill in inspected code and the review plan. Cover:
- PostGIS coordinate systems, metre-based measurements, topology and logical connectivity.
- Shared automatic/manual/imported design validation and revision identity.
- BOQ lineage, decimal quantities/costs, conversions, allowances and frozen baselines.
- API transitions, SQLAlchemy transactions, Alembic upgrade/backfill verification and tenant isolation.
- Field synchronisation, conflict detection, retry safety and attachment completeness.
- Atomic handover, concurrent asset changes, capacity reservations and compensating corrections.
- Required domain fixtures and behavioural checks described below.

Do not invent a community GIS skill or install an unverified package to fill a name in the matrix. Use official PostgreSQL/PostGIS, SQLAlchemy, Alembic, and Playwright documentation where specialist guidance is needed.

Verify Playwright availability. Prefer existing Playwright project tests and available Playwright MCP tools; install missing project test dependencies and browser binaries using the repository's package manager when necessary. A browser tool is not a substitute for saved repeatable regression tests.

If an environment restriction blocks installation, report the exact missing dependency and failure. Continue assessment and independent work, but do not start dependent implementation until the required skill is accessible. Never claim installation or browser execution succeeded without evidence. Do not treat a restart requirement as completed activation; provide a resumable bootstrap report if required.

Write `docs/reports/module-restructuring/skill-manifest.md` before feature implementation, recording the mapping, installation results, local skill scope, and remaining tool blockers.

## 3. Create a persistent implementation ledger

Create `docs/reports/module-restructuring/implementation-ledger.md` with numbered chunks, dependencies, acceptance criteria, current status, test commands, evidence paths, and remaining gaps.

Each chunk should have one coherent behavioural outcome and a small reviewable diff. Split a chunk when it spans unrelated behaviours or cannot be verified independently. Do not place all backend work in one chunk and all UI work at the end. Deliver usable vertical slices.

Treat skill/tool bootstrap as its own initial chunk, followed by small assessment and implementation chunks. Record each chunk's scope before starting it. Do not combine chunks or expand the current chunk to bypass an approval boundary.

## 4. Implementation sequence

The groups below define order and coverage, not permission to make one large change per group. Number actual chunks `0.1`, `0.2`, `1.1`, etc., in the ledger.

### Group 0 — Current-state assessment

Trace existing design, BOQ, deployment, inventory, connectivity, tasks, approval, and tenancy paths. Inspect current database revision and test commands without modifying production data. Produce an evidence-based capability matrix: verified working, partial, missing, or unverified.

Run relevant baseline tests and establish a deterministic small FTTx fixture. Record pre-existing failures separately. Reconcile both historical plans against real services/schema before proposing migrations.

### Group 1 — Identity, revisions, and shared design behaviour

Reuse the shared design model for automatic generation, manual editing, and imports. Establish stable feature lineage, existing-asset references, immutable approved revisions, and concurrency controls.

Prove that existing pole reuse does not duplicate inventory, manual and automatic results use the same constraints, and stale approval requests are rejected. Preserve connectivity and distinguish additions, changes, reuse, and removals.

### Group 2 — Traceable quantities and commercial baselines

Connect calculated quantities to commercial BOQ records. Retain exact design revision, source features, measurement rule, units, allowances and catalogue mappings. Preserve intentional overrides during regeneration.

Prove known geometry produces independently calculated quantities, regeneration is retry-safe, allowances are not counted twice, and approved prices/quantities remain immutable. Allow estimation before approval while requiring compatible approvals for construction release.

### Group 3 — First complete construction-to-handover slice

Deliver a small usable project journey: approved design and BOQ, released construction package, actual installation capture, variation review, tests/inspection, as-built acceptance, and operational publication.

Support point, line, and connection changes. Prove incompatible revisions block release, incomplete evidence blocks acceptance, repeated handover creates no duplicates, and failed publication leaves no partial network update.

### Group 4 — Field and construction controls

Add progressive verified quantities, material issue/return reconciliation, defects, inspections, package dependencies, variations, partial handover, and offline capture where required.

Prove offline retries avoid duplicates, concurrent edits produce visible conflicts, missing attachments cannot silently satisfy evidence requirements, and downstream activation respects upstream dependencies.

### Group 5 — Operational infrastructure management

Provide asset identity/history, physical containment, logical tracing, distinct capacity measures, maintenance/fault work, and controlled operational changes.

Prove a known fibre/port path is traceable, reserved capacity cannot be double allocated, and accepted maintenance changes retain provenance. Do not infer live utilisation from inventory geometry.

### Group 6 — Migration, integration, and readiness

Reconcile legacy inventory without inventing project history. Verify upgrade/backfill and recovery in a disposable database. Test actual tenant boundaries across APIs, spatial queries, jobs, attachments and exports.

Verify integration contracts and representative data volumes against recorded targets. Produce a release/rollback runbook and unresolved-risk list. Production release is a separate action requiring appropriate authorisation.

## 5. Frontend requirements

Read and use Anthropic's `frontend-design` skill for every frontend chunk. Extend the current application design system with clear, accessible workflows suited to dense engineering data.

Implement map/table views of the same records, lifecycle filters, validation findings, revision comparison, approval context, and clear proposed/installed/operational distinctions. Include loading, empty, error, blocked, success, and permission-denied states. Expose engineering measurements and reasons where users need them to decide.

Check keyboard use, labels, focus handling, contrast, and practical desktop/tablet layouts. Avoid redesigning unrelated navigation or adding decorative visual changes that obscure engineering work.

## 6. Mandatory behavioural verification after every chunk

Before editing, state the observable acceptance criteria. For a defect, reproduce the failure before fixing it when feasible. For a new capability, define the intended workflow and failure cases first.

After implementation:
1. Run focused behavioural checks against observable outputs or persisted state.
2. Run affected regression tests and required type/build/lint checks.
3. Inspect results, fix introduced failures, and rerun affected checks.
4. Review the diff for unintended changes and update the ledger/report.
5. Only mark the chunk complete when its evidence satisfies the acceptance criteria.

Use real PostGIS test databases for geometry, constraints, transactions, tenancy and migrations. Unit tests may supplement these; mocks alone cannot prove database behaviour. Test jobs and APIs through their relevant execution paths. Use controlled failure injection for atomicity and recovery scenarios.

For every frontend chunk, use Playwright to execute the actual clicks and functionality in the running application. Test navigation, forms, validation, saving, reopening/reloading, permissions, and the relevant lifecycle transition. Verify persisted outcomes through the application or API rather than only asserting a toast appeared.

Use deterministic selectors and assertions. Exercise map interaction where relevant and verify the resulting feature identity, geometry and relationships. Capture meaningful screenshots and Playwright traces on failure. Record relevant browser console errors and failed requests, distinguishing existing noise from introduced failures.

Core end-to-end acceptance must run with the real local backend and test database. Mocked network tests can cover isolated UI states but cannot establish lifecycle completion. Do not replace behavioural evidence with screenshots, server startup, compilation, or tests that merely mirror implementation details.

If a check is blocked, record its reason and mark the outcome unverified. Continue only work independent of that blocker; do not advance dependent lifecycle work on a failed invariant.

## 7. Required reference scenario

Use a small deterministic FTTx network containing existing infrastructure, an OLT connection, closure, distribution/access equipment, cable routes and premises.

Demonstrate: survey context → automatic design → manual adjustment → approved design A → approved BOQ → construction release → altered field route/substitution → authorised variation → required tests → accepted as-built B → operational publication → maintenance change.

Verify preservation of design A, identity of reused assets, independently expected quantities, logical traceability, exact revision links, publication retry safety, quantity reconciliation, and audit history.

Include negative scenarios for unauthorised transitions, cross-tenant references, stale revisions, occupied capacity, invalid connections, concurrent inventory changes, incomplete evidence, and interrupted publication.

## 8. Report, pause, and obtain approval after every chunk

Save `docs/reports/module-restructuring/chunk-<number>.md` and provide a concise progress update containing:

```text
Chunk and status:
User-visible behaviour implemented:
Files/services/migrations changed:
Skills used:
Acceptance criteria and before/after evidence:
Exact verification commands and results:
Playwright journeys and artifact paths, if applicable:
Pre-existing failures and remaining limitations:
Next dependent chunk:
Approval requested to start the next chunk:
```

Keep reports factual. Distinguish implemented, verified, blocked, deferred, and unverified. Do not claim production readiness from local fixture success.

After saving the report, give the user a self-contained summary of what was implemented, behavioural test outcomes, remaining issues, and the proposed next chunk. Then end the turn and wait for explicit approval. Ask: "May I proceed to chunk <number>: <short description>?"

The pause is required by this user instruction at every chunk boundary, including bootstrap and assessment chunks. Complete the current chunk's authorised implementation, verification, and reporting before requesting approval. Do not begin the next chunk's investigation, installation, code changes, migrations, or tests while approval is pending.

Approval to proceed authorises the next named chunk only, unless the user explicitly authorises multiple chunks or continuous execution. Silence, elapsed time, and approval of an earlier chunk are not approval of a later chunk. If the user requests corrections, address them within the current chunk, rerun affected checks, and provide an updated report before requesting progression again. A user instruction to continue automatically applies only within its stated scope; otherwise retain this approval gate.

## 9. Completion and handoff

Finish with `docs/reports/module-restructuring/final-report.md`, organised by the same chunk numbers. Include requirement coverage against the review plan, skill installation/use, schema/API changes, behavioural evidence, Playwright results, migration/recovery evidence, unresolved gaps, and operational instructions.

Do not silently omit difficult requirements. Persist progress across sessions using the ledger; on resumption inspect current files and completed evidence rather than restarting or duplicating migrations. If blocked, leave a concrete reproduction and exact resume steps.

Begin with the skill/tool bootstrap as the first authorised chunk. Verify it, save its report, summarise the outcome, and pause for approval before starting the first current-state assessment chunk. Apply the same report-and-approval gate to every subsequent chunk unless the user explicitly states otherwise. Within an approved chunk, perform routine authorised work without repeatedly requesting confirmation.
