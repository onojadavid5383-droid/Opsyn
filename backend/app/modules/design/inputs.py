# ============================================================
# OPSYN DESIGN INPUTS — app/modules/design/inputs.py
#
# A design's own inputs (decision D6): roads, homepasses, poles, buildings,
# pickup points and existing structures, uploaded per design as GeoJSON or
# Excel. Parsing reuses the network upload readers (network/upload.py:
# read_rows, point_from_row, line_from_row) so both upload paths accept the
# same files the same way.
#
#   road                LineString / MultiLineString  (Excel: geometry_wkt)
#   homepass            Point, with a customer count  (normalised to
#                       properties.customers — the field the engine reads)
#   pole, pickup,
#   existing_structure,
#   handhole, manhole   Point
#   building            Polygon / MultiPolygon / Point
#
# All-or-nothing: any invalid feature rejects the file (every error is
# reported, nothing is written). mode=replace swaps the layer's features,
# mode=append adds to them.
#
# Import keywords (chunk C.7, DC-32): for poles, handholes and manholes a
# tenant may set the attribute that says whether each structure is NEW (to
# be built and bought) or EXISTING (already in the live network: reused).
# With a setting, every feature must carry one of its keywords (else the
# file is rejected, naming the row); an existing one must carry its asset
# code, which must be a live asset of that type (checked by the caller,
# import_keywords.resolve_existing). Without a setting nothing changes.
# ============================================================

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from typing import Any

from shapely.geometry import shape

from app.modules.network.upload import FileError, line_from_row, point_from_row, read_rows

MAX_FEATURES = 50_000
MAX_ERRORS_REPORTED = 200

GEOMETRY_TYPES: dict[str, tuple[str, ...]] = {
    "road": ("LineString", "MultiLineString"),
    "homepass": ("Point",),
    "pole": ("Point",),
    "pickup": ("Point",),
    "existing_structure": ("Point",),
    "handhole": ("Point",),
    "manhole": ("Point",),
    "building": ("Polygon", "MultiPolygon", "Point"),
}

LAYER_LABELS: dict[str, str] = {
    "road": "Roads", "homepass": "Homepasses", "pole": "Poles", "building": "Buildings",
    "pickup": "Pickup points", "existing_structure": "Existing structures",
    "handhole": "Handholes", "manhole": "Manholes",
}

# Where a homepass's customer count may be found, in order of preference
COUNT_FIELDS: tuple[str, ...] = ("customers", "homepass", "homepasses", "count", "units", "hp", "name")


@dataclass
class ParsedInputs:
    features: list[dict[str, Any]] = field(default_factory=list)     # {geometry, properties}
    errors: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    file_hash: str = ""
    existing: list[tuple[int, str]] = field(default_factory=list)     # (row, asset code) classified EXISTING


@dataclass(frozen=True)
class KeywordRule:
    """A tenant's import keywords for one layer (design_import_keywords)."""
    attribute: str
    new: frozenset[str]                 # lower-case
    existing: frozenset[str]            # lower-case
    code_attribute: str


def _prop(props: dict[str, Any], name: str) -> Any:
    """A property by name, ignoring case."""
    want = name.strip().lower()
    return next((v for k, v in props.items() if str(k).strip().lower() == want), None)


def classify(props: dict[str, Any], rule: KeywordRule) -> tuple[str | None, str | None, str | None]:
    """(status 'new' | 'existing', asset code, error) for one feature under the tenant's rule."""
    raw = _prop(props, rule.attribute)
    value = "" if raw is None else str(raw).strip()
    if not value:
        return None, None, f"no value in '{rule.attribute}': it must say new or existing"
    word = value.lower()
    if word in rule.new:
        return "new", None, None
    if word in rule.existing:
        code = _prop(props, rule.code_attribute)
        code = "" if code is None else str(code).strip()
        if not code:
            return None, None, f"an existing structure needs its asset code in '{rule.code_attribute}'"
        return "existing", code, None
    return None, None, f"'{value}' in '{rule.attribute}' is neither a new nor an existing keyword"


def _finite(coords: Any) -> bool:
    if isinstance(coords, (int, float)):
        return math.isfinite(coords)
    return all(_finite(c) for c in coords)


