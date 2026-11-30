"""The corridor graph: where underground ducts can run (underground plan §6, §11; Phase 5 slice 2).

Nodes are corridor vertices plus the points that must be on it (chambers hosting devices). Edges are:
  corridor   a piece of a corridor between two consecutive nodes (ducts run beside the road, never in it)
  crossing   a straight link across one road between two different corridors, at most ``reach`` long and
             running over the road surface: a proposed road crossing
  existing   a surveyed duct between two chambers (add_existing), with the ways it still has free for new
             cables; it costs EXISTING_COST_FACTOR of its length, so routes reuse it (plan §14, expansion),
             and a cable using it takes one way

A route minimises length plus ``crossing_penalty_m`` for each crossing it uses that no earlier route used, so
routes keep to their own side when the detour is short and share crossings once one is built (§11.2:
"consolidate multiple network cables into shared crossings", "avoid unnecessary crossings").

Pure shapely + heapq; no QGIS types.
"""
from __future__ import annotations

import heapq
import math
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

from shapely import STRtree
from shapely.geometry import LineString, Point
from shapely.ops import substring

from .corridors import CorridorNetwork

Key = Tuple[float, float]

NODE_ROUND = 3                  # node identity: millimetre-rounded coordinates
CROSSING_PENALTY_M = 60.0       # a new crossing costs this much more than the same length beside the road
CROSSING_REACH_EXTRA_M = 2.0    # a crossing may be this much longer than the widest corridor-to-corridor gap
EXISTING_COST_FACTOR = 0.2      # a metre of surveyed duct with free ways costs this much of a new one
BESIDE_EXISTING_FACTOR = 3.0    # a new duct alongside a surveyed one costs this many times its length
# Plan §11.3: road class sets how hard a crossing is. A refused class is never crossed by a new duct; the others
# multiply the new-crossing penalty. OSM classes are planning inputs, never construction authorisation.
REFUSED_CROSSING_CLASSES = frozenset({"motorway", "motorway_link"})
CROSSING_CLASS_FACTOR = {"trunk": 3.0, "trunk_link": 3.0, "primary": 2.0, "primary_link": 2.0,
                         "secondary": 1.5, "secondary_link": 1.5}
MAX_GRAPH_NODES = 250_000       # P5-S01: a corridor graph bigger than this fails the run cleanly
CROSSING_SAMPLE_M = 5.0         # crossings start from every chamber, and from other corridor points this far apart


def key(xy) -> Key:
    return (round(float(xy[0]), NODE_ROUND), round(float(xy[1]), NODE_ROUND))


@dataclass
class Edge:
    a: Key
    b: Key
    length: float
    kind: str                     # "corridor" | "crossing" | "existing"
    corridor_id: Optional[int] = None
    coords: List[Key] = field(default_factory=list)
    capacity: Optional[int] = None   # existing: ways still free for new cables
    ref: object = None               # existing: the surveyed duct this edge stands for
    beside: list = field(default_factory=list)   # corridor: the surveyed-duct edges it runs alongside
    factor: float = 1.0              # crossing: road-class multiplier on the new-crossing penalty
    road_classes: Tuple[str, ...] = ()   # crossing: the classes of the roads it crosses

    @property
    def id(self) -> Tuple[Key, Key]:
        return (self.a, self.b) if self.a <= self.b else (self.b, self.a)


@dataclass
class Route:
    nodes: List[Key]
    edges: List[Edge]

    @property
    def length(self) -> float:
        return sum(e.length for e in self.edges)

    @property
    def crossings(self) -> List[Edge]:
        """New (proposed) road crossings on this route."""
        return [e for e in self.edges if e.kind == "crossing"]

    @property
    def reused(self) -> List[Edge]:
        return [e for e in self.edges if e.kind == "existing"]

    def coords(self) -> List[Key]:
        out: List[Key] = []
        for node, edge in zip(self.nodes, self.edges):
            piece = edge.coords if edge.coords and edge.coords[0] == node else list(reversed(edge.coords))
            out.extend(piece if not out else piece[1:])
        return out or list(self.nodes)


