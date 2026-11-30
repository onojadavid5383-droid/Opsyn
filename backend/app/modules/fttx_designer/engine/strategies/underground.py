"""Verbatim port of the pure-algorithm Underground-deployment functions from
``FTTx Designer — dual PON integrated.py``: ``place_ug_structures``,
``route_duct_segments``, ``route_duct_segments_with_ledger``,
``_build_underground_boq``.

No logic changes from the source script — only the QGIS types and
cross-module imports.

Deliberately excluded from this module (and not yet ported anywhere):
``_load_existing_ug_structures`` and the full ``UndergroundStrategy``
class. Both are irreducibly built on ``QgsProject.instance().
mapLayersByName(...)`` — resolving "the existing handhole/manhole layer the
user picked, by name, from the currently-open project" — a desktop-GUI
layer-selection paradigm with no equivalent in a stateless web backend (an
"existing structures" upload would need its own resolution path in the
wizard, decided in Phase 3/4, not assumed here). The four functions above
have no such dependency — they operate purely on already-resolved
``RoadSegment``/``FDT``/``DomeClosure``/``SupportStructure`` objects (plus,
for ``_build_underground_boq``, an already-constructed ``QgsVectorLayer``)
— so they port cleanly now, ahead of the strategy class that will
eventually call them.

``_build_underground_boq`` uses ``QgsFeature(boq_layer.fields())`` (the
same bound-construction pattern ``boq.py`` already relies on) plus
``boq_layer.addFeature(feat)`` — a single-feature counterpart to
``dataProvider().addFeatures([...])`` added to the ``geometry_compat``
``QgsVectorLayer`` shim alongside this port.
"""

from __future__ import annotations

import math
from decimal import Decimal
from typing import TYPE_CHECKING, Dict, List, Optional

from ..cascade import _project_tag
from ..config import CORRIDOR_ANGLE_THRESHOLD, TOPOLOGY_SNAP_TOLERANCE, FTTXConfig
from ..domain import DomeClosure, DuctRoute, FDT, HandholeStructure, ManholeStructure, RoadSegment, SupportStructure
from ..errors import FTTXError
from ..geometry_compat import QgsFeature, QgsGeometry, QgsPointXY, QgsVectorLayer
from ..perf_logger import PerformanceLogger
from ..spatial_utils import DistanceCalculator

if TYPE_CHECKING:
    from ..cable_routing import CableRouter
    from ..topology import RoadTopologyEngine
    from .duct_occupancy import DuctOccupancyLedger


# The desktop script's topology engine had _node_degree() and a per-edge
# 'bearing'; the web RoadTopologyEngine (engine/topology.py) has neither, so the
# verbatim port crashed on trigger 2 and could never fire trigger 3 (Phase 0
# findings P0-F02/F03, docs/plans/underground_handover.md). These two helpers
# read the same facts from what the web engine does store.

def _node_degree(topo: 'RoadTopologyEngine', nid: int) -> int:
    """Roads meeting at a node, gap-healed connectors included (``topo.adj``)."""
    return len(topo.adj.get(nid, ()))


def _deflection_at_node(topo: 'RoadTopologyEngine', nid: int, road_a: int, road_b: int) -> Optional[float]:
    """Change of direction, in degrees, for a route passing through ``nid`` from
    ``road_a`` to ``road_b``: 0 = straight on, 90 = a right-angle corner.
    None when either road's direction at the node can't be read."""
    import math

    def _leaving(road_id: int):
        edge = topo._edges.get(road_id)
        if not edge or edge.get('geometry') is None:
            return None
        verts = _polyline_vertices(edge['geometry'])
        if len(verts) < 2:
            return None
        here, nxt = (verts[0], verts[1]) if edge.get('start') == nid else (verts[-1], verts[-2])
        dx, dy = nxt.x() - here.x(), nxt.y() - here.y()
        return math.atan2(dy, dx) if (dx or dy) else None

    a, b = _leaving(road_a), _leaving(road_b)
    if a is None or b is None:
        return None
    between = abs(math.degrees(a - b)) % 360.0
    between = 360.0 - between if between > 180.0 else between   # angle between the two outgoing directions
    return 180.0 - between


def _polyline_vertices(geom: 'QgsGeometry') -> List['QgsPointXY']:
    if geom.isMultipart():
        parts = geom.asMultiPolyline()
        return [pt for part in parts for pt in part]
    return list(geom.asPolyline())


def place_ug_structures(
    roads: Dict[int, 'RoadSegment'],
    topo: Optional['RoadTopologyEngine'],
    fdts: List['FDT'],
    closures: List['DomeClosure'],
    config: 'FTTXConfig',
    dist_calc: 'DistanceCalculator',
    logger: 'PerformanceLogger',
) -> List[SupportStructure]:
    """Place proposed underground structures according to the spec's eight triggers.

    Trigger  Source in existing data
    -------  -------------------------------------------------------
    1  Regular user spacing      Walk chainage along every road geometry
    2  Major intersections       nodes where >= 3 roads meet (topo.adj)
    3  > 45° bends               change of direction > CORRIDOR_ANGLE_THRESHOLD at degree-2 nodes
    4  FDT locations             fdt.snapped_geometry or fdt.geometry
    5  Closure locations         closure.snapped_geometry or closure.geometry
    6  Branching points          same as intersections (covered by trigger 2)
    7  Long pulling sections     NOT IMPLEMENTED (never was, desktop included): plan Phase 5
    8  Road crossings            NOT IMPLEMENTED (never was, desktop included): plan Phase 5

    Triggers 2-3 see only road endpoints: a road that meets another mid-line
    is not a node until T-junction splitting exists (P0-F05).

    Candidates are deduplicated at ``TOPOLOGY_SNAP_TOLERANCE * 3`` metres.
    """
    SNAP_DEDUP = TOPOLOGY_SNAP_TOLERANCE * 3
    struct_type = config.ug_infrastructure_type   # "handhole" | "manhole"
    spacing     = config.ug_spacing_m

    candidates: List[QgsPointXY] = []

    # ---- Trigger 2 + 6: intersections / branching (degree >= 3) ----
    if topo is not None:
        for nid, ndata in topo._nodes.items():
            if _node_degree(topo, nid) >= 3:
                candidates.append(ndata['point'])

        # ---- Trigger 3: > 45° bends at degree-2 nodes ----
        for nid, ndata in topo._nodes.items():
            if _node_degree(topo, nid) != 2:
                continue
            edge_ids = sorted(ndata['edges'])       # real roads only; a healed connector has no direction
            if len(edge_ids) < 2:
                continue
            deflection = _deflection_at_node(topo, nid, edge_ids[0], edge_ids[1])
            if deflection is not None and deflection > CORRIDOR_ANGLE_THRESHOLD:
                candidates.append(ndata['point'])

    # ---- Trigger 4: at each FDT ----
    for fdt in fdts:
        pt = fdt.snapped_geometry if fdt.snapped_geometry else fdt.geometry
        if pt:
            candidates.append(pt)

    # ---- Trigger 5: at each closure ----
    for closure in closures:
        pt = closure.snapped_geometry if closure.snapped_geometry else closure.geometry
        if pt:
            candidates.append(pt)

    # ---- Trigger 1: regular spacing along every road ----
    for road in roads.values():
        geom = road.geometry
        if not geom or geom.isEmpty():
            continue
        length = geom.length()
        pos = spacing
        while pos < length:
            pt_geom = geom.interpolate(pos)
            if pt_geom and not pt_geom.isEmpty():
                candidates.append(pt_geom.asPoint())
            pos += spacing

    # ---- Deduplicate by snap tolerance ----
    structures: List[SupportStructure] = []
    accepted_pts: List[QgsPointXY] = []

    for pt in candidates:
        too_close = any(
            dist_calc.distance_points(pt, existing) < SNAP_DEDUP
            for existing in accepted_pts
        )
        if too_close:
            continue

        sid = len(structures)
        if struct_type == "manhole":
            s = ManholeStructure(
                id=sid, geometry=pt, status="proposed",
                mh_id=f"MH-{sid + 1:04d}",
            )
        else:
            s = HandholeStructure(
                id=sid, geometry=pt, status="proposed",
                hh_id=f"HH-{sid + 1:04d}",
            )
        structures.append(s)
        accepted_pts.append(pt)

    logger.log(
        f"  place_ug_structures: {len(candidates)} candidates → "
        f"{len(structures)} deduplicated {struct_type}s placed"
    )
    return structures


def route_duct_segments(
    structures: List[SupportStructure],
    roads: Dict[int, 'RoadSegment'],
    cable_router: 'CableRouter',
    config: 'FTTXConfig',
    logger: 'PerformanceLogger',
) -> List[DuctRoute]:
    """Connect consecutive SupportStructures with duct route segments.

    Structures are sorted by their nearest road and chainage so the routing
    order follows the physical road sequence rather than arbitrary insertion
    order.  Each consecutive pair becomes one ``DuctRoute``.

    Strict Mode raises ``FTTXError`` on any empty path.
    Assisted Mode logs and skips the gap.
    """
    if len(structures) < 2:
        logger.log("route_duct_segments: fewer than 2 structures — no segments generated.")
        return []

    # Assign a sort key: (road proximity, position along that road)
    def _sort_key(s: SupportStructure):
        best_road = None
        best_dist = float('inf')
        best_pos  = 0.0
        pt_geom   = QgsGeometry.fromPointXY(s.geometry)
        for road in roads.values():
            if not road.geometry or road.geometry.isEmpty():
                continue
            dist = road.geometry.distance(pt_geom)
            if dist < best_dist:
                best_dist = dist
                best_road = road.road_id if hasattr(road, 'road_id') else 0
                best_pos  = road.geometry.lineLocatePoint(pt_geom)
        return (best_road or 0, best_pos)

    sorted_s = sorted(structures, key=_sort_key)

    routes: List[DuctRoute] = []
    rid = 0
    for i in range(len(sorted_s) - 1):
        a = sorted_s[i]
        b = sorted_s[i + 1]

        geom, length = cable_router.find_shortest_path_points(a.geometry, b.geometry)

        if geom is None or geom.isEmpty():
            msg = (
                f"route_duct_segments: no road path between "
                f"structure {a.id} ({a.structure_type}) → "
                f"structure {b.id} ({b.structure_type})."
            )
            if config.ug_routing_mode == "strict":
                raise FTTXError(
                    f"[STRICT MODE] {msg} "
                    f"Add existing infrastructure or switch to Assisted Mode."
                )
            logger.log(f"WARNING [ROUTING_FAILURE]: {msg} Skipping segment.")
            continue

        rid += 1
        routes.append(DuctRoute(
            start_structure    = a,
            end_structure      = b,
            geometry           = geom,
            length             = length,
            duct_type          = config.ug_duct_type,
            duct_diameter      = config.ug_duct_diameter_mm,
            duct_ways          = config.ug_duct_ways,
            installation_method= config.ug_installation_method,
            spare_pct          = config.ug_spare_capacity_pct,
            status             = "proposed",
            route_id           = _project_tag("DR", f"{rid:04d}"),
        ))

    logger.log(
        f"route_duct_segments: generated {len(routes)} duct route segments "
        f"({sum(r.length for r in routes):.1f} m total)"
    )
    return routes


def route_duct_segments_with_ledger(
    structures: List[SupportStructure],
    roads: Dict[int, 'RoadSegment'],
    cable_router: 'CableRouter',
    config: 'FTTXConfig',
    ledger: Optional['DuctOccupancyLedger'],
    logger: 'PerformanceLogger',
) -> List[DuctRoute]:
    """route_duct_segments + occupancy-aware routing.

    Extends the base ``route_duct_segments`` with two ledger operations:

    1. After generating routes, calls ``ledger.apply_to_routes()`` to
       populate ``occupied`` and ``duct_ways`` from persisted data.

    2. For segments that are at capacity (``spare_ways() == 0``), attempts
       an alternate path via the cable router's secondary graph.  If no
       alternate exists and ``config.ug_routing_mode == 'strict'``, raises
       ``FTTXError``.  In Assisted Mode the segment is flagged
       ``status = "capacity_exceeded"`` and logged.

    If ``ledger`` is None (occupancy disabled or open failed), falls back
    to plain ``route_duct_segments`` with no occupancy logic.
    """
    # Base routing
    routes = route_duct_segments(structures, roads, cable_router, config, logger)

    if not routes or ledger is None or not ledger.is_open():
        return routes

    # Apply persisted occupancy
    ledger.apply_to_routes(routes)

    # Check capacity and flag / fail over-capacity segments
    at_capacity: List[DuctRoute] = []
    for route in routes:
        if route.spare_ways() == 0 and route.occupied > 0:
            at_capacity.append(route)

    if at_capacity:
        logger.log(
            f"OccupancyLedger: {len(at_capacity)} segment(s) at or over capacity:"
        )
        for r in at_capacity:
            msg = (
                f"  route {r.route_id}: {r.occupied}/{r.duct_ways} ways used "
                f"({r.duct_type} {r.duct_diameter}mm)"
            )
            logger.log(msg)
            if config.ug_routing_mode == "strict":
                raise FTTXError(
                    f"[STRICT MODE] Duct at capacity: {msg}. "
                    f"Install additional duct or switch to Assisted Mode."
                )
            # Assisted mode: mark segment for attention but continue
            r.status = "capacity_exceeded"

    # Save updated routes back to ledger
    ledger.save_routes(routes)

    # Log summary
    summary = ledger.summary()
    logger.log(
        f"OccupancyLedger summary: {summary.get('routes', 0)} routes, "
        f"{summary.get('occupied_ways', 0)}/{summary.get('total_ways', 0)} ways used, "
        f"{summary.get('spare_ways', 0)} spare"
    )
    return routes


