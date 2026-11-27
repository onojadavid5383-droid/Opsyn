"""Road width per segment from OSM-style attributes (plan §6.1; Phase 2).

Which value is used, first match wins:

    1  manual override       the configured override attribute (ug_width_override_field)   confidence high
    2  osm_width             width=*                                                       high
    3  osm_carriageway       width:carriageway=*                                           high
    4  osm_est_width         est_width=*                                                   medium
    5  lanes                 lanes=* x ug_lane_width_m                                     medium
    6  class_default         highway=* -> ROAD_WIDTH_DEFAULTS_M                            low
    7  unknown_default       no usable class: the residential default                      very_low

The plan lists the manual override last, "where necessary". It is applied
first here because an override exists precisely to correct the other values
(decision recorded in docs/plans/underground_handover.md, Phase 2).

The defaults are configurable planning estimates, not engineering standards
(§6.1). Attribute values are untrusted (test plan P2-S01):
- "7.5", "7.5 m", "7,5" and "24 ft" are read
- anything else is reported (INVALID_WIDTH / INVALID_LANES) and the next
  source is used
- a value outside 1-100 m is never used: no NaN, infinity or 1e308 reaches
  the geometry
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

# Plan §6.1 table. motorway is per carriageway. Unlisted classes map to their nearest listed class.
ROAD_WIDTH_DEFAULTS_M: Dict[str, float] = {
    "motorway": 14.0, "trunk": 12.0, "primary": 12.0, "secondary": 10.0, "tertiary": 8.0,
    "residential": 6.0, "unclassified": 6.0, "service": 4.0, "living_street": 4.0, "track": 3.0,
}
UNKNOWN_CLASS_WIDTH_M = ROAD_WIDTH_DEFAULTS_M["residential"]
MIN_WIDTH_M, MAX_WIDTH_M = 1.0, 100.0
MAX_LANES = 16
_MAX_TEXT = 32
_FEET = 0.3048
_NUMBER = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*(m|metres?|meters?|ft|feet|')?\s*$", re.IGNORECASE)


@dataclass
class RoadWidth:
    width_m: float
    source: str
    confidence: str            # "high" | "medium" | "low" | "very_low"
    highway: str = ""
    issues: List[str] = field(default_factory=list)


def parse_width(value: Any) -> Optional[float]:
    """Metres from an OSM width value, or None when it can't be trusted."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
    else:
        text = str(value)
        if len(text) > _MAX_TEXT:
            return None
        m = _NUMBER.match(text)
        if not m:
            return None
        number = float(m.group(1).replace(",", "."))
        if (m.group(2) or "").lower() in ("ft", "feet", "'"):
            number *= _FEET
    if not math.isfinite(number) or not (MIN_WIDTH_M <= number <= MAX_WIDTH_M):
        return None
    return round(number, 3)


def parse_lanes(value: Any) -> Optional[int]:
    if value is None or isinstance(value, bool):
        return None
    text = str(value).strip()
    if not text.isdigit():
        return None
    lanes = int(text)
    return lanes if 1 <= lanes <= MAX_LANES else None


def highway_class(value: Any) -> str:
    text = str(value or "").strip().lower()[:_MAX_TEXT]
    if text.endswith("_link"):
        text = text[: -len("_link")]
    return text if text in ROAD_WIDTH_DEFAULTS_M else ""


def road_width(attribute: Callable[[str], Any], lane_width_m: float, override_field: Optional[str]) -> RoadWidth:
    """Width for one road, reading attributes through ``attribute(name)`` (None when absent)."""
    issues: List[str] = []
    highway = highway_class(attribute("highway"))

    def explicit(name: str, source: str, confidence: str) -> Optional[RoadWidth]:
        raw = attribute(name)
        if raw in (None, ""):
            return None
        width = parse_width(raw)
        if width is None:
            issues.append(f"INVALID_WIDTH: {name}={str(raw)[:_MAX_TEXT]!r} is not a width from "
                          f"{MIN_WIDTH_M:g} to {MAX_WIDTH_M:g} m; ignored")
            return None
        return RoadWidth(width, source, confidence, highway, issues)

    for name, source, confidence in (
        ((override_field, "manual", "high"),) if override_field else ()
    ) + (("width", "osm_width", "high"), ("width:carriageway", "osm_carriageway", "high"),
         ("est_width", "osm_est_width", "medium")):
        found = explicit(name, source, confidence)
        if found:
            return found
    raw_lanes = attribute("lanes")
    if raw_lanes not in (None, ""):
        lanes = parse_lanes(raw_lanes)
        if lanes is None:
            issues.append(f"INVALID_LANES: lanes={str(raw_lanes)[:_MAX_TEXT]!r} is not 1-{MAX_LANES}; ignored")
        else:
            return RoadWidth(round(lanes * lane_width_m, 3), "lanes", "medium", highway, issues)
    if highway:
        return RoadWidth(ROAD_WIDTH_DEFAULTS_M[highway], "class_default", "low", highway, issues)
    return RoadWidth(UNKNOWN_CLASS_WIDTH_M, "unknown_default", "very_low", highway, issues)


def layer_attribute_reader(feature) -> Callable[[str], Any]:
    """``attribute(name)`` for a compat-layer feature; None for a field the layer doesn't have
    (the compat ``QgsFeature.attribute`` already returns None for an unknown name)."""

    def read(name: str) -> Any:
        value = feature.attribute(name)
        return None if value is None or (isinstance(value, float) and math.isnan(value)) else value
    return read
