# Infrastructure redesign implementation plan

Status: Draft for discussion and implementation sequencing  
Date: 12 November 2026  
Scope: Infrastructure tracking, infrastructure utilization, and configurable project monitoring

Complementary execution plan: [Field collection and monitoring integration workstream](INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md). It maps its chunks to this plan's requirements and verification gates, defines a separate worktree and file ownership for parallel work, and requires an implementation note after every chunk. Implementation is progressing in that isolated worktree; [execution notes and verification](../reports/infrastructure-implementation/WORKTREE_HANDOFF.md) distinguish verified shared integration through IF-4B.14 and disposable logical recovery in IF-4B.15 from remaining environment deployment, client/UI, domain and operational gates. This main plan remains the product authority and is not marked complete by isolated results.

## 1. Intended outcome

Build a reliable operational inventory for an existing organization, including organizations whose historical records are incomplete. Staff must be able to locate and manage infrastructure, reconcile customer assignments, assess serviceable capacity, and deliver projects through controlled departmental handovers.

Provide three separate map workspaces backed by shared records:

1. Infrastructure tracking: physical assets, connectivity, condition and history.
2. Utilization: occupied, reserved, unavailable and available resources.
3. Project monitoring: region, area and street polygons showing delivery and customer migration progress.

Project monitoring maps must use polygons only. Asset counts, customer counts and supporting evidence appear in panels and reports. Infrastructure and utilization maps remain separate and are accessible through authorized links.

## 2. Established requirements

- Model active and passive infrastructure, including equipment not listed in the initial examples.
- Represent equipment using reusable templates and installed instances, with realistic port layouts and physical containment.
- Support cables, buffer tubes/ribbons, fiber colors, splices, terminations, ducts and supporting civil structures.
- Allow controlled editing of all infrastructure records and relationships while preserving permanent internal identity.
- Support manual reconciliation of legacy records, including occupancy without complete customer or port identification.
- Keep offline service state separate from physical occupancy.
- Integrate bulk uploads, matching, conflict review, backups and recoverable history across the inventory.
- Expose restricted serviceability integration for coverage checking.
- Configure projects without coding each new project type.
- Use one accumulating project record with department-owned sections, rather than separate forms for every stage.
- Show a project in a departmental pipeline only after an authorized push to that department/unit.
- Block pushes until applicable required data, evidence and approvals are complete, or an authorized handover exception is approved and recorded.
- Separate infrastructure deployment completion from customer migration completion; configure migration as applicable for PCC migration and not applicable for expansion without migration.
- Reuse published project templates across projects and group related projects in monitoring portfolios.
- Design field forms in Opsyn, publish versioned XForms to a collection server, and collect deployment evidence using supported field clients, including offline collection.
- Configure departmental capabilities, staff role levels, assignments and ownership rules from the frontend.
- Provide customer migration charts over time.
- Restrict departmental visibility to required data, including through APIs, maps, reports, exports and attachments.

## 3. Existing implementation and discovery limits

The initial source review identified:

| Component | Existing foundation | Implementation direction |
|---|---|---|
| QGIS FTTx designer | Routing, architecture capacity profiles, optical calculations, support structures and cable core generation | Preserve the engineering engine; integrate through versioned inputs and outputs rather than rewriting it immediately. |
| `backend/app/modules/infrastructure` | Sites, nodes, ports, subscribers, capacity alerts, uploads and audit records | Inventory existing consumers and migrate responsibilities deliberately. |
| `backend/app/modules/network` | Assets, cables, ports, connections, fibers, geometries and design lineage | Preferred foundation for authoritative physical inventory, subject to detailed verification. |
| `backend/app/modules/form_builder` | Versioned schemas, field permissions, associations, submissions and dynamic schema support | Extend for the shared project record and validation; avoid requiring database changes for each project. |
| Projects and engineering | Pipeline templates, design, deployment and as-built services | Extend existing workflows and verify actual end-to-end behavior before adding parallel mechanisms. |
| Departmental authorization and workflows | Department feature grants, minimum role levels, role overrides, departmental workflow definitions and frontend workflow builder | Extend existing controls; verify permission precedence and record-level enforcement rather than creating parallel RBAC. |
| Field collection | `backend/DYNAMIC_FORM_BUILDER_PLAN_1.md` describes compatible field types and future mobile integration | Complete the XForm publication, collection-server adapter, submission and review lifecycle; field compatibility alone is not an implemented integration. |
| Frontend network map | Map, register, inspector and topology components | Reuse shared mapping utilities while keeping the three workspace states separate. |

This is a source-based planning assessment, not a completed runtime, security or production-readiness audit. Existing features, database constraints, telemetry integrations and promotion behavior need verification during discovery. No claim is made that all proposed capabilities are currently absent.

## 4. Architecture and ownership

### 4.1 Keep the current application structure initially

Retain the existing FastAPI, PostgreSQL/PostGIS, React, Redis and worker architecture. Implement clear domain service boundaries within the application before considering separate services. Use PostgreSQL transactions for authoritative changes and background workers for imports, notifications and integrations.

### 4.2 Define one owner for each fact

Create an ownership matrix for asset identity, geometry, physical connections, customer service assignment, occupancy, telemetry, project scope and workflow state.

Prefer the network inventory as the physical source of truth. Existing infrastructure tables must not remain independent writable copies of the same facts indefinitely. Introduce compatibility adapters or read projections, migrate consumers incrementally and reconcile mirrored records before retiring legacy write paths.

Inventory data owns physical facts. Telemetry owns observations. Utilization owns allocations and capacity policy. Projects own scope, work state and evidence. A project does not overwrite an asset's operational state merely because its workflow advances.

For this infrastructure initiative, SmartOLT is a historical customer-data source and a source of operational observations. Approved manual uploads and reconciliation establish the customer/service records authoritative for Opsyn assignments and migration monitoring. Do not automatically overwrite these records with unclean SmartOLT customer data. Review existing inbound customer/task automation and SmartOLT port synchronization against this ownership policy: external data may produce observations or reconciliation candidates, but must not silently replace accepted identities, physical assignments or capacity evidence. Existing unrelated customer onboarding workflows must be assessed before changing their behavior.

### 4.3 Identity and time

- Stable internal UUIDs; editable external codes with alias/history support.
- Tenant-aware uniqueness for business identifiers.
- Preserve design lineage and explicit replacement relationships.
- Store timestamps in UTC and display in the user's configured timezone.
- Distinguish event occurrence, recording, synchronization and verification times.
- Include record versions for optimistic concurrency checks.

### 4.4 Reliable events

