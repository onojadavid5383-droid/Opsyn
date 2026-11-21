# OpSyn GIS Infrastructure Lifecycle — Review and Restructuring Plan

**Version:** 1.0  
**Date:** 2026-11-04  
**Status:** Proposed architecture and delivery plan for review  
**Scope:** Design, BOQ, construction, as-built acceptance, infrastructure management, and their integration with work management.

**Scope correction reviewed 2026-11-07 (Africa/Lagos):** Read [Module classification addendum](Module_Restructuring_Classification_Addendum.md) alongside this plan. It restores Tasks (Internal and External) and Engineering (Infrastructure and Projects), with Auto and Manual design methods inside project Design. Its classification requirements supersede conflicting task-unification exclusions in reconciliation/DC-4; existing lifecycle controls remain applicable. This is a planning correction, not evidence of implementation.

Related documents:
- [Original module restructuring plan](Module_Restructuring_Plan.md)
- [Existing phased implementation plan](Module_Restructuring_Implementation_Phases.md)
- [FTTx Designer integration plan](FTTx_Designer_Web_Integration_Plan.md)

This document proposes how to revise the two restructuring documents. It does not assert that the described capabilities are implemented or authorise production migration. Existing implementation must be assessed before selecting schema or API changes.

## 1. Product intent

OpSyn should provide a shared GIS workspace for planning, designing, estimating, constructing, commissioning, and managing infrastructure. Each project must preserve traceable relationships between surveyed conditions, design revisions, approved quantities and costs, construction work, verified as-built records, and operational assets.

Users should be able to answer:

1. What exists here, how reliable is the record, and what capacity is available?
2. What do we propose to build, and why?
3. What quantities and costs does that proposal require?
4. What exactly was approved and released to the contractor or crew?
5. What has actually been installed, inspected, and tested?
6. How does the installation differ from the approved design and BOQ?
7. Which accepted assets are operational, and what services depend on them?
8. What needs maintenance, expansion, replacement, or retirement?

The first delivery target is an FTTx workflow. Shared lifecycle concepts should support other infrastructure types without prematurely implementing a generic GIS platform for every industry.

## 2. Review findings and required changes

| Topic | Gap in the existing proposal | Required revision |
|---|---|---|
| Product structure | Navigation and screen organisation lead the architecture | Define records, ownership, lifecycle, and approval gates first |
| Projects and tasks | Cross-department work is conflated with projects | Separate genuine projects from requests, tasks, and work orders |
| Design | Automatic and manual design are presented as separate destinations | Use one design workspace and model, with multiple creation methods |
| Survey | Input uploads substitute for an explicit survey workflow | Record provenance, accuracy, observations, verification, and constraints |
| BOQ | Design linkage is insufficiently revision-specific | Tie every approved BOQ baseline to an immutable design revision |
| Construction | Proposed/completed statuses omit execution controls | Introduce packages, quantities, inspections, material movements, and variations |
| As-built | Documentation is deferred until deployment completion | Capture actual installation progressively and verify it before acceptance |
| Handover | Updating inventory is described without reconciliation rules | Define controlled, transactional, retry-safe publication |
| Operations | Capacity monitoring is narrower than infrastructure management | Include connectivity, condition, work history, maintenance, and retirement |
| GIS | Map features are not enough to describe a telecom network | Model geography, physical assets, containment, and logical connectivity |
| Delivery | Large schema/frontend phases defer complete workflow validation | Deliver small working journeys with behavioural checks after every chunk |

## 3. Existing implementation: evidence and review boundary

The initial review sampled source files; it did not run application workflows, migrations, or the database. File presence establishes an implementation starting point, not operational completeness.

