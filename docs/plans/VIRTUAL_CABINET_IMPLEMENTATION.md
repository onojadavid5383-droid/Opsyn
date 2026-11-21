# Virtual cabinet integration

Use the React network-map inspector and its existing query, form, and styling conventions. FastAPI network routes use tenant-scoped async SQLAlchemy sessions on PostgreSQL/PostGIS. Alembic owns the schema. The live asset, cable, ports, fibre ends, splices, claims and network audit records already cover the cabinet's external relationships. Deployment and as-built publication retain ownership of the design-to-live transition.

1. Extend the live cabinet with an approved module layout and deterministic slot identifiers. Register only explicitly installed modules in the existing port inventory. Preserve imported ports and leave legacy splice-tray counts untouched.
2. Add the layout to the existing maintenance capacity proposal, review and publication flow. Publish layout, newly installed ports and approval provenance in the same transaction.
3. Show one module at a time in the network-map inspector. Reuse recorded fibre terminations, claims and path results for installed ports. Show explicit empty states on records without a layout.
4. Extend the shared fibre identity used by the cable list, splice and port views. Record physical patch cords and numbered splice trays, then show them in directional traces. Map stored manual and imported routes.
5. Extend the existing Cabinet filter with inventory measures and server-side sorting. Verify with focused frontend and backend tests.

Use explicit maintenance proposals for cabinet capacity and cable construction changes. Record observed trays, terminations and patches with the existing network write permission and append their history to the asset audit. Preserve imported identifiers, committed endpoint assignments, tenant boundaries and stored route provenance.

## Remaining implementation plan

The five steps above describe the delivered baseline. Migrations 0136 and 0137 are applied in local development. CAB-0002 has a legacy splice-tray count of 576 and still needs verified design, installation and connection records. Use isolated fixtures for automated tests. The [engineering report](../reports/infrastructure-implementation/virtual-cabinet.md) records the baseline and previous verification.

### Ownership and skills

| Section | Lead writing the implementation | Skills and review |
| --- | --- | --- |
| 1. Manufacturer templates | Fibre engineer owns the identification rules. Backend/data engineer writes template versioning and validation. | Fibre construction and identification, PostgreSQL/Alembic, React catalogue forms. Full-Stack Contract Integrator reviews the shared identity contract. |
| 2. Installed hardware | Backend/data engineer owns slot identity and publication. Frontend engineer writes the module selector and replacement workflow. | Transactional inventory, maintenance approvals, audit and React accessibility. Full-Stack Contract Integrator checks publish and refetch. |
| 3. Connection planning and tracing | Fibre topology engineer owns compatibility and routing. Frontend/GIS engineer writes the connection editor and map interactions. | Optical plant modelling, graph traversal, FastAPI contracts and MapLibre. Full-Stack Contract Integrator checks planned and commissioned views. |
| 4. BOQ, deployment and as-built | Deployment engineer writes component handover. BOQ engineer owns quantity rules and versioning. | Design versions, quantity reconciliation, field evidence and transactional promotion. Implementation Orchestrator reviews lifecycle boundaries. |
| 5. Capacity alerts | Operations backend engineer writes threshold evaluation. Frontend engineer writes threshold settings and alerts. | Capacity measurement, deduplication, permissions and React operational views. Full-Stack Contract Integrator checks calculation and delivery. |
| 6. Exports and trace history | Backend reporting engineer writes persistence and authorized exports. Frontend engineer writes the history and export controls. | Tenant-safe reporting, audit retention, versioned snapshots and browser downloads. Full-Stack Contract Integrator checks authorization and artefacts. |
| 7. Release acceptance | QA engineer writes and runs the release journey. Database and GIS engineers review migration and performance evidence. | Playwright, PostGIS upgrade verification, large-inventory profiling and MapLibre. Implementation Orchestrator reviews release evidence. |

The [OpSyn Implementation Orchestrator](opsyn-implementation-orchestrator/SKILL.md) owns sequencing and acceptance review. The [Full-Stack Contract Integrator](opsyn-implementation-orchestrator/fullstack-contract-integrator/SKILL.md) reviews every browser-to-database change. Each lead writes the corresponding Playwright test with QA and records the fixture, command and result. Owners above are role assignments.

### 1. Versioned manufacturer templates

Add reusable cabinet and cable templates in the existing catalogue. Support module configuration, cable construction, separate tube and core colour sequences, and manufacturer markings. Pin records to a template version and preserve the current TIA-598 defaults for existing records. Expose the same identifiers in inventory, connection editing and traces.

**End-to-end behavioural test.** Given a catalogue editor and an existing TIA-598 cable, publish a custom 288F template with a repeat-group marking, then register a new cable using it. Reopen the cable and verify that two tubes with the same base colour display distinct group and marking labels, and that the selected core has the same identity in its trace. Publish a new template version and reopen both cables. The original cable retains its defaults and the configured cable retains its pinned version. Check the persisted associations through the authenticated API.