def _build_underground_boq(
    boq_layer: 'QgsVectorLayer',
    structures: List[SupportStructure],
    duct_routes: List[DuctRoute],
    config: 'FTTXConfig',
    logger: 'PerformanceLogger',
) -> None:
    """Append underground BOQ rows to the shared BOQ layer.

    Quantities derived strictly from generated design — never hard-coded.

    Item                          Derivation
    -------------------------     ------------------------------------------
    HDPE/uPVC duct (m)            sum of all duct_route.length
    Proposed handholes (no.)      count structures where type == 'handhole'
    Proposed manholes (no.)       count structures where type == 'manhole'
    Pull rope (m)                 total duct length × 1.05 (5 % waste factor)
    Warning tape (m)              total duct length
    Marker tape (no.)             total duct length ÷ 50 m intervals
    Duct couplers (no.)           number of duct route segments
    End caps (no.)                number of structures × duct_ways
    """
    # Purchased quantities count proposed infrastructure only. Surveyed (existing) chambers and ducts are
    # reused: reported on their own rows, never bought (plan §18.3; opsyn-gis-lifecycle §3).
    reused_routes   = [r for r in duct_routes if r.status == "existing"]
    duct_routes     = [r for r in duct_routes if r.status != "existing"]
    reused_chambers = sum(1 for s in structures if s.status == "existing")
    structures      = [s for s in structures if s.status != "existing"]
    total_duct_m   = sum(r.length for r in duct_routes)
    n_handholes    = sum(1 for s in structures if s.structure_type == "handhole")
    n_manholes     = sum(1 for s in structures if s.structure_type == "manhole")
    n_segments     = len(duct_routes)
    n_structures   = len(structures)

    items = [
        (f"{config.ug_duct_type} Duct ({config.ug_duct_diameter_mm}mm)",
            round(total_duct_m, 2),    "m"),
        ("Proposed Handholes",      n_handholes,                       "no."),
        ("Proposed Manholes",       n_manholes,                        "no."),
        ("Pull Rope",               round(total_duct_m * 1.05, 2),    "m"),
        ("Warning Tape",            round(total_duct_m, 2),            "m"),
        # one every 50 m, plus one; none at all with no new duct (U52: existing mode bought 1)
        ("Marker Tape",             int(total_duct_m / 50) + 1 if total_duct_m > 0 else 0, "no."),
        ("Duct Couplers",           n_segments,                        "no."),
        ("End Caps",                n_structures * config.ug_duct_ways,"no."),
    ]
    crossings = [r for r in duct_routes if r.crossing]
    if crossings:
        items.append(("Proposed Road Crossings", len(crossings), "no."))
    by_ways: Dict[int, float] = {}
    for r in duct_routes:
        by_ways[r.duct_ways] = by_ways.get(r.duct_ways, 0.0) + r.length
    if len(by_ways) > 1 or any(r.cables for r in duct_routes):
        items += [(f"Duct {ways}-way", round(m, 2), "m") for ways, m in sorted(by_ways.items())]
    if reused_chambers or reused_routes:
        items += [
            ("Existing Chambers Reused", reused_chambers,                                "no."),
            ("Existing Duct Reused",     round(sum(r.length for r in reused_routes), 2), "m"),
        ]

    boq_layer.startEditing()
    for item_name, qty, unit in items:
        feat = QgsFeature(boq_layer.fields())
        # Write into the 'street_name' field as item name, level_type = 'UNDERGROUND'
        # so the BOQ layer schema stays unchanged (no new columns needed in Phase 3)
        try:
            attrs = ["UNDERGROUND", item_name, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.0, 0, 0.0, 0, 0.0]
            feat.setAttributes(attrs)
            feat.setAttribute("total_standard_length", float(qty) if unit == "m" else 0.0)
            feat.setAttribute("street_name", f"{item_name}: {qty} {unit}")
        except Exception:
            pass
        boq_layer.addFeature(feat)
    boq_layer.commitChanges()

    logger.log(
        f"_build_underground_boq: {len(items)} items — "
        f"{total_duct_m:.1f} m duct, "
        f"{n_handholes} HH, {n_manholes} MH"
    )


# ── Web UndergroundStrategy (plan Phase 0.5: switch and seam) ────────────────
#
# The minimal strategy that lets a run choose Underground through the existing
# deployment_type switch (docs/plans/underground_aerial_integration_analysis.md
# §5, §7). What it does now, and what replaces it later:
#
#   load_structures   proposed chambers from the road topology (spacing,
#                     junctions, bends); existing chambers from a survey arrive
#                     in plan Phase 1
#   augment_*         chambers at FDT and closure sites (triggers 4-5)
#   route_cable       box-to-box routing exactly as aerial, on the road graph;
#                     the corridor graph replaces it in plan Phase 2
#   output layers     ug_handholes, ug_manholes, ug_duct_routes
#   extend_boq        civil rows appended to the shared BOQ layer
#
# Unlike the desktop class it never reads a QGIS project or a GeoPackage:
# its inputs are the uploaded layers and the pipeline's own objects.

_CHAMBER_CAPACITY_FIELDS = ["Chamber_Type", "Size_Class", "Hostable", "Hosted", "Catalogue_Source"]
UG_HANDHOLE_FIELDS = ["HH_ID", "Status", "Capacity", "Route_ID", "Host_Device", "Chainage", "Offset", "Remarks",
                      *_CHAMBER_CAPACITY_FIELDS]
UG_MANHOLE_FIELDS = ["MH_ID", "Status", "Capacity", "Route_ID", "Host_Device", "Chainage", "Remarks",
                     *_CHAMBER_CAPACITY_FIELDS]
UG_DUCT_FIELDS = ["Route_ID", "Start_Node", "End_Node", "Length", "Duct_Type", "Duct_Size", "Number_of_Ways",
                  "Cable_Type", "Installation_Method", "Occupied", "Spare", "Status", "Blocked", "Available",
                  "Connectivity", "Capacity_Status", "Geometry_Confidence", "Crossing", "Reserved", "Usable_New",
                  "Cables", "Design_Cables"]
UG_SURVEY_ISSUE_FIELDS = ["Severity", "Code", "Message", "Placemark"]
UG_ROAD_WIDTH_FIELDS = ["Road_ID", "Highway", "Width_m", "Width_Source", "Confidence", "Issues"]
UG_CORRIDOR_FIELDS = ["Corridor_ID", "Kind", "Length_m", "Road_IDs"]
UG_DEVICE_HOSTING_FIELDS = ["Device", "Device_Type", "Chamber", "Chamber_Status", "Reused", "Corridor_ID",
                            "Customers", "Spare_Ports", "Underutilised_Reason"]
UG_ALTERNATIVE_FIELDS = ["Rank", "Alternative", "Selected", "Profile", "Feasible", "Violations", "Total", "Currency",
                         "Cost_Basis", "New_Duct_m", "Crossings", "Crossing_m", "Reused_Duct_m", "New_Chambers",
                         "Optical_Failed", "Description"]
UG_OPTICAL_FIELDS = ["Mode", "Specs_Source", "Customers", "Passed", "Marginal", "Failed", "Invalid", "Worst_Margin_dB",
                     "Final_Ready", "Reason"]

# Plan §16.2: the duct-network alternatives every expansion/greenfield run evaluates, in this fixed order
# (P6-E07). Each varies how the corridor graph weighs a new crossing against a detour beside the road, and
# reuse of a surveyed duct against a new one. (name, crossing penalty m, existing-duct factor, beside factor, text)
NETWORK_ALTERNATIVES = (
    ("shared_crossings", 60.0, 0.2, 3.0, "Crossings cost 60 m extra until built, then are shared; surveyed ducts "
                                         "cost a fifth of new ones"),
    ("fewer_crossings", 200.0, 0.2, 3.0, "Crossings cost 200 m extra: longer detours beside the road instead"),
    ("maximum_reuse", 60.0, 0.02, 6.0, "Surveyed ducts are nearly free, and new duct beside them twice as costly"),
    ("shortest_new", 20.0, 1.0, 1.0, "Plain lengths: reuse only where it is also the shorter way, cheap crossings"),
)
UNPRICED_CROSSING_WEIGHT = 5     # without rates the cost basis is a length proxy: a crossing metre counts this much
UNPRICED_CHAMBER_M = 10          # ... and a new chamber this many metres of trench

UG_COVERAGE_FIELDS = ["Total_Customers", "Served", "Unserved", "Unserved_Homepasses", "Reasons"]
UG_BOQ_FIELDS = ["Line_Key", "Section", "Item", "Status", "Quantity", "Unit", "Basis", "Note"]
SLACK_ALLOWANCE = 0.05          # cable slack allowance on fibre lengths (coils at chambers and devices): an estimate

UG_COST_FIELDS = ["Item", "Description", "Quantity", "Unit", "Rate", "Total", "Currency", "Source"]
UG_DROP_CHECK_FIELDS = ["FAT", "Customer", "Length", "FAT_Corridor", "Customer_Corridor", "Crosses_Road",
                        "Crossed_m"]

# Findings of customer allocation itself (Phase 4), as opposed to the survey or civil checks
ALLOCATION_ISSUE_CODES = frozenset({"CONTROLLED_UNDERUTILIZATION", "HOMEPASS_ON_ROAD_SURFACE", "DEVICE_UNHOSTED",
                                    "DROP_ROAD_CROSSING", "DROP_TOO_LONG", "CUSTOMERS_UNSERVED"})
# Findings of the civil design itself (Phase 5 pulling limits), plus the allocation ones
DESIGN_ISSUE_CODES = ALLOCATION_ISSUE_CODES | frozenset({
    "EXCESSIVE_CUMULATIVE_BEND", "EXISTING_EXCESSIVE_CUMULATIVE_BEND", "EXISTING_SECTION_TOO_LONG",
    "NO_DUCT_PATH", "NO_EXISTING_DUCT_PATH", "NO_EXISTING_INFRASTRUCTURE", "CAPACITY_CONSTRAINT",
    "DUCT_ROUTE_OVER_LIMIT", "SURVEY_IGNORED_GREENFIELD", "COST_RATE_MISSING", "COSTS_NOT_CONFIGURED",
    "HIGH_COST_PER_HOMEPASS", "OPTICAL_BUDGET_EXCEEDED", "OPTICAL_PATH_INVALID", "OPTICAL_VALIDATION_PRELIMINARY",
    "FAT_WITHOUT_FDT", "FAT_WITHOUT_PON", "CORE_OVER_CAPACITY", "CORE_COLOUR_MISMATCH", "CORE_DUPLICATE",
    "NO_SPARE_CORES"})
NO_CROSS_RADIUS_M = 10.0         # no new crossing starts or ends this close to a chamber marked NO_CROSS
HOST_REUSE_M = 15.0              # a chamber this close to a device's corridor point can host it (plan §9.2)
DROP_CROSSING_TOLERANCE_M = 0.5  # a drop over a road surface for this long or less doesn't cross it
AMBIGUOUS_ASSOCIATION_M = 10.0      # a surveyed chamber further than this from every corridor needs verification


