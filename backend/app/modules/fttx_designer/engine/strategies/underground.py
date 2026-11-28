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
        ("Marker Tape",             int(total_duct_m / 50) + 1,       "no."),
        ("Duct Couplers",           n_segments,                        "no."),
        ("End Caps",                n_structures * config.ug_duct_ways,"no."),
    ]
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
                  "Connectivity", "Capacity_Status", "Geometry_Confidence", "Crossing", "Reserved", "Usable_New"]
UG_SURVEY_ISSUE_FIELDS = ["Severity", "Code", "Message", "Placemark"]
UG_ROAD_WIDTH_FIELDS = ["Road_ID", "Highway", "Width_m", "Width_Source", "Confidence", "Issues"]
UG_CORRIDOR_FIELDS = ["Corridor_ID", "Kind", "Length_m", "Road_IDs"]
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

    def load_structures(self, layers, roads, dist_calc, config, logger) -> List[SupportStructure]:
        """Surveyed chambers (existing, at their surveyed positions) plus proposed ones.

        Strict routing mode uses the survey only. Otherwise proposed chambers from the road topology are
        added, except within the dedup distance of a surveyed one: a surveyed chamber is never moved or
        duplicated (plan §17.2).
        """
        self._roads, self._dist_calc, self._logger = roads, dist_calc, logger
        self._road_widths = self._measure_roads(layers.get('road'), config, logger)
        self._corridors = self._build_corridors(config, logger)
        existing = self._load_survey(layers.get('survey'), config, logger)
        self._structures = list(existing)
        if not (existing and config.ug_routing_mode == "strict"):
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

    def _load_survey(self, survey_layer, config, logger) -> List[SupportStructure]:
        """Chambers and links from the run's survey layer (plan Phase 1)."""
        self._survey = None
        self._survey_routes = []
        if survey_layer is None or survey_layer.featureCount() == 0:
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
        if self._config.ug_routing_mode == "strict" and getattr(self, "_survey", None) is not None:
            logger.log("UndergroundStrategy.augment_structures: strict mode, survey only: nothing added")
            return
        dedup = TOPOLOGY_SNAP_TOLERANCE * 3
        added = 0
        points = [s.geometry for s in self._structures]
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

    def record_devices(self, fdts, fats, closures) -> None:
        """Count the FDTs, FATs and closures each chamber hosts (devices snapped onto it)."""
        by_point = {}
        for s in self._structures:
            by_point[(round(s.geometry.x(), 2), round(s.geometry.y(), 2))] = _code(s)
        for device in list(fdts) + list(fats) + list(closures):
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

    def create_extra_output_layers(self, crs, project, config) -> Dict[str, 'QgsVectorLayer']:
        logger = self._logger or PerformanceLogger()
        survey_routes = list(getattr(self, "_survey_routes", []))
        proposed = [s for s in self._structures if s.status != "existing"]
        proposed_routes: List[DuctRoute] = []
        if self._cable_router is not None and len(proposed) >= 2:
            # Proposed ducts join proposed chambers only; linking them into the surveyed network is plan Phase 5.
            proposed_routes = route_duct_segments_with_ledger(
                proposed, self._roads, self._cable_router, config, self._ledger, logger)
        self._duct_routes = survey_routes + proposed_routes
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
                  **_ways(r, config.ug_spare_capacity_pct)} for r in self._duct_routes]
        issues = []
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


def _code(s: SupportStructure) -> str:
    return getattr(s, "hh_id", "") or getattr(s, "mh_id", "") or f"S-{s.id + 1:04d}"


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
