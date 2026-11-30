"""Turn surveyed chamber points into candidate duct segments (plan §7, Phase 1).

Decisions (docs/plans/underground_handover.md, Phase 0.5 → Phase 1):

D1  Consecutive chambers of one sequence (same route and side, sorted by
    number) are linked as INFERRED segments. Across a missing number the link
    is still made, with a MISSING_SEQUENCE warning. A chamber is never
    created for the missing number.
D2  Ways for a segment: an explicit ``CONNECT``/``CROSS`` value, else the
    ``NEXT_WAYS`` in force (set at a chamber, inherited downstream until
    changed), else the sequence's ``WAYS``, else the config default. The
    config default is marked ``capacity_status="assumed"`` (§7.3): an
    assumption, never surveyed capacity.

Other rules:
- ``BREAK`` on a chamber: no link to the next one.
- ``END``: no link onward; later chambers in the sequence are flagged.
- ``CONFIRMED``: the outgoing link is physically confirmed.
- ``UNKNOWN``: its capacity is unknown.
- ``OCCUPIED``/``BLOCKED`` apply to the chamber's outgoing link, or to the
  named one (``OCCUPIED=HH-R01-L-005:1``).
- Available ways = total - occupied - blocked (§10.1). An impossible count is
  critical and is never stored as negative availability.
- Route identifiers keep sequences apart (§5.2). Nothing links two sequences
  except an explicit ``CONNECT``/``CROSS``, and only to a chamber in the same
  survey file (one run, one tenant: M13).
- Geometry is the straight line between the two surveyed points
  (``geometry_confidence="straight_line"``). Corridor-following geometry is
  plan Phase 2. Lengths are geodesic metres.
- Surveyed coordinates and everything physical are copied as surveyed, never
  changed (§17.2).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from pyproj import Geod

from .kml_reader import Placemark, SurveyRead
from .naming import ChamberName, Keywords, looks_like_chamber, parse_chamber_name, parse_keywords

EXCESSIVE_SEPARATION_M = 150.0
_GEOD = Geod(ellps="WGS84")


@dataclass
class SurveyChamber:
    code: str
    name: ChamberName
    raw_name: str
    lon: float
    lat: float
    keywords: Keywords
    placemark: int


@dataclass
class SurveyPoint:
    """A placemark that isn't a chamber (homepass, equipment, obstruction): kept for later phases."""
    name: str
    lon: float
    lat: float
    keywords: Keywords
    placemark: int


@dataclass
class SurveySegment:
    start: str
    end: str
    total_ways: int
    occupied: int
    blocked: int
    connectivity: str            # "confirmed" | "inferred"
    capacity_status: str         # "surveyed" | "assumed" | "unknown" | "invalid"
    crossing: bool
    source: str                  # "sequence" | "connect" | "cross"
    length_m: float
    geometry_confidence: str = "straight_line"

    @property
    def available(self) -> Optional[int]:
        if self.capacity_status == "invalid":
            return None
        return max(0, self.total_ways - self.occupied - self.blocked)


@dataclass
class SurveyIssue:
    code: str
    severity: str                # "critical" | "warning" | "info"
    message: str
    placemark: Optional[str] = None


@dataclass
class SurveyModel:
    chambers: Dict[str, SurveyChamber] = field(default_factory=dict)
    points: List[SurveyPoint] = field(default_factory=list)
    segments: List[SurveySegment] = field(default_factory=list)
    issues: List[SurveyIssue] = field(default_factory=list)

    def issue(self, code, severity, message, placemark=None):
        self.issues.append(SurveyIssue(code, severity, message, placemark))


def build_survey_model(read: SurveyRead, default_ways: int = 4) -> SurveyModel:
    model = SurveyModel()
    for item in read.issues:
        model.issue(item.code, item.severity, item.message, item.placemark)
    _classify(read.placemarks, model)
    for sequence in _sequences(model):
        _link_sequence(sequence, model, default_ways)
    _explicit_links(model)
    return model


def _classify(placemarks: List[Placemark], model: SurveyModel) -> None:
    for pm in placemarks:
        keywords = parse_keywords(pm.description)
        parsed = parse_chamber_name(pm.name)
        if parsed.name is None:
            if looks_like_chamber(pm.name):
                model.issue("INVALID_NAMING", "critical", f"'{pm.name}' {parsed.problem}; it was not used.", pm.name)
            else:
                model.points.append(SurveyPoint(pm.name, pm.lon, pm.lat, keywords, pm.index))
            continue
        code = parsed.name.code
        if parsed.normalised:
            model.issue("NAME_NORMALISED", "info", f"'{pm.name}' was read as {code}.", pm.name)
        if code in model.chambers:
            model.issue("DUPLICATE_CHAMBER_ID", "critical",
                        f"{code} appears more than once; only the first (placemark {model.chambers[code].placemark + 1}) is used.",
                        pm.name)
            continue
        for problem in keywords.problems:
            model.issue("INVALID_KEYWORD", "critical", f"{code}: {problem}; it was ignored.", pm.name)
        model.chambers[code] = SurveyChamber(code, parsed.name, pm.name, pm.lon, pm.lat, keywords, pm.index)


def _sequences(model: SurveyModel) -> List[List[SurveyChamber]]:
    groups: Dict[Tuple[str, str], List[SurveyChamber]] = {}
    for chamber in model.chambers.values():
        groups.setdefault(chamber.name.sequence, []).append(chamber)
    return [sorted(g, key=lambda c: c.name.number) for _, g in sorted(groups.items())]


def _length(a: SurveyChamber, b: SurveyChamber) -> float:
    return abs(_GEOD.inv(a.lon, a.lat, b.lon, b.lat)[2])