def _in_range(coords: Any) -> bool:
    if coords and isinstance(coords[0], (int, float)):
        return -180 <= coords[0] <= 180 and -90 <= coords[1] <= 90
    return all(_in_range(c) for c in coords)


def _coordinates_2d(coords: Any) -> list:
    """Design input geometry is stored in 2D; ignore optional elevation."""
    if coords and isinstance(coords[0], (int, float)):
        return list(coords[:2])
    return [_coordinates_2d(c) for c in coords]


def _check_geometry(layer: str, geom: dict[str, Any]) -> str | None:
    gtype = geom.get("type")
    if gtype not in GEOMETRY_TYPES[layer]:
        return f"{LAYER_LABELS[layer]} must be {' or '.join(GEOMETRY_TYPES[layer])} (got {gtype})"
    coords = geom.get("coordinates")
    if coords is None or not _finite(coords) or not _in_range(coords):
        return "coordinates are missing or outside longitude −180..180 / latitude −90..90"
    try:
        shp = shape(geom)
    except Exception:
        return "the geometry could not be read"
    if shp.is_empty:
        return "the geometry is empty"
    if layer == "road" and shp.length == 0:      # before is_valid: say what is actually wrong
        return "a road needs two distinct points"
    if not shp.is_valid:
        return "the geometry is not valid (self-crossing or unclosed ring)"
    return None


def _count(props: dict[str, Any]) -> tuple[int | None, bool]:
    """(customer count, found). Non-numeric values are skipped."""
    for key in COUNT_FIELDS:
        for k, v in props.items():
            if k.lower() != key or v in (None, ""):
                continue
            try:
                n = float(str(v).strip())
            except ValueError:
                continue
            if math.isfinite(n) and n >= 0 and n == int(n):
                return int(n), True
    return None, False


def parse_input_file(layer: str, filename: str, data: bytes, rule: KeywordRule | None = None) -> ParsedInputs:
    out = ParsedInputs(file_hash=hashlib.sha256(data).hexdigest())
    try:
        _headers, rows = read_rows(filename, data)
    except FileError as exc:
        out.errors.append({"row": 0, "field": "file", "error": str(exc)})
        return out

    no_count = 0
    for n, raw, geom in rows:
        if len(out.features) + len(out.errors) >= MAX_FEATURES:
            out.errors.append({"row": 0, "field": "file",
                               "error": f"More than {MAX_FEATURES:,} features; split the file"})
            break
        raw = raw or {}
        if geom is None:                      # Excel: the geometry comes from columns
            if layer == "road":
                line, err = line_from_row(raw, None)
                geom = {"type": "LineString", "coordinates": line} if line else None
            elif layer == "building" and raw.get("geometry_wkt"):
                geom, err = None, "Excel buildings are points (longitude, latitude); upload polygons as GeoJSON"
            else:
                pt, err, _f = point_from_row(raw, None)
                geom = {"type": "Point", "coordinates": pt} if pt else None
            if geom is None:
                out.errors.append({"row": n, "field": "geometry", "error": err or "no geometry"})
                continue
        props = {k: v for k, v in raw.items() if k not in ("longitude", "latitude", "geometry_wkt")}
        err = _check_geometry(layer, geom)
        if err:
            out.errors.append({"row": n, "field": "geometry", "error": err})
            continue
        if layer == "homepass":
            count, found = _count(props)
            if not found:
                no_count += 1
                count = 1
            props["customers"] = count
        if rule is not None:
            state, code, kerr = classify(props, rule)
            if kerr:
                out.errors.append({"row": n, "field": rule.attribute, "error": kerr})
                continue
            props["import_status"] = state
            if code:
                props["live_asset_code"] = code
                out.existing.append((n, code))
        geom = {"type": geom["type"], "coordinates": _coordinates_2d(geom["coordinates"])}
        out.features.append({"geometry": geom, "properties": _json_safe(props)})

    if not out.features and not out.errors:
        out.errors.append({"row": 0, "field": "file", "error": "The file has no features"})
    if no_count:
        out.warnings.append(f"{no_count} homepasses had no customer count and were counted as 1")
    out.errors = out.errors[:MAX_ERRORS_REPORTED]
    return out


def _json_safe(props: dict[str, Any]) -> dict[str, Any]:
    return json.loads(json.dumps(props, default=str))
