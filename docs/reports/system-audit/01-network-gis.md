# 1. Network GIS Unification Plan

**Plan:** `docs/plans/Network_GIS_Unification_Plan.md` (prepared 2026-09-25; decisions D1–D7). Each of phases 1–10
has its own "As implemented" record. The GIS lifecycle restructuring programme (2026-11) built on it and revised
several of its parts. Those revisions are noted below.

| Phase | Plan's acceptance | Status | Evidence | Notes |
|---|---|---|---|---|
| 1 GIS foundation | `/network` renders migrated assets as vector tiles; search, zoom, select and inspect; dashboard, sync and capacity monitor still work | **Done**, later revised | `modules/network`, `modules/gis`; `test_network_gis.py`; browser suite | SmartOLT sync and capacity monitor **retired in 6.2** (DC-3), not repointed |
| 2 Asset catalogue | Every major FTTx asset and cable type stored, rendered and inspected with distinct styling | **Done** | `network/attributes.py`, `asset_types.py`, `GET /network/catalogue`; unit tests | Wide-zoom visibility changed in 6.5 (civil 15; FAT-tier and B2B / distribution 14) |
| 3 Topology, trace, utilisation | ONU/FAT traces to OLT/POP on stored connections; utilisation from the service | **Done** | 0089; `topology.py`; `test_fibre_paths_db.py` (hop-by-hop, both directions) | Extended by 5.3, 5.4 and the virtual-cabinet work |
| 4 Design container | Create a design, upload inputs, see them, compute BOQ and validation | **Done** | 0090; `design/`; `test_design_db.py` and others | |
| 5 Auto design | Project → Design → Auto → engine → PostGIS → map | **Done** | 0091; `auto_design.py`; `test_auto_design_db.py` | 6.5: own queue; refuses runs over 15,000 homepasses |
| 6 Manual design | A design built entirely by hand, with undo/redo that survives a reload | **Done** | `design/operations.py`; `test_manual_design_db.py`; browser | Device codes carry the project abbreviation (C.9) |
| 7 Hybrid recalculation | The "move FAT-0014" scenario updates geometry, length, BOQ and validation | **Done** | `design/recalc.py`; `test_hybrid_recalc_db.py`; `hybrid-recalc.e2e.ts` (C.6) | |
| 8 Versioning and audit | No design state is ever lost | **Done** | 0092; `network_audit_log`; version tests | |
| 9 Design and BOQ approval | Only an approved design and BOQ can move to deployment | **Done** | 0093; `approval/`; restructuring 1.x–2.x | |
| 10 Deployment and promotion | The §48 scenario (minus D5 customer links) | **Done** | 0094; restructuring groups 3–4 | |
| 11 Operations, scale, clean-up | See the next table | **Mostly missing** | see below | |

## Phase 11 in detail

| Item | Status | Evidence |
|---|---|---|
| `outage_incidents.asset_id` and geometry | **Missing** | No asset column on the outage model (`all_modules.py`) |
| SmartOLT events resolve to OLT/ONU assets and mark them FAULTY | **Missing** | Nothing in `tasks/` or `infrastructure/` sets FAULTY. SmartOLT port sync retired (6.2); `poll-smartolt-alarms` still scheduled (`celery_app.py`) |
| Downstream trace computes the impacted endpoints of an outage | **Missing** | Traces exist (`fibre_paths`); no outage-impact use |
| Operations map layers (incidents, LOS, power, outages, field work) | **Missing** | `gis/layer_registry.py` has the network group only |
| Load test with 100k assets | **Done, beyond the target** | 6.5: 5,000,000 features; tiles p95 235 ms for one user; R2 for concurrency |
| Dashboard MiniMap to MapLibre | **Missing** | `pages/dashboard/MiniMap.tsx` uses Leaflet |
| Remove the Leaflet dependencies | **Missing** | `package.json`: `leaflet`, `react-leaflet`, `react-leaflet-cluster`, `@types/leaflet*`. Used by `MiniMap.tsx`, `InfraMapView.tsx`, `ResilientTileLayer.tsx`, `mapIcons.ts` |
| Legacy upload tables read-only | **Partial, by decision** | 6.2 made the legacy registers read-only (sites, nodes, routes, ports, configs). DC-3 kept olts, cabinets and splitter_boxes as **mirrored sources**: their bulk upload still mirrors into `net_assets` |
| Deliverables (architecture, schema, API, lifecycle, migration, testing, setup, maintenance, performance, limitations, extension points) | **Partial** | Spread over the restructuring reports, `integration-contracts.md`, `release-runbook.md`, `risk-register.md`, chunk 6.5. No single architecture or ERD document |

## Findings

1. **GIS-1 (medium): there is no operational link from outages and alarms to the network.** Outages aren't tied to
   assets, alarms don't mark plant FAULTY, and there's no impact trace or operations layer. The "operational
   intelligence" half of the GIS brief isn't built. The maintenance change sets (5.5) let FAULTY be recorded by
   hand, through a ticket.
2. **GIS-2 (low): two map stacks.** Leaflet remains for the dashboard mini-map and the legacy infrastructure map,
   alongside MapLibre. That means extra bundle weight and two styling systems.
3. **GIS-3 (info): no single architecture or ERD document,** which the plan's §47 deliverable list asks for.
