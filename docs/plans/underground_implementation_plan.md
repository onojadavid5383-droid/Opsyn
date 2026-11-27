# FTTx Intelligent Underground Auto-Design System
## Technical Implementation Plan

**Project type:** Enhancement of the existing QGIS FTTx Auto-Design Engine  
**Design approach:** Combined infrastructure-driven and demand-driven design  
**Survey platform:** Google Earth Pro  
**Primary road data source:** OpenStreetMap (OSM)  
**Implementation strategy:** Modular enhancement of the existing system

---

## 1. Project objectives

The primary objective is to develop an intelligent underground FTTx design engine capable of generating technically feasible, cost-effective and deployment-ready fiber networks with minimal manual intervention.

The system shall:

- Significantly reduce field survey and network design time.
- Eliminate compulsory manual drawing of existing duct routes.
- Automatically reconstruct underground infrastructure from surveyed chamber points.
- Automatically determine road widths, road sides and accessible underground corridors.
- Maximize the utilization of existing civil infrastructure.
- Minimize excavation, new chambers, ducts, road crossings and overall deployment costs.
- Preserve the existing single-PON and dual-PON splitter architecture.
- Prevent customer drop cables from crossing roads.
- Support intelligent chamber sharing and duct sharing.
- Validate civil, geographical and optical network integrity.
- Generate accurate underground designs, material quantities and BOQs.

## 2. Core engineering principles

The following principles shall govern the implementation:

1. Customer drop cables must never cross roads.
2. Network cables other than customer drops may cross roads at approved locations where economically beneficial.
3. Cable routes must not pass through unrelated buildings or prohibited areas.
4. Existing infrastructure should be reused where technically feasible and economically beneficial.
5. Mandatory engineering constraints must not be compromised to reduce costs.
6. Unknown infrastructure information must not be represented as confirmed information.
7. Civil infrastructure and optical network infrastructure must be managed independently but remain interconnected.
8. FAT and FDT classifications shall be determined by splitter ratio, hierarchy level and network function.
9. Existing aerial design functionality must not be negatively affected by underground design enhancements.
10. Surveyors should capture only essential information that cannot be reliably derived automatically.

---

## 3. Design modes

Introduce three underground design modes.

### 3.1 Existing infrastructure mode

- Utilize existing chambers, ducts and approved crossings.
- Do not propose new civil infrastructure.
- Identify infrastructure capacity limitations.
- Report customers that cannot be served.
- Permit inferred infrastructure in preliminary designs, subject to verification.

### 3.2 Expansion mode

- Reuse existing underground infrastructure.
- Propose new chambers and ducts where required.
- Extend infrastructure to underserved road corridors.
- Introduce economically beneficial road crossings.
- Upgrade insufficient infrastructure capacity.

### 3.3 Greenfield mode

- Generate a complete new underground network.
- Determine optimal chamber locations.
- Generate underground duct corridors.
- Design road crossings where required.
- Optimize the entire network based on customer demand and construction costs.

## 4. Optimization profiles

The optimization profile shall operate independently of the selected design mode.

| Profile | Objective |
|---|---|
| Minimum Cost | Minimize total deployment cost |
| Maximum Reuse | Maximize utilization of suitable existing infrastructure |
| Balanced | Balance cost, reuse, maintenance and expansion requirements |

**Default profile:** Minimum Cost.

All profiles must comply with mandatory engineering constraints.

---

## 5. Google Earth Pro survey integration

### 5.1 Point-based survey methodology

The system shall eliminate compulsory manual duct line capturing.

Surveyors shall primarily capture:

- Existing handholes.
- Existing manholes.
- Homepass locations.
- Existing network equipment, where applicable.
- Exceptional obstructions.
- Confirmed crossing connections.

The system shall accept KML/KMZ survey files and convert their placemarks, descriptions and folder information into structured infrastructure records.

### 5.2 Sequential chamber naming

Introduce sequential naming conventions to enable automatic connectivity reconstruction.

Example:

```
HH-R01-L-001
HH-R01-L-002
HH-R01-L-003

HH-R01-R-001
HH-R01-R-002
HH-R01-R-003
```

Naming components:

| Component | Meaning |
|---|---|
| HH | Handhole |
| MH | Manhole |
| R01 | Unique route identifier |
| L | Left-side sequence |
| R | Right-side sequence |
| 001 | Sequential chamber number |

