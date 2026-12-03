from pathlib import Path

def edit(path, changes):
    path = Path(path)
    raw = path.read_bytes()
    nl = "\r\n" if b"\r\n" in raw else "\n"
    source = raw.decode("utf8").replace("\r\n", "\n")
    for old, new in changes:
        assert source.count(old) == 1, (path,old)
        source = source.replace(old,new)
    path.write_bytes(source.replace("\n",nl).encode("utf8"))

root = "backend/app/modules/fttx_designer/engine/"
edit(root+"roads/corridor_graph.py", [
    ("ignore_capacity: bool = False) -> Optional[Route]:",
     "ignore_capacity: bool = False, *, shortest: bool = False) -> Optional[Route]:"),
    ("capacity shortfall from a missing path); such a route takes nothing.",
     "capacity shortfall from a missing path); such a route takes nothing.\n        With ``shortest``, minimize physical length among the usable edges."),
    ("c = cost + step", "c = cost + (edge.length if shortest else step)"),
    ("""        if consolidate:
            self.used_crossings.update(e.id for e in edges if e.kind == "crossing")
            for e in edges:
                if e.kind == "existing":
                    e.capacity = (e.capacity or 0) - 1
        return Route(nodes, edges)""",
     """        route = Route(nodes, edges)
        if consolidate:
            self.reserve(route)
        return route

    def reserve(self, route: Route) -> None:
        self.used_crossings.update(e.id for e in route.edges if e.kind == "crossing")
        for edge in route.edges:
            if edge.kind == "existing":
                edge.capacity = (edge.capacity or 0) - 1"""),
])
edit(root+"strategies/underground.py", [
    ('        from ..civil import duct_capacity, size_duct',
     '        from .. import runtime_config as rc\n        from ..civil import duct_capacity, size_duct'),
    ('''            route = graph.route((a.x(), a.y()), (b.x(), b.y()), existing_only=(mode == "existing"))
            if route is None:''',
     '''            start, end = (a.x(), a.y()), (b.x(), b.y())
            route = graph.route(start, end, consolidate=False, existing_only=(mode == "existing"))
            if mode == "greenfield" and route is not None and cable.name.startswith("B2B_"):
                # Check an unweighted route before consuming capacity or consolidating crossings.
                if _duct_cable_length(start, end, route) > rc.MAX_BOX_TO_BOX_DISTANCE:
                    shortest = graph.route(start, end, consolidate=False, shortest=True)
                    if shortest and _duct_cable_length(start, end, shortest) < _duct_cable_length(start, end, route):
                        route = shortest
            if route is None:'''),
    ('''            self._cable_ducts.append((cable.name, route.length, len(route.crossings)))''',
     '''            graph.reserve(route)
            self._cable_ducts.append((cable.name, route.length, len(route.crossings)))'''),
    ('''        from .. import runtime_config as rc
        coords = [(a.x(), a.y())] + list(route.coords()) + [(b.x(), b.y())]''',
     '''        from .. import runtime_config as rc
        from ..config import B2B_EXCESS_COST_PER_M
        coords = [(a.x(), a.y())] + list(route.coords()) + [(b.x(), b.y())]'''),
    ('''        flagged = bool((cable.core_info or {}).get("length_exception"))
        if cable.name.startswith("B2B_") and cable.length > limit and not flagged:''',
     '''        if not cable.name.startswith("B2B_"):
            return
        info = cable.core_info or {}
        excess = max(0.0, cable.length - limit)
        info["length_limit_m"] = limit
        info["length_excess_m"] = round(excess, 2)
        info["length_exception"] = bool(info.get("length_exception")) and excess > 0
        info["exception_cost_estimate"] = round(excess * B2B_EXCESS_COST_PER_M, 2) if info["length_exception"] else 0.0
        cable.core_info = info
        if excess > 0:'''),
    ('''[(c, c.geometry, c.length) for c in getattr(self, "_network_cables", [])]''',
     '''[(c, c.geometry, c.length, dict(c.core_info or {})) for c in getattr(self, "_network_cables", [])]'''),
    ('''        for cable, geometry, length in snap["cables"]:
            cable.geometry, cable.length = geometry, length''',
     '''        for cable, geometry, length, core_info in snap["cables"]:
            cable.geometry, cable.length, cable.core_info = geometry, length, dict(core_info)'''),
    ('''def _code(s: SupportStructure) -> str:''',
     '''def _duct_cable_length(start, end, route) -> float:
    coords = [start, *route.coords(), end]
    return sum(math.dist(a, b) for a, b in zip(coords, coords[1:]))


def _code(s: SupportStructure) -> str:'''),
])