class UndergroundStrategy:
    """Concrete strategy for Underground deployment (web engine)."""

    def __init__(self, config: 'FTTXConfig'):
        self._config = config
        self._structures: List[SupportStructure] = []
        self._duct_routes: List[DuctRoute] = []
        # Set by run_fttx_design before the calls that need them (hasattr pattern, as aerial ignores them)
        self._cable_router: Optional['CableRouter'] = None
        self._roads: Dict[int, 'RoadSegment'] = {}
        self._topo: Optional['RoadTopologyEngine'] = None
        self._ledger: Optional['DuctOccupancyLedger'] = None
        self._dist_calc: Optional['DistanceCalculator'] = None
        self._logger: Optional['PerformanceLogger'] = None
        from ..civil import CivilCatalogue
        self._catalogue = CivilCatalogue.defaults()      # replaced by the tenant's (run_fttx_design)
        self._chamber_info: Dict[str, dict] = {}           # code -> {"type", "flags", "size", "hosted"}
        # Phase 4 (customer allocation): corridors are built once, before FAT generation (service_unit_for)
        self._road_widths: Dict[int, tuple] = {}
        self._corridors = None
        self._unit_of = None
        self._chamber_corridor: Dict[str, int] = {}        # chamber code -> corridor id it sits on
        self._hosting: List[tuple] = []                    # (device, type, chamber code or None, corridor id, reused)
        self._run_issues: List[tuple] = []                 # (severity, code, message, QgsPointXY or None)
        self._drop_checks: List[dict] = []
        self._allocation: Optional[dict] = None
        from ..civil.costing import RateCard
        self._rates = RateCard()                            # replaced by the tenant's (run_fttx_design)
        self._served_fids: set = set()
        self._cost = None
        self._network_params = NETWORK_ALTERNATIVES[0]
        self._optical_trace = None              # set by run_fttx_design: traces the cables as they stand
        self._optical_confirmed = False         # True only with the tenant's confirmed equipment specs
        self._issue_rows: List[dict] = []
        self._alternatives: List[dict] = []

    def load_structures(self, layers, roads, dist_calc, config, logger) -> List[SupportStructure]:
        """Surveyed chambers (existing, at their surveyed positions) plus proposed ones.

        Strict routing mode uses the survey only. Otherwise proposed chambers from the road topology are
        added, except within the dedup distance of a surveyed one: a surveyed chamber is never moved or
        duplicated (plan §17.2).
        """
        self._roads, self._dist_calc, self._logger = roads, dist_calc, logger
        if self._corridors is None:                    # service_unit_for normally built them already
            self._road_widths = self._measure_roads(layers.get('road'), config, logger)
            self._corridors = self._build_corridors(config, logger)
        existing = self._load_survey(layers.get('survey'), config, logger)
        self._structures = list(existing)
        on_corridors = self._corridors is not None and bool(self._corridors.corridors)
        if not (existing and config.ug_routing_mode == "strict") and not on_corridors:
            dedup = TOPOLOGY_SNAP_TOLERANCE * 3
            for p in place_ug_structures(roads, self._topo, [], [], config, dist_calc, logger):
                if not any(dist_calc.distance_points(p.geometry, e.geometry) < dedup for e in existing):
                    self._structures.append(self._new_structure(len(self._structures), p.geometry))
        logger.log(f"UndergroundStrategy: {len(existing)} surveyed + "
                   f"{len(self._structures) - len(existing)} proposed {config.ug_infrastructure_type}s")
        return self._structures

    def _measure_roads(self, road_layer, config, logger) -> Dict[int, tuple]:
        """Width per road feature (plan §6.1): {feature id: (geometry, RoadWidth)}."""
        from ..roads import layer_attribute_reader, road_width
        widths: Dict[int, tuple] = {}
        if road_layer is None:
            return widths
        for feat in road_layer.getFeatures():
            measured = road_width(layer_attribute_reader(feat), config.ug_lane_width_m, config.ug_width_override_field)
            widths[feat.id()] = (feat.geometry(), measured)
            for issue in measured.issues:
                logger.log(f"WARNING [ROAD-WIDTH] road {feat.id()}: {issue}")
        sources: Dict[str, int] = {}
        for _geom, measured in widths.values():
            sources[measured.source] = sources.get(measured.source, 0) + 1
        logger.log(f"UndergroundStrategy: road widths by source {dict(sorted(sources.items()))}")
        return widths

    def _build_corridors(self, config, logger):
        """Routing corridors beside the roads (plan §6.2-§6.4), from the measured widths."""
        from ..roads.corridors import build_corridors
        roads = []
        for rid, (geom, measured) in sorted(getattr(self, "_road_widths", {}).items()):
            shape = getattr(geom, "_geom", None)
            if shape is None or shape.is_empty:
                continue
            parts = list(shape.geoms) if shape.geom_type == "MultiLineString" else [shape]
            roads.extend((rid, part, measured.width_m) for part in parts if part.geom_type == "LineString")
        network = build_corridors(roads, config.ug_road_edge_setback_m)
        logger.log(f"UndergroundStrategy: {len(network.corridors)} corridors "
                   f"({sum(c.kind == 'block' for c in network.corridors)} round blocks), "
                   f"{len(network.excluded_areas)} enclosed area(s) excluded")
        return network

    def _associate(self, model, by_code, logger) -> Dict[str, tuple]:
        """Each surveyed chamber's corridor (plan §6.2, P2-E07/E08): {code: (corridor, distance)}.
        Coordinates are never changed. Far from every corridor -> AMBIGUOUS_ROAD_ASSOCIATION; an L/R label
        that disagrees with the geometry -> ROAD_SIDE_MISMATCH (the geometry wins, plan §5.2)."""
        from shapely.geometry import Point
        network = getattr(self, "_corridors", None)
        if network is None or not network.corridors:
            return {}
        out: Dict[str, tuple] = {}
        for code, chamber in model.chambers.items():
            pt = by_code[code].geometry
            corridor, distance = network.nearest(Point(pt.x(), pt.y()))
            out[code] = (corridor, distance)
            if distance > AMBIGUOUS_ASSOCIATION_M:
                model.issue("AMBIGUOUS_ROAD_ASSOCIATION", "warning",
                            f"{code} is {distance:.1f} m from the nearest road corridor; its position is kept as "
                            f"surveyed and it needs verification.", chamber.raw_name)
        for sequence in _sequences_of(model):
            if len(sequence) < 2:
                continue
            first, last = by_code[sequence[0].code].geometry, by_code[sequence[-1].code].geometry
            direction = (last.x() - first.x(), last.y() - first.y())
            for chamber in sequence:
                side = self._geometric_side(by_code[chamber.code].geometry, direction)
                if side and side != chamber.name.side:
                    model.issue("ROAD_SIDE_MISMATCH", "warning",
                                f"{chamber.code} is labelled {chamber.name.side} but lies on the "
                                f"{'left' if side == 'L' else 'right'} of the road in the direction of its "
                                f"sequence; the geometry is used.", chamber.raw_name)
        return out

    def _geometric_side(self, pt, direction):
        """'L' or 'R' of the nearest road for someone walking along ``direction``; None when unclear."""
        from shapely.geometry import Point
        point = Point(pt.x(), pt.y())
        best = None
        for _rid, (geom, _w) in getattr(self, "_road_widths", {}).items():
            shape = getattr(geom, "_geom", None)
            if shape is not None and not shape.is_empty and (best is None or shape.distance(point) < best.distance(point)):
                best = shape
        if best is None or best.distance(point) < 0.01:
            return None
        at = best.project(point)
        here, ahead = best.interpolate(max(0.0, at - 1.0)), best.interpolate(min(best.length, at + 1.0))
        tx, ty = ahead.x - here.x, ahead.y - here.y
        if tx * direction[0] + ty * direction[1] < 0:
            tx, ty = -tx, -ty
        foot = best.interpolate(at)
        cross = tx * (point.y - foot.y) - ty * (point.x - foot.x)
        return "L" if cross > 0 else ("R" if cross < 0 else None)

    def _design_mode(self) -> str:
        """Plan §3.1: existing | expansion | greenfield (see FTTXConfig.ug_design_mode)."""
        mode = (getattr(self._config, "ug_design_mode", "") or "").lower()
        if mode:
            return mode
        strict = self._config.ug_routing_mode == "strict" and getattr(self, "_survey", None) is not None
        return "existing" if strict else "expansion"

    def _load_survey(self, survey_layer, config, logger) -> List[SupportStructure]:
        """Chambers and links from the run's survey layer (plan Phase 1)."""
        self._survey = None
        self._survey_routes = []
        if survey_layer is None or survey_layer.featureCount() == 0:
            return []
        if (getattr(config, "ug_design_mode", "") or "") == "greenfield":
            self._run_issues.append(("warning", "SURVEY_IGNORED_GREENFIELD",
                                     f"Greenfield mode designs new infrastructure only: the survey's "
                                     f"{survey_layer.featureCount()} placemark(s) were not used.", None))
            logger.log("UndergroundStrategy: greenfield mode, survey ignored")
            return []
        from ..survey import SurveyRead, build_survey_model
        from ..survey.kml_reader import Placemark
        points: Dict[int, 'QgsPointXY'] = {}
        placemarks = []
        for feat in survey_layer.getFeatures():
            index = int(feat.attribute("placemark"))
            points[index] = feat.geometry().asPoint()          # reprojected into the run's metric CRS
            folders = tuple(p for p in str(feat.attribute("folders") or "").split(" / ") if p)
            placemarks.append(Placemark(index, str(feat.attribute("name") or ""),
                                        str(feat.attribute("description") or ""), folders,
                                        float(feat.attribute("lon")), float(feat.attribute("lat"))))
        placemarks.sort(key=lambda pm: pm.index)
        model = build_survey_model(SurveyRead(placemarks, []), default_ways=config.ug_duct_ways)
        self._survey = model
        by_code: Dict[str, SupportStructure] = {}
        for code, chamber in model.chambers.items():
            sid = len(by_code)
            flags = sorted(chamber.keywords.flags)
            remarks = " ".join(flags + ([f"SIZE={chamber.keywords.size}"] if chamber.keywords.size else []))
            pt = points[chamber.placemark]
            if chamber.name.kind == "MH":
                s = ManholeStructure(id=sid, geometry=pt, status="existing", mh_id=code, remarks=remarks)
            else:
                s = HandholeStructure(id=sid, geometry=pt, status="existing", hh_id=code, remarks=remarks)
            s.route_id = f"{chamber.name.route}-{chamber.name.side}"
            kind = "manhole" if chamber.name.kind == "MH" else "handhole"
            chamber_type = self._catalogue.chamber_for(kind, chamber.keywords.size)
            s.capacity = chamber_type.hostable if chamber_type else None
            self._chamber_info[code] = {"type": chamber_type, "flags": set(chamber.keywords.flags),
                                        "size": chamber.keywords.size, "hosted": 0}
            by_code[code] = s
        self._survey_verification(model)
        placed = self._associate(model, by_code, logger)
        for code, (corridor, distance) in placed.items():
            if distance <= AMBIGUOUS_ASSOCIATION_M:
                self._chamber_corridor[code] = corridor.corridor_id
        for seg in model.segments:
            a, b = by_code[seg.start], by_code[seg.end]
            geometry, length, confidence = QgsGeometry.fromPolylineXY([a.geometry, b.geometry]), seg.length_m, seg.geometry_confidence
            if placed:
                (ca, da), (cb, db) = placed[seg.start], placed[seg.end]
                near = da <= AMBIGUOUS_ASSOCIATION_M and db <= AMBIGUOUS_ASSOCIATION_M
                if near and ca.corridor_id == cb.corridor_id and not seg.crossing:
                    from shapely.geometry import Point
                    from ..roads.corridors import path_along
                    path = path_along(ca, Point(a.geometry.x(), a.geometry.y()), Point(b.geometry.x(), b.geometry.y()))
                    coords = [a.geometry] + [QgsPointXY(x, y) for x, y in path.coords] + [b.geometry]
                    geometry, confidence = QgsGeometry.fromPolylineXY(coords), "corridor"
                    length = geometry.length()
                elif near and ca.corridor_id != cb.corridor_id and not seg.crossing:
                    # Plan §7.1: no unauthorised road crossings. Two corridors are separated by a road.
                    if seg.source == "sequence":
                        model.issue("UNAUTHORISED_CROSSING", "warning",
                                    f"{seg.start}→{seg.end} would cross a road (different corridors) without CROSS; "
                                    f"it was not linked. Add CROSS=… if a crossing duct exists.", seg.start)
                        continue
                    model.issue("CONNECT_CROSSES_ROAD", "warning",
                                f"{seg.start}→{seg.end} is a CONNECT between different corridors, so it crosses a "
                                f"road; record it as CROSS if that is what was surveyed.", seg.start)
            self._survey_routes.append(DuctRoute(
                start_structure=a, end_structure=b,
                geometry=geometry, length=length,
                duct_type=config.ug_duct_type, duct_diameter=config.ug_duct_diameter_mm, duct_ways=seg.total_ways,
                installation_method="existing", spare_pct=config.ug_spare_capacity_pct, occupied=seg.occupied,
                status="existing", route_id=f"{seg.start}>{seg.end}", blocked=seg.blocked,
                connectivity=seg.connectivity, capacity_status=seg.capacity_status,
                geometry_confidence=confidence, crossing=seg.crossing))
        for issue in model.issues:
            text = f"[SURVEY {issue.code}] {issue.message}"
            if issue.severity == "critical":
                logger.error(text)
            elif issue.severity == "warning":
                logger.log(f"WARNING {text}")
        logger.log(f"UndergroundStrategy: survey gave {len(by_code)} chambers, {len(self._survey_routes)} links, "
                   f"{sum(i.severity == 'critical' for i in model.issues)} critical issue(s)")
        return list(by_code.values())

    def augment_structures(self, fdts, closures, dist_calc, logger) -> None:
        """Add chambers at FDT and closure sites, skipping any within the dedup distance of one already placed.
        Strict mode with a survey proposes no civil infrastructure at all (plan §3.1)."""
        if self._design_mode() == "existing":
            logger.log("UndergroundStrategy.augment_structures: existing mode, survey only: nothing added")
            return
        dedup = TOPOLOGY_SNAP_TOLERANCE * 3
        added = 0
        points = [s.geometry for s in self._structures]
        if self._corridors is not None and self._corridors.corridors:
            return             # FDTs, FATs and closures are hosted on their corridor (host_devices, record_cables)
        for device in list(fdts) + list(closures):
            pt = device.snapped_geometry if device.snapped_geometry else device.geometry
            if not pt or any(dist_calc.distance_points(pt, p) < dedup for p in points):
                continue
            self._structures.append(self._new_structure(len(self._structures), pt))
            points.append(pt)
            added += 1
        logger.log(f"UndergroundStrategy.augment_structures: added {added} at FDT/closure sites")

    def _new_structure(self, sid: int, pt: 'QgsPointXY') -> SupportStructure:
        kind = "manhole" if self._config.ug_infrastructure_type == "manhole" else "handhole"
        chamber_type = self._catalogue.default_chamber(kind)
        if kind == "manhole":
            s = ManholeStructure(id=sid, geometry=pt, status="proposed", mh_id=f"MH-{sid + 1:04d}")
        else:
            s = HandholeStructure(id=sid, geometry=pt, status="proposed", hh_id=f"HH-{sid + 1:04d}")
        s.capacity = chamber_type.hostable
        self._chamber_info[_code(s)] = {"type": chamber_type, "flags": set(), "size": chamber_type.size_class,
                                        "hosted": 0}
        return s

    def _survey_verification(self, model) -> None:
        """Phase 3 verification needs (plan §7.3, §9.4): sizes and capacities the survey left unconfirmed,
        and damaged infrastructure. Reported once per kind of gap, naming the chambers."""
        unsized = [c for c, info in self._chamber_info.items() if info["type"] is None]
        if unsized:
            model.issue("CHAMBER_SIZE_UNVERIFIED", "warning",
                        f"{len(unsized)} surveyed chamber(s) have no verified SIZE ({', '.join(unsized[:5])}"
                        f"{'…' if len(unsized) > 5 else ''}); their hosting capacity is unknown, so they host nothing "
                        f"until verified.")
        assumed = [f"{seg.start}→{seg.end}" for seg in model.segments if seg.capacity_status in ("assumed", "unknown")]
        if assumed:
            model.issue("CAPACITY_ASSUMED", "warning",
                        f"{len(assumed)} link(s) have no surveyed duct capacity ({', '.join(assumed[:3])}"
                        f"{'…' if len(assumed) > 3 else ''}); the default ways are an assumption, not available "
                        f"capacity, and need verification before final approval.")
        for code, info in self._chamber_info.items():
            if "DAMAGED" in info["flags"]:
                model.issue("DAMAGED_INFRASTRUCTURE", "warning",
                            f"{code} is marked DAMAGED: it needs inspection or repair, and it can't be reused in a "
                            f"final design until that is resolved.", code)

    # -- Phase 4: customer allocation on corridors (plan §8, §9.2) ---------------------------------

    def service_unit_for(self, layers, roads, dist_calc, config, logger):
        """A homepass's service unit = the corridor nearest to it, which its drop reaches without crossing a
        road. A corner building takes the nearer of its two frontages (P4-E05). None when there are no
        corridors: allocation is then per road, as aerial."""
        self._roads, self._dist_calc, self._logger = roads, dist_calc, logger
        if self._corridors is None:
            self._road_widths = self._measure_roads(layers.get('road'), config, logger)
            self._corridors = self._build_corridors(config, logger)
        network = self._corridors
        if not network.corridors:
            return None
        from shapely import STRtree
        from shapely.geometry import Point
        tree = STRtree([c.geometry for c in network.corridors])
        cache: Dict[tuple, int] = {}

        def unit_of(hp) -> int:
            key = (round(hp.geometry.x(), 3), round(hp.geometry.y(), 3))
            if key not in cache:
                cache[key] = network.corridors[int(tree.nearest(Point(*key)))].corridor_id
            return cache[key]

        self._unit_of = unit_of
        units = {unit_of(hp) for road in roads.values() for hp in road.homepasses}
        logger.log(f"UndergroundStrategy: customers grouped into {len(units)} corridor service unit(s)")
        return unit_of

    def refine_service_units(self, fats, roads):
        """Restrict pooling only where the initial FAT groups have no short corridor drops."""
        from shapely.geometry import Point
        from .. import runtime_config as rc
        from ..roads.corridors import path_along

        unit_of = self._unit_of
        if unit_of is None:
            return None
        limit = rc.MAX_BOX_TO_CUSTOMER_DISTANCE + rc.DROP_LENGTH_TOLERANCE
        by_id = {c.corridor_id: c for c in self._corridors.corridors}
        homepasses = {hp.fid: hp for road in roads.values() for hp in road.homepasses}
        split = set()
        for fat in fats:
            assigned = [homepasses[fid] for fid in fat.customer_allocations if fid in homepasses]
            if not assigned:
                continue
            unit = unit_of(assigned[0])
            corridor = by_id[unit]
            if unit in split or corridor.geometry.length <= limit:
                continue
            line = corridor.geometry
            customers = [Point(hp.geometry.x(), hp.geometry.y()) for hp in assigned]
            here = Point(fat.geometry.x(), fat.geometry.y())
            host = line.interpolate(_minimax_position(line, line.project(here), customers))
            if any(path_along(corridor, host, customer).length + customer.distance(line) > limit
                   for customer in customers):
                split.add(unit)
        if not split:
            return None

        # Leave room for frontage legs within each local section.
        pitch = rc.MAX_BOX_TO_CUSTOMER_DISTANCE * 0.8
        sections: Dict[tuple, int] = {}
        first_section = max(by_id) + 1

        def section_of(hp) -> int:
            unit = unit_of(hp)
            if unit not in split:
                return unit
            chainage = by_id[unit].geometry.project(Point(hp.geometry.x(), hp.geometry.y()))
            key = unit, int(chainage / pitch)
            if key not in sections:
                sections[key] = first_section + len(sections)
            return sections[key]

        return section_of

    def host_devices(self, fdts, fats, homepasses, dist_calc, logger) -> None:
        """Move each FDT and FAT off the road into a chamber on a corridor (plan §9.2: reuse an existing
        chamber with room, share one this run proposed, else propose a new one). A FAT goes on its
        customers' corridor, an FDT on the corridor nearest to it. Hosting is recorded explicitly."""
        from shapely.geometry import Point
        from .. import runtime_config as rc

        drop_limit = rc.MAX_BOX_TO_CUSTOMER_DISTANCE + rc.DROP_LENGTH_TOLERANCE
        network = self._corridors
        if network is None or not network.corridors:
            return
        by_id = {c.corridor_id: c for c in network.corridors}
        hp_by_fid = {h.fid: h for h in homepasses}
        seen, devices = set(), [(fdt, "FDT") for fdt in fdts]
        for fat in [f for fdt in fdts for f in fdt.fats] + list(fats):
            if id(fat) not in seen:
                seen.add(id(fat))
                devices.append((fat, "FAT"))
        tally: Dict[str, int] = {}
        self._hosting = []
        strict = self._design_mode() == "existing"
        for device, kind in devices:
            pt = (getattr(device, "offset_geometry", None) or getattr(device, "snapped_geometry", None)
                  or device.geometry)
            here = Point(pt.x(), pt.y())
            corridor = None
            if kind == "FAT" and self._unit_of is not None and device.customer_allocations:
                votes: Dict[int, int] = {}
                for fid, count in device.customer_allocations.items():
                    hp = hp_by_fid.get(fid)
                    if hp is not None:
                        unit = self._unit_of(hp)
                        votes[unit] = votes.get(unit, 0) + count
                if votes:
                    corridor = by_id.get(max(sorted(votes), key=lambda u: votes[u]))
            if corridor is None:
                corridor = network.nearest(here)[0]
            line = corridor.geometry
            customers = ([Point(hp_by_fid[fid].geometry.x(), hp_by_fid[fid].geometry.y())
                          for fid in device.customer_allocations if fid in hp_by_fid] if kind == "FAT" else [])
            spot = _host_position(line, here, customers, drop_limit)
            target = QgsPointXY(spot.x, spot.y)

            def within_reach(position):
                return all(customer.distance(Point(position.x(), position.y())) <= drop_limit
                           for customer in customers)

            chamber, reused = self._host_chamber(corridor.corridor_id, target, tally, dist_calc, strict, within_reach)
            if chamber is not None:
                target = chamber.geometry
                tally[_code(chamber)] = tally.get(_code(chamber), 0) + 1
            else:
                self._run_issues.append(("warning", "DEVICE_UNHOSTED",
                                         f"{device.name} has no chamber with room on corridor "
                                         f"{corridor.corridor_id} and existing mode proposes none; it needs a "
                                         f"chamber before construction.", target))
            device.snapped_geometry = QgsPointXY(target.x(), target.y())
            if kind == "FAT":
                device.offset_geometry = QgsPointXY(target.x(), target.y())
            self._hosting.append((device, kind, _code(chamber) if chamber else None, corridor.corridor_id, reused))
        logger.log(f"UndergroundStrategy.host_devices: {len(self._hosting)} device(s) on corridors, "
                   f"{sum(1 for h in self._hosting if h[4])} in existing chambers, "
                   f"{sum(1 for h in self._hosting if h[2] is None)} unhosted")

    def _host_chamber(self, corridor_id, target, tally, dist_calc, strict, within_reach=lambda _: True):
        """(chamber, reused) for a device at ``target`` on a corridor, in plan §9.2 order."""
        def room(s) -> bool:
            info = self._chamber_info.get(_code(s), {})
            chamber_type = info.get("type")
            if chamber_type is None or info.get("flags", set()) & {"FULL", "TRANSIT", "DAMAGED"}:
                return False
            return tally.get(_code(s), 0) < chamber_type.hostable

        near = sorted(((dist_calc.distance_points(target, s.geometry), _code(s), s) for s in self._structures
                       if self._chamber_corridor.get(_code(s)) == corridor_id), key=lambda t: (t[0], t[1]))
        for status in ("existing", "proposed"):
            for gap, _c, s in near:
                if gap <= HOST_REUSE_M and s.status == status and room(s) and within_reach(s.geometry):
                    return s, status == "existing"
        if strict:
            return None, False
        chamber = self._new_structure(len(self._structures), target)
        self._structures.append(chamber)
        self._chamber_corridor[_code(chamber)] = corridor_id
        return chamber, False

    def route_drops(self, fdts, homepasses, b2c_cables, logger) -> None:
        """Drops run underground along the corridor (plan §8.1): a drop whose FAT and customer share a
        corridor follows it from the FAT's chamber to the customer's frontage, then goes straight in. Then
        the checks: no drop crosses a road, i.e. runs over the road surface for more than
        DROP_CROSSING_TOLERANCE_M (P4-E01, measured on the road polygons); the routed length is within the
        drop limit (P4-E02); and every customer is served or listed as unserved (P4-E08)."""
        from shapely.geometry import LineString, Point
        from .. import runtime_config as rc
        from ..homepass_assignment import _parse_homepass_value
        from ..roads.corridors import path_along
        network = self._corridors
        surface = network.surface if network is not None else None
        by_id = {c.corridor_id: c for c in network.corridors} if network is not None else {}
        fat_unit = {h[0].name: h[3] for h in self._hosting if h[1] == "FAT"}
        limit = rc.MAX_BOX_TO_CUSTOMER_DISTANCE + rc.DROP_LENGTH_TOLERANCE
        self._drop_checks = []
        self._b2c_cables = list(b2c_cables)                  # Phase 8 BOQ: drop cable quantities
        crossings = too_long = 0
        on_surface: set = set()
        for cable in b2c_cables:
            shape = getattr(cable.geometry, "_geom", None)
            if shape is None or shape.is_empty:
                continue
            start, end = Point(shape.coords[0]), Point(shape.coords[-1])
            customer_unit = network.nearest(end)[0].corridor_id if by_id else None
            corridor = by_id.get(fat_unit.get(cable.start_device))
            if corridor is not None and corridor.corridor_id == customer_unit:
                along = list(path_along(corridor, start, end).coords)
                if along and Point(along[0]).distance(end) < Point(along[-1]).distance(end):
                    along.reverse()
                coords = [shape.coords[0]] + along + [shape.coords[-1]]
                coords = [c for i, c in enumerate(coords) if i == 0 or Point(c).distance(Point(coords[i - 1])) > 1e-6]
                shape = LineString(coords)
                cable.geometry = QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in coords])
                cable.length = shape.length
            measured = shape
            if surface is not None and surface.contains(end):
                if len(shape.coords) > 2:
                    measured = LineString(shape.coords[:-1])
                elif not surface.covers(start):
                    # With coincident frontage and chamber, deduplication leaves
                    # just one leg. Exempt only a continuous entry ending at the homepass.
                    overlap = shape.intersection(surface)
                    if overlap.geom_type == "LineString" and overlap.distance(end) <= 1e-6:
                        frontage = min(overlap.coords, key=lambda xy: start.distance(Point(xy)))
                        cable.geometry = QgsGeometry.fromPolylineXY(
                            [QgsPointXY(*xy) for xy in [shape.coords[0], frontage, shape.coords[-1]]]
                        )
                        measured = LineString([shape.coords[0], frontage])
                if measured is not shape and cable.end_device not in on_surface:
                    on_surface.add(cable.end_device)
                    self._run_issues.append(("warning", "HOMEPASS_ON_ROAD_SURFACE",
                                             f"{cable.end_device} lies inside the road surface: its position "
                                             f"or the road's width needs checking. Its drop is measured to "
                                             f"its frontage.", QgsPointXY(end.x, end.y)))
            crossed = measured.intersection(surface).length if surface is not None else 0.0
            crosses = crossed > DROP_CROSSING_TOLERANCE_M
            crossings += crosses
            self._drop_checks.append({"geometry": cable.geometry, "FAT": cable.start_device,
                                      "Customer": cable.end_device, "Length": round(cable.length, 3),
                                      "FAT_Corridor": fat_unit.get(cable.start_device),
                                      "Customer_Corridor": customer_unit, "Crosses_Road": crosses,
                                      "Crossed_m": round(crossed, 3)})
            if crosses:
                where = measured.intersection(surface).representative_point()
                self._run_issues.append(("critical", "DROP_ROAD_CROSSING",
                                         f"The drop {cable.start_device} -> {cable.end_device} crosses a road "
                                         f"({crossed:.1f} m over the road surface).", QgsPointXY(where.x, where.y)))
            if cable.length > limit:
                too_long += 1
                self._run_issues.append(("critical", "DROP_TOO_LONG",
                                         f"The drop {cable.start_device} -> {cable.end_device} is "
                                         f"{cable.length:.1f} m along the corridor (limit {limit:.0f} m).", None))
        allocated: Dict[int, int] = {}
        for fat in [f for fdt in fdts for f in fdt.fats]:
            for fid, count in fat.customer_allocations.items():
                allocated[fid] = allocated.get(fid, 0) + count
            if fat.underutilised_reason:
                spare = _fat_ports(fat) - fat.total_customers
                self._run_issues.append(("warning", "CONTROLLED_UNDERUTILIZATION",
                                         f"{fat.name}: {fat.total_customers} customer(s), {spare} spare port(s). "
                                         f"{fat.underutilised_reason}", fat.snapped_geometry or fat.geometry))
        wanted = {h.fid: max(_parse_homepass_value(h.customer_count), 0) for h in homepasses}
        served = sum(min(allocated.get(fid, 0), n) for fid, n in wanted.items())
        unserved = {fid: n - allocated.get(fid, 0) for fid, n in wanted.items() if allocated.get(fid, 0) < n}
        self._served_fids = {fid for fid, n in wanted.items() if n > 0 and fid not in unserved}
        self._allocation = {"total": sum(wanted.values()), "served": served, "unserved": sum(unserved.values()),
                            "unserved_homepasses": sorted(unserved), "drop_crossings": crossings,
                            "drops": len(self._drop_checks), "drops_too_long": too_long}
        if unserved:
            self._run_issues.append(("warning", "CUSTOMERS_UNSERVED",
                                     f"{sum(unserved.values())} customer(s) at {len(unserved)} homepass(es) have "
                                     f"no FAT: {sorted(unserved)[:10]}", None))
        logger.log(f"[UG-ALLOCATION] customers total={self._allocation['total']} served={served} "
                   f"unserved={self._allocation['unserved']}; drops={len(self._drop_checks)} "
                   f"road crossings={crossings}")
        if crossings:
            logger.error(f"[UG-DROP_ROAD_CROSSING] {crossings} drop(s) cross a road surface")

    def record_devices(self, fdts, fats, closures) -> None:
        """Count the FDTs, FATs and closures each chamber hosts: the explicit hosting from host_devices, and
        for anything it didn't place (closures), the chamber the device was snapped onto."""
        hosted = set()
        for device, _kind, code, _corridor, _reused in self._hosting:
            hosted.add(id(device))
            if code is not None and code in self._chamber_info:
                self._chamber_info[code]["hosted"] += 1
        by_point = {}
        for s in self._structures:
            by_point[(round(s.geometry.x(), 2), round(s.geometry.y(), 2))] = _code(s)
        for device in [d for d in list(fdts) + list(fats) + list(closures) if id(d) not in hosted]:
            pt = getattr(device, "snapped_geometry", None) or getattr(device, "geometry", None)
            if pt is None:
                continue
            code = by_point.get((round(pt.x(), 2), round(pt.y(), 2)))
            if code is None and self._dist_calc is not None:
                near = [s for s in self._structures if self._dist_calc.distance_points(pt, s.geometry) < 0.5]
                code = _code(near[0]) if near else None
            if code is not None and code in self._chamber_info:
                self._chamber_info[code]["hosted"] += 1

    def _capacity_issues(self) -> List[tuple]:
        """(severity, code, message, chamber) for hosting that the chambers can't take (plan §9.3-9.4)."""
        found = []
        for code, info in sorted(self._chamber_info.items()):
            hosted, flags, chamber_type = info["hosted"], info["flags"], info["type"]
            if not hosted:
                continue
            if flags & {"FULL", "TRANSIT"}:
                found.append(("warning", "CHAMBER_CANNOT_HOST",
                              f"{code} is marked {'/'.join(sorted(flags & {'FULL', 'TRANSIT'}))} but would host "
                              f"{hosted} device(s); they need another chamber.", code))
            elif chamber_type is None:
                found.append(("warning", "CHAMBER_CAPACITY_UNKNOWN",
                              f"{code} would host {hosted} device(s) but its size is unverified.", code))
            elif hosted > chamber_type.hostable:
                existing = code in self._existing_codes()
                found.append(("critical" if existing else "warning", "CHAMBER_CAPACITY_EXCEEDED",
                              f"{code} ({chamber_type.code}) would host {hosted} device(s); it holds "
                              f"{chamber_type.hostable} with its {chamber_type.reserve_pct} % reserve kept free.", code))
        return found

    def _existing_codes(self) -> set:
        return {_code(s) for s in self._structures if s.status == "existing"}

    def route_cable(self, fdts, cable_router, logger, profile=None):
        """Box-to-box routing, identical to aerial until the corridor graph exists (plan Phase 2)."""
        from ..cable_routing import route_fdt_to_fats, route_legacy_fdt_to_fats_by_road
        from ..config import CascadeArchitecture
        if self._config.cascade_architecture == CascadeArchitecture.LEGACY:
            return route_legacy_fdt_to_fats_by_road(fdts, cable_router, logger)
        return route_fdt_to_fats(fdts, cable_router, logger, profile=profile)

    def build_boq(self, *args, **kwargs) -> None:
        """Not called by the web pipeline (it populates the shared BOQ itself); see extend_boq."""
        return None

    def record_cables(self, b2b_cables, closure_cables, closures) -> None:
        """The network cables that need ducts. Closures are hosted on their nearest corridor first, like FDTs."""
        self._network_cables = list(b2b_cables) + list(closure_cables)
        network = self._corridors
        if network is None or not network.corridors or self._dist_calc is None:
            return
        from shapely.geometry import Point
        strict = self._design_mode() == "existing"
        tally: Dict[str, int] = {}
        for _device, _kind, code, _c, _r in self._hosting:
            if code:
                tally[code] = tally.get(code, 0) + 1
        for closure in closures:
            pt = closure.snapped_geometry or closure.geometry
            corridor = network.nearest(Point(pt.x(), pt.y()))[0]
            spot = corridor.geometry.interpolate(corridor.geometry.project(Point(pt.x(), pt.y())))
            target = QgsPointXY(spot.x, spot.y)
            chamber, reused = self._host_chamber(corridor.corridor_id, target, tally, self._dist_calc, strict)
            if chamber is not None:
                target = chamber.geometry
                tally[_code(chamber)] = tally.get(_code(chamber), 0) + 1
            else:
                self._run_issues.append(("warning", "DEVICE_UNHOSTED",
                                         f"{closure.name} has no chamber with room on corridor "
                                         f"{corridor.corridor_id} and existing mode proposes none.", target))
            closure.snapped_geometry = QgsPointXY(target.x(), target.y())
            self._hosting.append((closure, "CLOSURE", _code(chamber) if chamber else None, corridor.corridor_id,
                                  reused))

    def _duct_network(self, config, logger) -> List[DuctRoute]:
        """Plan §10-§11 (Phase 5 slice 2): proposed ducts are the corridor paths the network cables take.

        Each FDT->FAT, FAT->FAT and closure->FDT cable is routed on the corridor graph between the chambers
        hosting its two ends; crossings cost extra until one is built, then are shared. The corridor pieces
        carrying the same set of cables become one duct section, between chambers: the hosting ones, plus a
        proposed junction chamber where cables join or part. Each section is sized for its cables with the
        reserve (size_duct); a crossing is its own section, marked crossing and proposed.

        Surveyed ducts with free ways (after the reserve) are graph edges too, and cheap, so cables reuse them
        (expansion, plan §14); each cable takes a way. Existing mode routes on surveyed ducts only and builds
        nothing: a cable with no surveyed path is reported, and the FATs it would feed are unserved
        (NO_EXISTING_INFRASTRUCTURE, P5-E01). Every routed cable is redrawn along its duct path."""
        mode = self._design_mode()
        from ..civil import duct_capacity, size_duct
        from ..roads.corridor_graph import CorridorGraph, crossing_reach
        cables = list(getattr(self, "_network_cables", []))
        ends: Dict[str, 'QgsPointXY'] = {}
        chamber_at: Dict[tuple, SupportStructure] = {}
        by_code = {_code(s): s for s in self._structures}
        for device, _kind, code, _c, _r in self._hosting:
            pt = device.snapped_geometry or device.geometry
            ends[device.name] = pt
            if code in by_code:
                chamber_at[_key(pt)] = by_code[code]
        anchors = [(p.x(), p.y()) for p in ends.values()]
        anchors += [(s.geometry.x(), s.geometry.y()) for s in self._structures if s.status == "existing"]
        widths = [w.width_m for _g, w in getattr(self, "_road_widths", {}).values()]
        from shapely.geometry import Point
        from ..roads.corridor_graph import REFUSED_CROSSING_CLASSES
        roads = []
        for _rid, (geom, measured) in getattr(self, "_road_widths", {}).items():
            shape = getattr(geom, "_geom", None)
            if shape is not None and not shape.is_empty:
                parts = list(shape.geoms) if shape.geom_type == "MultiLineString" else [shape]
                roads += [(part, measured.highway) for part in parts if part.geom_type == "LineString"]
        no_cross = [Point(by_code[c].geometry.x(), by_code[c].geometry.y()).buffer(NO_CROSS_RADIUS_M)
                    for c, info in self._chamber_info.items() if "NO_CROSS" in info.get("flags", ()) and c in by_code]
        _name, penalty, existing_factor, beside_factor, _text = self._network_params
        graph = CorridorGraph(self._corridors, anchors,
                              reach_m=crossing_reach(widths, config.ug_road_edge_setback_m),
                              crossing_penalty_m=penalty, existing_factor=existing_factor,
                              beside_factor=beside_factor, no_cross=no_cross, roads=roads,
                              refused_classes=() if config.ug_allow_motorway_crossing else REFUSED_CROSSING_CLASSES)
        self._graph = graph
        for survey in getattr(self, "_survey_routes", []):
            if survey.capacity_status == "invalid":
                continue
            free = duct_capacity(survey.duct_ways, survey.occupied, survey.blocked,
                                 config.ug_spare_capacity_pct)["usable_new"] or 0
            a, b = survey.start_structure.geometry, survey.end_structure.geometry
            graph.add_existing((a.x(), a.y()), (b.x(), b.y()), _route_coords(survey) or [(a.x(), a.y()), (b.x(), b.y())],
                               survey.length, free, survey)
        no_path: set = set()
        load: Dict[tuple, List[str]] = {}
        edges: Dict[tuple, object] = {}
        self._cable_ducts = []
        for cable in cables:
            a, b = ends.get(cable.start_device), ends.get(cable.end_device)
            if a is None or b is None:
                continue
            route = graph.route((a.x(), a.y()), (b.x(), b.y()), existing_only=(mode == "existing"))
            if route is None:
                no_path.add(cable.name)
                code = "NO_EXISTING_DUCT_PATH" if mode == "existing" else "NO_DUCT_PATH"
                if mode == "existing" and graph.route((a.x(), a.y()), (b.x(), b.y()), existing_only=True,
                                                      ignore_capacity=True) is not None:
                    # §23: the surveyed ducts reach, but their usable ways (after the reserve) are taken
                    self._run_issues.append(("warning", "CAPACITY_CONSTRAINT",
                                             f"{cable.name}: the surveyed ducts between {cable.start_device} and "
                                             f"{cable.end_device} have no usable way left after the "
                                             f"{config.ug_spare_capacity_pct} % reserve; expansion mode would add "
                                             f"duct capacity.", a))
                    continue
                self._run_issues.append(("warning", code,
                                         f"{cable.name}: no {'surveyed duct' if mode == 'existing' else 'corridor'} "
                                         f"path between {cable.start_device} and {cable.end_device}; it needs a "
                                         f"duct route before construction.", a))
                continue
            self._cable_ducts.append((cable.name, route.length, len(route.crossings)))
            self._redraw(cable, a, b, route)
            for edge in route.edges:
                if edge.kind == "existing":
                    edge.ref.cables.append(cable.name)      # its surveyed Occupied stays as surveyed
                    continue
                load.setdefault(edge.id, []).append(cable.name)
                edges[edge.id] = edge
        if mode == "existing":
            self._existing_mode_service(cables, no_path, logger)
        reused = sum(1 for r in getattr(self, "_survey_routes", []) if r.cables)
        if reused:
            logger.log(f"UndergroundStrategy: {reused} surveyed duct(s) reused by this design's cables")
        if not edges:
            return []
        # a surveyed chamber may sit a few metres off its corridor: its graph node is its projection. Every
        # surveyed chamber is mapped, hosting or not, so a new section that meets the survey there ends in it
        # rather than in a new junction chamber beside it
        for device, _kind, code, _c, _r in self._hosting:
            if code in by_code:
                pt = device.snapped_geometry or device.geometry
                chamber_at.setdefault(graph.node_for((pt.x(), pt.y())), by_code[code])
        for s in self._structures:
            if s.status == "existing":
                chamber_at.setdefault(_key(s.geometry), s)
                chamber_at.setdefault(graph.node_for((s.geometry.x(), s.geometry.y())), s)
        sections = _sections(edges, load, set(chamber_at) | graph.anchor_keys)
        routes: List[DuctRoute] = []
        reserve = config.ug_spare_capacity_pct
        ducts = self._catalogue.ducts
        biggest = max(ducts, key=lambda d: d.ways) if ducts else None
        for n, (coords, names, crossing) in enumerate(sections, 1):
            start = self._chamber_for(chamber_at, coords[0])
            end = self._chamber_for(chamber_at, coords[-1])
            chosen = size_duct(len(names), ducts, reserve) if ducts else None
            if chosen is None:
                self._run_issues.append(("warning", "CAPACITY_CONSTRAINT",
                                         f"{len(names)} cable(s) share a duct section with no catalogue duct big "
                                         f"enough after the {reserve} % reserve; the largest is used and the "
                                         f"section needs a second duct.", QgsPointXY(*coords[0])))
                chosen = biggest
            geometry = QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in coords])
            routes.append(DuctRoute(
                start_structure=start, end_structure=end, geometry=geometry,
                length=sum(math.dist(p, q) for p, q in zip(coords, coords[1:])),
                duct_type=chosen.material if chosen else config.ug_duct_type,
                duct_diameter=int(round(chosen.external_diameter_mm)) if chosen else config.ug_duct_diameter_mm,
                duct_ways=chosen.ways if chosen else config.ug_duct_ways,
                installation_method=config.ug_crossing_method if crossing else config.ug_installation_method,
                spare_pct=reserve, occupied=len(names),
                status="proposed", route_id=f"UD-{n:04d}", connectivity="proposed", capacity_status="proposed",
                geometry_confidence="corridor", crossing=crossing, cables=sorted(names),
                type_code=chosen.code if chosen else ""))
        crossings = sum(1 for r in routes if r.crossing)
        logger.log(f"UndergroundStrategy: duct network {len(routes)} section(s), "
                   f"{sum(r.length for r in routes):.1f} m, {crossings} proposed road crossing(s), "
                   f"{len(self._cable_ducts)} of {len(cables)} cable(s) in ducts")
        return routes

    def _redraw(self, cable, a, b, route) -> None:
        """The cable is drawn and measured along its duct path (plus the short legs to a chamber off its
        corridor). A box-to-box cable that comes out over the limit this way is reported: the hop gates
        before measured it along the road."""
        from .. import runtime_config as rc
        coords = [(a.x(), a.y())] + list(route.coords()) + [(b.x(), b.y())]
        coords = [c for i, c in enumerate(coords) if i == 0 or math.dist(c, coords[i - 1]) > 1e-6]
        if len(coords) < 2:
            return
        before = cable.length
        cable.geometry = QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in coords])
        cable.length = sum(math.dist(p, q) for p, q in zip(coords, coords[1:]))
        limit = rc.MAX_BOX_TO_BOX_DISTANCE
        flagged = bool((cable.core_info or {}).get("length_exception"))
        if cable.name.startswith("B2B_") and cable.length > limit and not flagged:
            self._run_issues.append(("critical", "DUCT_ROUTE_OVER_LIMIT",
                                     f"{cable.name} is {cable.length:.1f} m along its ducts (it was {before:.1f} m "
                                     f"along the road); the box-to-box limit is {limit:.0f} m.",
                                     QgsPointXY(*coords[0])))

    def _existing_mode_service(self, cables, no_path, logger) -> None:
        """Existing mode (plan §3.1, P5-E01): a FAT without a surveyed chamber, or fed through a cable with no
        surveyed duct path, can't be built; its customers are unserved with NO_EXISTING_INFRASTRUCTURE."""
        unhosted = {d.name for d, kind, code, _c, _r in self._hosting if code is None}
        cut = set(unhosted)
        changed = True
        while changed:
            changed = False
            for cable in cables:
                if cable.end_device not in cut and (cable.name in no_path or cable.start_device in cut):
                    cut.add(cable.end_device)
                    changed = True
        fats = [d for d, kind, _code, _c, _r in self._hosting if kind == "FAT" and d.name in cut]
        for fat in fats:
            self._served_fids -= set(fat.customer_allocations)
        if self._allocation is not None:
            cut_fids = sorted({fid for fat in fats for fid in fat.customer_allocations})
            self._allocation["no_infrastructure_homepasses"] = cut_fids
        lost = sum(f.total_customers for f in fats)
        if not fats:
            return
        self._run_issues.append(("warning", "NO_EXISTING_INFRASTRUCTURE",
                                 f"{lost} customer(s) at {len(fats)} FAT(s) can't be served by the surveyed "
                                 f"infrastructure alone (no chamber, or no surveyed duct path): "
                                 f"{', '.join(sorted(f.name for f in fats)[:8])}"
                                 f"{'…' if len(fats) > 8 else ''}. Expansion mode would add what is missing.", None))
        if self._allocation is not None:
            self._allocation["served"] -= lost
            self._allocation["unserved"] += lost
            self._allocation["no_existing_infrastructure"] = lost
        logger.log(f"[UG-ALLOCATION] existing mode: {lost} customer(s) unserved, NO_EXISTING_INFRASTRUCTURE")

    # -- Phase 6: alternatives and profiles (plan §16.1-16.2) -------------------------------------------

    def _choose_network(self, config, survey_routes, logger) -> List[DuctRoute]:
        """Evaluate every NETWORK_ALTERNATIVES duct network, keep the best under the run's profile, and build it.

        Each alternative is planned in full (routes, sections, chambers, pulling limits) and costed, then
        everything it changed is put back. The mandatory constraints come first (§16.1): an alternative with a
        violation (a cable without a duct path, a cable over its limit along its ducts, a section no catalogue
        duct can hold) is never selected while one without exists, however cheap it is (P6-E04). The result is
        the best of the alternatives evaluated, never claimed to be globally optimal (§16.2)."""
        snapshot = self._snapshot()
        trials = []
        quiet = _QuietLogger()
        for params in NETWORK_ALTERNATIVES:
            self._network_params = params
            first_issue = len(self._run_issues)
            routes = self._duct_network(config, quiet)
            self._duct_routes = self._apply_pulling_limits(survey_routes, routes, config, quiet)
            trials.append(self._measure(config, params, self._run_issues[first_issue:]))
            self._restore(snapshot)
        profile = getattr(config, "ug_optimisation_profile", "balanced") or "balanced"
        order = _rank_alternatives(trials, profile)
        best = order[0]
        for rank, index in enumerate(order, 1):
            trials[index]["Rank"] = rank
            trials[index]["Selected"] = index == best
            trials[index]["Profile"] = profile
        self._alternatives = [trials[i] for i in order]
        self._network_params = NETWORK_ALTERNATIVES[best]
        routes = self._duct_network(config, logger)
        built = self._apply_pulling_limits(survey_routes, routes, config, logger)
        logger.log(f"UndergroundStrategy: {len(trials)} duct-network alternative(s) evaluated, profile {profile}: "
                   f"selected {trials[best]['Alternative']} (the best of those evaluated, not a proven optimum)")
        return built

    def _measure(self, config, params, new_issues) -> dict:
        """One alternative's figures, from the state it left (its routes and chambers are still in place)."""
        from ..civil.costing import cost_design
        result = cost_design(self.cost_quantities(config), self._rates, len(self._served_fids))
        proposed = [r for r in self._duct_routes if r.status != "existing"]
        crossing_m = sum(r.length for r in proposed if r.crossing)
        new_m = sum(r.length for r in proposed if not r.crossing)
        chambers = sum(1 for s in self._structures if s.status != "existing")
        violations = {code for _sev, code, _msg, _pt in new_issues
                      if code in ("NO_DUCT_PATH", "DUCT_ROUTE_OVER_LIMIT", "CAPACITY_CONSTRAINT")}
        optical_failed = None
        if self._optical_trace is not None:
            # §16.2 / P7-E05: an alternative that puts a customer over the optical budget is a violation
            from ..optical import evaluate_optical_design
            overview = evaluate_optical_design(self._optical_trace())
            optical_failed = overview["failed_customers"] + overview["invalid_customers"]
            if optical_failed:
                violations.add("OPTICAL_BUDGET_EXCEEDED")
        violations = sorted(violations)
        priced = bool(self._rates.rates)
        if priced:
            total = result.total
        else:
            total = (Decimal(str(round(new_m, 3))) + UNPRICED_CROSSING_WEIGHT * Decimal(str(round(crossing_m, 3)))
                     + UNPRICED_CHAMBER_M * chambers).quantize(Decimal("0.01"))
        return {"Alternative": params[0], "Description": params[4], "Feasible": not violations,
                "Violations": ",".join(violations), "Total": str(total), "_total": total,
                "Currency": result.currency if priced else "", "Cost_Basis": "priced" if priced else "length proxy",
                "New_Duct_m": round(new_m, 3), "Crossings": sum(1 for r in proposed if r.crossing),
                "Crossing_m": round(crossing_m, 3),
                "Reused_Duct_m": round(sum(r.length for r in self._duct_routes if r.status == "existing" and r.cables), 3),
                "New_Chambers": chambers, "Optical_Failed": optical_failed}

    def _snapshot(self) -> dict:
        return {"issues": len(self._run_issues), "structures": len(self._structures),
                "info": set(self._chamber_info),
                "cables": [(c, c.geometry, c.length) for c in getattr(self, "_network_cables", [])],
                "survey": [(r, list(r.cables)) for r in getattr(self, "_survey_routes", [])],
                "allocation": dict(self._allocation) if self._allocation is not None else None,
                "served": set(self._served_fids), "routes": list(self._duct_routes)}

    def _restore(self, snap: dict) -> None:
        del self._run_issues[snap["issues"]:]
        del self._structures[snap["structures"]:]
        for code in set(self._chamber_info) - snap["info"]:
            del self._chamber_info[code]
            self._chamber_corridor.pop(code, None)
        for cable, geometry, length in snap["cables"]:
            cable.geometry, cable.length = geometry, length
        for route, cables in snap["survey"]:
            route.cables = list(cables)
        self._allocation = dict(snap["allocation"]) if snap["allocation"] is not None else None
        self._served_fids = set(snap["served"])
        self._duct_routes = list(snap["routes"])

    def record_optical(self, result, crs, structure=()) -> Dict[str, 'QgsVectorLayer']:
        """Plan §13.5 (Phase 7): the optical verdict of the built design, after the run's trace.

        Without the tenant's confirmed equipment specs the results are preliminary (P7-E03): a customer over
        budget is a warning, and final validation is not possible. With them, a customer over budget is
        critical (OPTICAL_BUDGET_EXCEEDED, P7-E02) and the design isn't final-ready. An optical path that can't
        be traced is always critical. Returns the issues layer (with these findings) and ug_optical_validation."""
        from ..optical import evaluate_optical_design
        confirmed = bool(self._optical_confirmed)
        new = []
        if result is None:
            overview = None
            reason = "the optical trace is turned off for this run"
        else:
            overview = evaluate_optical_design(result)
            failed, invalid = overview["failed_customers"], overview["invalid_customers"]
            worst = overview["worst_margin_db"]
            if failed:
                new.append(("critical" if confirmed else "warning", "OPTICAL_BUDGET_EXCEEDED",
                            f"{failed} customer(s) are over the optical budget (worst margin {worst:.2f} dB)"
                            + ("." if confirmed else ", by the planning defaults: preliminary until the "
                                                     "equipment specs are confirmed.")))
            if invalid:
                new.append(("critical", "OPTICAL_PATH_INVALID",
                            f"{invalid} customer(s) have no complete optical path from the OLT."))
            # P7-E04: the hierarchy and core plan (optical_validation.check_optical_structure)
            new.extend(structure)
            if not confirmed:
                new.append(("warning", "OPTICAL_VALIDATION_PRELIMINARY",
                            "No confirmed optical equipment specs for this tenant: the optical results use planning "
                            "defaults and are preliminary; final validation is blocked until the specs are set."))
            faults = any(sev == "critical" for sev, _c, _m in structure)
            reason = ("final-ready" if confirmed and not failed and not invalid and not faults else
                      "preliminary: equipment specs not confirmed" if not confirmed else
                      "over the optical budget, with invalid paths or with core plan faults")
        rows = [{"geometry": None, "Severity": sev, "Code": code, "Message": msg, "Placemark": ""}
                for sev, code, msg in new]
        self._issue_rows = list(self._issue_rows) + rows
        ready = (bool(overview) and confirmed and not overview["failed_customers"] and not overview["invalid_customers"]
                 and not any(sev == "critical" for sev, _c, _m in structure))
        summary = [{"geometry": None, "Mode": "final" if confirmed and overview else "preliminary",
                    "Specs_Source": "tenant" if confirmed else "planning defaults",
                    "Customers": overview["total_customers"] if overview else None,
                    "Passed": overview["passed_customers"] if overview else None,
                    "Marginal": overview["marginal_customers"] if overview else None,
                    "Failed": overview["failed_customers"] if overview else None,
                    "Invalid": overview["invalid_customers"] if overview else None,
                    "Worst_Margin_dB": round(overview["worst_margin_db"], 3)
                    if overview and overview["worst_margin_db"] is not None else None,
                    "Final_Ready": ready, "Reason": reason}]
        self._optical_ready = ready
        return {"ug_survey_issues": QgsVectorLayer.from_records(self._issue_rows, field_names=UG_SURVEY_ISSUE_FIELDS,
                                                                crs=crs, layer_id="Underground_Survey_Issues"),
                "ug_optical_validation": QgsVectorLayer.from_records(summary, field_names=UG_OPTICAL_FIELDS, crs=crs,
                                                                     layer_id="Underground_Optical_Validation")}

    # -- Phase 8: the underground BOQ (plan §18) ---------------------------------------------------------

    def _coverage_row(self) -> List[dict]:
        """Plan §17 / P8-E05: served + unserved = total customers, with the unserved homepasses and why."""
        a = self._allocation
        if a is None:
            return []
        unserved = sorted(set(a.get("unserved_homepasses") or []) | set(a.get("no_infrastructure_homepasses") or []))
        reasons = []
        if a.get("unserved_homepasses"):
            reasons.append("CUSTOMERS_UNSERVED")
        if a.get("no_existing_infrastructure"):
            reasons.append("NO_EXISTING_INFRASTRUCTURE")
        return [{"geometry": None, "Total_Customers": a["total"], "Served": a["served"], "Unserved": a["unserved"],
                 "Unserved_Homepasses": ",".join(str(f) for f in unserved), "Reasons": ",".join(reasons)}]

    def _boq_lines(self, config) -> List[dict]:
        """The BOQ of the built design, one row per line (plan §18.1-18.3, test plan P8-E01..E04).

        Integrity: each chamber and each duct section is counted once (a section is one trench carrying one duct
        whatever its cables); reused (existing) infrastructure is listed apart from proposed, never in both;
        route length (the ducts the cables run in) is listed apart from total cable length, and trench length
        apart from duct-way length (length x ways). Basis: "verified" when the quantity rests on the design and
        confirmed survey data, "estimated" when it rests on assumed or inferred data (an unverified chamber size,
        a link of assumed capacity or inferred connectivity) or on an allowance. Line keys are deterministic, so
        the same run gives the same lines (P8-E04)."""
        rows: List[dict] = []

        def add(section, key, item, status, quantity, unit, basis="verified", note=""):
            rows.append({"geometry": None, "Line_Key": f"{section}:{status}:{key}", "Section": section, "Item": item,
                         "Status": status, "Quantity": round(quantity, 3) if isinstance(quantity, float) else quantity,
                         "Unit": unit, "Basis": basis, "Note": note})

        # -- civil, proposed
        proposed = [s for s in self._structures if s.status != "existing"]
        by_type: Dict[tuple, int] = {}
        for s in proposed:
            chamber_type = self._chamber_info.get(_code(s), {}).get("type")
            k = (s.structure_type, chamber_type.code if chamber_type else "UNTYPED")
            by_type[k] = by_type.get(k, 0) + 1
        for (kind, code), n in sorted(by_type.items()):
            add("civil", f"chamber:{code}", f"New {kind} {code}", "proposed", n, "ea")
        for remark, label in (("pulling chamber", "of which intermediate pulling chambers"),
                              ("junction chamber", "of which junction chambers")):
            n = sum(1 for s in proposed if s.remarks == remark)
            if n:
                add("civil", f"chamber-role:{remark.split()[0]}", label, "proposed", n, "ea")
        new_ducts = [r for r in self._duct_routes if r.status != "existing"]
        trench = [r for r in new_ducts if not r.crossing]
        if trench:
            metres = sum(r.length for r in trench)
            add("civil", "trench", "Excavation (trench) length", "proposed", metres, "m")
            add("civil", "reinstatement", "Surface reinstatement", "proposed", metres, "m", "estimated",
                "trench length; surface types not surveyed")
        by_duct: Dict[tuple, List[float]] = {}
        for r in new_ducts:
            by_duct.setdefault((r.type_code or f"{r.duct_type}-{r.duct_ways}W", r.duct_ways), []).append(r.length)
        for (code, ways), lengths in sorted(by_duct.items()):
            add("civil", f"duct:{code}", f"New duct {code} ({ways}-way)", "proposed", sum(lengths), "m")
            add("civil", f"duct-ways:{code}", f"Duct-way length {code} (length x {ways} ways)", "proposed",
                sum(lengths) * ways, "m")
        by_method: Dict[str, List[float]] = {}
        for r in new_ducts:
            if r.crossing:
                by_method.setdefault(r.installation_method or "hdd", []).append(r.length)
        for method, lengths in sorted(by_method.items()):
            add("civil", f"crossing:{method}", f"Road crossings by {method}", "proposed", len(lengths), "ea",
                note="proposed until technically verified and approved (§11.4)")
            add("civil", f"crossing-length:{method}", f"Road-crossing length by {method}", "proposed", sum(lengths), "m")
        # -- civil, reused (zero purchase: listed, never bought)
        hosting = [s for s in self._structures if s.status == "existing" and self._chamber_info.get(_code(s), {}).get("hosted")]
        if hosting:
            unverified = [s for s in hosting if self._chamber_info.get(_code(s), {}).get("type") is None]
            add("civil", "reuse-chamber", "Existing chambers reused", "reused", len(hosting), "ea",
                "estimated" if unverified else "verified",
                f"{len(unverified)} with an unverified size" if unverified else "")
        reused = [r for r in self._duct_routes if r.status == "existing" and r.cables]
        if reused:
            uncertain = [r for r in reused if r.capacity_status != "surveyed" or r.connectivity != "confirmed"]
            add("civil", "reuse-duct", "Existing duct reused", "reused", sum(r.length for r in reused), "m",
                "estimated" if uncertain else "verified",
                f"{len(uncertain)} link(s) of assumed capacity or inferred connectivity" if uncertain else "")
        # -- optical
        fats = [d for d, kind, _c, _x, _r in self._hosting if kind == "FAT" and not getattr(d, "is_relay", False)]
        fdts = [d for d, kind, _c, _x, _r in self._hosting if kind == "FDT"]
        closures = [d for d, kind, _c, _x, _r in self._hosting if kind == "CLOSURE"]
        pons = 2 if str(getattr(config.pon_architecture, "value", config.pon_architecture)) == "dual_pon" else 1
        if fdts:
            add("optical", "splitter:1x2:L1", "Splitter 1x2 (level 1, at the FDT)", "proposed", len(fdts) * pons, "ea")
        by_ratio: Dict[str, int] = {}
        for fat in fats:
            by_ratio[fat.splitter_type or "unknown"] = by_ratio.get(fat.splitter_type or "unknown", 0) + 1
        for ratio, n in sorted(by_ratio.items()):
            add("optical", f"splitter:{ratio}:L2", f"Splitter {ratio} (level 2, at the FAT)", "proposed", n, "ea")
        if closures:
            add("optical", "closure", "Dome closures", "proposed", len(closures), "ea")
        cables = list(getattr(self, "_network_cables", []))
        by_cable: Dict[str, List[float]] = {}
        for c in cables:
            ci = c.core_info or {}
            kind = (f"{ci['cable_capacity']}-core feed" if ci.get("cable_capacity") else
                    str(ci.get("cable_type") or "network"))
            by_cable.setdefault(kind, []).append(c.length)
        for kind, lengths in sorted(by_cable.items()):
            add("optical", f"cable:{kind}", f"Fibre cable, {kind}: total cable length", "proposed", sum(lengths), "m")
            add("optical", f"slack:{kind}", f"Slack allowance, {kind} ({int(SLACK_ALLOWANCE * 100)} %)", "proposed",
                sum(lengths) * SLACK_ALLOWANCE, "m", "estimated", "planning allowance for coils")
        route = sum(r.length for r in self._duct_routes if r.cables)
        if route:
            add("optical", "route", "Cable route length (ducts carrying network cables, each once)", "proposed",
                route, "m", note="route length, not cable length: several cables share a route")
        drops = list(getattr(self, "_b2c_cables", []))
        if drops:
            add("optical", "drop", "Customer drop cable length", "proposed", sum(c.length for c in drops), "m")
            add("optical", "termination", "Customer terminations (drops)", "proposed", len(drops), "ea")
        return sorted(rows, key=lambda r: (r["Section"] != "civil", r["Status"] != "proposed", r["Line_Key"]))

    def cost_quantities(self, config) -> List[tuple]:
        """What this design builds and reuses, as (item code, Decimal quantity) for costing (plan §16.3).
        Each new chamber and duct section is counted once; a crossing is priced as a crossing, not trench."""
        from ..civil.costing import to_decimal
        out: List[tuple] = []
        for s in self._structures:
            info = self._chamber_info.get(_code(s), {})
            if s.status == "existing":
                if info.get("hosted"):
                    out.append(("REUSE_CHAMBER", Decimal(1)))
                continue
            chamber_type = info.get("type")
            out.append((f"CHAMBER:{chamber_type.code if chamber_type else 'UNTYPED'}", Decimal(1)))
            out.append(("CHAMBER_INSTALL", Decimal(1)))
        for r in self._duct_routes:
            metres = to_decimal(r.length)
            if r.status == "existing":
                if r.cables:
                    out.append(("REUSE_DUCT", metres))
                continue
            out.append((f"DUCT:{r.type_code or f'{r.duct_type}-{r.duct_ways}W'}", metres))
            method = (r.installation_method or "duct").upper()
            out.append((f"CROSSING_{method}" if r.crossing else f"TRENCH_{method}", metres))
        return out

    def _cost_lines(self, config, logger) -> List[dict]:
        """The ug_costs rows: every priced or unpriced line, then TOTAL and PER_HOMEPASS (amounts as exact
        decimal strings). Rates come only from the rate card (P6-S03)."""
        from ..civil.costing import cost_design
        result = cost_design(self.cost_quantities(config), self._rates, len(self._served_fids))
        self._cost = result
        rows = [{"geometry": None, "Item": line.code, "Description": line.description, "Quantity": str(line.quantity),
                 "Unit": line.unit, "Rate": None if line.rate is None else str(line.rate),
                 "Total": None if line.total is None else str(line.total), "Currency": result.currency,
                 "Source": line.source} for line in result.lines]
        rows.append({"geometry": None, "Item": "TOTAL", "Description": "Total deployment cost (priced lines)"
                     + ("" if result.complete else ", incomplete: some rates are missing"),
                     "Quantity": None, "Unit": "", "Rate": None, "Total": str(result.total),
                     "Currency": result.currency, "Source": ""})
        per = result.per_homepass
        rows.append({"geometry": None, "Item": "PER_HOMEPASS", "Description": "Cost per served homepass",
                     "Quantity": str(result.served_homepasses), "Unit": "homepass", "Rate": None,
                     "Total": None if per is None else str(per), "Currency": result.currency, "Source": ""})
        if not self._rates.rates:
            self._run_issues.append(("warning", "COSTS_NOT_CONFIGURED",
                                     "No construction rates are set up for this tenant: the cost lines give "
                                     "quantities only.", None))
        elif result.missing:
            self._run_issues.append(("warning", "COST_RATE_MISSING",
                                     f"{len(result.missing)} cost item(s) have no rate: "
                                     f"{', '.join(result.missing[:8])}{'…' if len(result.missing) > 8 else ''}. "
                                     f"The total covers the priced lines only.", None))
        threshold = getattr(config, "ug_cost_alert_per_homepass", 0.0) or 0.0
        if per is not None and threshold > 0 and per > to_threshold(threshold):
            self._run_issues.append(("warning", "HIGH_COST_PER_HOMEPASS",
                                     f"{per} {result.currency} per served homepass is above the "
                                     f"{to_threshold(threshold)} alert ({result.served_homepasses} served).", None))
        logger.log(f"UndergroundStrategy: cost {result.total} {result.currency} "
                   f"({'complete' if result.complete else f'{len(result.missing)} item(s) unpriced'}), "
                   f"{per} per served homepass")
        return rows

    def _chamber_for(self, chamber_at, xy) -> SupportStructure:
        """The chamber at a duct section's end: the hosting one, else a proposed junction chamber there."""
        k = _key(QgsPointXY(*xy))
        found = chamber_at.get(k)
        if found is None:
            found = self._new_structure(len(self._structures), QgsPointXY(*xy))
            found.remarks = "junction chamber"
            self._structures.append(found)
            chamber_at[k] = found
        return found

    def _apply_pulling_limits(self, survey_routes, proposed_routes, config, logger) -> List[DuctRoute]:
        """Plan §12.1-12.2 (Phase 5): a proposed duct longer than the maximum section, or bending more than the
        cumulative limit between its chambers, gets intermediate proposed chambers and is split there. A
        surveyed duct is never changed: it is reported for verification instead."""
        import dataclasses
        from ..civil import PullingLimits, plan_sections, point_at, split_path
        limits = PullingLimits(config.ug_max_section_m, config.ug_significant_bend_deg,
                               config.ug_max_cumulative_bend_deg)
        out: List[DuctRoute] = []
        for route in survey_routes:
            coords = _route_coords(route)
            for code, message, at in (plan_sections(coords, limits).issues if coords else []):
                where = point_at(coords, at)
                self._run_issues.append(("warning", f"EXISTING_{code}",
                                         f"Surveyed duct {route.route_id}: {message}; it needs verification.",
                                         QgsPointXY(*where)))
            out.append(route)
        added = 0
        for route in proposed_routes:
            coords = _route_coords(route)
            plan = plan_sections(coords, limits) if coords else None
            if not plan or not plan.breaks:
                out.append(route)
                continue
            for code, message, at in plan.issues:
                if code == "EXCESSIVE_CUMULATIVE_BEND":
                    self._run_issues.append(("warning", code, f"Duct {route.route_id}: {message} (proposed).",
                                             QgsPointXY(*point_at(coords, at))))
            pieces = split_path(coords, plan.breaks)
            chambers = [route.start_structure]
            for at in plan.breaks:
                chamber = self._new_structure(len(self._structures), QgsPointXY(*point_at(coords, at)))
                chamber.remarks = "pulling chamber"
                self._structures.append(chamber)
                chambers.append(chamber)
                added += 1
            chambers.append(route.end_structure)
            for k, piece in enumerate(pieces):
                geometry = QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in piece])
                out.append(dataclasses.replace(
                    route, start_structure=chambers[k], end_structure=chambers[k + 1], geometry=geometry,
                    length=sum(math.dist(p, q) for p, q in zip(piece, piece[1:])),
                    route_id=f"{route.route_id}-{k + 1}"))
        if added:
            logger.log(f"UndergroundStrategy: {added} intermediate pulling chamber(s) proposed "
                       f"(sections <= {limits.max_section_m:g} m, bends <= {limits.max_cumulative_bend_deg:g} deg)")
        return out

    def create_extra_output_layers(self, crs, project, config) -> Dict[str, 'QgsVectorLayer']:
        logger = self._logger or PerformanceLogger()
        survey_routes = list(getattr(self, "_survey_routes", []))
        proposed = [s for s in self._structures if s.status != "existing"]
        proposed_routes: List[DuctRoute] = []
        chosen = None
        if self._corridors is not None and self._corridors.corridors:
            chosen = self._choose_network(config, survey_routes, logger)
        elif self._cable_router is not None and len(proposed) >= 2:
            # Proposed ducts join proposed chambers only; linking them into the surveyed network is plan Phase 5.
            proposed_routes = route_duct_segments_with_ledger(
                proposed, self._roads, self._cable_router, config, self._ledger, logger)
        self._duct_routes = chosen if chosen is not None else \
            self._apply_pulling_limits(survey_routes, proposed_routes, config, logger)
        handholes, manholes = [], []
        for s in self._structures:
            geom = QgsGeometry.fromPointXY(s.geometry)
            info = self._chamber_info.get(_code(s), {})
            chamber_type = info.get("type")
            common = {"Status": s.status, "Capacity": s.capacity or 0, "Route_ID": s.route_id or "",
                      "Host_Device": s.host_device or "", "Chainage": round(s.chainage, 3), "Remarks": s.remarks,
                      "Chamber_Type": chamber_type.code if chamber_type else "", "Size_Class": info.get("size") or "",
                      "Hostable": chamber_type.hostable if chamber_type else None, "Hosted": info.get("hosted", 0),
                      "Catalogue_Source": self._catalogue.source}
            if s.structure_type == "manhole":
                manholes.append({"geometry": geom, "MH_ID": _code(s), **common})
            elif s.structure_type == "handhole":
                handholes.append({"geometry": geom, "HH_ID": _code(s), "Offset": round(s.offset, 3), **common})
        ducts = [{"geometry": r.geometry, "Route_ID": r.route_id, "Start_Node": _code(r.start_structure),
                  "End_Node": _code(r.end_structure), "Length": round(r.length, 3), "Duct_Type": r.duct_type,
                  "Duct_Size": r.duct_diameter, "Number_of_Ways": r.duct_ways, "Cable_Type": "",
                  "Installation_Method": r.installation_method, "Occupied": r.occupied,
                  "Spare": r.spare_ways(), "Status": r.status, "Blocked": r.blocked, "Available": _available(r),
                  "Connectivity": r.connectivity, "Capacity_Status": r.capacity_status,
                  "Geometry_Confidence": r.geometry_confidence, "Crossing": r.crossing,
                  "Cables": ",".join(r.cables), "Design_Cables": len(r.cables),
                  **_ways(r, config.ug_spare_capacity_pct)} for r in self._duct_routes]
        costs = self._cost_lines(config, logger)            # before the issues layer: it adds cost findings
        boq = self._boq_lines(config)
        coverage = self._coverage_row()
        issues = [{"geometry": QgsGeometry.fromPointXY(pt) if pt is not None else None, "Severity": severity,
                   "Code": code, "Message": message, "Placemark": ""}
                  for severity, code, message, pt in self._run_issues]
        self._issue_rows = issues                            # record_optical adds its findings after the trace
        by_code = {_code(s): s for s in self._structures}
        hosting = []
        for device, kind, code, corridor_id, reused in self._hosting:
            chamber = by_code.get(code) if code else None
            customers = device.total_customers if kind == "FAT" else None
            hosting.append({"geometry": QgsGeometry.fromPointXY(device.snapped_geometry or device.geometry),
                            "Device": device.name, "Device_Type": kind, "Chamber": code or "",
                            "Chamber_Status": chamber.status if chamber else "", "Reused": reused,
                            "Corridor_ID": corridor_id, "Customers": customers,
                            "Spare_Ports": (_fat_ports(device) - customers) if kind == "FAT" else None,
                            "Underutilised_Reason": getattr(device, "underutilised_reason", "") or ""})
        model = getattr(self, "_survey", None)
        if model is not None:
            for severity, code, message, chamber in self._capacity_issues():
                model.issue(code, severity, message, chamber)
                (logger.error if severity == "critical" else (lambda t: logger.log(f"WARNING {t}")))(
                    f"[CIVIL {code}] {message}")
            chambers = {c.code: c for c in model.chambers.values()}
            chambers.update({c.raw_name: c for c in model.chambers.values()})
            structures = {_code(s): s for s in self._structures}
            for issue in model.issues:
                chamber = chambers.get(issue.placemark or "")
                host = structures.get(chamber.code) if chamber else None
                issues.append({"geometry": QgsGeometry.fromPointXY(host.geometry) if host else None,
                               "Severity": issue.severity, "Code": issue.code, "Message": issue.message,
                               "Placemark": issue.placemark or ""})
        else:
            # No survey: proposed chambers only; their capacity findings go to Validation Results
            for severity, code, message, _chamber in self._capacity_issues():
                logger.log(f"WARNING [CIVIL {code}] {message}")
        return {
            "ug_costs": QgsVectorLayer.from_records(costs, field_names=UG_COST_FIELDS, crs=crs,
                                                    layer_id="Underground_Costs"),
            "ug_boq": QgsVectorLayer.from_records(boq, field_names=UG_BOQ_FIELDS, crs=crs,
                                                  layer_id="Underground_BOQ"),
            "ug_coverage": QgsVectorLayer.from_records(coverage, field_names=UG_COVERAGE_FIELDS, crs=crs,
                                                       layer_id="Underground_Coverage"),
            "ug_alternatives": QgsVectorLayer.from_records(
                [{"geometry": None, **row} for row in self._alternatives], field_names=UG_ALTERNATIVE_FIELDS,
                crs=crs, layer_id="Underground_Alternatives"),
            "ug_handholes": QgsVectorLayer.from_records(handholes, field_names=UG_HANDHOLE_FIELDS, crs=crs,
                                                        layer_id="Underground_Handholes"),
            "ug_manholes": QgsVectorLayer.from_records(manholes, field_names=UG_MANHOLE_FIELDS, crs=crs,
                                                       layer_id="Underground_Manholes"),
            "ug_duct_routes": QgsVectorLayer.from_records(ducts, field_names=UG_DUCT_FIELDS, crs=crs,
                                                          layer_id="Underground_Duct_Route"),
            "ug_survey_issues": QgsVectorLayer.from_records(issues, field_names=UG_SURVEY_ISSUE_FIELDS, crs=crs,
                                                            layer_id="Underground_Survey_Issues"),
            "ug_road_widths": QgsVectorLayer.from_records(
                [{"geometry": geom, "Road_ID": rid, "Highway": w.highway, "Width_m": w.width_m,
                  "Width_Source": w.source, "Confidence": w.confidence, "Issues": "; ".join(w.issues)}
                 for rid, (geom, w) in sorted(getattr(self, "_road_widths", {}).items())],
                field_names=UG_ROAD_WIDTH_FIELDS, crs=crs, layer_id="Underground_Road_Widths"),
            "ug_corridors": QgsVectorLayer.from_records(
                [{"geometry": QgsGeometry(c.geometry), "Corridor_ID": c.corridor_id, "Kind": c.kind,
                  "Length_m": round(c.length_m, 3), "Road_IDs": ",".join(map(str, c.road_ids))}
                 for c in (getattr(self, "_corridors", None).corridors if getattr(self, "_corridors", None) else [])],
                field_names=UG_CORRIDOR_FIELDS, crs=crs, layer_id="Underground_Corridors"),
            "ug_device_hosting": QgsVectorLayer.from_records(hosting, field_names=UG_DEVICE_HOSTING_FIELDS,
                                                             crs=crs, layer_id="Underground_Device_Hosting"),
            "ug_drop_checks": QgsVectorLayer.from_records(self._drop_checks, field_names=UG_DROP_CHECK_FIELDS,
                                                          crs=crs, layer_id="Underground_Drop_Checks"),
        }

    def extend_boq(self, output_layers, config, logger) -> None:
        boq = output_layers.get("boq")
        if boq is None:
            return
        # The shared BOQ counts the distinct structures FATs/FDTs are mounted on as "total_poles"
        # (total_structures defaults to it). Underground, those structures are chambers.
        for feat in boq.getFeatures():
            poles = feat.attribute("total_poles") or 0
            if not feat.attribute("total_structures"):
                feat.setAttribute("total_structures", poles)
            feat.setAttribute("total_poles", 0)
        _build_underground_boq(boq, self._structures, self._duct_routes, config, logger)


