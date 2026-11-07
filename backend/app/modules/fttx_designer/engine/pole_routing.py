"""Aerial box-to-box routing over the snapped support-structure network."""

from __future__ import annotations

import heapq
import math
from typing import Dict, List, Optional, Sequence, Tuple

from .domain import RoadSegment, SupportStructure
from .geometry_compat import QgsGeometry, QgsPointXY
from .spatial_utils import DistanceCalculator


# Poles are commonly offset slightly from a road centreline. This tolerance
# limits which corridors they can join without requiring a separate pole-road
# assignment layer.
_MAX_ROAD_MATCH_M = 15.0
# At a junction, a pole may be associated with both roads when their
# centre-lines are nearly equally close.
_JUNCTION_ROAD_MATCH_DELTA_M = 3.0
# A device's snapped point can be fanned out around its pole for display.
_MAX_DEVICE_TO_POLE_M = 5.0
# pole_max_spacing_m triggers densification; it is not a hard span rejection.
# Allow a small tolerance so an otherwise direct hop just above the trigger
# does not take a large graph loop.
_DIRECT_SPAN_TOLERANCE_FACTOR = 1.25
# Span policy (kept explicit; see the FTTx design-consistency fix):
#   * consecutive poles on one road are joined at any length -- an existing
#     same-road span longer than pole_max_spacing_m is accepted, and the
#     proposal pass densifies planned routes to that setting;
#   * a transfer through road junctions is capped at max_junction_span_m;
#   * on every span, a turn of _CORNER_TURN_DEG or more needs a support
#     within _CORNER_SUPPORT_RADIUS_M (a pole set back from the road also
#     supports the corner where its own drop meets the road).
_CORNER_TURN_DEG = 40.0
_CORNER_SUPPORT_RADIUS_M = 12.0
# Bounded corridor search: simple paths explored per source pole.
_MAX_CORRIDOR_EXPANSIONS = 4000


def _turn_deg(before: QgsPointXY, corner: QgsPointXY, after: QgsPointXY) -> float:
    incoming = (corner.x() - before.x(), corner.y() - before.y())
    outgoing = (after.x() - corner.x(), after.y() - corner.y())
    if math.hypot(*incoming) <= 1e-12 or math.hypot(*outgoing) <= 1e-12:
        return 0.0
    return abs(math.degrees(math.atan2(
        incoming[0] * outgoing[1] - incoming[1] * outgoing[0],
        incoming[0] * outgoing[0] + incoming[1] * outgoing[1])))


def _offset_from_span(point: QgsPointXY, a: QgsPointXY, b: QgsPointXY, dist_calc: DistanceCalculator) -> float:
    dx, dy = b.x() - a.x(), b.y() - a.y()
    norm = dx * dx + dy * dy
    t = 0.0 if norm <= 1e-18 else max(0.0, min(1.0, ((point.x() - a.x()) * dx + (point.y() - a.y()) * dy) / norm))
    return dist_calc.distance_points(point, QgsPointXY(a.x() + dx * t, a.y() + dy * t))


def _device_to_device_spans(chain_points: Sequence[QgsPointXY], dist_calc: DistanceCalculator,
                            span_ok=None) -> List[int]:
    """Indexes of the chain poles the cable is strung on: always the first
    and last (the devices' own poles). An empty pole in between is skipped
    only when the straight span that replaces it passes within
    ``_CORNER_SUPPORT_RADIUS_M`` of it *and* ``span_ok(a, b)`` confirms the
    span stays in the street (never over a building). Greedy, so each span
    reaches as far along the chain as that allows."""
    if len(chain_points) <= 2:
        return list(range(len(chain_points)))
    kept = [0]
    last = len(chain_points) - 1
    while kept[-1] < last:
        anchor = kept[-1]
        reach = anchor + 1
        for candidate in range(anchor + 2, last + 1):
            if all(_offset_from_span(chain_points[k], chain_points[anchor], chain_points[candidate], dist_calc)
                   <= _CORNER_SUPPORT_RADIUS_M for k in range(anchor + 1, candidate)) and (
                    span_ok is None or span_ok(chain_points[anchor], chain_points[candidate])):
                reach = candidate
        kept.append(reach)
    return kept