### 2. Selective module installation and replacement

Allow engineers to select individual module positions, record hardware identity and propose replacements. Publish through the existing ticket and independent approval workflow. Preserve unaffected slot IDs and require an explicit transfer or disconnection for occupied or claimed ports.

**End-to-end behavioural test.** Given a 576F layout, propose installation of T01 and T03 and verify that T02 is unavailable. The author attempts approval and is refused. A separate approver approves, and publication creates 48 installed ports on a 24-position layout. Attach a fibre to T03, then try to publish a replacement without transferring the connection. Publication fails and the original trace and port ID remain. Publish an approved replacement with an explicit transfer, reopen the cabinet and check the preserved slot identity and old/new hardware in audit history.

### 3. Guided connection planning and directional tracing

Add a guided editor for termination, patch, splice and splitter relationships, with pre-save compatibility and occupancy checks. Define explicit input-to-output mappings for multi-input splitters and show planned and commissioned paths independently. Reuse recorded route geometry and mark missing segments in the trace.

**End-to-end behavioural test.** Given a commissioned OLT path and two splitter inputs, an engineer tries an occupied endpoint and receives a validation error. They save a valid planned connection to the second input, reload and verify that it appears in the design trace while the commissioned trace still follows the original input. Commission the approved connection and trace both inputs from the browser. Each trace reaches only its mapped outputs, a disconnected output is identified, and every highlighted cable uses stored geometry.

### 4. Component BOQ, deployment and as-built handover

Carry component identities and planned quantities through the existing design version, BOQ, construction package, field submission and handover workflows. Capture actual hardware and connections with evidence. Record discrepancies through the existing review or variation process and publish the accepted components atomically.

**End-to-end behavioural test.** Given a design with three modules and two trays, approve the design and verify the BOQ quantities. Release a construction package and submit an as-built record with two installed modules and one tray, including evidence. The reviewer sees the variance and resolves it through the applicable workflow. Before handover the live inventory still shows its prior state. After approved handover, reload the live cabinet, verify the accepted quantities and connections, and compare the design, BOQ, submission and handover provenance.

### 5. Capacity thresholds and alerts

Implement tenant-configurable thresholds with defaults of 70%, 85%, 95% and 100%. Evaluate the relevant installed capacity measure for cabinets, cables and splitter outputs, retaining the existing distinction between design capacity, claims and physical occupancy. Define alert deduplication and recovery using the existing notification conventions.

**End-to-end behavioural test.** Given a cabinet with 20 installed ports and the default thresholds, record occupancy of 13, then 14, 17, 19 and 20 ports through normal operator actions. Verify one alert for each threshold crossing, with no duplicate after reload or reprocessing. Release enough capacity to clear the condition and repeat a crossing. Verify the new event, then update the threshold in settings and confirm that another tenant retains its own settings.

### 6. Registry export and persisted trace history

Add a cabinet register export that respects current filters and export permissions. Add immutable saved trace snapshots with the starting endpoint, direction, completion state, evidence and actor. Keep the existing live trace and connection audit available.

**End-to-end behavioural test.** Given two tenants and a filtered cabinet register, an authorized engineer downloads the export and verifies its rows and installed-capacity values. They save a trace, publish an approved connectivity change and reopen the saved trace. The snapshot displays the earlier path and the live trace displays the new path. An account without export permission and a user from the other tenant are refused through the API as well as the browser.

### 7. Integrated release acceptance

Use the existing fibre-path, capacity and maintenance Playwright specs as starting points. Run the combined journey on a representative migrated copy with role-separated users and a large inventory. Record measured load and interaction times against the repository’s agreed acceptance targets.

**End-to-end behavioural test.** Given an upgraded database with a legacy cabinet resembling CAB-0002 and an isolated 576F commissioning fixture, open both records in the browser. The legacy cabinet renders one inspector section with its original tray count and unknown installation. On the new cabinet, register a template, approve installed modules, submit an as-built package, publish it, and trace from an OLT through the cabinet to a downstream endpoint and back. Verify the expected trace branches, map routes, capacity alerts, audit history and export. Reload and repeat selected checks against the real API and database with a large cable inventory and a restricted account.

### Dependency and acceptance rules

- Run sections 1 and 2 before component commissioning in section 4. Section 3 supplies the connection contract for section 4. Sections 5 and 6 can proceed once their inventory and trace response contracts are stable. Section 7 verifies the integrated result.
- Run each section against a real FastAPI instance and disposable PostgreSQL/PostGIS using the existing Playwright harness. Use browser actions for the primary flow, authenticated API reads for persisted state, and targeted database assertions for integrity when needed. For sections with schema changes, exercise the upgrade from the deployed revision.
- A section passes when its named journey passes with evidence for the successful action, a refusal or rollback, persisted state after reload, and the relevant audit or history record. Unit and API tests cover edge cases alongside the browser journey.