def _route_coords(route: DuctRoute) -> List[tuple]:
    """A duct route's path as (x, y) pairs in the run's metric CRS; [] when it isn't a single line."""
    shape = getattr(route.geometry, "_geom", None)
    if shape is None or shape.is_empty:
        return []
    if shape.geom_type == "MultiLineString":
        from shapely.ops import linemerge
        shape = linemerge(shape)
    return [tuple(c[:2]) for c in shape.coords] if shape.geom_type == "LineString" else []


class _QuietLogger:
    """Swallows the log lines of alternatives that are evaluated and then put back."""

    def log(self, *_a, **_k):
        return None

    error = start_module = end_module = log


def _rank_alternatives(trials: List[dict], profile: str) -> List[int]:
    """Alternative indexes, best first, under a profile (§16.1-16.2). Feasible ones always come before the
    others. minimum_cost: total, then more reuse. maximum_reuse: more reused duct, then total. balanced: the
    smallest sum of how far an alternative is from the best total and from the most reuse, each scaled 0-1 over
    the alternatives evaluated (ties by total). The fixed alternative order breaks any remaining tie."""
    totals = [float(t["_total"]) for t in trials]
    reuse = [float(t["Reused_Duct_m"]) for t in trials]

    def spread(values, i, best_low):
        lo, hi = min(values), max(values)
        if hi - lo <= 1e-9:
            return 0.0
        return (values[i] - lo) / (hi - lo) if best_low else (hi - values[i]) / (hi - lo)

    if profile == "minimum_cost":
        key = lambda i: (not trials[i]["Feasible"], totals[i], -reuse[i], i)                # noqa: E731
    elif profile == "maximum_reuse":
        key = lambda i: (not trials[i]["Feasible"], -reuse[i], totals[i], i)                # noqa: E731
    else:
        key = lambda i: (not trials[i]["Feasible"],                                         # noqa: E731
                         round(spread(totals, i, True) + spread(reuse, i, False), 9), totals[i], i)
    return sorted(range(len(trials)), key=key)