def unsupported_corners(
    points: Sequence[QgsPointXY],
    supports: Sequence[Tuple[QgsPointXY, float]],
    dist_calc: DistanceCalculator,
) -> List[QgsPointXY]:
    """Corners of ``points`` turning ``_CORNER_TURN_DEG`` or more with no
    support (point, radius) close enough."""
    compact: List[QgsPointXY] = []
    for point in points:
        if not compact or dist_calc.distance_points(point, compact[-1]) > 1e-6:
            compact.append(point)
    missing = []
    for before, corner, after in zip(compact, compact[1:], compact[2:]):
        if _turn_deg(before, corner, after) < _CORNER_TURN_DEG:
            continue
        if not any(dist_calc.distance_points(support, corner) <= radius
                   for support, radius in supports):
            missing.append(corner)
    return missing


def build_pole_graph(
    structures: Sequence[SupportStructure],
    roads: Dict[int, RoadSegment],
    dist_calc: DistanceCalculator,
    topology=None,
    max_junction_span_m: float = 60.0,
    edge_paths: Optional[Dict[Tuple[int, int], List[QgsPointXY]]] = None,
    max_road_match_m: float = _MAX_ROAD_MATCH_M,
) -> Tuple[List[SupportStructure], Dict[int, Dict[int, float]]]:
    """Connect consecutive poles along each road into a weighted graph.

    A pole near an intersection may be assigned to multiple road corridors,
    joining those corridors through the shared physical support. Repaired road
    junctions from ``RoadTopologyEngine`` are also honored: the nearest
    supported poles on incident roads are joined when the physical span is
    within the configured pole spacing. Edges always represent pole-to-pole
    spans use road distance and preserve road geometry for the final route.
    """
    poles = [
        structure for structure in structures
        if structure.structure_type.lower() == "pole"
    ]
    adjacency: Dict[int, Dict[int, float]] = {index: {} for index in range(len(poles))}
    paths = edge_paths if edge_paths is not None else {}
    if len(poles) < 2 or not roads:
        return poles, adjacency

    road_members: Dict[int, List[Tuple[float, int]]] = {}
    support_radius: Dict[int, float] = {}
    for pole_index, pole in enumerate(poles):
        pole_geometry = QgsGeometry.fromPointXY(pole.geometry)
        candidates: List[Tuple[float, int, float]] = []
        for road_id, road in roads.items():
            geometry = getattr(road, "geometry", None)
            if geometry is None or geometry.isEmpty():
                continue
            distance = float(dist_calc.distance(geometry, pole_geometry))
            if distance <= max_road_match_m:
                chainage = float(geometry.lineLocatePoint(pole_geometry))
                candidates.append((distance, road_id, chainage))
        if not candidates:
            continue
        candidates.sort()
        best_distance = candidates[0][0]
        support_radius[pole_index] = max(_CORNER_SUPPORT_RADIUS_M, best_distance + 0.5)
        best_road_geometry = roads[candidates[0][1]].geometry
        for distance, road_id, chainage in candidates:
            if distance > min(max_road_match_m, best_distance + _JUNCTION_ROAD_MATCH_DELTA_M):
                break
            if road_id != candidates[0][1]:
                candidate_geometry = roads[road_id].geometry
                if not candidate_geometry.intersects(best_road_geometry):
                    continue
            road_members.setdefault(road_id, []).append((chainage, pole_index))

    def add_edge(left: int, right: int, points: Sequence[QgsPointXY]) -> None:
        compact: List[QgsPointXY] = []
        for point in points:
            if (not compact or abs(point.x() - compact[-1].x()) > 1e-8
                    or abs(point.y() - compact[-1].y()) > 1e-8):
                compact.append(point)
        if len(compact) < 2:
            return
        weight = sum(dist_calc.distance_points(a, b) for a, b in zip(compact, compact[1:]))
        if weight >= adjacency[left].get(right, float("inf")):
            return
        adjacency[left][right] = weight
        adjacency[right][left] = weight
        paths[(left, right)] = compact
        paths[(right, left)] = list(reversed(compact))

    def road_path(road_id: int, start: QgsPointXY, end: QgsPointXY) -> List[QgsPointXY]:
        geometry = roads[road_id].geometry
        parts = geometry.asMultiPolyline() if geometry.isMultipart() else [geometry.asPolyline()]
        best = None
        for part in parts:
            if len(part) < 2:
                continue
            line = QgsGeometry.fromPolylineXY(part)
            start_geom, end_geom = QgsGeometry.fromPointXY(start), QgsGeometry.fromPointXY(end)
            proximity = dist_calc.distance(line, start_geom) + dist_calc.distance(line, end_geom)
            if best is None or proximity < best[0]:
                best = (proximity, part, line)
        if best is None:
            return [start, end]
        _, part, line = best
        a = float(line.lineLocatePoint(QgsGeometry.fromPointXY(start)))
        b = float(line.lineLocatePoint(QgsGeometry.fromPointXY(end)))
        lo, hi = sorted((a, b))
        intermediate = []
        travelled = 0.0
        for p, q in zip(part, part[1:]):
            # lineLocatePoint/interpolate use CRS units, not geodesic metres.
            travelled += math.hypot(q.x() - p.x(), q.y() - p.y())
            if lo + 1e-6 < travelled < hi - 1e-6:
                intermediate.append(q)
        if a > b:
            intermediate.reverse()
        return [start, line.interpolate(a).asPoint(), *intermediate,
                line.interpolate(b).asPoint(), end]

    def road_span(road_id: int, left: int, right: int) -> List[QgsPointXY]:
        return road_path(road_id, poles[left].geometry, poles[right].geometry)

    def turns_supported(points: Sequence[QgsPointXY], support_indices) -> bool:
        """Every turn of at least ``_CORNER_TURN_DEG`` has a support pole
        within ``_CORNER_SUPPORT_RADIUS_M``. One rule for every span, so the
        same physical bend gets the same decision whether it lies inside one
        road feature or where two features meet."""
        return not unsupported_corners(
            points,
            [(poles[index].geometry, support_radius.get(index, _CORNER_SUPPORT_RADIUS_M))
             for index in support_indices],
            dist_calc)

    # Consecutive poles on one road. No span cap here (pole_max_spacing_m is
    # a densification trigger, not a hard limit; see module constants), but a
    # bend in the road between them needs support like any other corner.
    for road_id, members in road_members.items():
        members.sort(key=lambda item: item[0])
        ordered_indices: List[int] = []
        for _, pole_index in members:
            if not ordered_indices or ordered_indices[-1] != pole_index:
                ordered_indices.append(pole_index)
        for left, right in zip(ordered_indices, ordered_indices[1:]):
            if left == right:
                continue
            span = road_span(road_id, left, right)
            if turns_supported(span, (left, right)):
                add_edge(left, right, span)

    # Road joins may lie between supports. Transfer through junctions only
    # along road geometry, within the configured span limit, and with support
    # for a substantial direction change.
    if max_junction_span_m > 0:
        def supported_path(points, support_indices):
            compact = []
            for point in points:
                if not compact or dist_calc.distance_points(point, compact[-1]) > 1e-6:
                    compact.append(point)
            length = sum(dist_calc.distance_points(a, b) for a, b in zip(compact, compact[1:]))
            if length > max_junction_span_m + 1e-6:
                return False
            return turns_supported(compact, support_indices)

        # Junctions: every point where road centre-lines meet, i.e. shared
        # endpoints, T-junctions and crossings on a road's interior. The road
        # router nodes the network the same way (unary union), so the support
        # graph agrees with it about which streets connect.
        junction_roads: Dict[Tuple[float, float], set] = {
            key: set(incident) for key, incident in _road_junctions(roads).items()
        }
        # Virtual connectors are explicitly repaired road gaps, not arbitrary
        # proximity links between parallel streets or separate networks.
        # RoadTopologyEngine gives each one its own negative road id.
        links: List[Tuple[Tuple[float, float], Tuple[float, float]]] = []
        if topology is not None:
            node_points = getattr(topology, "node_points", {})
            topo_nodes = getattr(topology, "_nodes", {})
            for node_id, edges in getattr(topology, "adj", {}).items():
                for neighbor_id, road_id, _weight in edges:
                    if road_id >= 0 or node_id >= neighbor_id:
                        continue
                    left_point, right_point = node_points.get(node_id), node_points.get(neighbor_id)
                    if left_point is None or right_point is None:
                        continue
                    keys = []
                    for point, nid in ((left_point, node_id), (right_point, neighbor_id)):
                        key = (round(point.x(), 6), round(point.y(), 6))
                        junction_roads.setdefault(key, set()).update(
                            rid for rid in topo_nodes.get(nid, {}).get("edges", set()) if rid in roads)
                        keys.append(key)
                    links.append((keys[0], keys[1]))

        # Corridor graph: poles and junctions are stops along each road; a
        # road piece joins consecutive stops. Short pole-less links between
        # junctions (split ways, slip roads) are walked through, not dead ends.
        stops: Dict[int, List[Tuple[float, tuple]]] = {}
        for road_id, members in road_members.items():
            for chainage, pole_index in members:
                stops.setdefault(road_id, []).append((chainage, ("p", pole_index)))
        for key, incident in junction_roads.items():
            for road_id in incident:
                if road_id not in roads:
                    continue
                chainage = float(roads[road_id].geometry.lineLocatePoint(
                    QgsGeometry.fromPointXY(QgsPointXY(*key))))
                stops.setdefault(road_id, []).append((chainage, ("j", key)))

        def stop_point(node: tuple) -> QgsPointXY:
            return poles[node[1]].geometry if node[0] == "p" else QgsPointXY(*node[1])

        corridor: Dict[tuple, List[Tuple[tuple, List[QgsPointXY], float]]] = {}

        def link(a: tuple, b: tuple, points: List[QgsPointXY]) -> None:
            length = sum(dist_calc.distance_points(p, q) for p, q in zip(points, points[1:]))
            corridor.setdefault(a, []).append((b, points, length))
            corridor.setdefault(b, []).append((a, list(reversed(points)), length))

        for road_id, items in stops.items():
            items.sort(key=lambda item: item[0])
            for (_, a), (_, b) in zip(items, items[1:]):
                if a != b:
                    link(a, b, road_path(road_id, stop_point(a), stop_point(b)))
        for a, b in links:
            link(("j", a), ("j", b), [QgsPointXY(*a), QgsPointXY(*b)])

        # From every pole, search outward through junctions (never through
        # another pole) within the span limit; each pole reached that way is
        # joined if the turns on the path are supported. Every simple path
        # within the cap is tried (bounded), not only the shortest to each
        # node: an unsupported shortcut must not hide a longer supported
        # corridor. add_edge keeps the shortest supported one, with its
        # weight measured from the same geometry it stores.
        for source in range(len(poles)):
            start_node = ("p", source)
            if start_node not in corridor:
                continue
            expansions = 0
            stack: List[Tuple[tuple, float, Tuple[tuple, ...], Tuple[List[QgsPointXY], ...]]] = [
                (start_node, 0.0, (start_node,), ())]
            while stack and expansions < _MAX_CORRIDOR_EXPANSIONS:
                node, cost, visited, pieces = stack.pop()
                expansions += 1
                if node[0] == "p" and node != start_node:
                    if len(pieces) > 1:  # through at least one junction
                        path = [point for points in pieces for point in points]
                        if supported_path(path, (source, node[1])):
                            add_edge(source, node[1], path)
                    continue
                for neighbor, points, length in corridor.get(node, ()):
                    candidate = cost + length
                    if candidate > max_junction_span_m + 1e-6 or neighbor in visited:
                        continue
                    stack.append((neighbor, candidate, visited + (neighbor,), pieces + (points,)))

    return poles, adjacency


