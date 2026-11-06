# Fix prompt: FTTx customer counts, upload workflow, and pole-routing consistency

Prepared from a read-only code review on 2026-11-06. This document is an implementation brief; creating it did not implement the fixes below.

## Objective and scope

Implement focused corrections to the existing FTTx designer. Read the current checkout and tests before editing. Preserve unrelated uncommitted changes, including the ongoing network GIS restructuring. Do not replace the designer or repeat completed UI redesigns.

Start with `docs/reports/module-restructuring/HANDOFF.md`. It records subsequent completion of the earlier 65-hop pole-routing fix. The current source contains those changes. Treat the old failure as regression evidence, not proof that the same defects are still present. Do not revert working junction discovery, physical support anchors, or proposed-pole generation.

Deliver corrections in this order: customer-count semantics; upload/config persistence; remaining routing inconsistencies; regression verification. Do not change customer allocations or capacity limits merely to make the popup appear correct. Do not commit, push, or alter saved design results as part of these fixes.

## 1. Correct the FAT customer metric

### User-confirmed meaning

- One input homepass point represents a building/premises.
- Its configured numeric attribute is the number of potential customers in that building. One point can represent multiple customers.
- A building's customer demand can be split between FATs. Each FAT counts only the allocation assigned to it.
- For a selected FAT, the existing **Customers downstream** metric must show customers directly served by that FAT. It must not count premises or include customer allocations served by later FATs in the cascade.
- Keep the upstream/downstream device lists. Their traversal is a separate concern from the selected FAT's local customer quantity.

### Confirmed defect and evidence

`frontend/src/features/network-map/FttxRunPreview.tsx`, `FttxRelationshipPanel` (approximately lines 342-364), creates nodes named `Customer ${customer_id}`, traverses the whole downstream graph with a `Set`, and displays `customers.length`. This both collapses multiple allocations at one building and includes subsequent FATs' buildings.

Saved output was checked for run `594da6f2-a1b9-40ac-977e-ce87db4017e8` during the investigation:

| Selected FAT | Saved `total_customers` | Direct customer drop records | Unique direct building IDs | Existing popup |
|---|---:|---:|---:|---:|
| FAT-AAA-21B-04 | 7 | 7 | 2 | 2 |
| FAT-AAA-03B-01 | 8 | 8 | 4 | 15 |

The four FATs in the second FAT's B-wing each serve 8 customers: 32 allocations across 15 unique building IDs in total. The requested metric for FAT-AAA-03B-01 is **8**, not 15 or 32.

Relevant backend sources:

- `engine/fat_generation.py`: `customer_allocations` records per-building allocated quantities and the rebalancer checks their sum against `total_customers`.
- `engine/cable_routing.py`, `route_fat_to_homepasses`: emits one drop per allocated customer; several drops can have the same building/customer endpoint ID.
- `engine/output_layers.py`: writes each FAT's `total_customers` to the output feature.
- `engine/config.py`: `MIN_FAT_CAPACITY = 7`, `MAX_FAT_CAPACITY = 8`.
- `engine/validation.py`, `validate_capacity_and_absorption_model`: rejects ordinary customer-serving FATs outside 7-8; permits only the explicitly flagged single global final-FAT exception below the minimum and zero-customer relay FATs. Do not remove these rules.

### Required implementation

1. Read the selected FAT's authoritative saved `total_customers` from the results feature. Handle numeric serialization explicitly; preserve a legitimate zero. Missing or invalid counts must not silently become zero, eight, or a count of unique building IDs.
2. Keep the metric label **Customers downstream**, with the local-allocation meaning above. Do not add a building counter or another explanatory panel unless needed to resolve an existing ambiguity.
3. If a full-cascade metric is retained anywhere, name it separately and sum allocations across each distinct served FAT once. For FDT/closure/pickup selections, aggregate the distinct customer-serving FATs in that device's scope. Avoid double counting through both ownership and cable edges, cycles, repeated paths, or split-building IDs. Preserve the existing device-relationship feature.
4. Inspect older-output compatibility. If a fallback is needed, use a verified allocation quantity, such as this output format's per-customer drop records scoped to the selected FAT. Do not assume that all other network representations use one edge per customer. Show an unavailable value when the data cannot establish the quantity.
5. Do not present every count below 7 as an engine violation: relay/final-FAT exemptions exist. The current FAT output does not export their flags; if the UI needs to classify capacity compliance, expose that provenance explicitly rather than guessing from a name or count.

