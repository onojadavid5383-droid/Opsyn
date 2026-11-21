# Plan reconciliation — historical plans vs verified current state (chunk 0.5)

Authority: [Module_Restructuring_Review_Plan.md](../../plans/Module_Restructuring_Review_Plan.md). Evidence:
[capability-matrix.md](capability-matrix.md) (chunks 0.2–0.4), [chunk-0.3.md](chunk-0.3.md) and [chunk-0.4.md](chunk-0.4.md).

Verdicts:
- **Superseded**: the capability exists in a different, working form; build nothing new.
- **Keep**: the intent is still required and is carried into a revised chunk.
- **Defer**: valid, but scheduled later or pending a decision.
- **Drop**: wrong or out of scope for this programme.

Migration identifiers: on 2026-11-04 the graph has 92 revisions and a single head `0109`, and `0110` is free. Every migration chunk
re-checks `alembic heads` before allocating, and no historical number (for example the plan's `0084`, which is occupied) is reused.

## 1. Module_Restructuring_Plan.md (2026-10-09)

| § | Proposal | Verdict | Reason and evidence | Carried to |
|---|---|---|---|---|
| 1 | Current-state analysis: Engineering is "limited to infrastructure assets" | Superseded | Out of date. Design, approval, deployment, promotion and topology now exist (matrix §A, B) | — |
| 2.1 | Tasks = internal + external; Engineering = infrastructure + projects (design, BOQ, deployment) | Superseded in part | Review plan §4 separates projects, work management and domain records. The engineering lifecycle split is kept in substance | Groups 1–5 |
| 3.1 | Unified task UI on `task_scope` | Drop (this programme) | `task_scope` already exists (`tasks/models.py:128`) and is used by the UI. Review §4 and §16 require reassessing the internal/external terminology rather than building on it | Decision DC-4 |
| 3.2.1 | Engineering navigation tree | Superseded | Review §12 navigation; design UI lives in `features/network-map/design/*` | Per-chunk UI only |
| 3.2.2A | Auto design via the FTTx designer; SQL for `designs`, `design_versions`, runs, `net_assets`, `net_cables` | Superseded | All exist (0085, 0087, 0090). The SQL differs from the plan (`designs` vs `project_designs`, statuses). The auto path is **regressed** (PF-2) | 0.7 |
| 3.2.2B | Manual design: CAD precision, QGIS-style analysis, Google Earth 3D/terrain | Superseded (core) / Defer (advanced) | Placement, vertex edit, snap, routing, undo/redo and attributes exist (D9, `ManualToolbar`, `EditLayer`). Review §7 defers terrain, viewshed and advanced CAD to validated need | DC-8 |
| 3.2.2B | `design_edit_log` table | Superseded | `design_operations` with exact before/after images (D9) | — |
| 3.2.2B | Manual design "leveraging existing equipment" | Keep | Live assets can be *connected to* (verified 0.4) but not reused, modified or retired as proposals (D6, D7) | 1.4, 1.5 |
| 3.2.3 | BOQ: design-linked items plus products; `project_boq`, `boq_items`, `products` | Keep (intent), Superseded (SQL) | Tables exist (0099) but are unused. The approved BOQ is opaque JSON. Review §8 needs revision-bound lineage, Decimal, overrides and rate snapshots | DC-5, 2.1–2.6 |
| 3.2.4A | `projects.deployment_status`; entry criteria design/BOQ approved, budget, resources | Superseded in part | `deployment_status` lives on `designs`; the design-and-BOQ gate exists (C1). Budget, resources, permits and material readiness are missing | 3.1 |
| 3.2.4A | `project_deployment`, `deployment_milestones` tables | Superseded | `deployments` (0094). Milestones become construction packages and dependencies, not new parallel tables | 3.1, 4.4 |
| 3.2.4B | As-built: variance, photos, tests, inventory registration; `project_as_built`, `as_built_items` | Keep (intent), Drop (tables) | Variance and promotion exist (C3, H1). Field submissions, evidence, acceptance and handover batches are missing. They are modelled as as-built revision, submission and batch records rather than parallel copies | 3.2–3.6 |
| 4.1 | Migration `0084_engineering_projects_schema`, additive phases | Drop (number), Keep (additive principle) | `0084` is occupied; next free is `0110` | All migration chunks |
| 4.2 | Backward compatibility, dual-write transition | Keep, constrained | Review §13: dual-write only with named ownership, reconciliation and recovery | 6.2 |
| 5 | UI/UX guidelines | Superseded | Review §12 plus `frontend-design` within the existing design system | Per-chunk |
| 6 | API contracts | Superseded | Real routes inventoried in chunk 0.2 | — |
| 7 | `engineering.*` permissions and role matrix | Superseded in part | Keys exist: `design.edit/review/approve`, `boq.review/approve`, `deployment.update`, `asbuilt.capture`, `network.promote` (0093/0094). The gaps are install-vs-verify separation and acceptance | DC-10, 3.4, 3.5 |
| 8 | Unit, integration and E2E strategy | Superseded | Behavioural verification per chunk on real PostGIS plus Playwright (prompt §6) | All |
| 9.1 | Indexes | Keep | Checked per migration (GiST and FK indexes; `supabase-postgres-best-practices`) | All migration chunks |
| 9.2 | Caching | Defer | Needs agreed scale targets (review §6.2) | DC-12, 6.5 |
| 10 | Documentation | Keep | User and technical documentation in the final report and runbook | 6.6, F |
| 11 | Adoption and efficiency targets | Superseded | Review §17: establish baselines before targets | 6.5 |
| 12 | Risks | Keep | Folded into the unresolved-risk list | 6.6 |
| 13 | 16–20 week timeline | Drop | Review §16: estimate after the first measured vertical slice | — |
| App. A–C | Schema diagrams, mockups, migration scripts | Superseded | Live-catalogue sketch in matrix §C | — |

## 2. Module_Restructuring_Implementation_Phases.md (42 phases)

| Phase(s) | Proposal | Verdict | Reason and evidence | Carried to |
|---|---|---|---|---|
| 1 | Schema: design and BOQ tables | Superseded | 0090, 0099 exist | 2.1 reshapes the BOQ tables |
| 2 | Schema: deployment and as-built tables | Superseded in part | 0094 `deployments`, `asbuilt_geom` | 3.1–3.6 (additive) |
| 3 | Seed product catalogue | Defer | Needs the catalogue scope and currency decision | DC-11, 2.3 |
| 4, 5 | ORM models, Pydantic schemas | Superseded | Exist for design, approval, deployment and network | — |
| 6–15 | Task scope index, unified list and board APIs and UI, scope badges, creation modal | Drop (this programme) | `task_scope` exists. Review §4 separates work management from the lifecycle. Task completion must not drive domain transitions (true today by absence) | DC-4 |
| 16–19 | Engineering navigation, routes, landing pages | Superseded / Defer | Design workspace inside `NetworkMapPage`. A project workspace and navigation are added only when a lifecycle chunk needs them | 3.1 (project workspace entry), per-chunk |
| 20 | RBAC engineering permissions | Superseded in part | Existing keys (above) | DC-10 |
| 21, 22 | Design service and CRUD | Superseded | Verified passing in 0.3 (`test_design_db`) | — |
| 23 | Link the FTTx designer to the design container | Superseded, **regressed** | `auto_design.queue_generate` and `import_run` exist; the engine fails on dense grids (PF-2) | 0.7 |
| 24, 25 | Design API client, design list | Superseded | `api/design.api.ts`, `ProjectDesigns.tsx` | — |
| 26–30 | Drawing toolbar, asset palette, properties, MapLibre drawing, coordinate input | Superseded (core) / Defer (advanced) | `ManualToolbar`, `EditLayer`, `editMachine`, `AttributeFields`. Coordinate entry not verified; behaviour checked in browser chunks | 1.5 (Playwright touches the editing flow) |
| 31 | Manual design validation | Superseded | Shared `validation_service` (D3). A same-defect, three-path proof is still owed | 1.6 |
| 32 | Manual design workspace | Superseded | `DesignWorkspace.tsx` | — |
| 33–35 | BOQ generation service, endpoints, UI | Superseded in part | Quantities and approval exist (B1, B2); lineage, costs, overrides and baselines are missing | 2.1–2.5 |
| 36, 37 | Deployment service and endpoints | Superseded in part | Exists (C1, C2); no package or evidence model | 3.1 |
| 38 | As-built service | Superseded in part | Capture overwrites working rows; no review, variation or acceptance | 3.2–3.5 |
| 39 | Deployment dashboard | Superseded in part | `DeploymentDrawer`, `DeploymentLayer` | 3.x UI |
| 40 | End-to-end testing | Keep | Reference journey via saved Playwright plus DB suites | Every chunk, 3.7 |
| 41 | User guide | Keep (deferred) | — | F |
| 42 | Data migration from the old structure | Keep (revised) | Legacy `infrastructure_*` reconciliation without invented history | DC-3, 6.2, 6.3 |
| Deps, parallel work, checkpoints | — | Superseded | Ledger dependencies and per-chunk approval gate | Ledger |

## 3. FTTx_Designer_Web_Integration_Plan.md

| Item | Verdict | Evidence | Carried to |
|---|---|---|---|
| No QGIS in the shipped system | Done | Only reference is a docstring in `engine/geometry_compat/__init__.py` showing the replaced import | — |
| Engine ported into ~20 modules; runs table; Celery task; wizard; DED report endpoint | Done (structure) | `fttx_designer/engine/` (37 entries), 0085/0098, `fttx_design_run` task, `FttxDesignerWizardPage`, `POST /fttx-designer/runs/{id}/ded-report` | — |
| Golden-output regression tests against the original script (§9 phase 2) | Missing | No golden fixtures; targeted unit tests only (`test_b2b_planning_consistency`, `test_fdt_grouping_anchor`). Directly relevant to PF-2, which the recent engine commits may have introduced | 0.7 (add a regression test for the fixed behaviour) |
| Dedicated Celery queue and worker (§7) | Missing | No `task_routes` in `app/core/celery_app.py` | DC-12, 6.5 |
| OpSyn provenance stamping and document registry (§6.6) | Missing | No `core/provenance.py` or registry table | DC-13 (outside this programme unless you include it) |
| 100k-homepass load target (§10 Q3) | Open | — | DC-12 |
| Optical engine discrepancy (§10 Q1) | Open (outside scope) | `design_versions.optical_summary` and the run's `optical_loss_summary` exist; the current behaviour wasn't assessed | Not carried |

## 4. Decisions required

DC-2 is needed next (chunk 0.6) and DC-1 right after (0.7). The others are needed by the chunk named in the "Needed by" column. The recommended default
is what I'll assume unless you say otherwise **at the gate of the chunk that needs it**.

| # | Decision | Recommended default | Impact if different | Needed by |
|---|---|---|---|---|
| DC-1 | PF-2 auto-design engine regression: fix now or defer | **Fix now** (0.7): reproduce, bisect `ac5ab73..14dfd23`, fix the root cause, add a regression test | Deferring keeps D6 (existing-pole reuse) unprovable and the reference scenario manual-only | 0.7 |
| DC-2 | May existing lifecycle suites be edited to provision their own project, and may CI run them? | **Yes** (0.6): add the reference fixture's project to their setup; add a CI step with `NETWORK_GIS_DB_URL` | Without it, every lifecycle regression stays invisible to CI | 0.6 |
| DC-3 | Authoritative inventory | **`net_*` is authoritative.** `olts/cabinets/splitter_boxes` stay mirrored sources. `infrastructure_sites/nodes/routes/ports` are reconciled later, with no new lineage on them. **6.2 decided by the user 2026-11-18: retire them** (with recorded provenance; no invented project history) -- ~~and capacity monitoring is re-pointed to the live network~~ (user, 2026-11-19, superseded the same day). **Revised 2026-11-19:** the virtual cabinet plan (`docs/plans/VIRTUAL_CABINET_IMPLEMENTATION.md`, section 5) builds capacity thresholds and alerts on the live network, so the user chose **6.2 retires only**: the legacy monitoring configs and alert rules become read-only history, the legacy monitoring jobs stop, and live monitoring is built once, by that plan. Done in 6.2 (migration 0138) | Choosing `infrastructure_*` would mean rebuilding topology, approval and deployment | 1.3 onwards; reconciliation in 6.2 |
| DC-4 | Meaning of `projects`; tasks vs domain transitions (review §16) | **Keep `projects` as the design container** (FK exists). No reclassification of existing project data in this programme. Work-management links are added only where a lifecycle step needs them (5.5). Task unification (historical phases 6–15) stays out of scope | Reclassification would add a data-migration chunk in Group 6 | 3.1  **Amended 2026-11-07 by the classification addendum:** container role and "no bulk reclassification" kept; Internal/External task views and the Engineering organisation restored. See `chunk-C.0.md` §4 |
| DC-5 | Commercial records | **Reuse and alter 0099 `project_boq`, `boq_items`, `products`** (0 rows, unused) to hold revision-bound baselines and lineage. Backfill existing BOQ approvals from `approval_requests.payload` | New tables would leave dead parallel tables | 2.1 |
| DC-6 | Write the reference fixture into the **dev** database for Playwright journeys | **Yes**, via the guarded `seed_fttx_reference` (fixed ids, `REF-` codes). Reversible by deleting those ids | Without dev data, browser chunks need a separate full stack on a test DB (slower; more setup) | 1.5 |
| DC-7 | Proposal model | **Keep the existing in-place model** (design rows in `net_*` with `design_id`, promoted in place). Add explicit live-asset change references (reuse, modify, retire) and handover batches. No rewrite to copy-on-publish | A copy-on-publish rewrite is a large, risky change to verified code | 1.4 |
| DC-8 | Field delivery and offline | **Online web workflow first.** Decide offline and QField interop before Group 4.5 from real field needs | Offline in scope early would add sync, conflict and attachment work before the core journey is proven | 4.5 |
| DC-9 | Handover unit | **Construction package**, initially one package per design. Multiple packages and partial handover come in 4.4 | — | 3.1 |
| DC-10 | Separation of duties | **Separate a verify/accept permission from `deployment.update`.** Record the admin self-approval bypass as an explicit override with a reason instead of a silent bypass | Keeping today's model lets an installer verify their own work | 3.4 |
| DC-11 | Currency and rates | **One base currency per tenant.** Rates come from `products.standard_cost`, snapshotted into the approved baseline. Procurement stays external | Multi-currency adds conversion-rate provenance | 2.3 |
| DC-12 | Scale targets (homepasses per run, map features, latency) | **Decided by the user 2026-11-18:** (1) one auto-design run handles up to **100,000 homepasses**; (2) one tenant's live network up to **5 million map features** (assets, cables, ducts); (3) **95% of map tiles < 300 ms, a record's details panel < 1 s**, with concurrent users; (4) **10 maximum-size runs submitted together across tenants all complete within 15 min**, measured from submission to saved and available results (queue time included), while the map and ordinary requests still meet (3). No caching or queue changes before 6.5 measures against these | — | 6.5 |
| DC-13 | Provenance stamping and document registry (FTTx plan §6.6) | **Outside this programme**, tracked separately | Including it adds a cross-cutting export chunk | — |
| DC-14 | Tenant-safe references (T1 confirmed in 0.4) | **Fix early (1.0)**: a database-level guarantee that lifecycle references stay in-tenant, before more FKs are added | Leaving it to Group 6 means every new FK repeats the gap | 1.0 |

### 4a. BOQ restructure decisions (user, 2026-11-06)

Taken after reviewing an external BOQ manager and its PDF (an unrelated system, used as an idea source only). These decisions replace the
earlier chunks 2.3–2.6 with the revised Group 2 in the ledger.

| # | Decision (user) | Consequence |
|---|---|---|
| DC-16 | **Allowances are zero until configured** (chunk 2.2) | The mechanism exists; no design has allowance values by default |
| DC-17 | **Master and child BOQs.** The first approved BOQ of a project is the **master**. A **child** BOQ is created (a) when an approved design is adjusted, and (b) when the as-built is done after deployment (with an as-built reference). A child is a **complete** BOQ, restating every line as it now stands (4 poles → 5; a removed clip is absent), with a "changes vs parent" view beside it | A chain of BOQs per project, not splits by site or OLT; one construction package per design (DC-9) is unchanged. The as-built child is counted from the accepted as-built revision with **installed lengths** (0116) |
| DC-18 | **Every BOQ, master and child, needs approval.** Only an approved BOQ goes on to finance, stores/procurement, audit or deployment | An explicit "released to downstream teams" step; unapproved BOQs are never visible to them as final |
| DC-19 | **Numbering:** master `PROJ-42-MBOQ-0001`; children `PROJ-42-BOQ-0002`, `-0003`, … (one 4-digit sequence per project; the as-built child carries an as-built reference) | Numbers are assigned at submission and never reused |
| DC-20 | **Catalogue = products and templates**, created by hand. A product is one item with its unit and price. A template is a **folder of related products** (e.g. a Pole template: pole, bracket, clamps, J-hooks). They cover items that aren't on the map | Admin pages for products and templates. Managed by whoever holds a new permission the admin grants (e.g. `catalogue.manage`) |
| DC-21 | **Templates link to design feature types.** Loading a linked template brings **all** its products, multiplied by that feature's count in the design. Items not needed are then **removed**, and the removals persist across regeneration | Template items enter the BOQ as template lines (origin and template recorded). A removal is an explicit, reasoned exclusion that regeneration respects |
| DC-22 | **Rates:** the **as-built child uses current catalogue prices**; on 2026-11-07 the user extended this to **every child BOQ** (design adjustments too) | Each line records its price source and date. *Open:* the price basis for a design-adjustment child (current prices for all lines, or the parent's approved price for lines already on it). Assumed current prices, like the as-built child, until the user says otherwise |
| DC-23 | **Packaging (length classes): prepare, not active yet.** A box-to-box or drop cable run is classified into the smallest length class that fits, e.g. 40 m → the 50 m product | Recommendation adopted for the hook (no standard prescribes classes): classify each run by **engineering** length; smallest class ≥ length (optional minimum spare, default 0); **never split** a run (splices or connectors add optical loss); drops beyond the largest class are already a validation error; box-to-box beyond the largest class falls back to bulk cable per metre. Classes per cable type and fibre count, each mapped to a product, **empty until configured** |
| DC-24 | **No tax** | Amount = the sum of line totals; no tax fields |
| DC-25 | **The PDF carries the tenant's logo and name** (tenant branding settings) | Plus version, parent, approval trail and a content fingerprint |
| DC-26 | **No relationship to the other system** | Our own screens, numbering and PDF; nothing imported from it |
| DC-27 | **Numbering for projects without a ticket number** (2026-11-07): `PRJ-` + the first 8 characters of the project id, e.g. `PRJ-0A0000A1-MBOQ-0001` | Every project can be numbered; numbers are stable and unique |
| DC-28 | **Which projects are under Engineering › Projects** (2026-11-07) | `project_type` in {infrastructure, cable_upgrade, olt_installation} **or owns a design**; others under Tasks. Computed rule, no migration (user, 2026-11-07). Chunk C.3 |
| DC-29 | **BOQs and Product catalogue placement** (2026-11-07) | Own entries under Engineering (user, 2026-11-07). Chunk C.1 |
| DC-30 | **FTTx Designer becomes part of Projects** (2026-11-07) | A project houses all planning and design: Auto (hybrid: engine then manual adjustment with recalculation, e.g. 2 m → 3.5 m replaces the length everywhere) and Manual (place step by step; import homepasses, poles, handholes/manholes, later underground routes). Every design has its BOQ link (user, 2026-11-07). Chunk C.5–C.7 |
| DC-31 | **FTTx routes and legacy runs** (2026-11-07) | Routes kept and lead into the project; runs linked to a design appear under its project; unlinked runs attached per run by an engineer, no bulk move or invented history. Chunk C.5 |
| DC-32 | **New or existing imported structures** (2026-11-07) | Keywords in an import decide whether a structure is new (bought) or already exists in the database (reused). The user will supply the keywords later; an existing-match must resolve to a real tenant asset, otherwise a named error. Chunk C.7 |
| DC-33 | **Field tolerances** (2026-11-09; confirmed by the user) | A device moved more than **2 m**, or a cable whose length changes by more than **max(5 m, 5 %)** of its designed length, needs an approved variation. **Substitutions and connection changes are scope changes and always need one.** A tenant overrides the numbers in `settings.field_tolerances`. Chunk 3.3 |
| DC-34 | **Required tests per type** (2026-11-09; confirmed by the user) | FDT and FAT: **OPTICAL_POWER**. Closure: **SPLICE_LOSS**. Feeder, distribution and box-to-box cables: **OTDR**. Drops, poles and others: none. A tenant overrides these in `settings.required_tests`. Chunk 3.4 |
| DC-35 | **Where evidence bytes live** (2026-11-09; confirmed by the user) | In the database (`field_evidence_content`), up to **10 MB** per file, for now. Moving them to object storage is a production decision (6.5 / release). Chunk 3.4 |
| DC-36 | **Where material issue/return records come from** (user, 2026-11-11) | Recorded **in OpSyn**: issues and returns against a construction package's released BOQ lines, with who, when, quantity and reason. An import/API for an external stores system can later write the same records. Chunk 4.2 |
| DC-37 | **Bulk cable spare** (user, 2026-11-11; resolves U12) | The length class's minimum spare is **material to return**: it is issued with the cable, it is not installed, and whatever isn't installed is expected back in stores. The as-built BOQ keeps installed metres only; installed/reported quantities exclude the spare; 4.2 reports unreturned material as a variance. Chunk 4.2 |
| DC-38 | **Required inspections before acceptance** (user, 2026-11-11) | Each package needs a **FINAL** site inspection with result PASS and complete (uploaded, hash-verified) evidence, recorded by someone **other than the person who accepts**. A tenant can require more inspection kinds in `settings.required_inspections` (like required tests, DC-34). Chunk 4.3 |
| DC-39 | **Closing a blocking defect** (user, 2026-11-11) | Anyone with construction rights records the **fix** (note + complete evidence); **someone other than the fixer verifies** it closed. An approver may instead **waive** it with a written reason, kept in the audit. An open or fixed-but-unverified blocking defect blocks acceptance. Chunk 4.3 |
| DC-40 | **How a design is split into packages** (user, 2026-11-13) | **Both**: the system proposes packages by FDT area (an FDT and everything it feeds, plus the feeder side), and the engineer can adjust the items before releasing. Releasing the whole design as one package still works. Chunk 4.4 |
| DC-41 | **Dependencies between packages** (user, 2026-11-13) | **Derived from connectivity plus manual additions**: a package depends on the package that holds what its cables connect to; an engineer can add a dependency with a reason but can't remove a physical one. Chunk 4.4 |
| DC-42 | **What an unfinished upstream package blocks** (user, 2026-11-13) | **Handover only**: a downstream package can be released, built, inspected and accepted in parallel; it can't be handed over to the live network until every package it depends on is in service. Chunk 4.4 |
| DC-8 (decided) | **Offline field capture** (user, 2026-11-14) | **Covered by the infrastructure field-collection workstream** (ODK Central, `backend/app/modules/field_collection/`), which captures offline and forwards to the lifecycle's field submissions. Chunk 4.5 only makes those submissions land in the right construction package now that a design can have several (0130). No offline queue is built in the web app |
| DC-43 | **How ducts are recorded** (user, 2026-11-14) | **Their own records**: a duct is a linear record drawn on the map (size, sub-ducts, owner, status) with a lifecycle like a cable; a cable records which duct sections it runs through, in order. Box-on-pole and equipment-at-site are explicit relations too; **none is inferred from proximity**. Basis for duct capacity (5.4) and duct BOQ lines. Chunk 5.2 |
| DC-44 | **What a maintenance work item is** (user, 2026-11-15) | **A ticket in Tasks**, linked to the live assets it concerns. A maintenance change set is opened from the ticket and its provenance names the ticket. Chunk 5.5 |
| DC-45 | **What may still be edited directly on live plant** (user, 2026-11-15) | **Records direct, plant via change set**: names, notes, attributes, ducts / mountings, fibre terminations, splices, reservations and observations stay direct (audited). Changes to the plant itself -- moving it, its type or capacity, faulty / repaired, replacing, retiring -- only through a maintenance change set. Chunk 5.5 |
| DC-46 | **Who approves a maintenance change set** (user, 2026-11-15) | **One other person**: one approval by someone other than its author (as DC-39), then published as a handover batch with provenance. Chunk 5.5 |
| DC-32 (decided) | **Import keywords are per organisation, set in the frontend** (user, 2026-11-16) | OpSyn is multi-tenant: each organisation names new and existing structures its own way. So the keywords are **not a fixed list**: each tenant keeps its own, managed from the frontend like the product catalogue (DC-20) -- by whoever holds the permission the administrator grants. Per tenant: for each import layer (homepass, pole, handhole, manhole), the attribute to read and the keywords meaning **new** (to be built and bought) and **existing** (already in the inventory: reused, not bought), matched case-insensitively. Rules kept from DC-32: an existing-match must resolve to a real tenant asset (else a named error, never a guess); a feature with no keyword is reported, not silently classified; a keyword in both lists is refused. **Refined by the user 2026-11-18: no keywords for homepasses** -- homepasses are not designed to move to the live map, so keywords apply to poles, handholes and manholes. Chunk C.7 |

## 5. Revised chunk sequence

This replaces the provisional Group 1–6 rows in the ledger. Each chunk has one behavioural outcome. Chunks with UI include their
own Playwright journey; UI is not deferred to the end. Strict xfails added in 0.4 are the acceptance tests for the chunks
that fix them: the marker must be removed and the test pass.

| # | Outcome | Depends | Acceptance (behavioural) | Migration |
|---|---|---|---|---|
| 0.6 | Lifecycle suites self-contained and run in CI | DC-2 | All lifecycle `*_db.py` suites pass from an empty migrated DB plus `seed.py`, with no hand-inserted rows (PF-1 gone). `docker-compose.test.yml` runs them; CI output shows them executed, not skipped | — |
| 0.7 | Auto-design engine defect (PF-2) fixed | DC-1, 0.6 | Reproduction, bisect result and root cause recorded. The 6 baseline auto/recalc tests pass. The reference auto-path xfail flips to pass (marker removed). A regression test pins the fixed behaviour; road numbering is deterministic or shown to be irrelevant | — |
| 1.0 | Tenant-safe references | DC-14 | As `opsyn_app`, a lifecycle row referencing another tenant's asset, cable, port or design is **refused by the database**. The T1 xfail is removed. Existing suites stay green. Migration upgrade, downgrade and upgrade rehearsed on a disposable DB | 0110 (composite keys or check triggers) |
| 1.1 | Lifecycle state machine consistent | — | Reject and withdraw use legal transitions (or `TRANSITIONS` gains the documented edge). A test asserts every bulk lifecycle change is a legal move | — |
| 1.2 | Approval decisions are concurrency-safe and revision-checked | 1.1 | Two concurrent decisions on one step: exactly one succeeds, the other gets 409. A decision on a request whose version is no longer current gets 409 | — |
| 1.3 | Promotion keeps per-feature lineage | DC-3, DC-7 | The A.2 xfail is removed: promoted rows keep their own `lineage_id`, and the design of origin is recorded separately | 0111 (if a column is needed) |
| 1.4 | Existing assets reused, not duplicated (auto path) | 0.7, 1.3, DC-7 | Engine "existing" poles become reuse references to the live asset, not new rows. After promotion the D6 xfails pass: one live pole with its original id, and the approved BOQ doesn't purchase it | next free |
| 1.5 | Manual reuse, modify and retire of live assets, with classified revision compare **plus UI** | 1.4, DC-6 | Manual ops can reference, propose modifying or retiring a live asset; validation applies; compare shows add, modify, reuse and remove. Playwright: open the reference design, reuse the existing pole, see it classified as "reuse" in compare, reload, persisted | possibly |
| 1.6 | Shared validation proven across auto, manual and import | 0.7 | The same defect introduced through each of the three paths gives the same finding (code, severity, feature) | — |
| 1.7 | Frozen revisions immutable in the database | — | An UPDATE of a frozen `design_versions` snapshot is refused by the DB; restore still creates a new version | next free |
| 2.1 | Revision-bound BOQ baseline with feature lineage (DC-5) | 1.4 | Submitting a BOQ writes relational lines bound to the exact design version, each with source feature ids (many-to-many), rule and version, origin and unit, using Decimal. Regenerating the same version is idempotent. Existing payload approvals are backfilled and verified | next free |
| 2.2 | Lengths and allowances | 2.1 | Route length, engineering requirement and installed length are distinct. Each allowance (slack, loops) is one recorded line, applied once. Fixture quantities match independent hand or geodesic computation | possibly |
| 2.3 | Catalogue mapping and frozen cost baseline (DC-11) | 2.1 | Lines map to catalogue products. The approved baseline snapshots rate, currency and date. A later rate change doesn't alter the approved cost | possibly |
| 2.4 | Manual overrides survive regeneration | 2.1 | An override with a reason persists across regeneration; overrides without a reason are refused | — |
| 2.5 | BOQ workspace UI | 2.1–2.4 | Playwright: open the BOQ, drill a line to its source features on the map, add an override, submit, approve as another user, reload, and see the frozen baseline | — |
| 2.6 | Release compatibility on relational baselines | 2.1 | Estimates are allowed before approval. Release requires the approved design version **and** a baseline bound to it. Mismatch gives 409 with reasons | — |
| 3.1 | Construction package release (DC-4, DC-9) **plus UI** | 2.6 | A package references the exact design version and baseline. Release is blocked on incompatible revisions. Playwright release dialog shows exactly what is released | next free |
| 3.2 | Field submissions separate from working rows | 3.1 | Captured geometry, substitution or connection change creates a submission; working rows are unchanged until review. Point, line and connection are all covered | next free |
| 3.3 | Variation approval | 3.2 | A submission outside tolerance requires an approved variation before acceptance. An unapproved variation blocks acceptance | possibly |
| 3.4 | Tests, evidence and separation of duties (DC-10) | 3.2 | Required tests per asset type. Evidence counts only when its upload is complete. The installer can't verify their own work | possibly |
| 3.5 | As-built acceptance creates revision B **plus UI** | 3.3, 3.4 | Acceptance blocked until variations, tests and blocking defects are clear. Revision B frozen; design A preserved. Playwright review-and-accept journey | — |
| 3.6 | Atomic, idempotent handover batch | 3.5, 1.3, 1.4 | The H1 xfail is removed: a repeat returns the prior batch. An injected mid-apply failure leaves no partial update. A concurrent live-asset change is detected (reconciliation, not overwrite). The proposed→operational id map is recorded. The event is written after commit | next free |
| 3.7 | Reference journey end to end | 3.6 | Saved Playwright plus DB journey of review plan §15 on the fixture, including the negative cases | — |
| 4.1 | Reported, verified and accepted progress quantities | 3.7 | Per-line quantity states reconcile to the baseline | possibly |
| 4.2 | Material issue and return reconciliation | 4.1 | Issued − returned − installed variance is reported per line | next free |
| 4.3 | Defects and inspections | 3.5 | Blocking defects block acceptance; inspections are recorded with actor and evidence | next free |
| 4.4 | Multiple packages, dependencies, partial handover | 3.6 | A downstream package can't activate before its upstream is in service | possibly |
| 4.5 | Offline and queued field capture (if DC-8 requires it) | 3.2, DC-8 | Retries with the same op id create no duplicates; stale-base edits create visible conflicts; attachment upload is part of sync | possibly |
| 5.1 | Asset history from construction to maintenance (UI) | 3.6 | Asset timeline shows creation, handover batch, changes and actors; Playwright | — |
| 5.2 | Containment and support relations | 1.0 | Cable-in-duct, box-on-pole and equipment-at-site are explicit; proximity never infers them | next free |
| 5.3 | Fibre and port path tracing | 5.2 | A known fibre path OLT port → splices → FAT port is traceable | next free |
| 5.4 | Capacity measures and reservations | 5.3 | Design, installed, reserved, allocated and observed are distinct, each with a source. Double allocation is refused; reservations have an owner and expiry | next free |
| 5.5 | Maintenance and fault changes with provenance | 3.6, 5.1 | A maintenance work item changes a live asset only through a controlled change set published like a handover, keeping provenance | possibly |
| 6.1 | Tenant boundary sweep | 1.0 | API, tiles, Celery jobs, exports and attachments are tested for cross-tenant denial and missing-context behaviour | — |
| 6.2 | Legacy `infrastructure_*` reconciliation (DC-3) | 6.1 | Mirror or retire with recorded provenance and confidence; no invented project history | possibly |
| 6.3 | Upgrade, backfill and downgrade rehearsal | all migrations | All new migrations rehearsed on a disposable DB with representative data, plus recovery | — |
| 6.4 | Integration contracts | 3.6 | Outbox and event contracts documented and tested | — |
| 6.5 | Scale and performance (DC-12) | 6.3 | Measured against agreed targets; queue and caching decisions made only from measurements | — |
| 6.6 | Release and rollback runbook, risk list | all | Runbook plus unresolved-risk list; production release remains a separate authorised action | — |
| F | Final report | all | `final-report.md` by chunk | — |
