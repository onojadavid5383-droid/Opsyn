# OpSyn virtual cabinet engineering report

## A. Codebase findings

The Network Map and Infrastructure Register use React, TanStack Query and MapLibre. The network API uses FastAPI, scoped permissions and SQLAlchemy transactions. PostgreSQL/PostGIS holds live and design assets, and Alembic owns schema changes. Existing port, fibre-end, splice, containment, capacity, audit, maintenance and as-built services provide the integration points. The implementation plan is in [VIRTUAL_CABINET_IMPLEMENTATION.md](../../plans/VIRTUAL_CABINET_IMPLEMENTATION.md).

## B. Implemented features

- 144F, 288F and 576F design presets with 24 positions per module, plus custom capacities in multiples of 12, 24 or 48. Global numbering is stable across layout extensions with the same module width. Each slot has a deterministic UUID that becomes the installed port ID once its installation is published.
- Approved installation records, installed and design utilization, and distinct availability, reservation, allocation, occupied and faulty states. The current installation form records consecutive modules starting at T01. Existing individually recorded ports retain their identifiers.
- Explicit fibre terminations, cabinet and ODF patch cords, numbered splice trays and positions, and upstream or downstream traces from cabinet ports and cable cores. Trays are created from explicit field records.
- Consistent default TIA-598 identifiers across inventory and traces, including absolute tube number, repeat group, core position, absolute core number and colour. Approved cable constructions support 1–48 fibres per tube when the width divides the recorded fibre count. Publication rejects construction changes that would relabel or remove recorded fibres.

## C. Database changes

- [0136_virtual_cabinet.py](../../../backend/alembic/versions/0136_virtual_cabinet.py) adds validated cabinet module sizes and cable tube widths, extends the `net_ports` type constraint, and adds tenant-scoped patch ends. A port can hold one patch end. A patch identifier and side are unique per tenant.
- [0137_splice_trays.py](../../../backend/alembic/versions/0137_splice_trays.py) adds tenant-scoped splice trays, a same-device foreign key from a splice to its tray, and a unique index on occupied tray positions. Splices without recorded positions remain valid.
- The migrations have no data backfill. Downgrade refuses when it would discard recorded data.

## D. Frontend changes

- [NetworkRegister.tsx](../../../frontend/src/features/network-map/NetworkRegister.tsx) extends the Cabinet filter with inventory metrics, project, location, last update and server-side sorting. [LiveMapDraw.tsx](../../../frontend/src/features/network-map/LiveMapDraw.tsx) offers design presets when drawing a cabinet.
- [FibrePathSections.tsx](../../../frontend/src/features/network-map/FibrePathSections.tsx) shows module positions, installed port actions, patches, splice trays, expandable trace branches and JSON export. [MaintenanceSections.tsx](../../../frontend/src/features/network-map/MaintenanceSections.tsx) collects and displays approved plant changes.
- [TopologySections.tsx](../../../frontend/src/features/network-map/TopologySections.tsx) exposes buffer groups, core selection and recorded terminations. [FibreTraceLayer.tsx](../../../frontend/src/features/network-map/FibreTraceLayer.tsx) draws manual and imported routes from PostGIS. Each mapped cable segment identifies its traced cores. Traces label cables whose route is unavailable.

## E. Backend changes

- [change_sets.py](../../../backend/app/modules/network/change_sets.py) publishes physical module installations and cable construction changes with the existing ticket, separate approver, stale-record check and audit provenance.
- [fibre_paths.py](../../../backend/app/modules/network/fibre_paths.py) validates installed endpoints, patch compatibility and splice occupancy. Physical traversal follows recorded terminations, fibre continuity, splices, patches and splitter internals. Directional tracing uses cable source and destination orientation at the start. Branches have independent loop detection and share a hop budget.
- [router.py](../../../backend/app/modules/network/router.py) extends the existing ports, splices and asset list APIs. It adds permission-checked patch, splice-tray and cable-core trace routes.

## F. Verification

The migration upgrade, downgrade to 0135 and re-upgrade succeeded on disposable PostGIS. All 126 focused backend tests passed, including 1×8, 1×16 and 1×32 splitter traversal. Frontend type checking, all 53 focused tests and all 470 tests in the full frontend suite passed.

The backend checks run from `backend` with `DATABASE_URL`, `SYSTEM_DB_URL` and `NETWORK_GIS_DB_URL` pointing to a disposable PostGIS database.

```sh
alembic upgrade head
alembic downgrade 0135
alembic upgrade head
python -m pytest -p no:cacheprovider tests/unit/test_virtual_cabinet.py tests/unit/test_network_gis.py tests/unit/test_network_topology.py tests/integration/test_change_sets_db.py tests/integration/test_fibre_paths_db.py tests/integration/test_capacity_db.py -q
```

The frontend checks run from `frontend` in Windows PowerShell.

```sh
npm.cmd run typecheck
npm.cmd test -- src/__tests__/fibre-paths.test.tsx src/__tests__/capacity.test.tsx src/__tests__/maintenance.test.tsx src/__tests__/network-map.test.tsx src/__tests__/equipment-toolbar.test.tsx
npm.cmd test
```

## G. Outstanding items

- Reusable manufacturer construction and colour templates, physical tube markings, independent module selection or replacement, and explicit multi-input splitter routing.
- Dedicated cabinet registry export, configurable capacity alert thresholds, and persisted trace history beyond the exported trace and connection audit.
- Physical component scheduling, BOQ quantities and as-built commissioning for individual modules and trays. Existing project association and handover remain the asset-level workflows.
- Deployment and browser validation against the target environment. CAB-0002 still needs verified design, installation and connection records. Its recorded splice-tray count remains separate from fibre capacity.

## H. Final engineering verdict

**Partially implemented against the master prompt.** The cabinet inspection and recorded fibre tracing workflow is integrated in source. A real path through CAB-0002 depends on field-verified records.