def _road_junctions(roads: Dict[int, RoadSegment]) -> Dict[Tuple[float, float], set]:
    """Points where two or more road centre-lines meet, with their roads."""
    from shapely.geometry import MultiPoint, Point
    from shapely.strtree import STRtree

    ids, shapes = [], []
    for road_id, road in roads.items():
        geometry = getattr(road, "geometry", None)
        if geometry is None or geometry.isEmpty():
            continue
        ids.append(road_id)
        shapes.append(geometry._geom)
    junctions: Dict[Tuple[float, float], set] = {}
    if len(shapes) < 2:
        return junctions
    tree = STRtree(shapes)
    for left, shape in enumerate(shapes):
        for right in tree.query(shape):
            right = int(right)
            if right <= left:
                continue
            meeting = shape.intersection(shapes[right])
            if meeting.is_empty:
                continue
            # Overlapping stretches meet along a line: join at its ends.
            points = []
            for part in getattr(meeting, "geoms", [meeting]):
                if isinstance(part, Point):
                    points.append(part)
                elif hasattr(part, "boundary"):
                    points.extend(getattr(part.boundary, "geoms", []))
            for point in MultiPoint(points).geoms if points else []:
                key = (round(point.x, 6), round(point.y, 6))
                junctions.setdefault(key, set()).update((ids[left], ids[right]))
    return junctions