def to_threshold(value: float) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


def _key(pt) -> tuple:
    return (round(pt.x(), 3), round(pt.y(), 3))


def _sections(edges, load, stops) -> List[tuple]:
    """Join used corridor-graph edges into duct sections: (coords, cable names, is_crossing). A section ends at
    a chamber (``stops``), where the cables carried change, at a junction of three or more used edges, and on
    either side of a crossing (a crossing is a section of its own)."""
    from collections import defaultdict
    touching = defaultdict(list)
    for eid, edge in edges.items():
        touching[edge.a].append(eid)
        touching[edge.b].append(eid)

    def label(eid):
        return (frozenset(load[eid]), edges[eid].kind == "crossing")

    def through(node, eid) -> Optional[tuple]:
        """The edge a section continues on past ``node``, or None when it ends there."""
        if node in stops or len(touching[node]) != 2:
            return None
        other = touching[node][0] if touching[node][1] == eid else touching[node][1]
        if edges[eid].kind == "crossing" or edges[other].kind == "crossing" or label(other) != label(eid):
            return None
        return other

    done = set()
    out = []
    for eid in sorted(edges):
        if eid in done:
            continue
        chain = [eid]
        done.add(eid)
        edge = edges[eid]
        # walk both ways from this edge
        left, right = edge.a, edge.b
        nodes = [left, right]
        for forward in (False, True):
            node, cur = (right, eid) if forward else (left, eid)
            while True:
                nxt = through(node, cur)
                if nxt is None or nxt in done:
                    break
                done.add(nxt)
                e = edges[nxt]
                node = e.b if e.a == node else e.a
                if forward:
                    chain.append(nxt)
                    nodes.append(node)
                else:
                    chain.insert(0, nxt)
                    nodes.insert(0, node)
                cur = nxt
        coords = []
        for start, e_id in zip(nodes, chain):
            e = edges[e_id]
            piece = e.coords if e.coords and e.coords[0] == start else list(reversed(e.coords))
            coords.extend(piece if not coords else piece[1:])
        out.append((coords, set(load[eid]), edge.kind == "crossing"))
    return out