| Evidence | Observation | Follow-up required |
|---|---|---|
| `backend/alembic/versions/0090_design_container.py` | Existing design container, inputs, versions, issues, and operation-log schema | Verify current revision behaviour, immutability, and API coverage |
| `backend/alembic/versions/0099_engineering_boq_schema.py` | BOQ/product tables and design deployment fields already exist | Assess services, frontend, revision linkage, approval enforcement, and tenancy |
| `backend/app/modules/design/boq_service.py` | Computes working-set asset quantities and engine-derived street BOQ | Reconcile these quantities with commercial BOQ records and costing |
| `backend/app/modules/design/` | Contains automatic generation, editing operations, routing, validation, and version services | Trace shared model and rules across automatic, manual, and imported designs |
| `backend/app/modules/deployment/` | Router and service files exist | Inspect actual deployment/as-built capabilities before adding replacements |
| Original plan SQL | Mixes `designs` and `project_designs`; examples differ from migration 0090 statuses and geometry | Rewrite against verified current schema |
| Original migration proposal | Assigns engineering work to revision 0084, already used for username uniqueness | Allocate new revisions from the actual migration graph |
| Existing 42-phase plan | Assumes numbered migrations and implementation steps without current-state reconciliation | Replace assumptions with capability gaps and dependency-based chunks |

Before implementation, produce a capability matrix with: capability, source references, current behaviour, test evidence, gap, intended change, dependencies, and migration impact. Classify each capability as verified working, partial, missing, or unverified.

## 4. Domain boundaries and ownership

| Domain | Owns | Relationships |
|---|---|---|
| Projects and delivery | Scope, geography, budget, packages, delivery milestones, acceptance, closure | References designs, BOQs, work orders, and handed-over assets |
| Design | Alternatives, revisions, inputs, constraints, calculations, validation, engineering approval | References existing assets and proposes additions/changes/removals |
| Quantity and commercial control | Measurement rules, catalogue mappings, rates, BOQ revisions, variations, reconciliation | References exact design revisions and work packages |
| Construction and fieldwork | Assignments, installed quantities, observations, inspections, redlines, evidence | Executes an approved package baseline |
| Network and infrastructure | Authoritative assets, connectivity, capacity, condition, lifecycle history | Receives accepted changes and supports operational work |
| Work management | Requests, tasks, work orders, assignment, handovers, deadlines, notifications | Links work to domain records without replacing their state machines |

One project can have multiple designs, alternatives, approved revisions, BOQs, and construction packages. One asset can participate in many projects and maintenance jobs over its lifetime.

Task completion does not itself approve a design, accept construction, or activate an asset. Those transitions require domain-specific permissions and evidence.

Define requester type, department routing, contractor involvement, and project association separately. Reassess whether the existing internal/external terminology should remain visible to users.

## 5. End-to-end workflow and gates

```mermaid
flowchart LR
    A[Demand and feasibility] --> B[Survey and constraints]
    B --> C[Design and validation]
    C --> D[BOQ and baseline approval]
    D --> E[Construction release]
    E --> F[Installation and field capture]
    F --> G[Testing and as-built acceptance]
    G --> H[Operational handover]
    H --> I[Maintenance and expansion]
    I --> A
    F --> J[Change request]
    J --> C
```

| Stage | Required output | Gate and accountable role |
|---|---|---|
| Demand/feasibility | Need, boundary, existing-network context, options, preliminary estimate | Sponsor authorises scope |
| Survey | Verified observations, constraints, coordinates, accuracy, source evidence | Survey lead accepts input quality |
| Design | Versioned physical/logical design, calculations, unresolved issues, drawings | Engineering reviewer approves a specific revision |
| BOQ | Quantities, calculation lineage, rate snapshot, currency, assumptions, exclusions | Commercial/budget approver accepts a specific baseline |
| Release | Compatible approved design and BOQ, access/permits, material readiness, assigned package | Delivery manager releases construction package |
| Construction | Actual geometry, installed quantities, materials, inspections, redlines, defects | Supervisor verifies work progressively |
| Acceptance | Reviewed as-built revision, required tests, approved deviations, resolved blocking defects | Authorised engineer accepts package |
| Handover | Validated asset/connectivity changes, identifiers, documentation, operational owner | Operations accepts publication and readiness |
| Operations | Capacity, condition, maintenance/fault history, controlled changes | Asset/network owner governs lifecycle |

Support partial handover by independently accepted package. Define cross-package dependencies so an incomplete upstream connection prevents an invalid downstream activation. Track accepted, commissioned, and in-service separately where operational procedures require them.

## 6. Shared GIS and network foundation

### 6.1 Core records