The route identifier shall prevent accidental connections between unrelated chamber sequences.

Road-side labels shall be validated against the system's calculated road orientation. They shall not override actual geographical evidence.

### 5.3 Standard survey keywords

| Keyword | Purpose |
|---|---|
| WAYS=4 | Default number of duct ways |
| NEXT_WAYS=2 | Change outgoing duct capacity for subsequent segments |
| OCCUPIED=1 | Number of occupied ways on a specified connection |
| BLOCKED=1 | Number of blocked ways on a specified connection |
| SIZE=SMALL | Small chamber |
| SIZE=MEDIUM | Medium chamber |
| SIZE=LARGE | Large chamber |
| SIZE=UNKNOWN | Unverified chamber size |
| CONNECT=HH-R01-L-005:4 | Explicit connection with four ways |
| CROSS=HH-R01-R-003:2 | Road-crossing connection with two ways |
| BREAK | No connection to the next sequential chamber |
| END | End of chamber sequence |
| CONFIRMED | Verified outgoing connectivity |
| UNKNOWN | Unverified connectivity |
| FULL | No additional chamber hosting capacity |
| TRANSIT | Chamber intended for cable transit |
| DAMAGED | Infrastructure requires inspection or repair |
| NO_CROSS | Prohibited crossing location |
| NO_DIG | Prohibited excavation area |
| NO_ACCESS | Restricted access |
| DRAINAGE | Drainage obstruction |
| WALL | Physical barrier |
| GATE | Potential access location |
| ENTRY | Optional customer service entry point |

The parser shall define clear keyword precedence, scope and inheritance rules.

Connection-specific information shall be associated with individual duct segments rather than entire chambers.

### 5.4 Survey automation

The surveyor shall not be required to manually calculate:

- Duct length.
- Road width.
- Road chainage.
- Road orientation.
- Available duct capacity.
- Duct route geometry.
- Road junction geometry.
- Chamber spacing.
- Proposed infrastructure quantities.

These calculations shall be performed automatically.

---

## 6. OSM road intelligence engine

### 6.1 Automatic road width extraction

Determine road width using the following hierarchy:

1. OSM width attribute.
2. Carriageway width attribute, where available.
3. Estimated width attribute.
4. Lane count and configurable lane-width assumptions.
5. Road classification defaults.
6. Manual override where necessary.

Initial proposed defaults:

| Road classification | Default width |
|---|---:|
| Motorway | 14 m per carriageway |
| Primary | 12 m |
| Secondary | 10 m |
| Tertiary | 8 m |
| Residential | 6 m |
| Service | 4 m |
| Living street | 4 m |
| Track | 3 m |

These values shall be configurable planning estimates rather than fixed engineering standards.

The system shall record the width source and confidence level for every road segment.

### 6.2 Underground corridor generation

Automatically generate independent underground routing corridors on both sides of the road.

The nominal corridor offset shall be calculated as:

```
Corridor offset = (Road width / 2) + Road edge setback
```

Existing chamber coordinates shall refine corridor alignment without altering their surveyed positions.

The system shall account for:

- Curved roads.
- Divided carriageways.
- Parallel roads.
- Road junctions.
- Roundabouts.
- Road width changes.
- Existing chamber positions.
- Buildings and mapped obstructions.

### 6.3 Road junction intelligence

Automatically detect and process:

- T-junctions.
- Crossroads.
- Y-junctions.
- Roundabouts.
- Dead-end roads.
- Complex intersections.
- Grade-separated intersections.

Generate valid corridor connections around road corners without introducing unauthorized crossings.

Road intersections shall not automatically imply underground connectivity.

### 6.4 Connected corridor identification

Introduce a unique connected corridor ID.

The corridor ID shall determine which chambers, splitters and customers can connect without crossing a road.

Simple LEFT and RIGHT classifications alone shall not be considered sufficient for complex road networks.

---

## 7. Underground connectivity reconstruction

### 7.1 Sequential connectivity

Automatically reconstruct candidate duct segments between consecutively numbered chambers belonging to the same route sequence.

The system shall:

- Validate chamber order.
- Follow accessible road corridors.
- Apply inherited duct capacities.
- Process explicit connections.
- Process crossing connections.
- Respect BREAK and END instructions.
- Detect missing sequence numbers.
- Prevent duplicate duct segments.
- Prevent unauthorized road crossings.