def _code(s: SupportStructure) -> str:
    return getattr(s, "hh_id", "") or getattr(s, "mh_id", "") or f"S-{s.id + 1:04d}"


def _host_position(line, current, customers, limit):
    """Keep chamber placement local where a winding corridor makes chainage misleading."""
    chainage = line.project(current)
    preferred = line.interpolate(_minimax_position(line, chainage, customers))

    def longest_drop(point):
        return max((customer.distance(point) for customer in customers), default=0.0)

    if longest_drop(preferred) <= limit:
        return preferred

    # Customers on nearby legs of a long loop can be far apart in chainage.
    # In that case compare their local frontage projections and the original FAT anchor.
    projections = [line.interpolate(line.project(point)) for point in [current, *customers]]
    return min([preferred, *projections], key=lambda point: (longest_drop(point), point.distance(current)))


def _minimax_position(line, current: float, customers) -> float:
    """The distance along a corridor that makes the longest drop (along the corridor, then straight in) the
    shortest; ties go to the position nearest ``current``. With no customers, ``current`` itself.

    Along a line, the best position for two customers a, b balances them: t = (t_a + t_b + l_b - l_a) / 2,
    with t the position along the corridor and l the straight leg in. The optimum for all of them is one
    of those pair positions (or a customer's own), so only those are tried. On a closed corridor, the
    wrapped variants are tried too."""
    if not customers:
        return current
    total, closed = line.length, line.is_closed
    stops = [(line.project(c), c.distance(line)) for c in customers]

    def gap(a: float, b: float) -> float:
        d = abs(a - b)
        return min(d, total - d) if closed else d

    def cost(t: float) -> float:
        return max(gap(t, ti) + li for ti, li in stops)

    candidates = {current} | {ti for ti, _l in stops}
    for ta, la in stops:
        for tb, lb in stops:
            for shift in ((0.0, total) if closed else (0.0,)):
                t = (ta + tb + shift + lb - la) / 2.0
                candidates.add(t % total if closed and total else min(max(t, 0.0), total))
    return min(sorted(candidates), key=lambda t: (round(cost(t), 6), gap(t, current)))