- Physical infrastructure: sites, poles, ducts, chambers, cabinets, cables, closures, splitters, FATs, FDTs, and OLT equipment.
- Logical network: fibres, ports, splices, terminations, splitter connectivity, and service-path relationships.
- Geographic context: roads, premises/homepasses, boundaries, constraints, survey observations, and source datasets.
- Delivery records: design revisions, BOQ revisions, construction packages, field submissions, tests, acceptance, and handover batches.

Use explicit containment and support relationships: a cable occupies a duct; a box is mounted on a pole; equipment is housed at a site. Crossing geometries do not automatically establish network connections.

Keep stable identifiers and lineage from proposed features to accepted assets. Referencing an existing asset must not duplicate it. Existing infrastructure used as design context must not automatically become a newly purchased BOQ item.

### 6.2 GIS controls

Define coordinate reference systems, distance/area measurement methods, accuracy requirements by feature type, geometry validity, snapping tolerances, source licences, timestamps, and provenance. Preserve original imports and report rejected or transformed records.

Separate route length, engineering cable requirement, and installed cable measurement. Latitude/longitude coordinates must not be treated as metre-based geometry. Define when elevation, slack, sag, and installation allowances apply and avoid counting the same allowance twice.

Use spatial indexes, bounded map queries, and suitable layer delivery for expected data volumes. Agree scale targets and latency budgets before selecting rendering or caching changes.

Support an initial practical GIS exchange set, such as GeoPackage, GeoJSON, KML, and tabular import/export where needed. Preserve feature identifiers and validate round trips. Assess QGIS/field-tool integration before rebuilding advanced desktop GIS functions.

## 7. Design workspace and change control

Automatic generation, manual editing, and import must produce the same editable design representation and use the same engineering validation rules. Automatic output remains subject to review.

The workspace should provide existing-network context, editable proposed layers, properties, connectivity inspection, validation findings, version comparison, quantities, and drawing/report export.

Freeze approved revisions and their input/configuration provenance. Later edits create a new revision. Record the actual design revision being reviewed and prevent approval of a stale revision after concurrent edits.

Model proposed additions, modifications, reuse, and removals explicitly. Revalidate a proposed change against the current operational network before construction release and publication; an old design cannot assume current capacity remains available. Define reservation ownership, expiry, and release rules where shared capacity must be reserved.

Essential early tools: placement, vertex editing, snapping, measurement, routing, undo/redo, attributes, topology/connectivity checks, and revision comparison. Schedule advanced CAD commands, terrain rendering, and viewsheds according to validated operational needs.

## 8. BOQ, costs, procurement, and materials

Allow estimates during design. Freeze construction BOQs against approved design revisions; avoid circular rules that prohibit estimating until design approval.

Each generated line must retain source features, revision, calculation rule/version, unit, allowances, and catalogue mapping. Model many-to-many lineage: many route segments may contribute to one aggregate BOQ line, and one feature may generate several material/labour lines.

Use a catalogue spanning equipment, materials, civil works, labour, testing, permits, and services. Record quantity origin separately: derived, allowance, or manual. Manual adjustments require a reason and must survive regeneration through explicit overrides or exceptions.

Approved cost baselines preserve currency, rate source/date, unit conversions, rounding, taxes and contingency treatment, and approval history. Rate changes must not silently rewrite approved costs.

Track estimated, approved, committed/purchased, issued, returned, verified installed, and accepted final quantities separately. Changes after release follow a variation process with scope, cost, schedule, and approval impact. Procurement and stores may remain external systems with clearly owned integration contracts.

## 9. Construction and progressive as-built capture

Release bounded work packages with exact drawing/design/BOQ revisions, map area, tasks, resources, inspection requirements, and dependencies.

Field teams record actual point/line/polygon geometry, connections, identifiers, installation dates, photos, material usage, and test evidence. Store observation accuracy and verification status; raw field submissions do not immediately overwrite operational inventory.

Provide offline packages and queued edits where field connectivity requires them. Preserve operation identifiers for retry-safe synchronisation, detect concurrent changes, and provide conflict resolution. Treat attachments and their upload status as part of synchronisation.

Compute progress from defined quantities or weighted milestones and distinguish reported, verified, and accepted progress. Record defects and blocking punch-list items. Validate required tests against the asset/package type, including optical and continuity evidence where applicable.

