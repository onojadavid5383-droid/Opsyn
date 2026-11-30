"""Which homepass property can serve as the customer-count field.

The engine (``engine.homepass_assignment._parse_homepass_value``) reads the
configured field with ``int(float(value))`` and treats anything it cannot
convert as 0 customers. That is safe for the engine but silent for the user:
a text-only field would produce a zero-demand design that looks complete.
This module classifies every feature's value the same way the engine reads
it, so the API can reject an unusable field before execution and report
missing or invalid values in mixed data instead of hiding them.
"""
from __future__ import annotations

import math
from typing import Any, Dict, Optional

# The engine's default when no field is configured (FTTXConfig.homepass_field_name).
DEFAULT_HOMEPASS_FIELD = "Name"


def classify_value(value: Any) -> str:
    """'numeric' (> 0), 'zero', 'missing' or 'invalid' -- matching how the
    engine converts the value. Numeric strings are numeric; booleans,
    negatives, NaN and infinities are invalid."""
    if value is None:
        return "missing"
    if isinstance(value, bool):
        return "invalid"
    if isinstance(value, str):
        if not value.strip():
            return "missing"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "invalid"
    if not math.isfinite(number) or number < 0:
        return "invalid"
    return "zero" if int(number) == 0 else "numeric"


def property_stats(geojson: Optional[Dict[str, Any]]) -> Dict[str, Dict[str, int]]:
    """Per property key: counts of numeric / zero / missing / invalid values
    over every feature (a feature without the key counts as missing)."""
    features = (geojson or {}).get("features") or []
    props_list = [
        feat.get("properties") if isinstance(feat, dict) and isinstance(feat.get("properties"), dict) else {}
        for feat in features
    ]
    keys = sorted({key for props in props_list for key in props})
    stats: Dict[str, Dict[str, int]] = {}
    for key in keys:
        counts = {"numeric": 0, "zero": 0, "missing": 0, "invalid": 0}
        for props in props_list:
            counts[classify_value(props.get(key))] += 1
        stats[key] = counts
    return stats


def homepass_field_problem(geojson: Optional[Dict[str, Any]], field: Optional[str]) -> Optional[str]:
    """Why ``field`` cannot be the customer-count field, or None if it can.

    A field is usable when it exists on the current layer and at least one
    feature holds a number (zero included: zero demand is legitimate).
    Mixed data is usable; its missing/invalid counts are reported via
    ``property_stats``.
    """
    name = (field or DEFAULT_HOMEPASS_FIELD).strip()
    stats = property_stats(geojson).get(name)
    if stats is None:
        return f'Homepass field "{name}" is not on the uploaded homepass layer. Choose a field from the current layer.'
    if stats["numeric"] + stats["zero"] == 0:
        return (
            f'Homepass field "{name}" holds no numeric customer counts '
            f'({stats["invalid"]} non-numeric, {stats["missing"]} empty). Choose a numeric field.'
        )
    return None


def run_homepass_total(geojson: Optional[Dict[str, Any]], field: Optional[str]) -> int:
    """The premises a run would design for, counted as design auto design counts them
    (``design.auto_design.run_homepasses``): each feature's customer count, or 1 when
    it has none or it can't be read. Used against ``FTTX_MAX_RUN_HOMEPASSES``."""
    name = (field or DEFAULT_HOMEPASS_FIELD).strip()
    total = 0
    for feat in (geojson or {}).get("features") or []:
        props = feat.get("properties") if isinstance(feat, dict) else None
        value = props.get(name) if isinstance(props, dict) else None
        try:
            number = float(value) if value not in (None, "") and not isinstance(value, bool) else 1.0
            total += max(int(number), 1) if math.isfinite(number) else 1
        except (TypeError, ValueError):
            total += 1
    return total
