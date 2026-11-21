# Network connection and core allocation implementation plan

## Outcome

Extend **Network map → Show details → Connection → Add connection** into a guided form that records a directed equipment relationship and, where applicable, the complete physical path. One confirmation saves the cable assignment, selected cores and their two endpoint assignments together. This plan expands the guided connection work in the [Virtual cabinet implementation plan](VIRTUAL_CABINET_IMPLEMENTATION.md).

## Ownership and skills

| Section | Lead role | Lead skill | Supporting skills and review |
| --- | --- | --- | --- |
| 1. Connection form | Frontend/GIS engineer | [frontend-design](../../.claude/skills/frontend-design/SKILL.md) | [fullstack-contract-integrator](opsyn-implementation-orchestrator/fullstack-contract-integrator/SKILL.md) for dependent lookups, validation, and refetch. [webapp-testing](../../.claude/skills/webapp-testing/SKILL.md) for keyboard and browser behaviour. |
| 2. Cable eligibility and reuse | Fibre inventory engineer | [opsyn-gis-lifecycle](../../.claude/skills/opsyn-gis-lifecycle/SKILL.md) | Full-Stack Contract Integrator reviews endpoint identity, catalogue rules, and the availability breakdown from API to inspector. |
| 3. Two-ended allocation | Fibre topology engineer | [opsyn-gis-lifecycle](../../.claude/skills/opsyn-gis-lifecycle/SKILL.md) | Full-Stack Contract Integrator reviews preview, override, and trace consistency. A fibre engineer signs off on the tray-to-panel mapping and patch rules used in the fixture. |
| 4. Backend and data contract | Backend/data engineer | [fullstack-contract-integrator](opsyn-implementation-orchestrator/fullstack-contract-integrator/SKILL.md) | [supabase-postgres-best-practices](../../.claude/skills/supabase-postgres-best-practices/SKILL.md) for PostgreSQL locks, constraints, and migrations. OpSyn GIS Lifecycle reviews permissions, provenance, and lifecycle handling. |
| 5. Delivery sequence | Implementation lead | [opsyn-implementation-orchestrator](opsyn-implementation-orchestrator/SKILL.md) | OpSyn GIS Lifecycle reviews the upgrade and legacy reconciliation. [verification-before-completion](../../.claude/skills/verification-before-completion/SKILL.md) checks evidence at each rollout gate. |
| 6. Release acceptance | QA lead | [webapp-testing](../../.claude/skills/webapp-testing/SKILL.md) | Full-Stack Contract Integrator checks persisted results. Verification Before Completion checks the final release evidence. |

The lead role owns the section and pairs with QA on its behavioural test. Run the browser scenarios against a real test API and PostgreSQL database. Use isolated fixtures, record the seeded asset and cable IDs, and verify durable state through authenticated API reads and targeted database assertions where the API does not expose the invariant.

## 1. Connection form

| Field | Behaviour |
| --- | --- |
| Asset and Name | Use **Device** and **Cable** selectors with searchable name and code lookups. Show name, code and type in the result. Selecting a cable shows its category, endpoints and core usage before proceeding. |
| From device and To device | Search both endpoints. From is upstream and To is downstream. Preselect the inspected device as To for **is fed by**, or as From for **feeds**. For a cable inspected in a future entry point, use its known endpoints as defaults. |
| Cable | Require a cable for a new device relationship except when the destination is a customer ONU. Allow a recorded cable for an ONU. A cableless ONU link records the relationship with the physical drop unrecorded. |
| Link | Use the existing catalogue types for the logical relationship. Use the physical layout and selected operation to determine the fields required for termination, splice or patch. An in-cabinet splice selects both cable ends, buffers and cores. An internal patch selects both compatible ports. |
| Buffer and Core | Use recorded cable construction. With the current 12-position default, show **Buffer 1–12** and **Core 1–12** as applicable, with number, colour name and swatch. The default sequence is Blue, Orange, Green, Brown, Slate, White, Red, Black, Yellow, Violet, Rose and Aqua. For repeated colours include the group and any recorded marking. A partial buffer only shows its actual cores. Allow selecting several cores in one operation. |
| Tray, splice position and port | Display separate **From** and **To** panels. List installed trays in number order, then their positions, and list recorded ports by their own labels. Show occupied, reserved, faulty and unavailable choices with a reason. Also display the known tray-to-panel mapping where applicable. |
| Patch cord | For cabinet cross-connects, require the local patch at each endpoint that needs a jumper. Capture the two ports and validate their connector compatibility against the recorded hardware and cord. A splice-only or pre-connectorized layout follows its recorded termination method. |