As-built comparison must identify additions, removals, changed routes, equipment substitutions, connectivity changes, and quantity/cost differences. A single variance percentage is insufficient.

## 10. Acceptance and operational publication

Acceptance verifies completeness, connectivity, required evidence, authorised deviations, and resolution of blocking defects. Separate field submission from reviewer acceptance through permissions and audit records.

Publication applies an accepted change set to operational inventory:

1. Verify approval, package dependencies, tenancy, identifiers, and current target revisions.
2. Validate geometry, connections, capacity, and existing-asset references.
3. Apply additions, updates, and retirements atomically with provenance.
4. Record the handover batch and map proposed identities to operational identities.
5. Publish notifications/integration events reliably after durable state change.

Repeated publication must return the prior result without duplicate assets. Concurrent projects changing the same asset must trigger reconciliation rather than silent overwrite. Failed publication must leave no partial network update. Corrections after successful handover require an audited compensating change; never erase historical acceptance to simulate rollback.

## 11. Infrastructure management after handover

The operational workspace should support asset search and maps, containment, connection tracing, capacity allocation, condition, inspections, maintenance work orders, faults, replacement, and retirement history.

Distinguish design capacity, installed capacity, reserved capacity, allocated capacity, and observed operational utilisation. Name the source of each; geometric inventory alone does not establish live utilisation.

Connect fault/maintenance work to affected assets and, where topology permits, downstream services. Maintenance changes that alter network records follow controlled verification/publication. Define integration ownership for monitoring, OLT platforms, customers/services, procurement, and stores.

## 12. User navigation

Organise around user work while sharing the underlying records:

```text
Engineering
  Overview
  Projects
    Project workspace
      Scope and survey
      Design revisions
      BOQ and cost baselines
      Construction packages
      Field progress and variations
      As-built, tests and acceptance
      Handover and history
  Network and infrastructure
    Map and asset inventory
    Connectivity and capacity
    Inspections, maintenance and faults
    Lifecycle and change history
  Catalogues and engineering rules

Work management
  My work
  Team and department queues
  Tasks and work orders
  Approvals and inspections
  Schedule and reporting
```

Map, table, and project views should open the same records. Lifecycle layers and filters must make proposed, under-construction, accepted, and operational infrastructure visibly distinguishable.

## 13. Security, governance, and migration

Enforce tenant boundaries across relational links, spatial queries, attachments, background jobs, exports, and integrations. Tenant fields alone are insufficient: test actual cross-tenant access denial and missing-context behaviour.

Define who can edit, submit, approve, release, accept, publish, and retire. Apply appropriate separation of duties, geographic/package access, contractor access boundaries, and time-limited assignments. Audit transitions, overrides, calculations, and evidence changes.

Reuse existing records and services where viable. Allocate migrations from the current Alembic graph, use additive changes and explicit backfills, and validate data relationships before cutover. Preserve external contracts through adapters where required. Introduce dual-writing only with named ownership, reconciliation, and failure-recovery rules.

For legacy inventory without project history, retain it as existing infrastructure with recorded provenance and confidence; do not invent historical approvals. Retain accepted project history independently of archival/deletion behaviour for design workspaces.

## 14. Revised implementation chunks

Replace the current 42-phase sequencing after the capability assessment. Keep implementation chunks small enough to review and validate; split any row below into smaller increments where needed.

| Chunk | Outcome | Required behavioural evidence |
|---|---|---|
| 0 — Baseline assessment | Verified capability/gap map and reproducible demonstration dataset | Existing relevant checks run; actual available journey and failures recorded |
| 1 — Identity and revisions | Stable feature lineage, shared design representation, immutable approved revision | Manual/automatic edits use shared rules; stale approval rejected; existing asset reuse creates no duplicate |
| 2 — Quantity and commercial baseline | Traceable generated quantities and revision-bound BOQ approval | Known route yields expected quantities; regeneration avoids duplicates; approved rates/quantities remain frozen |
| 3 — First complete delivery journey | Small package moves through release, field capture, acceptance, and inventory publication | Revision mismatch blocks release; accepted point/line/connection changes publish once; rejected evidence cannot publish |
| 4 — Construction controls | Progressive work verification, variations, inspections, offline recovery, partial handover | Unapproved variation blocked; offline retry produces no duplicates; dependency blocks premature activation |
| 5 — Operational management | Connectivity/capacity views and maintenance change history | Trace a known path; prevent conflicting capacity allocation; verified maintenance updates preserve provenance |
| 6 — Migration and production readiness | Reconciled legacy records, integrations, access controls, agreed scale | Upgrade/backfill rehearsal; tenant isolation; interrupted handover recovery; representative load checks |