Persist important domain events with the business transaction using a transactional outbox. Workers publish notifications and map updates after commit. Consumers must handle duplicates and retries without duplicate assignments, migrations or notifications. Realtime delivery is an update mechanism; the database remains authoritative.

## 5. Shared security, integrity and recovery foundation

### 5.1 Access model

Combine organization, geographic scope, role, department/unit assignment, field ownership and workflow state. Define capabilities for view, edit, bulk edit, upload, approve import, connect, relocate, publish template, push, verify, restore and export.

Department membership primarily grants access to the relevant pipeline and departmental capabilities. A user's role level, explicit capabilities, project/review assignment, record ownership and current state determine permitted actions. Department membership alone never grants approval of every project. Seniority must not implicitly grant every action.

| Action | Required policy |
|---|---|
| View departmental pipeline | Authorized departmental membership and record scope |
| View designs and charts | Explicit read capability; does not imply write access |
| Create/edit/run design | Separate capabilities granted to applicable departmental roles |
| Remove an item from an owned design | Creator/ownership check, item-edit permission and editable design state; preserve history |
| Approve/reject design | Separate reviewer/manager capability and applicable review assignment |
| Delete an entire design | Separate restricted capability; item deletion or ownership is insufficient |
| Change accepted design | Authorized reopening/revision with accepted history retained |

Provide frontend administration for department creation and subsequent policy changes, role capabilities within departments, individual exceptions, geographic/portfolio scope, field ownership, approval responsibilities and workflow routing. Imports, sensitive corrections, recovery, template publication and polygon creation/approval are assigned to authorized departmental roles, not hardcoded department names. Show an effective-permission preview and audit policy changes. Individual grants must not accidentally bypass departmental or state restrictions.

The current feature dependency permits administrator bypass and positive role overrides independently of department grants. Confirm and document precedence, delegation and separation-of-duty rules during discovery. Existing broad `forms.admin` and `settings.admin` publishing checks need assessment against granular publication capabilities. Enforce the resulting policy in backend operations, background integrations and frontend controls.

Departmental project assignment is required for ordinary pipeline visibility. Organization-wide GIS or management visibility must be an explicit grant, not an implicit consequence of membership. Backend policies must filter fields and records consistently. Hidden fields must not leak through validation errors, lookup responses, search, aggregates or downloadable files.

Provide explicitly granted organization-wide project status summaries to other departments: designed, pending, approved, deploying and completed, with distinct status definitions. Management receives these counts and authorized additional project detail. GIS receives comprehensive project/spatial visibility and authorized data extraction, including reported field infrastructure before acceptance. These summary views do not create departmental assignments or edit/approval rights. Unaccepted field geometry is available in the authorized project/design spatial workspace, clearly distinguished from accepted inventory; the project-monitoring map remains polygon-only. Accepted infrastructure becomes visible through normal infrastructure-tracking permissions after controlled promotion.

Verify existing row-level security and application authorization, including tenant context in background jobs and database roles. Use tenant-safe relationship validation or composite constraints so foreign keys cannot connect records belonging to different organizations.

### 5.2 Integrity and audit

- Audit changes with actor, source, time, reason, before/after values and correlation/import IDs.
- Protect audit history against ordinary edits and restrict sensitive data access.
- Use explicit lifecycle transitions instead of destructive removal of connected assets.
- Validate geometry, parent containment, connection compatibility and capacity dependencies.
- Prevent duplicate active allocations with database constraints and transactional locking where appropriate.
- Use optimistic concurrency to reject stale interactive edits with a useful conflict response.

### 5.3 Integration and upload security

Use scoped service identities, expiring credentials, rate limits, request validation and idempotency keys. Store device secrets outside ordinary asset metadata. Restrict outbound integration destinations to reduce server-side request forgery risk. Validate upload types, sizes, decompression limits and geometry complexity; protect downloads and spreadsheet exports appropriately. Treat configurable expressions and workflow rules as restricted declarative data, not executable user code.

### 5.4 Backup and recovery

Back up the database, attachments/object storage, published templates, workflow configuration and essential deployment configuration. Encrypt backups, restrict restore access and maintain an isolated backup copy. Coordinate database and attachment recovery points.

Adopt the following initial operational defaults. These are project targets based on established backup practices, not universal standards or a claim that the current deployment meets them.

| Control | Initial target |
|---|---|
| Copies | Three copies across two storage types, including one off-site and an immutable or offline backup copy |
| Database | Base backups plus continuous PostgreSQL WAL archiving for point-in-time recovery |
| PITR retention | Rolling 30-day recovery window, retaining all required base backups and WAL |
| Longer retention | Daily recovery points for 30 days and monthly recovery points for 12 months |
| Recovery point objective (RPO) | At most 15 minutes of lost committed server data |
| Recovery time objective (RTO) | Restore core service within four hours |
| Verification | Daily automated backup checks, monthly sample restores and quarterly full isolated recovery exercises |

Coordinate attachment versioning/replication and configuration backups with database recovery so the full system can meet these objectives. Monitor archive lag, missing backup objects and failed jobs. Unsynchronized work on field devices is outside server backup protection. Validate storage cost and recovery duration during discovery and restore rehearsals; any target revision requires an explicit recorded decision. Backup expiry is separate from operational record/audit retention.

A selective record recovery is a validated compensating operation with dependency checks, not a blind overwrite of current records.

Complementary [IF-4B.15 evidence](../reports/infrastructure-implementation/IF-4B.15-implementation-note.md) verifies a 144-table synthetic same-cluster logical restore, actual-host reads and RLS drift refusal/recovery. It does not establish the production backup, retention or measured RPO/RTO targets above.

## 6. Phase 1 — Infrastructure tracking and data reconciliation

### 6.1 Equipment catalog

Create versioned templates for OLT chassis/cards/PON ports, ODF panels/adapters, cabinets, splitter assemblies, closures, poles, handholes, manholes, ducts and other asset types.

Templates define manufacturer/model, dimensions, material, slots, trays, port roles, connector types, optical characteristics, capacities, visual layout and applicable specifications. Installed instances record actual modules, serial numbers, location, lifecycle and condition. Template changes must not silently change installed equipment; upgrades require a reviewed instance migration.

Separate enclosure positions from installed optical components. Support a splitter with one upstream input, eight customer outputs and one continuation output by declaring each role and its loss/power characteristics. Do not infer optical behavior from a label such as `1x9`. Account for bidirectional PON transmission when defining port direction semantics.

### 6.2 Physical inventory and connectivity

Extend the existing model where necessary for:

- Site/container → cabinet/rack → chassis/panel/tray → module/component → port.
- Cable → tube/ribbon → fiber → splice/termination → port.
- Structures and routes that support or contain cables and ducts.
- Replacement, hosting and connectivity as different relationship types.