Keep the form inline in the existing Connection pane and use the current OpSyn controls. Keep **Add connection** and collapsible connection search in the sub-tab bar. Before confirmation show **From device → cable and cores → To device**, the per-core endpoint map and any proposed substitutions. Changing an endpoint or cable revalidates dependent selections and clears those that became invalid.

The outside-plant cable spans the cabinets. Within a splice-and-patch cabinet, the cable core can be spliced to a pigtail in a tray, presented at a panel port and connected with a patch cord to another port or splitter. Treat the cabinet cross-connect requirement as an OpSyn rule based on installed hardware. [TIA optical fibre component standard](https://tiaonline.org/standardannouncement/tia-issues-updated-optical-fiber-cabling-component-standard-ansi-tia-568-3-e/) · [CommScope tray and panel instructions](https://www.commscope.com/globalassets/digizuite/1001201-ifdh-288-rack-stubbed-cabinet-installation-instructions-adcp-96-121-rev-b.pdf) · [Corning cross-connect guidance](https://www.corning.com/optical-communications/in/en/home/applications/central-officeheadend-solutions/solutions/centrix.html)

**Behavioural test — Open, search and save a connection.** Open a cabinet on the map and choose **Show details → Connection → Add connection**. Use the keyboard to search for a device by name and for a cable by code. Verify that switching **is fed by / feeds** puts the cabinet on the correct side. Select a cable, buffer, core and endpoint ports, then change the cable and verify that incompatible selections clear. Review the new mapping, save and reload. Verify the persisted From, To, cable and core IDs against the preview. Repeat with a destination ONU and no cable, then with a destination closure and no cable. The ONU relationship saves with an unrecorded drop and the closure attempt is refused.

## 2. Cable eligibility and reuse

- Offer catalogue-supported cable sizes from **4 to 96 cores** for spans between ODFs, cabinets, closures and FDTs. Treat the range as an OpSyn policy. Use the actual cable's core count and construction to determine availability.
- Default **FDT → FAT** to **Box-to-box**. Use the selected cable's actual core count. Validate the category against the applicable catalogue rule and surface existing incompatible records for review.
- When a selected cable already spans the same pair, show its existing association and offer free cores on that span. Preserve the cable's stored end orientation. Resolve the chosen From and To devices against the canonical cable ends.
- When a cable already spans a different pair, show the existing endpoint codes and block reassignment in this form. Route intentional reassignment through the applicable maintenance workflow.
- An unassigned cable can receive its two endpoints as part of the same save when its record and route permit it. A partly assigned cable must agree with its known endpoint. Surface ambiguous or conflicting imported assignments for review.
- Show capacity for the whole cable and the selected buffer. For example, **12 total · 8 in use · 2 reserved · 2 available**. Also show faulty or otherwise unavailable cores if present. Availability requires eligible ends and claims at both endpoints for the requested operation. Distinguish compatible existing terminations that can be reused from ends occupied by another assignment. Count each core once in the summary.
- If a core is unavailable, identify its buffer, core and reason. Offer eligible alternatives on the same cable. If the cable has no eligible capacity, require a different eligible cable or a capacity change. Keep an existing allocation visible even when there are no free cores.

**Behavioural test — Reuse a span with remaining capacity.** Seed one 12-core cabinet-to-closure cable with eight used, two reserved and two available cores, plus a second closure. Open the same span and verify the counts and unavailable-core reasons. Allocate one free core and reload. The API and inspector show nine used, two reserved and one available on the original cable. Select that cable for the second closure and verify the existing endpoints are shown and confirmation is blocked. Allocate the last free core on the original span and verify that a further allocation is blocked. Open a separate FDT-to-FAT form and verify that Box-to-box is the default and the chooser reflects the selected cable's actual construction.

## 3. Two-ended allocation

1. After the engineer selects the source termination and cable cores, match the **same physical core IDs** at the far cable end. Allocate local tray positions, panel ports and patch ports independently at the two cabinets.
2. Prefer compatible matching positions when available. Otherwise propose the next compatible free positions, ordered by recorded tray and position, respecting tray-to-panel mappings and installed ports. For a batch, prefer keeping the group together when feasible. Claims, occupancy, connector compatibility and actual installation take precedence over numbering.
3. If A uses Trays 1–12 and B already has those trays occupied, alert the user and propose Trays 13–24 at B only if that installed capacity and mapping can support the requested allocation. If the request is for **12 cores**, allocate **12 compatible positions**. A single tray may have room for that batch.
4. Show why any proposed position differs, what is available and how much capacity is missing if allocation fails. Allow an engineer to override the proposal with other eligible positions. Require review of the final mapping before save. A preview does not claim resources.
5. Keep planned or reserved assignments distinct from confirmed physical terminations. Publish a complete live physical path after both ends and each required patch are confirmed through the applicable live work or accepted as-built workflow.

**Behavioural test — Allocate around occupied far-end trays.** Seed a cabinet pair with A's selected positions in Trays 1–12 and B's matching positions occupied. Configure B's Trays 13–24 as the next installed, compatible positions, with known panel and patch ports. Select the source allocation and verify the preview explains the substitution and preserves every core ID. Check that previewing alone creates no claims. Withhold a required patch and verify completion is blocked at the correct cabinet. Supply compatible patches and confirm both ends. Reload and compare the saved positions, ports and patches with the preview. Run the insufficient-capacity variant with too few eligible far-end positions and verify that no physical assignment is written.

## 4. Backend and data contract

The current create contract in `backend/app/modules/network/schemas.py` records source, destination, connection type and optional cable. Physical terminations, patches and splices are separate operations in `fibre_paths.py`. Reuse those domain rules. Use the existing cabinet layout, installed port, tray, fibre-end and capacity-claim records as the source of truth.

- Add a tenant-scoped lookup and allocation preview that returns device and cable eligibility, stable IDs for both endpoints and cores, occupancy, suggested assignments and conflict reasons. Use existing queries where they already expose the required data.
- Introduce a transactional create operation for the complete assignment. Validate permissions, lifecycle, tenant ownership, endpoint compatibility, cable requirement and ONU exception, cable construction, available capacity and topology rules. Reject self-links and cycles using the existing topology checks.
- Recheck eligibility under lock during save. Lock the affected inventory in a consistent order and use database uniqueness for physical endpoints and tray positions. Coordinate concurrent writers for claims, ports, splices, patches and cable endpoints. If a proposed position became occupied, return a specific conflict and a refreshed proposal for review.
- Commit the logical link, cable association, both endpoint records, any splices and patch cords, claim changes and audit entries together. Reuse the existing span or logical link on repeat allocations where applicable. Make retries idempotent and prevent duplicate reservations. Keep standalone inventory operations consistent with these validations.
- Review whether existing records can identify a multi-core assignment and its audit provenance. Add a migration only where that association or an integrity constraint is missing. Retain existing IDs, legacy cableless links and imported provenance. Flag incomplete legacy paths for reconciliation rather than inferring their cable, tray or port assignments. Apply the new cable rule to new assignments and explicit rewiring.
- Refresh connection lists, cable and cabinet capacity, port and tray occupancy, and directional traces after a successful save. A single saved relationship should appear as **Downstream** from its source and **Upstream** from its destination.

**Behavioural test — Competing saves and retry.** Open two authenticated browser sessions in the same tenant, preview the same free core and endpoint positions, then submit both confirmations concurrently. One succeeds. The other identifies the conflicting resource and offers a refreshed preview. Reload both inspectors and verify exactly one complete allocation and audit entry in the authenticated API and database, with no extra claim or partial endpoint. Replay the successful request with its original idempotency key and verify that the saved IDs and counts stay the same. In a rollback variant, inject a test-only failure after the first endpoint write and verify that the cable association, endpoint records and claims all roll back. In a tenant-isolation variant, exercise preview and save with a foreign fixture's IDs and verify that no foreign inventory or occupancy is exposed and no record is written.

## 5. Delivery sequence

1. **Inventory and contract.** Confirm endpoint identity and orientation, cable construction, claim semantics, installed tray/port mapping and compatibility rules. Agree on the preview, save and conflict payloads.
2. **Backend validation and allocation.** Implement cable eligibility, core availability, two-ended proposals and the atomic save path. Verify any required migration against existing live and imported fixtures.
3. **Inspector form.** Replace the current Add connection fields with searchable endpoints and cable, allocation controls, side-by-side preview and conflict handling. Add the cable usage summary and refetch affected views.
4. **Tracing and rollout.** Check the resulting path in both directions and verify audit and lifecycle handling. Release against test fixtures first. Review legacy exceptions before enabling new rules in production.

**Behavioural test — Upgrade a mixed inventory.** Start with a pre-change database containing a legacy cableless relationship, an imported cable with incomplete endpoint data and a commissioned trace. Apply the release build and any required migration. Open the existing records in the browser and verify that their IDs and provenance remain readable, the incomplete cable has a reconciliation state, and the commissioned trace returns the original hops. Use the new form to save a valid connection on verified inventory. Reload it and verify persistence. Attempt a new cableless link to a non-ONU device and verify the API rejects it while the legacy relationship remains available. Keep the migration output and browser evidence with the rollout record.

## 6. Release acceptance

| Scenario | Expected result |
| --- | --- |
| Cabinet → closure with a 12-core cable | One save records both ends. Reopening the same cable shows usage and permits another allocation only from eligible free cores on the same span. |
| One cable selected for a different endpoint pair | Existing endpoints are shown. Save is blocked. |
| ODF, cabinet, closure or FDT span | Catalogue-supported sizes in the agreed range appear. Buffer and core labels match the cable's actual construction. |
| FDT → FAT | Box-to-box is the default. Actual construction determines the available core choices. |
| Cabinet A uses Trays 1–12 and Cabinet B has them occupied | Preview reports the conflict and proposes the next installed compatible positions with the same core IDs. Insufficient capacity blocks completion. |
| Cabinet cross-connect without a required patch | Completion is blocked with the missing end and patch ports identified. Valid recorded patches appear in the physical trace. |
| Destination ONU with no cable | The logical link saves. The missing physical drop is shown in the trace. A cableless link to another device type is rejected. |
| Two users choose the same core, port or tray position | One save succeeds. The other gets a conflict without partial records. Retrying the successful request creates no duplicates. |
| Imported record with unknown endpoints or unverified tray inventory | Existing data remains readable. The allocation respects verified inventory and reports the missing information. |

Verify with backend allocation tests, PostgreSQL transaction and concurrency tests, and a Playwright journey from Add connection through reload, capacity review and bidirectional trace. Use isolated fixtures for cabinet capacity and existing allocations.

**Behavioural test — Commission and trace the complete path.** From the live map, create a cabinet cross-connect through the form using a verified cable, both device endpoints and required patches. Verify the intended relationship and capacity change on both devices. Reload, then launch the downstream trace from the source and the upstream trace from the destination using the map popups. Compare both traces with the committed cable core, tray positions, ports and patches. Verify the map uses the stored cable route and the audit view identifies the operator and saved assignment. Treat the run as a release gate alongside the section scenarios and record the Playwright command, fixture IDs and results.