### 7.2 Connectivity classification

Every duct segment shall have a connectivity classification.

| Classification | Description |
|---|---|
| Confirmed | Physical connection verified |
| Inferred | Connection derived from survey naming and geography |
| Proposed | New infrastructure required |

Physical connectivity confidence and route geometry confidence shall be recorded separately.

A confirmed physical connection may still have inferred route geometry.

### 7.3 Unknown infrastructure

Where duct capacity, condition or connectivity is unknown:

- Permit preliminary planning using clearly identified assumptions.
- Flag the infrastructure for verification.
- Do not represent unknown capacity as confirmed available capacity.
- Prevent final deployment approval where unresolved information affects feasibility.

---

## 8. Customer allocation and splitter placement

### 8.1 Preserve existing building-facing logic

Retain and enhance the existing road-facing building identification methodology.

The system shall:

- Identify buildings facing accessible road corridors.
- Determine the appropriate building frontage.
- Associate homepasses with accessible underground corridors.
- Evaluate multiple frontages for corner buildings.
- Avoid routes passing through unrelated buildings.
- Avoid compulsory customer entry-point surveying.

### 8.2 Corridor-based customer clustering

Customers shall be grouped according to accessible underground corridors before splitter allocation.

Retain the existing engineering requirements:

| Parameter | Requirement |
|---|---:|
| Minimum customers per FAT | 7 |
| Maximum customers per FAT | 8 |
| Maximum customer drop distance | 150 m |
| Maximum FAT-to-FAT distance | 150 m |
| Maximum FDT-to-FAT distance | 250 m |
| Maximum FATs per wing | 4 |

Distances shall be evaluated along feasible network routes according to the existing architecture.

### 8.3 Controlled underutilization

Where isolated underground corridors cannot satisfy minimum FAT utilization:

1. Search neighboring accessible corridors or connected streets.
2. Rebalance customer allocation.
3. Evaluate alternative splitter locations.
4. Permit controlled underutilization where necessary.
5. Record the reason for the exception.
6. Preserve spare splitter ports for future customers.

The minimum FAT capacity exception shall operate at the isolated corridor level rather than only at the final FAT in the entire project.

Customer road-crossing restrictions shall always take priority over minimum splitter utilization.

### 8.4 Customer drop routing

Customer drop cables shall:

- Remain within accessible road-side corridors.
- Never cross roads.
- Avoid unrelated buildings and restricted areas.
- Follow feasible routes.
- Remain within the maximum permitted drop distance.

Shared customer access infrastructure may be utilized where compatible with the existing building-facing methodology and installation requirements.

---

## 9. Chamber placement and optimization

### 9.1 Chamber placement triggers

Propose new chambers only where required for:

- Splitter hosting.
- Closure hosting.
- Cable pulling.
- Duct branching.
- Road-crossing access.
- Excessive pulling distance.
- Significant duct bends.
- Insufficient existing chamber capacity.
- Customer coverage.
- Network expansion.

### 9.2 Chamber selection priority

Evaluate the following options:

1. Reuse a suitable existing chamber.
2. Adjust splitter placement to utilize existing chambers.
3. Share existing chambers between compatible devices.
4. Propose a new handhole.
5. Propose a new manhole where required.

### 9.3 Chamber functions

Support the following chamber functions:

- Hosting chamber.
- Transit chamber.
- Junction chamber.
- Pulling chamber.
- Crossing access chamber.
- Multifunction chamber.

A chamber may perform multiple compatible functions.

Not every chamber shall require a splitter or closure.

### 9.4 Shared chamber infrastructure

Allow multiple compatible splitters and closures to occupy the same chamber, subject to:

- Physical dimensions.
- Existing occupancy.
- Device installation suitability.
- Cable bend radius.
- Cable slack storage.
- Duct entry capacity.
- Maintenance accessibility.

Reserve 25% of usable chamber space for future expansion.

The reserve calculation must not replace physical layout and clearance validation.

---

## 10. Duct capacity management

### 10.1 Existing duct capacity

Each duct segment shall maintain:

- Total ways.
- Occupied ways.
- Blocked ways.
- Available empty ways.
- Reserved ways.
- Internal duct diameter.
- Cable occupancy.
- Installation condition.
- Connectivity status.

Calculate available empty ways as:

```
Available empty ways =
Total ways - Occupied ways - Blocked ways
```