Maintain selectable fiber identification schemes with numbers, labels and colors; support manufacturer variations and tracer markings. Store fiber condition separately from usage. Existing virtual fiber generation can remain where it reliably represents unrecorded fibers, with persistent rows for recorded assignments or exceptions.

Validate upstream paths and optical budgets using applicable equipment specifications. Support incomplete relationships explicitly; do not invent a cabinet or upstream connection because it is geographically nearest.

### 6.3 Asset management interface

Provide an asset register, search by present and previous identifiers, dedicated asset pages, editable attributes, geometry editing, connection diagrams, photos, documents, inspection history and project links. Interactive equipment diagrams expose ports and their assignments. Bulk changes use previews and validation.

Distinguish lifecycle, condition, telemetry/service state and record verification state. An asset can be installed, operationally unknown and awaiting record verification simultaneously.

### 6.4 Manual customer-to-box reconciliation

Confirmed 14 November 2026: one customer has exactly one service connection. Each service ID belongs to only one customer within the organization. Import/reconciliation must enforce both directions of this relationship; an unresolved or invalid import stays in review rather than creating an ambiguous operational assignment.

Searching a box shows its customer output capacity, identified assignments, reported occupancy, unidentified occupied positions, reservations, unavailable outputs and verification history.

Implement two actions:

**Update box**

1. Enter the physically connected customer total and customer IDs known to staff.
2. Show existing assignments and proposed changes.
3. Identify existing unknown occupancy versus newly installed connections.
4. Require explicit confirmation for removals; omissions are not automatic disconnections.
5. Save the observation, reconciliation result and audit history together.

**Add customer**

1. Look up the customer within the organization and applicable permissions.
2. Prevent duplicate assignment to the same service endpoint.
3. Offer assignment if currently unassigned.
4. If assigned elsewhere, offer authorized relocation or record correction.
5. Collect a new service address for a physical move; preserve the address for a pure data correction.
6. Validate destination capacity, then update old and new assignments atomically.

Preserve unique customer identity separately from service identity. Enforce tenant-aware service-ID uniqueness: two customers cannot share a service ID, and one service cannot have duplicate active physical assignments. Whether a customer can hold multiple distinct services remains a business decision; do not infer one-to-one cardinality from service-ID uniqueness. Keep these operational identities and constraints outside arbitrary configurable form fields.

Example: an eight-output box with six reported connections and four identified customers has two unidentified occupied outputs. Identifying another existing customer keeps total occupancy at six. A new physical connection raises it to seven.

Reported occupancy above capacity is stored as an unresolved discrepancy and blocks new allocation. A reported total below known active physical assignments also requires reconciliation; neither figure is silently discarded.

### 6.5 Imports and matching

Implement a shared import framework for asset types, cables, fibers, relationships, boundaries and customer assignments. Support CSV/XLSX for tabular data and an agreed initial GIS format, preferably GeoJSON or GeoPackage after checking current tooling.

Workflow: upload → map columns → validate → match → resolve conflicts → preview → approve where required → commit → reconcile/report.

Matching order:

1. Stable internal ID within the correct organization and inventory/design context.
2. Exact trusted external identifier or approved alias.
3. Supporting model, parent, location and relationship evidence for a suggested match.

Classify rows as new, unchanged, update, possible duplicate, conflict or invalid. Never automatically merge based only on proximity/name similarity. Preserve blank values by default; clearing requires an explicit instruction. Missing rows do not imply deletion. Show why a match was suggested.

Commit validated dependency groups transactionally. For large imports, use explicit resumable batches and record which batches committed; never imply a partially committed import was atomic. Repeated imports must be idempotent. Detect intervening edits between preview and commit.

### 6.6 Phase 1 acceptance

- A template can represent an ordinary 1×8 and the specified continuation-output assembly without code changes per model.
- Users can trace recorded connections down to fiber/port level and distinguish unknown topology.
- Manual reconciliation preserves unidentified occupancy.
- Relocations update both boxes atomically and preserve service history.
- Duplicate uploads do not duplicate assets or assignments.
- Conflicting/stale updates require resolution.
- Authorized record recovery preserves valid dependencies.
- An isolated database-and-attachment restore succeeds against agreed recovery objectives.

## 7. Phase 2 — Utilization and serviceability

### 7.1 Capacity accounting

Use allocations, physical occupancy observations, reservations and faults as the evidence for utilization. Maintain fast projections where needed, with reconciliation against authoritative records. Do not rely on freely editable used-capacity counters alone.

Track different resources independently: customer outputs, OLT/PON subscriber limits, optical budget, fibers, bandwidth, trays, duct space and structural capacity. An eight-customer-output splitter has eight customer positions regardless of its input and continuation ports.

For fully reconciled customer outputs, availability is the count of usable outputs that are neither occupied nor reserved. For aggregate-only records, calculate conservative provisional availability from reconciled counts and mark confidence. Do not subtract overlapping occupied/faulty categories twice. If conflicting data prevents a reliable answer, return unknown/review-required instead of promising capacity.

An offline customer retains its allocation until an authorized disconnection, relocation or correction releases it. Identifying an unknown existing connection must not increase occupancy.

### 7.2 Reservations and allocation lifecycle

Support available → reserved → installed/occupied → released, with expiry, cancellation and failure states. Allocate under database concurrency controls so two simultaneous requests cannot claim the same last output. Expired reservations release capacity through an idempotent worker and are checked during allocation as well.

### 7.3 Alerts and maintenance

Configure warning/critical thresholds by resource and equipment type. Notify on threshold crossing, stale reconciliation, contradictory counts and overcapacity. Deduplicate repeated alerts and record acknowledgement/resolution. Set recovery thresholds to avoid repeated alert toggling around a boundary.

Allow scheduled counts and authorized corrections. Record the source, effective date and verification state of every observation. Telemetry can flag discrepancies but does not automatically erase physical assignments.

### 7.4 Coverage checker integration

Provide a versioned serviceability API that accepts location/address and service requirements. Evaluate:

1. Authorized coverage/service-area membership.
2. Feasible route and drop-distance rules, rather than straight-line proximity alone.
3. Available customer output and upstream capacity.
4. Technology compatibility and optical budget.
5. Infrastructure readiness and data freshness/confidence.

Return ranked eligible alternatives and clear reasons when service is unavailable or needs survey. A nearby free splitter outside a feasible service area is not an eligible alternative. Separate a read-only check from a capacity reservation, since a check cannot guarantee capacity remains free.