class CorridorGraph:
    def __init__(self, network: CorridorNetwork, anchors: Iterable[Tuple[float, float]] = (),
                 reach_m: float = 30.0, crossing_penalty_m: float = CROSSING_PENALTY_M,
                 no_cross: Optional[Sequence] = None, roads: Sequence[Tuple[LineString, str]] = (),
                 refused_classes: Iterable[str] = REFUSED_CROSSING_CLASSES,
                 existing_factor: float = EXISTING_COST_FACTOR, beside_factor: float = BESIDE_EXISTING_FACTOR):
        """``no_cross``: geometries no crossing may touch (NO_CROSS places). ``roads``: (centreline, highway class)
        pairs, so a crossing knows what it crosses; a class in ``refused_classes`` is never crossed."""
        self.network = network
        self.reach_m = reach_m
        self.crossing_penalty_m = crossing_penalty_m
        self.existing_factor = existing_factor      # Phase 6 alternatives vary these three
        self.beside_factor = beside_factor
        self._roads = [(line, str(cls or "")) for line, cls in roads]
        self._road_tree = STRtree([line for line, _c in self._roads]) if self._roads else None
        self._refused = frozenset(refused_classes)
        self._node_corridor: Dict[Key, Tuple[int, float]] = {}
        self.adj: Dict[Key, List[Edge]] = {}
        self.used_crossings: Set[Tuple[Key, Key]] = set()
        self.anchor_keys: Set[Key] = set()
        self._no_cross = list(no_cross or [])
        self._build([tuple(a) for a in anchors])

    # ── construction ──────────────────────────────────────────────────────────────────────────────

    def _add(self, edge: Edge) -> None:
        if edge.a == edge.b or edge.length <= 1e-9:
            return
        self.adj.setdefault(edge.a, []).append(edge)
        self.adj.setdefault(edge.b, []).append(edge)

    def _build(self, anchors: List[Tuple[float, float]]) -> None:
        """Two passes (U54: splitting edges after the fact was most of the build time on large grids):
        1. the stops on each corridor (its vertices, its ends and the anchors), and from them the crossings,
           whose far ends become stops on the other corridor;
        2. each corridor cut once at all its stops, then the crossing edges between those nodes."""
        corridors = list(self.network.corridors)
        if not corridors:
            return
        lines = [c.geometry for c in corridors]
        tree = STRtree(lines)
        index = {c.corridor_id: i for i, c in enumerate(corridors)}
        stops: Dict[int, Set[float]] = {}
        anchored: Dict[int, Set[float]] = {c.corridor_id: set() for c in corridors}
        for c in corridors:
            line = c.geometry
            stops[c.corridor_id] = {0.0, line.length, *[line.project(Point(xy)) for xy in line.coords]}
        for xy in anchors:
            c = corridors[int(tree.nearest(Point(xy)))]
            at = c.geometry.project(Point(xy))
            stops[c.corridor_id].add(at)
            anchored[c.corridor_id].add(at)
            self.anchor_keys.add(key(c.geometry.interpolate(at).coords[0]))
        self._check_size(sum(len(v) for v in stops.values()))
        found = self._find_crossings(corridors, lines, tree, index, stops, anchored)
        self._check_size(sum(len(v) for v in stops.values()))
        self._corridor_nodes: Dict[int, List[Key]] = {}
        for c in corridors:
            line = c.geometry
            ordered = sorted(stops[c.corridor_id])
            node_at = {t: key(line.interpolate(t).coords[0]) for t in ordered}
            for t, k in node_at.items():
                self._node_corridor.setdefault(k, (c.corridor_id, t))
            nodes: List[Key] = []
            for lo, hi in zip(ordered, ordered[1:]):
                if hi - lo <= 1e-6:
                    continue
                piece = substring(line, lo, hi)
                coords = [key(xy) for xy in piece.coords]
                coords[0], coords[-1] = node_at[lo], node_at[hi]
                self._add(Edge(coords[0], coords[-1], piece.length, "corridor", c.corridor_id, coords))
                if not nodes:
                    nodes.append(coords[0])
                nodes.append(coords[-1])
            self._corridor_nodes[c.corridor_id] = nodes
        for (ca, ta), (cb, tb), factor, classes in found:
            a = key(lines[index[ca]].interpolate(ta).coords[0])
            b = key(lines[index[cb]].interpolate(tb).coords[0])
            if a != b and a in self.adj and b in self.adj:
                self._add(Edge(a, b, math.dist(a, b), "crossing", None, [a, b], factor=factor, road_classes=classes))

    def _find_crossings(self, corridors, lines, tree, index, stops, anchored) -> List[tuple]:
        """Crossings from a corridor's stops (every anchor, other stops at least CROSSING_SAMPLE_M apart) to the
        nearest point of each other corridor within reach, when the link's middle is on the road surface (it
        crosses a road, not a block), it touches no third corridor and no NO_CROSS line. The far end is added to
        the other corridor's stops."""
        import shapely
        surface = self.network.surface
        if surface.is_empty:
            return []
        shapely.prepare(surface)
        found = []
        for c in corridors:
            line = c.geometry
            sources, last = [], -math.inf
            for t in sorted(stops[c.corridor_id]):
                if t in anchored[c.corridor_id] or t - last >= CROSSING_SAMPLE_M:
                    sources.append(t)
                    last = t
            for t in sources:
                here = line.interpolate(t)
                for j in tree.query(here, predicate="dwithin", distance=self.reach_m):
                    other = corridors[int(j)]
                    if other.corridor_id == c.corridor_id:
                        continue
                    t2 = other.geometry.project(here)
                    far = other.geometry.interpolate(t2)
                    link = LineString([here, far])
                    if not 1e-6 < link.length <= self.reach_m:
                        continue
                    if not surface.contains(link.interpolate(0.5, normalized=True)):
                        continue
                    if any(link.intersects(n) for n in self._no_cross):
                        continue                       # a NO_CROSS location (§11.2)
                    if any(corridors[int(i)].corridor_id not in (c.corridor_id, other.corridor_id)
                           and lines[int(i)].intersects(link) for i in tree.query(link)):
                        continue                       # it would pass through a third corridor
                    classes = self._crossed_classes(link)
                    if set(classes) & self._refused:
                        continue                       # §11.3: a refused road class (motorway)
                    factor = max([CROSSING_CLASS_FACTOR.get(k, 1.0) for k in classes] or [1.0])
                    stops[other.corridor_id].add(t2)
                    found.append(((c.corridor_id, t), (other.corridor_id, t2), factor, classes))
        return found

    @staticmethod
    def _check_size(total: int) -> None:
        if total > MAX_GRAPH_NODES:
            from ..errors import ValidationError
            raise ValidationError(
                f"[UG_NETWORK_TOO_LARGE] The underground corridor network has {total} nodes (limit "
                f"{MAX_GRAPH_NODES}); split the design area into smaller runs.")

    def _crossed_classes(self, link: LineString) -> Tuple[str, ...]:
        if self._road_tree is None:
            return ()
        return tuple(sorted({self._roads[int(i)][1] for i in self._road_tree.query(link)
                             if self._roads[int(i)][0].intersects(link)}))

    def add_existing(self, a, b, coords: Sequence, length: float, free_ways: int, ref: object = None) -> Optional[Edge]:
        """A surveyed duct between the chambers at ``a`` and ``b`` (their graph nodes are their projections onto
        their corridors). Its drawn path keeps its own vertices between those two nodes."""
        na, nb = self.node_for(a), self.node_for(b)
        if na is None or nb is None or na == nb:
            return None
        inner = [key(xy) for xy in list(coords)[1:-1]]
        edge = Edge(na, nb, float(length), "existing", None, [na, *inner, nb], max(0, int(free_ways)), ref)
        self._add(edge)
        # While it has free ways, a new duct alongside it costs more, so cables leave the surveyed network at its
        # chambers rather than run new duct beside it to a crossing or junction. Once it is full, a new duct
        # beside it costs its plain length again.
        zone = LineString(edge.coords).buffer(1.0)
        ca, cb = self._node_corridor.get(na), self._node_corridor.get(nb)
        if ca and cb and ca[0] == cb[0]:
            # the chambers may sit metres off their corridor: the stretch of corridor between their projections
            # is what a parallel new duct would use
            from .corridors import path_along
            corridor = next(c for c in self.network.corridors if c.corridor_id == ca[0])
            ends = corridor.geometry.interpolate(ca[1]), corridor.geometry.interpolate(cb[1])
            zone = zone.union(path_along(corridor, *ends).buffer(1.0))
        for edges in self.adj.values():
            for e in edges:
                if e.kind == "corridor" and edge not in e.beside and LineString(e.coords).within(zone):
                    e.beside.append(edge)
        return edge

    # ── routing ───────────────────────────────────────────────────────────────────────────────────

    def node_for(self, xy) -> Optional[Key]:
        """The graph node at (or nearest to) a point on a corridor."""
        k = key(xy)
        if k in self.adj:
            return k
        p = Point(xy)
        return min(self.adj, key=lambda n: Point(n).distance(p)) if self.adj else None

    def cost(self, edge: Edge, existing_only: bool = False, ignore_capacity: bool = False) -> float:
        if edge.kind == "existing":
            free = ignore_capacity or (edge.capacity or 0) > 0
            return edge.length * self.existing_factor if free else math.inf
        if existing_only:
            return math.inf
        if edge.kind == "crossing" and edge.id not in self.used_crossings:
            return edge.length + self.crossing_penalty_m * edge.factor
        if any((x.capacity or 0) > 0 for x in edge.beside):
            return edge.length * self.beside_factor          # while the surveyed duct beside it has room
        return edge.length

    def route(self, a, b, consolidate: bool = True, existing_only: bool = False,
              ignore_capacity: bool = False) -> Optional[Route]:
        """Cheapest route between two points on corridors; crossings it uses become shared for later routes,
        and each surveyed duct it uses gives up one free way. ``existing_only`` (existing mode, plan §3.1)
        uses surveyed ducts and nothing else. ``ignore_capacity`` treats full surveyed ducts as usable (to tell a
        capacity shortfall from a missing path); such a route takes nothing."""
        if ignore_capacity:
            consolidate = False
        start, goal = self.node_for(a), self.node_for(b)
        if start is None or goal is None:
            return None
        if start == goal:
            return Route([start], [])
        best: Dict[Key, float] = {start: 0.0}
        back: Dict[Key, Tuple[Key, Edge]] = {}
        heap = [(0.0, start)]
        while heap:
            cost, node = heapq.heappop(heap)
            if node == goal:
                break
            if cost > best.get(node, math.inf):
                continue
            for edge in self.adj.get(node, []):
                step = self.cost(edge, existing_only, ignore_capacity)
                if step == math.inf:
                    continue
                nxt = edge.b if edge.a == node else edge.a
                c = cost + step
                if c < best.get(nxt, math.inf) - 1e-9:
                    best[nxt] = c
                    back[nxt] = (node, edge)
                    heapq.heappush(heap, (c, nxt))
        if goal not in back:
            return None
        nodes, edges = [goal], []
        while nodes[-1] != start:
            prev, edge = back[nodes[-1]]
            edges.append(edge)
            nodes.append(prev)
        nodes.reverse()
        edges.reverse()
        if consolidate:
            self.used_crossings.update(e.id for e in edges if e.kind == "crossing")
            for e in edges:
                if e.kind == "existing":
                    e.capacity = (e.capacity or 0) - 1
        return Route(nodes, edges)


def crossing_reach(widths_m: Iterable[float], setback_m: float) -> float:
    """The longest sensible crossing: across the widest road, from one corridor to the other."""
    widest = max(widths_m, default=7.0)
    return widest + 2 * setback_m + CROSSING_REACH_EXTRA_M