Occupied ways may have additional cable capacity, subject to duct-sharing validation.

### 10.2 Dynamic duct sizing

Support configurable duct configurations, including:

- Two-way ducts.
- Four-way ducts.
- Six-way ducts.
- Eight-way ducts.
- Higher-capacity configurations where required.

Duct sizing shall be determined by cable demand, cable dimensions, installation feasibility and future expansion requirements.

### 10.3 Spare duct capacity

Reserve a minimum of 25% of total duct ways, rounded upward to the nearest whole way.

```
Required reserve = CEILING(Total ways × 0.25)
```

Blocked ways shall not count as spare capacity.

Where existing infrastructure cannot meet the reserve requirement, the system shall evaluate expansion or report the constraint for review.

### 10.4 Intelligent duct sharing

Permit multiple compatible cables within a single duct way where technically feasible.

Validate:

- Duct internal diameter.
- Cable external diameter.
- Permissible duct fill.
- Pulling feasibility.
- Cable compatibility.
- Maintenance accessibility.
- Future cable replacement requirements.

Unknown cable occupancy or dimensions must be verified before final approval.

---

## 11. Road-crossing optimization

### 11.1 Crossing policy

| Cable connection | Road crossing |
|---|---|
| Pickup to closure | Permitted |
| Closure to FDT | Permitted |
| FDT to FAT | Permitted |
| FAT to FAT | Permitted |
| FAT to customer | Strictly prohibited |

Permitted crossings shall remain subject to feasibility, cost optimization and required approvals.

### 11.2 Crossing selection

The system shall:

- Identify confirmed existing crossing ducts.
- Evaluate available crossing capacity.
- Consolidate multiple network cables into shared crossings.
- Compare alternative crossing locations.
- Evaluate new crossing construction costs.
- Avoid unnecessary crossings.
- Respect prohibited crossing locations.

### 11.3 Road classification restrictions

Road classification shall influence crossing cost and feasibility.

Higher-class roads shall have stricter crossing requirements and configurable construction restrictions.

OSM road classification shall not be treated as construction authorization.

### 11.4 Crossing construction methods

Support configurable construction methods, including:

- Horizontal directional drilling (HDD).
- Open-cut excavation.
- Reuse of existing crossing ducts.
- Other approved trenchless methods.

New crossings shall remain proposed until technically verified and approved.

---

## 12. Cable pulling and installation methods

### 12.1 Adaptive chamber spacing

Introduce the following configurable planning parameters:

| Parameter | Initial value |
|---|---:|
| Preferred chamber spacing | 80 m |
| Maximum straight duct section | 150 m |
| Significant bend detection | 45° |
| Maximum cumulative bend between pulling chambers | 180° |

These are preliminary planning defaults and must be overridden where manufacturer specifications or installation conditions require stricter limits.

### 12.2 Automatic bend detection

Analyze generated duct geometry to identify:

- Sharp bends.
- Gradual curves.
- Excessive cumulative bends.
- Potential cable pulling difficulties.
- Intermediate chamber requirements.

### 12.3 Installation methods

Support:

1. Conventional cable pulling — default.
2. Cable blowing.
3. Direct burial.

Each installation method shall have independent technical constraints and construction costs.

Direct burial shall not be automatically selected solely because it is cheaper.

---

## 13. Optical network architecture

### 13.1 Splitter classification

FAT and FDT shall be represented as functional splitter classifications based on:

- Splitter ratio.
- Hierarchy level.
- Upstream relationship.
- Downstream relationship.
- Network function.
- PON association.
- Wing assignment.

The underground design shall preserve the existing optical cascading architecture.

### 13.2 Single-PON and dual-PON architecture

| Parameter | Single PON | Dual PON |
|---|---:|---:|
| Level 1 splitters (1×2) | 1 | 2 |
| Wings | 2 | 4 |
| Maximum FATs per wing | 4 | 4 |
| Minimum FATs per FDT | 7 | 14 |
| Maximum FATs per FDT | 8 | 16 |
| Maximum customers | 64 | 128 |

Preserve the existing cascading splitter pattern, subject to verification of the current implementation and equipment specifications.

### 13.3 Fiber core management

Retain and validate:

- Fiber core allocation.
- Buffer allocation.
- Fiber color codes.
- Buffer color codes.
- PON assignments.
- Wing assignments.
- Upstream and downstream relationships.
- Closure-to-FDT core allocation.
- Spare fiber cores.
- Cascading sequence.