Public responses expose minimal serviceability information, not customer IDs, detailed internal topology or device credentials. Confirmed initial policy, 14 November 2026: uncertain capacity returns survey-required and cannot be reserved until a completed survey verifies usable capacity. A survey task can be created immediately. Manager approval alone does not bypass this survey requirement. A future change to provisional reservations would require an explicitly approved policy with expiry and limits; it must not hide contradictory occupancy or permit physical overcapacity.

### 7.5 Utilization interface and acceptance

Provide a dedicated utilization map and register with resource filters, occupancy breakdown, thresholds and reconciliation links.

Acceptance:

- Offline customers do not free outputs.
- Unknown physical occupancy reduces provisional availability.
- Simultaneous allocation attempts cannot oversubscribe a resource.
- Expired/cancelled reservations release capacity exactly once.
- Coverage alternatives satisfy route, capacity and readiness policies.
- Unverified planned infrastructure is excluded from sellable capacity.
- Alerts and summaries reconcile with underlying assignments and observations.

## 8. Phase 3 — Configurable project monitoring

### 8.1 Project template and shared record

Use consistent terminology:

- **Project template:** reusable, published configuration of forms, phases, permissions, evidence, progress rules and charts.
- **Workflow definition:** departmental routing, transitions, gates and approvals used by the template.
- **Project portfolio:** monitoring workspace grouping related project instances, such as PCC Migration; it is the user's conceptual folder.
- **Project instance:** one delivery project bound to its published template version and configured workflow provenance.

Monitoring starts by selecting the relevant portfolio/template context, then shows its projects, charts and geographic drill-down. Support multiple templates and portfolios. A portfolio may initially be created alongside its template; preserve separate identities so grouping is not confused with workflow versioning. Aggregate across compatible template versions only with explicit status/metric mappings. Reuse existing pipeline templates and departmental workflows with a defined ownership/mapping model, rather than creating a competing workflow engine. The form builder defines fields; the workflow builder defines routing; project configuration combines these with supported operational rules.

Extend the existing project/pipeline and form-builder foundations with a versioned project configuration containing:

- Department/unit routing and applicable approval steps.
- One shared record schema with department-owned sections.
- Field visibility/editability, required evidence and handover validation rules.
- Deployment and optional customer migration phase definitions, including applicability and completion rules.
- Geographic scope and aggregation rules.
- Progress denominators, status meanings and polygon styles.

Provide a guided administrator interface to publish templates and test sample records. Instantiate projects from a published version. Rule changes to active projects require an explicit migration/review; old data retains its original schema/rule provenance.

The system is configurable within supported field, workflow, geometry and rule capabilities. A fundamentally new operation may still require a platform extension; users must not need code changes merely to configure another migration project.

### 8.2 Geography and scope baseline

Manage region → area → street polygon hierarchy with stable IDs and boundary versions. Validate geometry and define how overlaps, boundary crossings and unassigned assets are handled. A street polygon represents an agreed operational area, not an automatically buffered road without review.

Survey/design defines project scope using these polygons. Candidate existing infrastructure is selected spatially, then GIS/design confirms technology, eligibility and exceptions. Assets crossing boundaries require an explicit ownership/counting rule to prevent double counting.

Polygon creation and approval follow configured departmental permissions. Proposed counting policy, pending confirmation: assign one accountable street for whole-asset counts, retain spatial intersections for reporting, and apportion cable length by boundary intersection where appropriate. Deduplicate shared assets in portfolio totals; do not silently assign ambiguous assets using nearest geometry.

Freeze an approved baseline covering legacy assets, proposed infrastructure and customer migration targets. Preserve original and current approved scope. Permit provisional legacy records where surveys uncover incomplete data, with controlled reconciliation to permanent assets.

### 8.3 Departmental pipeline and handover engine

Separate the internal workflow plan from visible departmental assignments. A project does not appear in a destination pipeline merely because a future stage exists.

On Push:

1. Authorize the sender and destination transition.
2. Validate current record version and applicable required fields, relationships, evidence, approvals and blockers.
3. Return actionable missing-data errors if validation fails, with no destination assignment or notification.
4. On success, record a handover snapshot and transition history and create the receiving assignment in one transaction.
5. Publish the receiving notification through the outbox after commit.

The destination can accept or return with a reason according to configured rules. Returns explicitly route the work back and identify correction requirements. Parallel unit assignments must be explicit, with ownership and completion rules; never show every project to every department by default.

Departed units retain only the authorized historical view and edit permissions appropriate to the handover state. Outstanding assignment counts, search and notification payloads follow the same visibility rules.

Allow handover with outstanding work when an authorized approver accepts a sufficient recorded reason under the configured workflow. Free-text entry alone does not bypass validation. Record unmet requirements, affected scope, evidence, reason, approver, receiving responsibility and resolution deadline in the handover snapshot. Configure which requirements are exception-eligible and which remain blocking. Approval authorizes only the specified transition; outstanding requirements remain outstanding. It does not mark the project complete, approve deployment evidence or release unverified capacity. No universal exception categories are assumed: template publication must define the allowed policy, and absent that policy the normal gates apply.

### 8.4 Delivery phases

Default PCC sequence:

Survey/design → deployment → monitoring verification → deployment phase complete → customer migration → migration verification → closure.

Deployment teams capture actual quantities, equipment identities, locations, deviations and evidence. Verification accepts or returns submitted work. Accepted as-built data is promoted through controlled inventory services, preserving lineage and recording replacement relationships. Verify current promotion functionality and make retries idempotent.

Verified deployment releases migration street by street for PCC migration. A street's deployment status and polygon style change when all applicable items in its approved scope are deployed and accepted by the responsible department. Include required upstream connections, cables and tests where applicable, rather than counting boxes alone. Other streets can remain in deployment. Deployment completion does not mean customer migration is complete.

| Template configuration | Completion behavior |
|---|---|
| PCC migration | Verified street deployment opens migration; reconciled target services must be connected/migrated and confirmed by the responsible department before migration completion |
| Expansion without migration | Customer migration is not applicable; verified deployment and applicable closure requirements complete the project |

Configure phase applicability, confirmation departments, evidence, completion gates and geography in the frontend when defining the project monitoring workflow. Expansion must not wait for customer records it is not expected to have. Overall project completion aggregates all applicable scope and closure requirements.

Confirmed 14 November 2026: a shared asset has one explicit owning street for whole-asset counts. Other streets reference it as a dependency and must not count it again. Owning-street assignment and dependency links are reviewed domain records; a geometric crossing alone does not establish ownership or connectivity. Cable-length apportionment and exact street/package acceptance boundaries still require discovery.