Expand the operational scope gradually. The first complete journey may use simple material records and online field capture; offline and external procurement integrations should not delay proving the core lifecycle.

After every implementation chunk, run its behavioural checks plus affected regression checks, resolve introduced failures, and report changed files, before/after outcomes, exact commands/results, and limitations. Do not report an unexecuted check as passed. Finish with a report organised by the same chunks.

## 15. Reference acceptance scenario

Use a deterministic small FTTx fixture containing an existing pole, an OLT connection, a closure, proposed distribution equipment, cables, and premises.

1. Create a project and verified survey context; reference the existing pole.
2. Generate a design and manually adjust a route using the same validation rules.
3. Approve revision A and a BOQ whose quantities can be independently checked.
4. Release a package referencing those exact approvals.
5. Record a different installed cable route and an equipment substitution in the field.
6. Block acceptance until required variation approvals, tests, and inspections are complete.
7. Accept revision B as the as-built record while preserving revision A.
8. Publish once, then repeat the request and verify there are no duplicates.
9. Verify the existing pole retains its identity and the resulting logical path is traceable.
10. Reconcile baseline and installed quantities, including issued/returned materials where supported.
11. Complete a maintenance change and verify asset history remains traceable to construction.

Negative cases: stale design approval, incompatible BOQ revision, unauthorised acceptance, cross-tenant reference, invalid connection, occupied capacity, conflicting concurrent asset update, incomplete attachment upload, and interrupted publication.

## 16. Decisions to record during review

These decisions should be explicit before the affected implementation chunk; independent assessment work can continue meanwhile.

| Decision | Proposed starting position |
|---|---|
| Initial domain scope | FTTx first, with reusable lifecycle foundations |
| Meaning of existing Projects records | Classify by business meaning; preserve genuine projects and route operational work to work management |
| Authoritative network records | Reuse verified existing network storage and add revision/lineage controls where needed |
| Design versus live editing | Isolated proposals with controlled operational publication |
| Commercial system ownership | OpSyn owns engineering quantities/baselines; procurement/finance ownership determined from actual integrations |
| Field delivery | Web/mobile workflow; assess existing field GIS interoperability and offline requirements |
| Operational handover unit | Accepted package with dependency checks |
| Approvals | Role- and transition-specific, with recorded separation-of-duty rules |
| Data-quality thresholds | Set by asset type and survey method; do not impose a universal variance target |
| Schedule | Estimate after capability assessment and a measured first vertical slice |

## 17. Deliverables and success measures

Review deliverables:
- Approved product vocabulary, lifecycle, domain ownership, and navigation.
- Evidence-based capability matrix and current-schema relationship diagram.
- Revision, connectivity, BOQ lineage, publication, and integration contracts.
- Updated main plan and replacement implementation sequence, with migration assumptions removed.
- Behavioural fixtures, acceptance gates, migration rehearsal, and reporting format.

Measure approval-to-release time, quantity-estimation error, verified progress, time from installation to accepted as-built, handover delay, inventory completeness, topology defects, duplicate publication count, and operational traceability. Establish baselines before setting targets. Treat variance as information to explain and approve; a low variance percentage alone does not prove accurate records.

## 18. Supporting references

These references informed the preceding architectural review; this document does not mandate their products or claim standards certification.

- [Esri: telecom network management](https://www.esri.com/en-us/industries/telecommunications/initiatives/next-gen-network-management) — GIS continuity across design, as-built records, and network operations.
- [PostGIS: ST_Length](https://postgis.net/docs/ST_Length.html) — measurement semantics and coordinate-system units.
- [QField project](https://github.com/opengisch/qfield/) — connected/offline field collection and synchronisation as an established field GIS workflow.