### 13.4 Civil and optical separation

A cable may traverse multiple chambers and duct segments without requiring a splice or termination.

The system shall distinguish between:

- Physical cable route.
- Cable pulling section.
- Optical cable continuity.
- Splice point.
- Splitter location.
- Termination point.

Transit chambers shall not automatically introduce optical splices.

### 13.5 Optical power budget

Calculate optical loss from the OLT to every customer.

Include:

- Fiber attenuation.
- Splitter insertion loss.
- Cascading through-port loss.
- Tap-port loss.
- Splice loss.
- Connector loss.
- Engineering safety margin.

Validate the calculated loss against the selected OLT/ONU optical budget.

Where equipment specifications are missing, identify the optical calculation as preliminary.

Reject final designs that exceed permitted optical limits.

Apply optical validation to both aerial and underground designs.

---

## 14. Partial infrastructure coverage

Where underground infrastructure exists on only one side of a road:

- Identify customer demand on the undeveloped side.
- Determine required splitter capacity.
- Reuse suitable upstream infrastructure.
- Propose only the necessary civil infrastructure.
- Consolidate road crossings.
- Maintain independent customer drop corridors.

Do not automatically duplicate infrastructure along the entire opposite side of the road.

Where serving a small number of customers requires disproportionately expensive infrastructure, generate a feasible design and flag it as:

```
HIGH COST PER HOMEPASS
```

Customers shall not be silently excluded because of deployment cost.

---

## 15. Infrastructure and equipment catalogues

Introduce configurable catalogues rather than hardcoding equipment and construction assumptions.

### 15.1 Chamber catalogue

Include:

- Chamber type.
- Internal dimensions.
- Usable space.
- Duct entry capacity.
- Installation cost.
- Maintenance clearance.
- Expansion reserve.

### 15.2 Splitter and closure catalogue

Include:

- Equipment dimensions.
- Splitter ratio.
- Splitter level.
- Port capacity.
- Insertion loss.
- Through-port loss.
- Tap-port loss.
- Underground installation compatibility.
- Equipment cost.

### 15.3 Cable catalogue

Include:

- Fiber core capacity.
- Buffer configuration.
- Cable external diameter.
- Minimum bend radius.
- Maximum pulling tension.
- Fiber attenuation.
- Installation compatibility.
- Cost per metre.

### 15.4 Duct catalogue

Include:

- Duct material.
- Internal and external diameter.
- Number of ways.
- Permissible fill.
- Installation method.
- Cost per metre.

### 15.5 Construction cost catalogue

Include:

- Excavation cost.
- Duct installation cost.
- Chamber installation cost.
- HDD crossing cost.
- Open-cut crossing cost.
- Surface reinstatement cost.
- Cable installation cost.
- Splicing and termination cost.

---

## 16. Network cost optimization engine

### 16.1 Optimization hierarchy

The engine shall prioritize:

1. Mandatory geographical restrictions.
2. Network connectivity.
3. Engineering and optical requirements.
4. Customer coverage.
5. Total deployment cost.
6. Existing infrastructure reuse.
7. Maintenance accessibility.
8. Material consumption.

Agreed spare capacity requirements shall be treated as engineering constraints, subject to explicitly documented exceptions.

### 16.2 Alternative design evaluation

Generate and compare feasible alternatives involving:

- Splitter locations.
- Single-PON and dual-PON configurations where permitted.
- Existing chamber reuse.
- Shared chamber configurations.
- Shared duct routes.
- Road-crossing locations.
- New infrastructure requirements.
- Installation methods.

Select the best feasible design according to the selected optimization profile.

The system shall not claim a globally optimal solution unless the optimization method can establish that result.

### 16.3 Cost calculation

Calculate the total deployment cost from:

```
Total deployment cost =
Civil infrastructure cost
+ Fiber infrastructure cost
+ Installation cost
+ Road-crossing cost
+ Surface reinstatement cost
+ Other configured construction costs
```

Shared infrastructure must be counted only once.

---

## 17. Survey and design validation

### 17.1 Survey validation

Detect:

- Duplicate chamber IDs.
- Missing sequence numbers.
- Invalid naming conventions.
- Invalid keywords.
- Contradictory connections.
- Incorrect road-side classification.
- Excessive chamber separation.
- Missing duct capacity.
- Invalid occupancy.
- Disconnected infrastructure.
- Missing crossing destinations.
- Ambiguous road associations.