Current deployment acceptance/promotion services operate around design/deployment packages. Discovery must resolve street-level acceptance and promotion boundaries, shared upstream dependencies and package closure before implementation. Do not merely change a street's dashboard status while leaving contradictory package/inventory state. Preserve immutable acceptance snapshots and idempotent promotion for each accepted scope.

Define deployment evidence per template: actual equipment identities, locations, quantities, deviations, photographs and applicable test results. Define customer completion evidence separately against identified services and destination assignments. The responsible confirmation department makes the acceptance decision; form receipt or a technician's completion flag is insufficient. Exact mandatory evidence fields remain to be agreed during template configuration.

One new asset may replace multiple old assets, or the reverse. Keep explicit replacement mappings; do not calculate success by assuming equal asset counts.

### 8.5 Polygon-only map

After portfolio/template selection, initial load shows all accessible project regions across all statuses. Filters select portfolio/template, project, region, area, street, phase and status. At lower zoom levels show region summaries; drill down to area and street polygons. Use server-side geometry simplification and aggregation as scale requires.

For shared geography, render the polygon once and show a multi-project summary. An unfiltered polygon must not imply it has one project status when constituent projects differ. Selecting a project reveals that project's phase status.

Use a phase selector for polygon shading: Deployment or Customer migration where applicable. Default it explicitly and always label the metric. The side panel shows applicable phases, counts, blockers, current responsible units and timestamps; show migration as not applicable for expansion workflows without it. Provide patterns/labels alongside color. No equipment point or cable line layers appear in this project workspace.

Polygon selection opens department-filtered project information and infrastructure comparisons where authorized. GIS can compare confirmed legacy, approved proposed, deployed and verified quantities by equipment type. Links to separate inventory/utilization maps enforce their own access rules.

### 8.6 Customer migration events and charts

For PCC migration, record the approximate customer count during initial project scoping. After deployment, record/reconcile the actual customers, their unique services and destination box assignments through the shared reconciliation services. Preserve the initial estimate separately from the approved actual target; for example an estimate of 100 may become an approved reconciled target of 94 with a reason and effective date. Under the confirmed one-customer/one-service policy, reconciled customer and service counts must agree; mismatches require correction rather than treating them as additional connections. Target changes require approval and cannot silently remove unfinished work to force completion.

Once all services in the approved actual target are connected/migrated and the responsible department confirms the required evidence, mark the street's migration complete. Close the project when all applicable streets and closure conditions pass. Unknown/unreconciled assignments remain visible blockers unless resolved through the applicable controlled scope process. Updating a customer-to-box identity for an existing connection must not create new occupancy or duplicate migration progress.

Record migration events against a service connection, customer, project, geographic scope, old/new infrastructure and relevant work item. Store actual occurrence, submission and verification timestamps plus actor/source. Record corrections/reversals explicitly instead of deleting historical evidence.

Provide cumulative verified migration against target, migrations per period, remaining customers and geographic comparisons. Separate reported and verified series. Filters include project, region, area, street and date range.

Define whether a chart is grouped by actual migration date or verification date and label that choice. For late submissions and reversals, support a documented historical calculation policy; retain sufficient events to explain restated totals. Show target changes with effective dates so denominator changes are visible.

Prevent repeated submission of the same migration from incrementing totals twice. Aggregate multiple legitimate services correctly rather than counting raw customer IDs indiscriminately. Chart access follows departmental field and record permissions.

### 8.7 Realtime and field synchronization

After commit, publish authorized updates through existing realtime facilities where suitable. Verify current transport capabilities; select server-sent events or WebSockets based on requirements. Clients refresh authoritative summaries and recover missed updates after reconnect.

Support offline field collection as part of delivery linkage, with larger-scale resilience improvements later. Mark unsynchronized work clearly where the client supports it. On synchronization, revalidate permissions, record versions, workflow state and evidence. Offline work cannot bypass handover gates or overwrite a newer accepted record silently.

#### XForm and collection-server integration

Required flow: Opsyn Form Builder → published versioned XForm → collection server → supported field client → submitted evidence → Opsyn validation/review → accepted project or inventory update.

XForms define forms; OpenRosa defines compatible form discovery/download and submission communication. XForm export or matching field names alone is not a complete integration. ODK Collect and KoboCollect are intended clients; identify the application referred to as GIC and verify each supported client/server/version combination before claiming compatibility.

Selected initial provider: ODK Central behind a provider adapter, with a disposable local API/OpenRosa pilot authorized for integration verification. Production hosting and supported field-client versions still require confirmation. Opsyn remains authoritative for project workflow, permissions and inventory acceptance. Supporting another provider such as KoboToolbox is a later adapter decision. An Opsyn-hosted collection endpoint would require a separate explicit scope for OpenRosa form lists/downloads, manifests/media, authentication, submission preflight/upload and protocol responses.

Implement:

1. A documented supported-field matrix and compiler/translation layer for types, required rules, conditional logic, calculations, choices, lookups, repeat groups, GPS and attachments. Block publication of unsupported semantics rather than silently dropping them. Handle coordinate order/CRS and repeat-to-domain mapping explicitly.
2. Immutable publication identity linking Opsyn schema/version, external form/version, workflow/template version and mapping version. Preserve old versions for historical and delayed submissions; define retirement rules and classify late versions for review.
3. Scoped collector/service identities and form access, restricted offline lookup datasets, credential revocation and protected attachments. Do not export unauthorized fields or customer lists to devices. Recheck current authority when submissions return; route revoked/outdated work safely for review.
4. Project, street, work-item, asset and service references validated against tenant and scope on ingestion. Multiple collection instances contribute evidence to the same accumulating project record, not separate unrelated project records.
5. Idempotent ingestion keyed by provider, tenant, form and submission instance/revision; retain original XML, source identifiers, occurrence/receipt times, normalized data and attachment references. Handle retries, revisions and polling/webhook replay without duplicate assignments or counts.
6. Durable receipt before acknowledgement, attachment-completeness checks, retry/checkpoint tracking and reconciliation against the external server. Separate received, validated, review-required, accepted and rejected states. Retain malformed, stale or conflicting submissions in an authorized review queue with actionable reasons.
7. A domain mapping/review step using existing deployment, customer reconciliation and inventory services. A collection submission is evidence, not direct unrestricted writes to inventory or dynamic tables. Approval and promotion retain their own permissions and audit trail.
8. An offline pilot covering interrupted media transfer, duplicate submission, outdated form, changed assignment, stale record and correction/resubmission. Recompute workflow/geometry/capacity summaries only from their applicable reported or accepted source state.
9. Durable form-publication intent before external writes, with an approved export policy and actual pinned validation of exact artifacts. Authenticate the publisher separately from collectors, reconcile exact remote identity after uncertain responses, and atomically confirm local mapping/artifact/audit. Local rollback or connection disable cannot undo a remote write already in progress; retain unresolved intents for authorized recovery rather than recreating forms blindly. See IF-4B.6 in the [complementary plan](INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md) and its linked execution note for isolated implementation evidence and outstanding installation.

