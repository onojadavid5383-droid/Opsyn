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
                 no_cross: Optional[Sequence[LineString]] = None):
        self.network = network
        self.reach_m = reach_m
        self.crossing_penalty_m = crossing_penalty_m
        self.adj: Dict[Key, List[Edge]] = {}
        self._by_corridor: Dict[int, List[Edge]] = {}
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
        if edge.kind == "corridor":
            self._by_corridor.setdefault(edge.corridor_id, []).append(edge)

    def _build(self, anchors: List[Tuple[float, float]]) -> None:
        corridors = list(self.network.corridors)
        if not corridors:
            return
        tree = STRtree([c.geometry for c in corridors])
        on: Dict[int, List[float]] = {c.corridor_id: [] for c in corridors}
        for xy in anchors:
            c = corridors[int(tree.nearest(Point(xy)))]
            at = c.geometry.project(Point(xy))
            on[c.corridor_id].append(at)
            self.anchor_keys.add(key(c.geometry.interpolate(at).coords[0]))
        self._corridor_nodes: Dict[int, List[Key]] = {}
        for c in corridors:
            line = c.geometry
            stops = sorted({0.0, line.length, *[line.project(Point(xy)) for xy in line.coords], *on[c.corridor_id]})
            nodes: List[Key] = []
            for lo, hi in zip(stops, stops[1:]):
                if hi - lo <= 1e-6:
                    continue
                piece = substring(line, lo, hi)
                coords = [key(xy) for xy in piece.coords]
                self._add(Edge(coords[0], coords[-1], piece.length, "corridor", c.corridor_id, coords))
                if not nodes:
                    nodes.append(coords[0])
                nodes.append(coords[-1])
            self._corridor_nodes[c.corridor_id] = nodes
        self._build_crossings(corridors)

    def _build_crossings(self, corridors) -> None:
        """A crossing from each node to the nearest point of every other corridor within reach, when the link
        runs over the road surface (so it really crosses a road, not a block) and touches no third corridor."""
        surface = self.network.surface
        lines = [c.geometry for c in corridors]
        tree = STRtree(lines)
        for c in corridors:
            for node in self._corridor_nodes.get(c.corridor_id, []):
                here = Point(node)
                for j in tree.query(here, predicate="dwithin", distance=self.reach_m):
                    other = corridors[int(j)]
                    if other.corridor_id == c.corridor_id:
                        continue
                    at = other.geometry.project(here)
                    far = key(other.geometry.interpolate(at).coords[0])
                    link = LineString([node, far])
                    if link.length > self.reach_m or link.length < 1e-6:
                        continue
                    if surface.is_empty or link.intersection(surface).length < 0.5 * link.length:
                        continue
                    if any(link.intersects(n) for n in self._no_cross):
                        continue                       # a NO_CROSS location (§11.2)
                    if any(corridors[int(i)].corridor_id not in (c.corridor_id, other.corridor_id)
                           and lines[int(i)].intersects(link) for i in tree.query(link)):
                        continue                       # it would pass through a third corridor
                    self._split_at(other.corridor_id, far)
                    self._add(Edge(node, far, link.length, "crossing", None, [node, far]))

    def _split_at(self, corridor_id: int, point: Key) -> None:
        """Make ``point`` (on a corridor) a node, splitting the corridor edge it lies on."""
        if point in self.adj:
            return
        p = Point(point)
        best = None
        for edge in self._by_corridor.get(corridor_id, []):
            d = LineString(edge.coords).distance(p)
            if d < 1e-3 and (best is None or d < best[0]):
                best = (d, edge)
        if best is None:
            return
        edge = best[1]
        line = LineString(edge.coords)
        at = line.project(p)
        first, second = substring(line, 0, at), substring(line, at, line.length)
        for e in (edge.a, edge.b):
            self.adj[e] = [x for x in self.adj[e] if x is not edge]
        self._by_corridor[corridor_id] = [x for x in self._by_corridor[corridor_id] if x is not edge]
        c1 = [key(xy) for xy in first.coords]
        c2 = [key(xy) for xy in second.coords]
        c1[-1] = point
        c2[0] = point
        self._add(Edge(edge.a, point, first.length, "corridor", corridor_id, c1))
        self._add(Edge(point, edge.b, second.length, "corridor", corridor_id, c2))

    def add_existing(self, a, b, coords: Sequence, length: float, free_ways: int, ref: object = None) -> Optional[Edge]:
        """A surveyed duct between the chambers at ``a`` and ``b`` (their graph nodes are their projections onto
        their corridors). Its drawn path keeps its own vertices between those two nodes."""
        na, nb = self.node_for(a), self.node_for(b)
        if na is None or nb is None or na == nb:
            return None
        inner = [key(xy) for xy in list(coords)[1:-1]]
        edge = Edge(na, nb, float(length), "existing", None, [na, *inner, nb], max(0, int(free_ways)), ref)
        self._add(edge)
        return edge

    # ── routing ───────────────────────────────────────────────────────────────────────────────────

    def node_for(self, xy) -> Optional[Key]:
        """The graph node at (or nearest to) a point on a corridor."""
        k = key(xy)
        if k in self.adj:
            return k
        p = Point(xy)
        return min(self.adj, key=lambda n: Point(n).distance(p)) if self.adj else None

    def cost(self, edge: Edge, existing_only: bool = False) -> float:
        if edge.kind == "existing":
            return edge.length * EXISTING_COST_FACTOR if (edge.capacity or 0) > 0 else math.inf
        if existing_only:
            return math.inf
        if edge.kind == "crossing" and edge.id not in self.used_crossings:
            return edge.length + self.crossing_penalty_m
        return edge.length

    def route(self, a, b, consolidate: bool = True, existing_only: bool = False) -> Optional[Route]:
        """Cheapest route between two points on corridors; crossings it uses become shared for later routes,
        and each surveyed duct it uses gives up one free way. ``existing_only`` (existing mode, plan §3.1)
        uses surveyed ducts and nothing else."""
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
                step = self.cost(edge, existing_only)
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