def _fat_ports(fat) -> int:
    """Customer ports of a FAT: its splitter's output count ("1:8" -> 8), else the FAT maximum."""
    from ..config import MAX_FAT_CAPACITY
    text = str(getattr(fat, "splitter_type", "") or "")
    tail = text.rsplit(":", 1)[-1] if ":" in text else ""
    return int(tail) if tail.isdigit() else MAX_FAT_CAPACITY


def _available(r: DuctRoute):
    """Empty ways (plan §10.1): total - occupied - blocked; None when the survey's counts are impossible."""
    if r.capacity_status == "invalid":
        return None
    return max(0, r.duct_ways - r.occupied - r.blocked)


def _sequences_of(model):
    """The survey's chambers grouped by (route, side), in number order."""
    groups = {}
    for chamber in model.chambers.values():
        groups.setdefault(chamber.name.sequence, []).append(chamber)
    return [sorted(g, key=lambda c: c.name.number) for _k, g in sorted(groups.items())]


def _ways(r: DuctRoute, reserve_pct: int) -> dict:
    """Reserved and usable-for-new ways (plan §10.1, §10.3); None when the survey's counts are impossible."""
    from ..civil import duct_capacity
    if r.capacity_status == "invalid":
        return {"Reserved": None, "Usable_New": None}
    cap = duct_capacity(r.duct_ways, r.occupied, r.blocked, reserve_pct)
    return {"Reserved": cap["reserved"], "Usable_New": cap["usable_new"]}