Server acknowledgement means the submission was durably received, not that deployment or migration has been approved. Field client offline storage is distinct from backup of server-side records.

Initial assignment delivery may provide a current-authority-checked manual brief containing the exact reusable form version, assigned work reference and box code. Brief issuance must be audited and retry-safe, must not invent GPS/evidence or distribute service credentials, and must be distinguished from device receipt or completion. Native prefill/import and supported client/version compatibility still require their own verified integration/pilot. The complementary IF-4B.7 slice records this initial manual path without replacing those acceptance requirements.

Initial submission discovery may run as bounded, assigned-staff requests. Retain a scoped source page before processing; consume at most one candidate per request through durable intake, and advance the local checkpoint only after matching receipts/associations are complete and conflict-free. Recheck current receipt state at advancement, including conflicts discovered after earlier capture. A failed local step must preserve recoverable raw evidence and the saved page; clients must not select provider URLs/cursors/actors. Completed passes can reset for later full scans to revisit revisions/late media. A discovery checkpoint is not deployment acceptance or a guarantee of latest remote state. Unattended workers require explicit durable authorization/delegation and coordinated startup; see complementary IF-4B.8 evidence.

Finite retry jobs may coordinate these requests while requiring the assigned capturer's current authentication for creation, status, claim, processing and cancellation. A job record is not a credential or ongoing delegation. Claim short leases before source I/O, then recheck cancellation/expiry/lease identity before local progress commits; retain raw evidence if that progress rolls back. Use bounded job lifetime, step count and backoff/exhaustion with an actionable paused state. Preserve immutable actor/event history and keep deployment acceptance separate. Complementary IF-4B.9 verifies the candidate job lifecycle; unattended authentication and shared scheduler installation remain separate gates.

Application installation must use an explicit managed lifecycle: trusted server-side profile/secret references, actual restricted app/inbox identities in the same database, exact approved migration and tenant-policy/FK/guard/grant preflight, unavailable routes until ready and bounded cleanup on failure/shutdown. Startup must not run migrations, repair grants, contact the collection provider or approve field data. Complementary IF-4B.11 verifies the owned boundary; IF-4B.14 verifies actual shared-host registration, trusted operator-file binding, default migration graph and combined backend regressions. Complementary [IF-4B.16](../reports/infrastructure-implementation/IF-4B.16-implementation-note.md) additionally verifies disposable production-mode app/raw/system topology and corrects explicit owner binding for app-only read access to the actual migration stamp; no migration writes/raw stamp access or runtime grant repair. Production secret binding, target deployment and operational/client release gates remain pending. Complementary [IF-4B.20A](../reports/infrastructure-implementation/IF-4B.20A-implementation-note.md) verifies safe approved publication metadata/history with real pinned-validator/API evidence; [IF-4B.20B](../reports/infrastructure-implementation/IF-4B.20B-implementation-note.md) now verifies integrated publication administration with actual shared-host browser/DB proof and controlled Central transport. [IF-4B.21](../reports/infrastructure-implementation/IF-4B.21-implementation-note.md) verifies package-pinned field collection and asset/package-drift refusal with seven new and six affected API/PostGIS journeys. [IF-4B.22](../reports/infrastructure-implementation/IF-4B.22-implementation-note.md) verifies assigned manual collection instructions and audited retry in the real browser; [IF-4B.23A](../reports/infrastructure-implementation/IF-4B.23A-implementation-note.md) verifies bounded coordinator choices through existing permissions. [IF-4B.23B](../reports/infrastructure-implementation/IF-4B.23B-implementation-note.md) verifies coordinator issuance/history UI with actual browser/DB proof at 0130. External 0131 compatibility is next; collector provisioning remains incomplete. Complementary [IF-4B.19](../reports/infrastructure-implementation/IF-4B.19-implementation-note.md) verifies assigned finite scans with current authorization, explicit steps, cancellation/retry, lease privacy and separate evidence acceptance; publication/collector/issuance administration and monitoring remain open. Complementary [IF-4B.18](../reports/infrastructure-implementation/IF-4B.18-implementation-note.md) verifies approved connection administration with existing RBAC, persisted pause/enable, actual revocation and retained-evidence separation; broader administration and monitoring remain open. Complementary [IF-4B.17](../reports/infrastructure-implementation/IF-4B.17-implementation-note.md) verifies an assigned-work browser workspace, retained position/photo reads, capture/forward and separate acceptance/rejection through the actual shared host and isolated DB. Five browser journeys and persisted DB outcomes pass with controlled provider transport; physical collection clients and the remaining administration/monitoring work stay open.

### 8.8 Phase 3 acceptance

- A PCC project template is configured without project-specific code.
- Multiple monitoring portfolios/templates group their own projects and charts with version-aware metrics.
- A technician can edit/remove an item in their own editable design when permitted, but cannot approve/reject or delete the entire design without separate authority.
- One record presents only each department's authorized sections.
- A project is absent from a destination pipeline before successful push.
- Missing required data blocks the push without partial state changes unless a scoped exception is explicitly approved; free-text reasons alone cannot bypass gates.
- Return and resubmission preserve evidence and transition history.
- PCC streets enter migration independently after accepted deployment; unresolved shared dependencies block premature release.
- PCC completion requires confirmed actual customer/service scope; expansion without migration completes after verified deployment and applicable closure conditions.
- Initial customer estimates, reconciled targets and approved scope changes remain distinguishable in charts.
- XForm publication, offline collection, complete evidence ingestion, departmental review and accepted inventory update pass an end-to-end pilot without duplicate effects.
- Initial project map shows all authorized regions and supports drill-down using polygons only.
- Overlapping projects and mixed phase states are represented honestly.
- Verified migration charts reconcile to unique underlying events and expose target changes.
- Unaccepted deployment records do not become available operational capacity.

## 9. Suggested data model additions

These are logical concepts, not a requirement to create a new table where an existing model already fits.