### Acceptance checks

- Two buildings containing a combined 7 allocated customers display 7.
- A FAT with 8 direct allocations and three downstream FATs displays 8; relationship lists still show the three downstream devices.
- A ten-customer building split 7/3 between FATs contributes 7 to the first and 3 to the second. A parent aggregate contributes 10, not 1 or 20. This is an allocation-counting fixture, not permission for an ordinary FAT to violate capacity validation.
- Missing, malformed, numeric-string, and zero totals are handled deliberately. Repeated edges and cyclic relationship data terminate and do not duplicate aggregate counts.
- Backend regressions continue rejecting ordinary counts of 6 and 9 and preserving the existing documented exceptions.

## 2. Make Upload Layers save consistently and advance only on explicit action

Inspect `frontend/src/pages/fttx-designer/FttxDesignerWizardPage.tsx`, especially `HomepassFieldSelector`, `LayerUploadCard`, `StepLayers`, and the step selection logic; also inspect `frontend/src/api/fttx-designer.api.ts` and `backend/app/modules/fttx_designer/router.py`.

### Confirmed gaps

- `HomepassFieldSelector` sends `{config: ...}` without `name`. `update_run_config` uses `RunCreate`, whose omitted name defaults to `None`, and unconditionally assigns `run.name = body.name`. Choosing the customer-count field can erase the run name.
- `StepLayers` checks only required layer presence and pending mutation count. A missing field, a field removed by replacing the homepass layer, or a failed field-save request can leave Continue enabled.
- Field state is initialized once and remains optimistic after a failed save. Replacing the homepass layer does not reliably reconcile that state with the new `property_keys`.
- Success callbacks invalidate queries without waiting for updated saved configuration. A save can cease being pending before Review has the configuration it will execute. Rapid field changes can also produce overlapping whole-config writes.
- Field choices include all property keys, including text-only fields. `engine/homepass_assignment.py`, `_parse_homepass_value`, converts missing/nonnumeric values to zero. Selecting an unsuitable field can therefore lose customer demand even when the property exists. This is distinct from the confirmed popup counting defect.

### Required implementation

1. Define and test omitted-field behavior at the config API boundary: omitting `name` preserves it, while an explicit supported rename/clear still works. Preserve authorization, tenant isolation, and status gates. Avoid relying only on one caller remembering to resend the name.
2. Make the chosen homepass count field a valid, saved choice from the current uploaded layer. Support the engine's valid `Name` default when present; do not accept a removed or nonexistent field. Validate that it represents numeric demand, including supported numeric strings. Reject an unsuitable text-only field before execution; report invalid/missing values in mixed data rather than silently presenting their conversion to zero as complete demand. Preserve legitimate zero demand and define mixed-data handling consistently with the engine.
3. Ensure rapid selection changes cannot finish with an older selection persisted after a newer selection. Keep the visible and persisted selection consistent after failure, retry, refetch, and homepass replacement.
4. Advance only when required uploads and the effective count-field configuration are confirmed saved, and only after **Save and Continue** is clicked. Wait for authoritative cache state or use the successful response before rendering Review. Preserve all metadata and other configuration keys.
5. Backend `ready` means the inputs satisfy its upload gate; it must not automatically navigate the UI to Review. Keep the existing explicit navigation behavior. Refreshing before the click must stay on Upload Layers.

### Acceptance checks

- Saving the count field preserves run name, project/design code, region, state, country, and other settings.
- The final required upload changes readiness but leaves the user on Upload Layers.
- Optional uploads and replacements remain available before continuing.
- A missing/removed field, failed save, or pending upload cannot proceed with an invalid or stale configuration.
- A text-only field cannot silently create a zero-demand design; numeric strings remain supported and legitimate zeros remain distinguishable from invalid values.
- After a successful explicit Continue, Review shows the exact persisted count field. Exercise delayed responses, rapid field changes, and replacement of a homepass file with different properties.