### 17.2 Automatic correction

Automatically normalize harmless formatting inconsistencies.

Never automatically modify:

- Surveyed chamber coordinates.
- Confirmed physical connectivity.
- Physical duct capacity.
- Existing infrastructure condition.
- Existing equipment occupancy.

### 17.3 Validation severity

| Severity | Action |
|---|---|
| Critical | Block affected infrastructure or design |
| Warning | Permit preliminary design with verification requirements |
| Information | Record calculations and harmless normalization |

### 17.4 Preliminary and final validation

Preliminary validation shall permit inferred infrastructure and documented assumptions.

Final validation shall require resolution of all critical issues and assumptions affecting construction feasibility.

Final deployment approval shall be blocked when mandatory engineering requirements are not satisfied.

---

## 18. Underground BOQ generation

The BOQ shall be generated from the actual selected network design.

### 18.1 Civil infrastructure quantities

Calculate:

- New handholes.
- New manholes.
- Existing chambers reused.
- New duct length by configuration.
- Existing duct length reused.
- Excavation length.
- Road-crossing length.
- HDD and open-cut quantities.
- Surface reinstatement quantities.
- Intermediate pulling chambers.

### 18.2 Optical infrastructure quantities

Calculate:

- Splitters by ratio and level.
- Closures.
- Fiber cable length by core capacity.
- Customer drop cable length.
- Splices.
- Connectors.
- Terminations.
- Cable slack allowances.
- Associated installation materials.

### 18.3 BOQ integrity

- Separate existing infrastructure from proposed infrastructure.
- Prevent duplicate counting of shared trenches.
- Prevent duplicate counting of shared ducts.
- Prevent duplicate counting of shared chambers.
- Distinguish route length from total cable length.
- Distinguish trench length from total duct-way length.
- Identify estimated and verified quantities.
- Calculate total deployment cost and cost per homepass.

---

## 19. System architecture

The underground design engine should be implemented as a collection of independent but interconnected modules.

| Module | Responsibility |
|---|---|
| Survey Import Engine | KML/KMZ import and placemark extraction |
| Survey Parser | Naming and keyword interpretation |
| Survey Validator | Input validation and correction |
| Road Intelligence Engine | Road topology, width and orientation |
| Corridor Generator | Underground corridor creation |
| Connectivity Engine | Existing duct reconstruction |
| Customer Allocation Engine | Road-facing building and corridor clustering |
| Chamber Engine | Placement, reuse and capacity |
| Duct Engine | Routing, sizing and sharing |
| Crossing Engine | Road-crossing optimization |
| Installation Engine | Pulling, blowing and burial constraints |
| Optical Design Engine | Splitter cascading and fiber allocation |
| Optical Validator | Optical power budget calculation |
| Cost Optimizer | Alternative design evaluation |
| BOQ Engine | Material quantities and construction costs |
| Design Validator | Final engineering compliance |
| Reporting Engine | Validation, coverage and cost reports |

Modules should communicate through clearly defined data structures rather than duplicate calculations or maintain conflicting infrastructure records.

---

## 20. Required data models

The implementation should introduce or extend the following core data entities:

| Entity | Purpose |
|---|---|
| RoadSegment | Road geometry, width, classification and orientation |
| UndergroundCorridor | Accessible underground routing corridor |
| Chamber | Existing or proposed civil access structure |
| DuctSegment | Physical connection between chambers |
| DuctWay | Individual duct capacity and occupancy |
| RoadCrossing | Approved or proposed crossing connection |
| SplitterAssembly | Optical splitter hierarchy and function |
| FiberCable | Physical cable and fiber capacity |
| CableRoute | Ordered sequence of civil infrastructure segments |
| FiberConnection | Optical core and port relationships |
| Homepass | Customer demand and accessible frontage |
| Obstruction | Physical or access restriction |
| EquipmentCatalogue | Technical equipment specifications |
| CostCatalogue | Material and construction unit costs |
| ValidationIssue | Errors, warnings and verification requirements |
| DesignAlternative | Candidate network design and cost |
| BOQItem | Unique material or construction quantity |

Every infrastructure record should have a stable identifier, source information, status and verification history.

---

## 21. Implementation phases

### Phase 0 — Existing system audit