def route_between_supports(
    poles: Sequence[SupportStructure],
    adjacency: Dict[int, Dict[int, float]],
    dist_calc: DistanceCalculator,
    start: QgsPointXY,
    end: QgsPointXY,
    start_anchor: Optional[QgsPointXY],
    end_anchor: Optional[QgsPointXY],
    start_name: Optional[str] = None,
    end_name: Optional[str] = None,
    max_direct_span_m: float = 60.0,
    edge_paths: Optional[Dict[Tuple[int, int], List[QgsPointXY]]] = None,
    diagnostic: Optional[Dict[str, object]] = None,
    span_ok=None,
) -> Optional[QgsGeometry]:
    """Return cable geometry through the shortest connected pole chain.

    Start and end are the cable attachment points; anchors identify the
    snapped supports. Pole-to-pole mode does not fall back to road routing.

    The road corridors decide *which* poles may be joined (``build_pole_graph``
    and its turn/span rules); the cable itself is strung aerially, so the
    emitted geometry hops straight from support to support: start device,
    each pole of the chain in order, end device. It never traces the road
    centre-line or drops to it between poles. ``edge_paths`` is accepted for
    call compatibility and to report spans the graph has no geometry for.
    """
    if diagnostic is not None:
        diagnostic.clear()
    if not poles:
        if diagnostic is not None:
            diagnostic["reason"] = "support graph has no poles"
        return None
    if start_anchor is None or end_anchor is None:
        if diagnostic is not None:
            missing = "start" if start_anchor is None else "end"
            if start_anchor is None and end_anchor is None:
                missing = "start and end"
            diagnostic["reason"] = f"{missing} support anchor is missing"
        return None

    def resolve(anchor: QgsPointXY, name: Optional[str], side: str) -> Optional[int]:
        named = [
            index for index, pole in enumerate(poles)
            if name and getattr(pole, "name", None) == name
        ]
        candidates = named or list(range(len(poles)))
        if not candidates:
            if diagnostic is not None:
                diagnostic["reason"] = f"{side} anchor has no candidate support pole"
            return None
        index = min(
            candidates,
            key=lambda i: dist_calc.distance_points(poles[i].geometry, anchor),
        )
        distance = dist_calc.distance_points(poles[index].geometry, anchor)
        if distance > _MAX_DEVICE_TO_POLE_M:
            if diagnostic is not None:
                diagnostic["reason"] = (
                    f"{side} anchor is {distance:.2f} m from support pole "
                    f"{name or index} (maximum {_MAX_DEVICE_TO_POLE_M:.2f} m)"
                )
            return None
        return index

    source = resolve(start_anchor, start_name, "start")
    target = resolve(end_anchor, end_name, "end")
    if source is None or target is None:
        return None

    def component_labels() -> Dict[int, int]:
        labels: Dict[int, int] = {}
        component = 0
        for seed in range(len(poles)):
            if seed in labels:
                continue
            stack = [seed]
            labels[seed] = component
            while stack:
                current = stack.pop()
                for neighbor in adjacency.get(current, {}):
                    if neighbor not in labels:
                        labels[neighbor] = component
                        stack.append(neighbor)
            component += 1
        return labels

    labels = component_labels()
    if diagnostic is not None:
        diagnostic.update({
            "start_pole": source,
            "end_pole": target,
            "start_component": labels[source],
            "end_component": labels[target],
        })

    if source == target:
        chain = [source]
    else:
        previous: Dict[int, Optional[int]] = {source: None}
        distances = {source: 0.0}
        queue: List[Tuple[float, int]] = [(0.0, source)]
        while queue:
            cost, current = heapq.heappop(queue)
            if cost != distances.get(current):
                continue
            if current == target:
                break
            for neighbor, span in adjacency.get(current, {}).items():
                candidate = cost + span
                if candidate < distances.get(neighbor, float("inf")):
                    distances[neighbor] = candidate
                    previous[neighbor] = current
                    heapq.heappush(queue, (candidate, neighbor))
        if target not in previous:
            if diagnostic is not None:
                diagnostic["reason"] = (
                    "support poles are disconnected "
                    f"(components {labels[source]} and {labels[target]})"
                )
            return None

        chain = []
        current: Optional[int] = target
        while current is not None:
            chain.append(current)
            current = previous[current]
        chain.reverse()
    if edge_paths is not None:
        for left, right in zip(chain, chain[1:]):
            if not edge_paths.get((left, right)):
                if diagnostic is not None:
                    diagnostic["reason"] = f"support span {left}->{right} has no route geometry"
                return None
    if diagnostic is not None:
        diagnostic["support_chain"] = list(chain)
    # The cable spans straight from the start device's pole to the end
    # device's pole. Empty poles in between are not vertices; a pole is kept
    # only where the straight span would otherwise leave the street, i.e. it
    # lies more than _CORNER_SUPPORT_RADIUS_M off the span (a corner).
    kept = _device_to_device_spans([poles[index].geometry for index in chain], dist_calc, span_ok)
    if diagnostic is not None:
        diagnostic["span_poles"] = [chain[i] for i in kept]
    points = [start, poles[chain[kept[0]]].geometry]
    street_spans = 0
    for left, right in zip(kept, kept[1:]):
        a, b = poles[chain[left]].geometry, poles[chain[right]].geometry
        if span_ok is not None and right == left + 1 and not span_ok(a, b):
            # Even neighbouring poles cannot be joined straight without
            # leaving the street: follow that span's street geometry.
            points.extend((edge_paths or {}).get((chain[left], chain[right]), [a, b])[1:-1])
            street_spans += 1
        points.append(b)
    points.append(end)
    if diagnostic is not None and street_spans:
        diagnostic["street_following_spans"] = street_spans

    deduped: List[QgsPointXY] = []
    for point in points:
        if (not deduped
                or abs(point.x() - deduped[-1].x()) > 1e-8
                or abs(point.y() - deduped[-1].y()) > 1e-8):
            deduped.append(point)
    if len(deduped) < 2:
        return QgsGeometry()
    return QgsGeometry.fromPolylineXY(deduped)
