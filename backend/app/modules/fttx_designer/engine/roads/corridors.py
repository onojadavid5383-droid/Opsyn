"""Underground routing corridors beside the roads (plan §6.2-§6.4; Phase 2).

Corridor lines are where the ground stops being road and becomes road edge +
setback. They are the boundary of the union of every road buffered by
``width/2 + setback``, in the run's metric CRS. By construction a corridor
line lies at least ``width/2 + setback`` from every road, so it never enters
a road surface. Going round a corner on one side of a street stays on that
side, and an intersection never joins opposite sides (§6.3).

Then three clean-ups, recorded as decisions in
docs/plans/underground_handover.md (Phase 2):

1. **Closing** (expand by ``min_strip_m/2``, shrink back). A gap between
   buffers narrower than ``min_strip_m`` closes up, so a narrow median between
   two carriageways (F09) or a sliver between near-parallel roads carries no
   corridor.
2. **Small enclosed areas** (``< min_area_m2``), such as a roundabout's
   central island (F08), carry no corridor.
3. **Dead ends cut the corridor.** At a road end that touches no other road,
   the buffer wraps round the tip and would join the two sides of the road.
   The ring is cut there, so each side is its own corridor. This includes
   roads that simply end at the edge of the uploaded data (F01). Being
   conservative is the point: two sides are only one corridor when
   geography makes them one.

Each remaining connected piece is one corridor, with a stable ID (sorted by
its centroid) and the roads it runs beside.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Sequence, Tuple

from shapely.geometry import LineString, MultiLineString, Point, Polygon
from shapely import STRtree
from shapely.geometry.base import BaseGeometry
from shapely.ops import linemerge, substring, unary_union

QUAD_SEGS = 8
DEAD_END_TOUCH_M = 0.5        # an end within this of another road is a junction, not a dead end
DEAD_END_CUT_FACTOR = 1.05    # cut radius = offset x this
BESIDE_TOLERANCE_M = 0.1      # a corridor is "beside" a road within its offset + this ...
BESIDE_MIN_LENGTH_M = 5.0     # ... for more than this length
ISLAND_MAX_AREA_M2 = 5000.0
ISLAND_MIN_CIRCULARITY = 0.9


@dataclass
class Corridor:
    corridor_id: int
    geometry: LineString
    kind: str                         # "block" (round an enclosed block) | "open" (a road's outer side)
    road_ids: Tuple[int, ...] = ()

    @property
    def length_m(self) -> float:
        return self.geometry.length


@dataclass
class CorridorNetwork:
    corridors: List[Corridor] = field(default_factory=list)
    surface: BaseGeometry = field(default_factory=Polygon)   # road surfaces (width/2), the exclusion area
    excluded_areas: List[Polygon] = field(default_factory=list)

    def nearest(self, point: Point) -> Tuple[Corridor, float]:
        best = min(self.corridors, key=lambda c: c.geometry.distance(point))
        return best, best.geometry.distance(point)


def build_corridors(roads: Sequence[Tuple[int, LineString, float]], setback_m: float,
                    min_strip_m: float = 5.0, min_area_m2: float = 400.0) -> CorridorNetwork:
    """``roads``: (road id, metric LineString, width in metres)."""
    roads = [(rid, line, width) for rid, line, width in roads if line is not None and not line.is_empty]
    if not roads:
        return CorridorNetwork()
    surface = unary_union([line.buffer(width / 2.0, quad_segs=QUAD_SEGS) for _rid, line, width in roads])
    offsets = {rid: width / 2.0 + setback_m for rid, _line, width in roads}
    outer = unary_union([line.buffer(offsets[rid], quad_segs=QUAD_SEGS) for rid, line, _w in roads])
    if min_strip_m > 0:
        outer = outer.buffer(min_strip_m / 2.0, quad_segs=QUAD_SEGS).buffer(-min_strip_m / 2.0, quad_segs=QUAD_SEGS)

    index = _RoadIndex(roads, offsets)
    pieces: List[Tuple[LineString, str]] = []
    excluded: List[Polygon] = []
    for poly in _polygons(outer):
        pieces.append((LineString(poly.exterior.coords), "open"))
        for hole in poly.interiors:
            area, ring = Polygon(hole), LineString(hole.coords)
            if area.area < min_area_m2 or _island(ring, index):
                excluded.append(area)
            else:
                pieces.append((ring, "block"))

    cutters = [Point(end).buffer(offsets[rid] * DEAD_END_CUT_FACTOR, quad_segs=QUAD_SEGS)
               for rid, line, _w in roads for end in (line.coords[0], line.coords[-1])
               if _is_dead_end(Point(end), rid, index)]
    cut = unary_union(cutters) if cutters else None

    lines: List[Tuple[LineString, str]] = []
    for ring, kind in pieces:
        if cut is None or not ring.intersects(cut):
            lines.append((ring, kind))
            continue
        rest = ring.difference(cut)
        for part in _lines(_join_ring_seam(rest, ring)):
            # Slivers left between neighbouring cuts (e.g. where two carriageway ends meet) are too short to route along
            if part.length >= max(2 * min_strip_m, 1.0):
                lines.append((part, "open"))

    lines.sort(key=lambda lk: (round(lk[0].centroid.x, 3), round(lk[0].centroid.y, 3), round(lk[0].length, 3)))
    corridors = []
    for number, (line, kind) in enumerate(lines, start=1):
        corridors.append(Corridor(number, line, kind, _beside(line, index)))
    return CorridorNetwork(corridors, surface, excluded)


class _RoadIndex:
    """Roads in a spatial index, so the per-corridor and per-end checks stay near-linear on large networks."""

    def __init__(self, roads, offsets):
        self.roads, self.offsets = roads, offsets
        self.tree = STRtree([line for _rid, line, _w in roads])
        self.reach = max(offsets.values()) + BESIDE_TOLERANCE_M

    def near(self, geom, distance):
        return [self.roads[i] for i in self.tree.query(geom, predicate="dwithin", distance=distance)]


def _beside(line: LineString, index: "_RoadIndex") -> Tuple[int, ...]:
    """Roads this corridor actually runs along (more than 5 m within its offset), not ones it merely passes."""
    return tuple(sorted({rid for rid, road, _w in index.near(line, index.reach)
                         if line.intersection(road.buffer(index.offsets[rid] + BESIDE_TOLERANCE_M,
                                                          quad_segs=QUAD_SEGS)).length > BESIDE_MIN_LENGTH_M}))


def _island(ring: LineString, index: "_RoadIndex") -> bool:
    """A roundabout's central island (F08): an enclosed area whose bordering roads join into one closed loop
    (one closed way, or a roundabout split into several), near-circular (4*pi*A/P^2 >= ISLAND_MIN_CIRCULARITY;
    a square block is 0.785) and smaller than ISLAND_MAX_AREA_M2."""
    area = Polygon(ring.coords)
    if area.area >= ISLAND_MAX_AREA_M2 or 4 * math.pi * area.area / (ring.length ** 2) < ISLAND_MIN_CIRCULARITY:
        return False
    beside = set(_beside(ring, index))
    joined = unary_union([line for rid, line, _w in index.roads if rid in beside])
    merged = joined if joined.geom_type == "LineString" else linemerge(joined)   # linemerge refuses a single line
    return merged.geom_type == "LineString" and Point(merged.coords[0]).distance(Point(merged.coords[-1])) < 0.5


def _polygons(geom: BaseGeometry) -> List[Polygon]:
    if geom.is_empty:
        return []
    return [geom] if geom.geom_type == "Polygon" else [g for g in geom.geoms if g.geom_type == "Polygon"]


def _lines(geom: BaseGeometry) -> List[LineString]:
    if geom.is_empty:
        return []
    if geom.geom_type == "LineString":
        return [geom]
    return [g for g in getattr(geom, "geoms", []) if g.geom_type == "LineString"]


def _join_ring_seam(rest: BaseGeometry, ring: LineString) -> BaseGeometry:
    """A closed ring cut elsewhere still has its arbitrary start/end seam: rejoin the two pieces that meet there."""
    parts = _lines(rest)
    if len(parts) < 2 or not ring.is_closed:
        return rest
    merged = linemerge(MultiLineString(parts))
    return merged


def _is_dead_end(end: Point, rid: int, index: "_RoadIndex") -> bool:
    return all(other == rid for other, _line, _w in index.near(end, DEAD_END_TOUCH_M))


def path_along(corridor: Corridor, a: Point, b: Point) -> LineString:
    """The corridor between the points nearest ``a`` and ``b``; the shorter way round on a closed ring."""
    line = corridor.geometry
    da, db = line.project(a), line.project(b)
    if not line.is_closed:
        return substring(line, min(da, db), max(da, db))
    total = line.length
    lo, hi = sorted((da, db))
    direct = hi - lo
    if direct <= total - direct:
        return substring(line, lo, hi)
    tail, head = substring(line, hi, total), substring(line, 0, lo)
    return LineString(list(tail.coords) + list(head.coords)[1:])


def corridor_index(network: CorridorNetwork) -> Dict[int, Corridor]:
    return {c.corridor_id: c for c in network.corridors}