def _link_sequence(chambers: List[SurveyChamber], model: SurveyModel, default_ways: int) -> None:
    route, side = chambers[0].name.sequence
    ways_values = {c.keywords.ints["WAYS"] for c in chambers if "WAYS" in c.keywords.ints}
    sequence_ways = next((c.keywords.ints["WAYS"] for c in chambers if "WAYS" in c.keywords.ints), None)
    if len(ways_values) > 1:
        model.issue("CONTRADICTORY_WAYS", "warning",
                    f"{route}-{side} gives WAYS={sorted(ways_values)}; the first chamber's value ({sequence_ways}) is used.")
    current = sequence_ways
    ended_at: Optional[str] = None
    for a, b in zip(chambers, chambers[1:]):
        if b.name.number - a.name.number > 1:
            missing = [f"{a.name.kind}-{route}-{side}-{n:03d}" for n in range(a.name.number + 1, b.name.number)]
            model.issue("MISSING_SEQUENCE", "warning",
                        f"{', '.join(missing[:5])}{'…' if len(missing) > 5 else ''} not surveyed between {a.code} and "
                        f"{b.code}; they are linked as inferred, and no chamber was created.", a.raw_name)
        if "NEXT_WAYS" in a.keywords.ints:
            current = a.keywords.ints["NEXT_WAYS"]
        if ended_at is None and "END" in a.keywords.flags:
            ended_at = a.code
        if ended_at is not None:
            # Nothing past an END is linked: a segment that contradicts END is never generated (P1-E04).
            model.issue("CHAMBER_AFTER_END", "warning",
                        f"{b.code} follows END at {ended_at}; it is not linked.", b.raw_name)
            continue
        if "BREAK" in a.keywords.flags:
            continue
        segment = _segment(a, b, current, default_ways, "sequence", crossing=False)
        _apply_occupancy(a, segment, model)
        model.segments.append(segment)


def _segment(a, b, ways, default_ways, source, crossing) -> SurveySegment:
    unknown = "UNKNOWN" in a.keywords.flags
    confirmed = "CONFIRMED" in a.keywords.flags or source != "sequence"
    status = "unknown" if unknown else ("surveyed" if ways is not None else "assumed")
    length = _length(a, b)
    return SurveySegment(a.code, b.code, ways if ways is not None else default_ways, 0, 0,
                         "confirmed" if confirmed else "inferred", status, crossing, source, length)


def _apply_occupancy(owner: SurveyChamber, segment: SurveySegment, model: SurveyModel, target: Optional[str] = None) -> None:
    kw = owner.keywords
    for key in ("OCCUPIED", "BLOCKED"):
        value = kw.targeted.get(key, {}).get(target or segment.end, kw.ints.get(key) if target is None else None)
        if value is not None:
            setattr(segment, key.lower(), value)
    if segment.occupied + segment.blocked > segment.total_ways:
        segment.capacity_status = "invalid"
        model.issue("INVALID_OCCUPANCY", "critical",
                    f"{segment.start}→{segment.end}: OCCUPIED={segment.occupied} + BLOCKED={segment.blocked} exceeds "
                    f"{segment.total_ways} ways.", owner.raw_name)
    if segment.length_m > EXCESSIVE_SEPARATION_M:
        model.issue("EXCESSIVE_SEPARATION", "warning",
                    f"{segment.start}→{segment.end} is {segment.length_m:.0f} m long (more than "
                    f"{EXCESSIVE_SEPARATION_M:.0f} m between chambers).", owner.raw_name)


def _explicit_links(model: SurveyModel) -> None:
    by_pair = {frozenset((s.start, s.end)): s for s in model.segments}
    for chamber in model.chambers.values():
        for link in chamber.keywords.links:
            target = model.chambers.get(link.target)
            if target is None:
                model.issue("MISSING_CONNECTION_TARGET", "critical",
                            f"{chamber.code}: {'CROSS' if link.crossing else 'CONNECT'} names {link.target}, which is not "
                            f"in this survey.", chamber.raw_name)
                continue
            if target.code == chamber.code:
                model.issue("INVALID_KEYWORD", "critical", f"{chamber.code} connects to itself.", chamber.raw_name)
                continue
            pair = frozenset((chamber.code, target.code))
            existing = by_pair.get(pair)
            if existing is not None and existing.source == "sequence":
                # The explicit link confirms the sequential one: one segment, never two (§7.1).
                existing.total_ways, existing.connectivity = link.ways, "confirmed"
                existing.capacity_status = "surveyed" if existing.capacity_status == "assumed" else existing.capacity_status
                existing.source = "cross" if link.crossing else "connect"
                existing.crossing = existing.crossing or link.crossing
                continue
            if existing is not None:
                if existing.total_ways != link.ways or existing.crossing != link.crossing:
                    model.issue("CONTRADICTORY_CONNECTION", "warning",
                                f"{chamber.code} and {target.code} describe their link differently; the first is used.",
                                chamber.raw_name)
                continue
            if "BREAK" in chamber.keywords.flags and _is_next(model, chamber, target):
                model.issue("CONTRADICTORY_CONNECTION", "warning",
                            f"{chamber.code} has BREAK and an explicit link to {target.code}; the explicit link is used.",
                            chamber.raw_name)
            segment = _segment(chamber, target, link.ways, link.ways, "cross" if link.crossing else "connect",
                               crossing=link.crossing)
            _apply_occupancy(chamber, segment, model, target=target.code)
            model.segments.append(segment)
            by_pair[pair] = segment


def _is_next(model: SurveyModel, a: SurveyChamber, b: SurveyChamber) -> bool:
    if a.name.sequence != b.name.sequence:
        return False
    later = [c.name.number for c in model.chambers.values() if c.name.sequence == a.name.sequence and c.name.number > a.name.number]
    return bool(later) and b.name.number == min(later)