- Review the complete existing FTTx script.
- Identify underground and aerial design dependencies.
- Document current data structures and algorithms.
- Identify reusable road-facing building logic.
- Verify current splitter cascading and fiber allocation.
- Identify hardcoded underground parameters.
- Establish regression tests before modifications.

**Deliverable:** Existing system audit and module-level implementation specification.

### Phase 1 — Survey import and connectivity foundation

- Implement KML/KMZ import.
- Implement sequential naming parser.
- Implement survey keyword dictionary.
- Implement route sequence identification.
- Implement connectivity reconstruction.
- Implement survey validation.

**Deliverable:** Automatically generated candidate underground connectivity from surveyed chamber points.

### Phase 2 — Road intelligence and corridor generation

- Process OSM road attributes.
- Implement road width extraction and estimation.
- Generate road-surface exclusion geometry.
- Generate accessible underground corridors.
- Process junctions and complex road topology.
- Assign connected corridor IDs.

**Deliverable:** Valid underground routing graph with road-crossing restrictions.

### Phase 3 — Existing civil infrastructure management

- Integrate existing chambers.
- Implement duct capacity tracking.
- Implement confirmed and inferred connectivity.
- Implement chamber catalogue.
- Implement duct catalogue.
- Implement shared chamber and duct capacity validation.

**Deliverable:** Capacity-aware underground infrastructure graph.

### Phase 4 — Customer allocation and splitter integration

- Preserve road-facing building logic.
- Implement corridor-based customer clustering.
- Enforce no-road-crossing customer drops.
- Implement controlled underutilization exceptions.
- Integrate single-PON and dual-PON configurations.
- Preserve cascading and wing assignments.

**Deliverable:** Valid underground splitter allocation and customer connectivity.

### Phase 5 — Intelligent civil infrastructure expansion

- Implement adaptive chamber placement.
- Implement dynamic duct sizing.
- Implement road-crossing optimization.
- Implement pulling distance and bend validation.
- Implement partial infrastructure expansion.
- Support pulling, blowing and direct burial.

**Deliverable:** Automatically generated existing, expansion and greenfield designs.

### Phase 6 — Cost and material optimization

- Implement construction cost catalogue.
- Generate alternative network designs.
- Implement Minimum Cost profile.
- Implement Maximum Reuse profile.
- Implement Balanced profile.
- Consolidate shared infrastructure.
- Calculate cost per homepass.

**Deliverable:** Cost-optimized underground network design.

### Phase 7 — Optical validation

- Implement optical equipment catalogue.
- Validate splitter hierarchy.
- Validate core and buffer allocation.
- Calculate optical power budget per customer.
- Detect invalid optical paths.
- Integrate optical constraints into alternative design evaluation.

**Deliverable:** Geographically and optically validated FTTx design.

### Phase 8 — BOQ and reporting

- Generate civil infrastructure BOQ.
- Generate optical infrastructure BOQ.
- Separate reused and proposed infrastructure.
- Implement duplicate quantity prevention.
- Generate validation reports.
- Generate coverage and cost reports.
- Generate survey verification requirements.

**Deliverable:** Deployment design package and BOQ.

### Phase 9 — GUI integration and testing

- Integrate design modes.
- Integrate optimization profiles.
- Integrate survey file selection.
- Integrate equipment and cost catalogues.
- Display design progress.
- Display validation results.
- Conduct aerial regression testing.
- Conduct underground pilot testing.
- Optimize processing performance.

**Deliverable:** Production-ready underground FTTx design engine, subject to successful acceptance testing.

---

## 22. GUI requirements

Keep the interface simple and avoid exposing unnecessary internal engineering parameters.

The main underground design interface should contain:

- Road layer selection.
- Homepass layer selection.
- Building layer selection.
- Existing infrastructure survey file selection.
- Optional obstruction layer selection.
- Design mode selection.
- Optimization profile selection.
- Single-PON or dual-PON selection.
- Installation method selection.
- Equipment catalogue selection.
- Construction cost catalogue selection.
- Preliminary or final validation selection.
- Output location.
- Design progress bar.
- Validation summary.

Advanced engineering settings should be managed separately from the main design form.

---

## 23. Testing and acceptance criteria

The following scenarios must be tested before production approval.