## 3. Complete routing consistency without undoing the completed connectivity repair

### Current baseline

The earlier run `6fb1c952-5f56-4595-bdf6-4cb678922f07` reproduced 65 failed hops, including the 9.39 m unmounted anchor and a graph with 40 components. Later work recorded in `HANDOFF.md` reports successful completion of the corresponding workload with 24 FDTs, 359 FATs, one support component, and no isolated poles. That reported replay was not repeated while preparing this prompt.

Current code already includes `support_geometry`, missing-device support proposals, geometry-derived road junctions, traversal of short pole-less links, recognition of all negative connector IDs, and route-span pole proposals. Preserve these and their tests. The old 15 m road-match mismatch and `-1`-only connector check are no longer valid descriptions of the current caller path.

### Confirmed remaining inconsistency

`engine/cable_routing.py`, `CableRouter.find_support_path_points` (approximately lines 528-540), can replace a routed pole path with a shorter **road** path when the pole path is at least 120 m and at least 2.5 times the straight distance. It does not prove support coverage for the replacement. The caller can still label the result `pole_to_pole`.

Remove silent mode substitution. A selected pole-to-pole route must be backed by the accepted support graph. Road routing may help find candidate support locations, but returning its geometry as the final pole route requires explicit support verification and inclusion in the support graph. Keep ordinary road mode working. When no compliant support route exists, return a truthful diagnostic; do not hide it by increasing tolerances or allowing unsupported cables.

### Support-proposal accounting gaps

`engine/structures.py`, `propose_poles_at_cable_turns`, resets its sampled unsupported distance whenever a point is within 12 m of any existing/proposed pole. This measures gaps between proximity envelopes rather than actual consecutive support locations. Its docstring promises that no span exceeds `max_span_m`, but the implementation can miss overshoot. A source-derived regression fixture is a straight 72 m route with endpoint poles and a 60 m setting: the 60 m sample enters the endpoint pole's 12 m radius before triggering a proposal. Verify this through the real function before changing it.

The same `_has_support` predicate checks only Euclidean distance. A pole on a nearby disconnected parallel street can suppress a corner/span proposal even though that pole cannot support the planned route in the support graph.

Measure actual support spans, including the final gap, and make support eligibility agree with the route corridor and support-graph rules. Resolve the existing spacing-policy inconsistency described below; do not conceal it by changing the proximity radius or promising an unverified hard maximum.

### Additional current gaps to reproduce before changing

- `engine/pole_routing.py` adds consecutive same-road edges before the junction-path support checks. Consequently, bends on a single road feature can bypass checks applied to equivalent geometry split across road features. Reproduce the same physical bend represented as one road and as several roads; make the support decision consistent.
- Distinguish `pole_max_spacing_m` as a pole-proposal/densification setting from a universal hard span limit. Current comments explicitly allow longer existing same-road spans. Do not invent a new engineering limit by applying the junction cap everywhere; preserve or explicitly document the established policy while eliminating unsupported-turn bypasses.
- Most layout/wing planning still uses the road-distance oracle; pole-specific evaluation happens later. Reproduce a case where road-feasible wing membership is support-infeasible. At minimum, perform final pole-mode feasibility/repair against the same support geometry that will be emitted. Preserve ownership, PON assignments, FAT/FDT capacities, customer drop limits, and bounded repair/cancellation behavior. Do not require a wholesale engine rewrite merely because initial planning uses roads.
- The junction corridor search retains only the shortest path to each node and validates turn support after reaching another pole. An unsupported shortest path may discard a longer supported alternative within the cap. Add that fixture before changing the search; any correction must remain bounded and preserve geometry/weight consistency.

### Acceptance checks

