"""Cable pulling limits and duct sizing (underground plan §10.2, §12.1-12.2; Phase 5).

Pure functions on plain coordinates: no QGIS types, no run state.

plan_sections   where a duct path needs intermediate pulling chambers: no section longer than the maximum
                straight section, and no section whose bends add up to more than the cumulative limit
bends           the significant bends of a path (a corner drawn as several short segments is one bend)
size_duct       the smallest catalogue duct whose usable ways (after the reserve) carry the cables
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Iterable, List, Optional, Sequence, Tuple

from .catalogue import DuctType, reserved_ways

Coord = Tuple[float, float]

BEND_WINDOW_M = 10.0      # deflections this close together are one bend (a rounded corner is several segments)


@dataclass(frozen=True)
class PullingLimits:
    """Plan §12.1 planning defaults; a manufacturer's or site's stricter limits override them."""
    max_section_m: float = 150.0
    significant_bend_deg: float = 45.0
    max_cumulative_bend_deg: float = 180.0


@dataclass
class SectionPlan:
    breaks: List[float] = field(default_factory=list)       # distances along the path for new chambers
    issues: List[Tuple[str, str, float]] = field(default_factory=list)   # (code, message, distance)
    bends: List[Tuple[float, float]] = field(default_factory=list)       # (distance, degrees)


def _deflection(a: Coord, b: Coord, c: Coord) -> float:
    """Change of direction at b, in degrees (0 = straight on)."""
    h1 = math.atan2(b[1] - a[1], b[0] - a[0])
    h2 = math.atan2(c[1] - b[1], c[0] - b[0])
    turn = abs(math.degrees(h2 - h1)) % 360.0
    return 360.0 - turn if turn > 180.0 else turn


def _clean(coords: Sequence[Coord]) -> List[Coord]:
    out: List[Coord] = []
    for c in coords:
        c = (float(c[0]), float(c[1]))
        if not out or math.dist(out[-1], c) > 1e-6:
            out.append(c)
    return out


def bends(coords: Sequence[Coord], window_m: float = BEND_WINDOW_M) -> List[Tuple[float, float]]:
    """(distance along, total deflection in degrees) for each bend. Vertices whose deflections lie within
    ``window_m`` of each other are added up into one bend, placed at the vertex with the largest share."""
    pts = _clean(coords)
    if len(pts) < 3:
        return []
    along = [0.0]
    for p, q in zip(pts, pts[1:]):
        along.append(along[-1] + math.dist(p, q))
    turns = [(along[i], _deflection(pts[i - 1], pts[i], pts[i + 1])) for i in range(1, len(pts) - 1)]
    turns = [t for t in turns if t[1] > 1e-6]
    out: List[Tuple[float, float]] = []
    group: List[Tuple[float, float]] = []
    for t in turns:
        if group and t[0] - group[-1][0] > window_m:
            out.append((max(group, key=lambda g: g[1])[0], sum(g[1] for g in group)))
            group = []
        group.append(t)
    if group:
        out.append((max(group, key=lambda g: g[1])[0], sum(g[1] for g in group)))
    return out


def plan_sections(coords: Sequence[Coord], limits: PullingLimits = PullingLimits()) -> SectionPlan:
    """Intermediate chamber positions for one duct path between two chambers (plan §12.1).

    1. Bends: walking from the start, a bend that would take the section's cumulative bend over the limit
       gets a chamber at the bend (EXCESSIVE_CUMULATIVE_BEND); that bend then belongs to neither section.
    2. Length: a section longer than the maximum gets the fewest evenly spaced chambers that bring every
       piece within it (SECTION_TOO_LONG).
    """
    pts = _clean(coords)
    plan = SectionPlan()
    if len(pts) < 2:
        return plan
    total = sum(math.dist(p, q) for p, q in zip(pts, pts[1:]))
    plan.bends = bends(pts)
    cut: List[float] = []
    running = 0.0
    for at, degrees in plan.bends:
        if running + degrees > limits.max_cumulative_bend_deg + 1e-9:
            plan.issues.append(("EXCESSIVE_CUMULATIVE_BEND",
                                f"bends add up to {running + degrees:.0f} deg between pulling chambers (limit "
                                f"{limits.max_cumulative_bend_deg:.0f} deg); a chamber is needed at {at:.1f} m",
                                at))
            cut.append(at)
            running = 0.0
            continue
        running += degrees
    stops = [0.0] + sorted(cut) + [total]
    breaks = list(cut)
    for lo, hi in zip(stops, stops[1:]):
        length = hi - lo
        if length > limits.max_section_m + 1e-9:
            pieces = math.ceil(length / limits.max_section_m - 1e-9)
            extra = [lo + length * k / pieces for k in range(1, pieces)]
            breaks.extend(extra)
            plan.issues.append(("SECTION_TOO_LONG",
                                f"a {length:.1f} m section is over the {limits.max_section_m:.0f} m maximum; "
                                f"{len(extra)} intermediate chamber(s) needed", lo))
    plan.breaks = sorted(b for b in breaks if 1e-6 < b < total - 1e-6)
    return plan


def point_at(coords: Sequence[Coord], distance: float) -> Coord:
    """The point ``distance`` metres along the path."""
    pts = _clean(coords)
    walked = 0.0
    for p, q in zip(pts, pts[1:]):
        step = math.dist(p, q)
        if walked + step >= distance:
            f = (distance - walked) / step if step else 0.0
            return (p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f)
        walked += step
    return pts[-1]


def split_path(coords: Sequence[Coord], breaks: Iterable[float]) -> List[List[Coord]]:
    """The path cut at each distance in ``breaks`` (ascending), each piece with its own end points."""
    pts = _clean(coords)
    cuts = sorted(breaks)
    pieces: List[List[Coord]] = []
    current = [pts[0]]
    walked = 0.0
    k = 0
    for p, q in zip(pts, pts[1:]):
        step = math.dist(p, q)
        while k < len(cuts) and cuts[k] <= walked + step + 1e-9:
            f = (cuts[k] - walked) / step if step else 0.0
            here = (p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f)
            current.append(here)
            pieces.append(_clean(current))
            current = [here]
            k += 1
        current.append(q)
        walked += step
    pieces.append(_clean(current))
    return [piece for piece in pieces if len(piece) >= 2]


def size_duct(cables: int, ducts: Sequence[DuctType], reserve_pct: int = 25) -> Optional[DuctType]:
    """Plan §10.2-10.3: the duct with the fewest ways whose usable ways (total minus the reserve, rounded up)
    carry ``cables``; None when no catalogue duct does. Ties go to the smaller outside diameter."""
    if cables < 0:
        raise ValueError("cables must not be negative")
    fits = [d for d in ducts if d.ways - reserved_ways(d.ways, reserve_pct) >= cables]
    return min(fits, key=lambda d: (d.ways, d.external_diameter_mm, d.code)) if fits else None