| Test scenario | Expected result |
|---|---|
| Sequential chamber points | Automatic candidate duct generation |
| Missing sequence number | Warning without fabricated existing chamber |
| Duct capacity change | Correct downstream capacity inheritance |
| BREAK instruction | No automatic connection across the break |
| Explicit branch connection | Correct connectivity |
| Existing road crossing | Reuse where capacity permits |
| Prohibited crossing | No route through restricted crossing |
| Customers on opposite sides | Independent customer drop allocation |
| T-junction and crossroads | Valid corridor topology |
| Roundabout | Valid corridor routing |
| Missing OSM width | Configurable estimated width |
| Existing chamber at unexpected location | Preserve coordinates and flag ambiguity |
| Insufficient FAT utilization | Controlled corridor-level exception |
| Shared chamber | Valid physical capacity and clearance |
| Shared duct | Valid cable fill and installation feasibility |
| Excessive pulling distance | Intermediate chamber evaluation |
| Insufficient duct capacity | Expansion or constraint report |
| Partial infrastructure | Demand-driven expansion |
| Sparse customer demand | High-cost-per-homepass warning |
| Excessive optical loss | Final design rejection |
| Shared excavation | BOQ counted only once |
| Existing aerial design | No unintended regression |

### Mandatory acceptance requirements

- Zero customer drop road crossings.
- Zero unauthorized network road crossings.
- Zero fabricated confirmed infrastructure records.
- Zero unreported unserved customers.
- Zero duplicate shared civil infrastructure quantities.
- Zero unresolved critical errors in approved final designs.
- Full traceability of infrastructure assumptions.
- Compliance with applicable splitter and fiber capacity constraints.
- Compliance with configured optical power budgets.
- Preservation of existing aerial design functionality.

---

## 24. Performance and survey efficiency

The system should be designed to process large FTTx projects efficiently.

Recommended implementation techniques include:

- Spatial indexing.
- Graph-based routing.
- Cached road topology.
- Cached corridor geometry.
- Reusable shortest-path calculations.
- Incremental infrastructure capacity updates.
- Component-based customer clustering.
- Candidate pruning during optimization.
- Deterministic processing for repeatable results.

Measure project performance using:

- Survey time per kilometre.
- Survey time per chamber.
- Manual duct lines captured.
- Automated design processing time.
- Percentage of existing infrastructure reused.
- Number of new chambers.
- New excavation length.
- Road-crossing count.
- Total deployment cost.
- Cost per homepass.
- Customer coverage.
- Number of unresolved verification issues.

Performance improvement targets should be established after benchmarking the existing system.

---

## 25. Final project deliverables

The completed system shall produce:

1. Validated survey infrastructure.
2. OSM-derived road width and corridor layers.
3. Existing and proposed chamber layers.
4. Existing, inferred and proposed duct layers.
5. Road-crossing infrastructure layer.
6. Splitter and closure layers.
7. Fiber cable routes.
8. Customer drop routes.
9. Fiber core and buffer allocation records.
10. Optical power budget report.
11. Infrastructure utilization report.
12. Customer coverage report.
13. Design validation report.
14. Survey verification report.
15. Underground BOQ.
16. Deployment cost report.
17. Cost-per-homepass report.
18. Design alternative comparison report.
19. Standardized Google Earth Pro survey template.
20. Surveyor naming and keyword reference guide.

## 26. Implementation governance

The coding agent shall not rewrite the entire existing system without justification.

Implementation must proceed incrementally, with each phase independently tested before introducing subsequent functionality.

Existing engineering logic shall be preserved unless a documented requirement explicitly supersedes it.

Every implementation phase shall report:

- Requirements implemented.
- Files and modules modified.
- Existing logic preserved.
- Tests performed.
- Tests passed and failed.
- Outstanding limitations.
- Requirements not yet implemented.

No phase shall be declared complete solely because the system executes without errors.

The final system must demonstrate geographical correctness, civil infrastructure feasibility, optical integrity, cost efficiency and accurate material accounting.

---

## 27. Final project vision

The completed underground FTTx design engine shall transform minimal point-based field survey data into a comprehensive, intelligent and cost-optimized underground network design.

The survey team captures essential physical infrastructure information. The system reconstructs connectivity, understands road geography, allocates customers, determines splitter locations, optimizes civil infrastructure, validates optical connectivity and generates the deployment BOQ.

The guiding principle is:

**Minimum manual surveying. Maximum intelligent automation. Zero compromise on mandatory engineering requirements.**