- A tempting shorter road path cannot silently replace a valid pole path or conceal an unsupported connection.
- Valid pole routes preserve real mounting anchors, geometry endpoints, and lengths; cosmetic FAT offsets do not change which pole is used.
- Equivalent road segmentation produces consistent junction/turn decisions; unrelated parallel streets are not connected merely because they are nearby.
- Span checks at the configured threshold, just above it, at 72 m with a 60 m setting, and between 5 m sampling boundaries follow an explicit consistent policy. A nearby pole on a disconnected street cannot suppress a required proposal.
- A supported alternative within the allowed search distance is not lost solely because a shorter candidate contains an unsupported turn. Road-mode feasibility alone cannot approve a disconnected pole hop, including wings outside the small local permutation search.
- Missing mounts can receive explicitly inventoried proposed poles only when enabled and within the existing siting, occupancy, and customer-reach rules. Disabled proposals leave actionable failures.
- Existing tests for missing supports, junctions, crossings, repaired gaps, geometry routing, planning consistency, and bounded repair remain green. Add a regression for the silent road fallback.
- If replaying saved inputs, use an isolated offline copy. Report actual output, route mode, component diagnostics, capacity results, and any remaining infeasible hops. Do not rewrite the saved run or claim success solely from the older handoff.

## 4. Preserve the accepted interface and fix regressions around it

The following work is already present and is a regression boundary:

- Configuration sections are **Parameters, Optical, Deployment, Execution**, in that order, as accessible collapsible rows. There is no Network Layers category.
- Project/design code, region, state, country, and the existing project/run identity values persist in run configuration and appear in Review. Do not introduce mandatory metadata rules that were never requested.
- The page header contains only the back arrow and project name. Do not restore the workspace eyebrow, run-ID caption, or setup heading/description removed at the user's request.
- Retain the compact aligned forms, upload rows, Opsyn tokens, restrained glass navigation, light/dark support, and mobile layout. Action footers must not cover inputs.
- The optical splitter-library and fiber-attenuation JSON editors remain removed. The engine still needs valid saved/default object values.

Two follow-up issues need attention:

1. `frontend/src/__tests__/auto-design.test.tsx`, controlled-form test, still queries `role="tab"` for Parameters. This was reproduced on 2026-11-06: one selected test fails because the UI now exposes an expanded accordion button. Update the test to the accepted interaction and preserve its controlled-field assertion; do not restore tabs just to satisfy the old selector.
2. `fttxSettings.ts` still throws when hidden optical object values are malformed, and `AutoDesignDrawer.tsx` converts settings outside a guarded mutation path. Verify this malformed-saved-config case and provide controlled recovery without reintroducing raw JSON editing. Preserve valid custom optical objects exactly; do not silently discard them or display a false successful save. Missing optional settings may use established defaults. Do not claim that valid existing runs currently fail this way.

## Verification and deliverables

Use the project's existing test tools and isolated fixtures. No new UI framework or external service is needed.

- Frontend: focused relationship-count tests; upload/config transition tests; the existing `auto-design.test.tsx` and `fttxSettings.test.ts`; then relevant typecheck and lint. Test both the standalone wizard and shared Auto Design drawer.
- Backend: focused config-update persistence test and relevant FAT-capacity, pole-routing, geometry, and planning regressions. Existing useful files include `test_missing_device_poles.py`, `test_pole_routing_diagnostics.py`, `test_pole_junction_routing.py`, `test_pole_graph_road_junctions.py`, `test_cable_routing_geometry.py`, and `test_b2b_planning_consistency.py`.
- Read test-environment instructions in `HANDOFF.md` before starting services. Do not run destructive database setup against the development database. The prior local Python lacked `rtree`; use the supported dependency environment and disclose unavailable checks.
- Browser: verify the two FAT examples display 7 and 8, manual Upload Layers continuation, metadata retention, removed JSON editors, and usable desktop/mobile layouts using isolated test data.
- Report changed files, confirmed causes, passing/failing checks, and remaining limitations briefly. Separate newly reproduced failures from historical evidence. Do not claim the entire engine is verified from a popup test or from a previously completed replay.

Expected outcome: the FAT popup reports allocated customers correctly; the upload workflow preserves identity and saves before explicit navigation; pole mode never disguises an unsupported road route; and the accepted interface remains intact.
