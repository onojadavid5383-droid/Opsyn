# ============================================================
# OPSYN CATALOGUE RULES — app/modules/catalogue/rules.py
#
# Pure rules of the product catalogue (chunk 2.3; DC-20, DC-21, DC-23).
# The BOQ (2.4) uses them; nothing here touches the database.
#
#   resolve_mapping   which product a design feature IS. A rule matches on
#                     feature kind + type, optionally a fibre count and
#                     attribute values (all must be equal). The most
#                     specific match wins (fibre count and each attribute
#                     add specificity), then the higher priority, then the
#                     oldest rule (stable). No match -> None ("unmapped").
#   classify_length   DC-23: the smallest length class that fits a run's
#                     ENGINEERING length (+ the class's min spare); a run is
#                     never split; beyond the largest class -> the bulk
#                     (per metre) class if one exists, else None. Classes for
#                     the run's exact fibre count take precedence over
#                     classes for any fibre count.
#   expand_template   DC-21: a template linked to a feature type brings all
#                     its items x that feature's count; unlinked: x 1.
# ============================================================

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Iterable


@dataclass(frozen=True)
class Mapping:
    id: str
    feature_kind: str               # asset | cable
    feature_type: str               # asset_type or cable_category
    product_id: str
    fiber_count: int | None = None
    attribute_match: dict[str, Any] | None = None
    priority: int = 0
    order: int = 0                  # creation order, for a stable tie-break


def _attrs_match(want: dict[str, Any] | None, have: dict[str, Any] | None) -> bool:
    have = have or {}
    return all(str(have.get(k)) == str(v) for k, v in (want or {}).items())


def resolve_mapping(feature_kind: str, feature_type: str, fiber_count: int | None, attributes: dict[str, Any] | None,
                    mappings: Iterable[Mapping]) -> Mapping | None:
    best, best_key = None, None
    for m in mappings:
        if m.feature_kind != feature_kind or m.feature_type != feature_type:
            continue
        if m.fiber_count is not None and m.fiber_count != fiber_count:
            continue
        if not _attrs_match(m.attribute_match, attributes):
            continue
        key = ((1 if m.fiber_count is not None else 0) + len(m.attribute_match or {}), m.priority, -m.order)
        if best_key is None or key > best_key:
            best, best_key = m, key
    return best


@dataclass(frozen=True)
class LengthClass:
    id: str
    cable_category: str
    product_id: str
    max_length_m: Decimal | None    # None = bulk, per metre, beyond the largest class
    fiber_count: int | None = None
    min_spare_m: Decimal = Decimal(0)


@dataclass(frozen=True)
class Classified:
    length_class: LengthClass | None   # None: no class configured for this cable (nothing to classify)
    bulk: bool                          # True: longer than every class; the bulk product, per metre
    reason: str


def classify_length(cable_category: str, fiber_count: int | None, engineering_m: Decimal,
                    classes: Iterable[LengthClass]) -> Classified:
    pool = [c for c in classes if c.cable_category == cable_category]
    exact = [c for c in pool if c.fiber_count is not None and c.fiber_count == fiber_count]
    pool = exact or [c for c in pool if c.fiber_count is None]
    if not pool:
        return Classified(None, False, "no length classes for this cable")
    sized = sorted((c for c in pool if c.max_length_m is not None), key=lambda c: c.max_length_m)
    for c in sized:
        if engineering_m + c.min_spare_m <= c.max_length_m:
            return Classified(c, False, f"{engineering_m} m -> {c.max_length_m} m class")
    bulk = next((c for c in pool if c.max_length_m is None), None)
    if bulk is not None:
        return Classified(bulk, True, f"{engineering_m} m is beyond the largest class: bulk cable per metre")
    return Classified(None, False, f"{engineering_m} m is beyond the largest class and no bulk product is set")


@dataclass(frozen=True)
class TemplateItem:
    product_id: str
    quantity: Decimal


def expand_template(items: Iterable[TemplateItem], feature_count: int | None) -> list[tuple[str, Decimal]]:
    """(product_id, quantity) for each item: x feature_count for a linked template, x 1 otherwise."""
    n = Decimal(1 if feature_count is None else feature_count)
    return [(i.product_id, i.quantity * n) for i in items]