| Domain | Concepts to add or extend |
|---|---|
| Catalog/inventory | Equipment template/version, installed component, external identifier alias, inspection/observation, replacement relationship |
| Utilization | Service assignment, occupancy observation, reconciliation case, reservation/allocation, resource-specific capacity policy |
| Imports | Import job, staged row, match candidate/decision, commit batch, conflict and recovery reference |
| Geography | Hierarchical boundary, boundary version, project geographic scope |
| Projects | Template version, shared project record, departmental section policy, work item, departmental assignment, handover snapshot, transition event |
| Monitoring/configuration | Project portfolio and membership, template/workflow binding, phase applicability, role/ownership policy, scoped handover exception |
| Field integration | Provider connection, publication/version mapping, collection instance/revision, original payload, normalized evidence, attachment manifest, ingestion checkpoint and review decision |
| Progress | Initial customer estimate, approved actual customer/service target, scope baseline/change, street acceptance/dependency, deployment evidence, verification decision, migration event/reversal, aggregate projection |
| Reliability | Outbox event, idempotency record, protected audit history, backup/restore execution metadata |

Avoid placing critical relationships and allocations solely in arbitrary JSON fields. Use structured relationships and database integrity for operational facts; use versioned flexible fields for configurable project details.

## 10. Implementation backlog and dependencies

| Increment | Main deliverable | Depends on | Exit evidence |
|---|---|---|---|
| 0. Discovery | Schema/consumer inventory, role/department/assignment matrix, customer automation review, data profiling, collection-provider selection and recovery sizing | None | Approved ownership, street/package acceptance design and migration decisions; representative anonymized legacy cases |
| 1. Shared controls | Authorization policies, audit/version checks, outbox, import conventions and restore procedure | 0 | Cross-tenant/department denial checks and successful isolated restore |
| 2. Physical inventory | Catalog, component/port/fiber model, asset editing and tracking map | 1 | Representative end-to-end equipment/path examples |
| 3. Legacy reconciliation | Box/customer actions, shared import matching, dependency-aware recovery | 2 | Incomplete-data and relocation scenarios accepted by GIS |
| 4. Utilization | Resource accounting, reservations, alerts and dedicated map | 3 | Accounting reconciliation and concurrent allocation checks |
| 5. Serviceability | Restricted coverage API and ranked alternatives | 4 | Route/capacity/readiness integration scenarios |
| 6. Project configuration | Shared record, portfolios, versioned templates, role/field policies, optional phases and handover exceptions | 1, stable inventory identifiers | Technician/manager permissions, PCC and expansion workflows, departmental handover pilot pass |
| 7. Delivery linkage and field collection | Geographic/customer baselines, street acceptance, XForm/provider adapter, offline collection, evidence review and verified promotion | 2, 3, 6; provider/client selection | Interrupted-connectivity field pilot and street-to-as-built-to-inventory scenario pass |
| 8. Project visualization | Polygon map, phase summaries, migration events and charts | 7, utilization readiness rules | Counts reconcile across map, charts and records |
| 9. Scale and resilience hardening | Broader offline/retry/conflict scenarios, monitoring and larger-scale optimization | 7, 8 | Recovery, load and expanded field-resilience targets pass; core offline collection already delivered in 7 |
| 10. Rollout | Data migration, controlled production pilot, training and operational handover | Applicable increments above | Pilot sign-off and rollback readiness |

Implement and review each phase in usable increments. Do not attach calendar promises until discovery establishes current functionality, team capacity, data volume and integration availability. Produce effort estimates after Increment 0.

## 11. Validation strategy

Use focused automated tests for business rules, database integration tests for integrity/transactions, and end-to-end tests for critical user journeys. Extend existing tests rather than creating a duplicate suite.

Priority scenarios:

1. Eight-output box, six occupied, four identified; identifying an unknown connection does not inflate occupancy.
2. New connection and relocation correctly account for old/new resources, including conflicts and failures.
3. Last available output receives two concurrent reservations; only one succeeds.
4. Repeated import, contradictory match, missing parent, stale preview and partial batch failure.
5. Unauthorized record/field/attachment/export access across departments and organizations.
6. Incomplete push, duplicate push, return, resubmission and concurrent record edit.
7. Project scope changes, overlapping projects, boundary changes and mixed street completion.
8. Late migration submission, duplicate migration, reversal and target revision.
9. Retry of verified as-built promotion without duplicated inventory or progress.
10. Backup restoration and offline synchronization conflict resolution.
11. Technician versus manager permissions, owned-item removal versus whole-design deletion, independent role grants and state restrictions.
12. Portfolio/template selection, compatible-version aggregation and summary-only departmental visibility without pipeline assignment.
13. PCC estimated versus actual targets, customer-to-box reconciliation, departmental confirmation and expansion completion without customers.
14. Approved/rejected/expired handover exceptions without false completion or premature capacity release; define expiry handling in workflow policy.
15. XForm translation and unsupported-field rejection, duplicate/revised external submissions, missing attachments, delayed versions, revoked collectors and interrupted transfers.
16. Street acceptance with shared upstream dependencies while the rest of a deployment package remains incomplete.

### Initial performance and sizing targets

Use these initial acceptance targets, subject to an explicit sizing decision during discovery rather than a claim about current performance:

| Operation | Target |
|---|---|
| Ordinary record lookup/save | p95 within one second |
| Portfolio dashboard summaries | p95 within two seconds |
| Initial map view/polygon drill-down | p95 within three seconds using bounded/simplified responses |
| Large imports/exports | Background execution with visible progress, failures and resumable batches where applicable |
| Accepted submission reflected in summaries | Within ten seconds under normal operation after Opsyn acceptance; external sync latency measured separately |

Measure API and user-visible timings separately and include network/hardware assumptions, concurrent active users, burst ingestion, attachment sizes and dataset shape in the benchmark report. Discovery must establish current counts and projected two-year volumes for assets, ports, fibers, customers/services, projects, submissions, versions and media. Test against at least twice the projected two-year volume and the agreed peak concurrency. There is no standard record count to substitute for this profiling. Use validated performance and section 5.4 recovery targets as release gates; record any justified revisions.

## 12. Rollout and migration

1. Back up and rehearse restoring the current system before schema/data migration.
2. Profile existing duplicates, missing identifiers, invalid geometries, broken references and inconsistent counts.
3. Map legacy identifiers to canonical records with reviewable decisions.
4. Pilot in one region with a representative mix of incomplete and reliable records.
5. Compare canonical projections to existing views; investigate differences rather than forcing agreement.
6. Move write ownership domain by domain behind controlled feature flags.
7. Run one PCC pilot through design, deployment, verification and customer migration.
   Include street-level acceptance, an initial estimate reconciled to actual services, and an offline collection-server round trip. Also pilot an expansion workflow that closes without customer migration.
8. Train GIS, designers, deployment, monitoring, migration teams and administrators on their own views.
9. Expand progressively; retire legacy write paths only after consumer migration and reconciliation.

Rollback must account for data written after cutover. Prefer reversible migrations and compensating operations; do not rely on restoring an old backup over valid subsequent work. Assign an owner for unresolved reconciliation cases and import failures.

Provisional physical-client baseline confirmed by the user on 14 November 2026:
Android 12 or newer, at least 4 GB RAM, preferably a Samsung Galaxy A-series or
equivalent smartphone, and ODK Collect v2026.3.4 subject to compatibility checks.
The exact device is not yet confirmed. Keep Android-specific testing separate
from server/API/compiler/artifact/browser implementation. Record actual device,
OS/app versions and offline/GPS/photo/retry/Central-to-Opsyn results when available;
see the [physical pilot milestone](../reports/infrastructure-implementation/ANDROID_PILOT_BASELINE_2026-11-14.md).

## 13. Decision register and remaining discovery choices

### Established direction from discussion

- Opsyn uses approved manual customer uploads/reconciliation for infrastructure assignments; unclean SmartOLT data is not allowed to overwrite these automatically. Service IDs are unique within the organization and cannot belong to two customers.
- Confirmed 14 November 2026: each customer has exactly one service connection; each service ID belongs to only one customer.
- Confirmed 14 November 2026: uncertain capacity requires a survey before reservation; manager approval alone is insufficient.
- Confirmed 14 November 2026: shared whole assets count once under one owning street, with other streets linked as dependants. Cable-length allocation and precise acceptance boundaries remain separate discovery items.
- Extend existing departmental RBAC and workflows. Departmental pipeline access, staff role capabilities, assignment, ownership and state are separate controls, administered through the frontend. Technician access does not imply manager approval/rejection or whole-design deletion rights.
- Authorized departmental roles control imports, sensitive corrections, restoration, template publishing and polygon creation/approval.
- Reusable project templates/workflow definitions support monitoring portfolios and multiple project types.
- PCC deployment is verified street by street, followed by customer migration against reconciled actual scope and confirmation by the responsible department. Initial estimates remain preserved.
- Expansion without migration completes after verified deployment and applicable closure conditions; phase applicability is configured in the workflow.
- Incomplete handover is possible with sufficient reason accepted by an authorized approver under a scoped exception policy. It does not establish completion or operational readiness.
- Other departments see explicitly granted project status counts, management sees authorized additional detail, and GIS has comprehensive authorized spatial visibility/extraction, including unaccepted field evidence. Summary visibility does not grant pipeline assignment or write authority.
- XForm-based field collection forms part of deployment delivery; receipt and approval are separate.
- Adopt the initial backup/recovery and performance baseline in sections 5.4 and 11, validating feasibility through profiling and recovery exercises.

### Choices still requiring confirmation or discovery evidence

- ODK Central is selected and a disposable local pilot is authorized. Confirm production hosting, supported field clients/versions and GIC identity; pilot success does not establish mobile-client compatibility or production readiness.
- Define boundary-crossing cable-length apportionment and street/package acceptance boundaries, applying the confirmed owning-street whole-asset count and shared-dependency rule.
- Configure the actual department names, staff roles, individual delegation rules, permission precedence and self-approval restrictions.
- Specify mandatory deployment and migration evidence, exception-eligible requirements, non-waivable gates and overdue-exception handling per template.
- Select representative equipment models, fiber color/numbering schemes and manufacturer optical specifications for the first catalog; include ordinary 1×8 and continuation-output assemblies. Do not invent product loss/capacity values.
- Measure record/media volumes, peak concurrency and infrastructure cost; prove the adopted performance and recovery targets or explicitly approve revisions.

### Related project plans and reconciliation

- [Universal Dynamic Data Collection Framework](../../backend/DYNAMIC_FORM_BUILDER_PLAN_1.md): reuse schema/version/migration foundations; its future Kobo-compatible field mapping must be completed by the integration lifecycle in section 8.7.
- [Form builder plan](formbuilder_plan.txt): reuse form associations, renderer and validation. Stage-form submissions are evidence contributing to one shared project record; flexible fields must not replace authoritative service/asset relationships or domain gates.
- [Workflow engine plan](phase5_plan.txt): reconcile task-generated projects and departmental routing with existing pipeline templates and published project configuration; avoid a second project creation/routing mechanism.
- [Network/GIS unification plan](Network_GIS_Unification_Plan.md) and [FTTx designer integration plan](FTTx_Designer_Web_Integration_Plan.md): preserve engineering calculations, feature permissions, design lineage, approval and as-built services.
- [Module restructuring classification addendum](Module_Restructuring_Classification_Addendum.md) and [implementation report chunk 3.5](../reports/module-restructuring/chunk-3.5.md): preserve established project classification and accepted-as-built/promotion boundaries while adding street-scoped delivery.

These documents contain plans and implementation reports from different dates. Verify behavior in current source and runtime before using an older statement as the current implementation contract. Dynamic table/schema migration support is not permission to bypass domain integrity or generate arbitrary executable rules.

## 14. Reference baseline

Apply specifications appropriate to the equipment and jurisdiction; do not treat IEEE alone as covering all fiber and civil infrastructure. Capture specification/version references in the catalog and confirm applicable editions during implementation.

- Broadband Forum TR-454, network map and equipment inventory: https://www.broadband-forum.org/technical-library/?number=TR-454
- ITU-T G.984.2, GPON optical physical media requirements: https://www.itu.int/ITU-T/recommendations/rec.aspx?rec=14000
- ITU-T G.9807.1, XGS-PON: https://www.itu.int/ITU-T/recommendations/rec.aspx?lang=en&rec=16365
- Manufacturer reference describing TIA-598 fiber identification: https://www.panduit.com/content/dam/panduit/en/website/solutions/markets/commercial-real-estate/documents/109870569.pdf
- OWASP API Security Top 10: https://api-security.owasp.org/editions/2023/en/0x11-t10/
- ODK OpenRosa protocol and form/submission interoperability: https://docs.getodk.org/openrosa/
- ODK OpenRosa submission receipt and multipart media behavior: https://docs.getodk.org/openrosa-form-submission/
- ODK Central server capabilities: https://github.com/getodk/central
- KoboCollect configuration: https://support.kobotoolbox.org/kobocollect_on_android_latest.html
- PostgreSQL 16 continuous archiving and point-in-time recovery: https://www.postgresql.org/docs/16/continuous-archiving.html
- Canadian Centre for Cyber Security, backup copies and restore testing: https://www.cyber.gc.ca/en/guidance/tips-backing-your-information-itsap40002

These references informed the initial discussion. This plan does not certify standards compliance or replace product specifications and applicable local engineering requirements.
