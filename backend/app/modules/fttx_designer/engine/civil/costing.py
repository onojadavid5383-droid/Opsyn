"""Construction cost of an underground design (underground plan §16.3; Phase 6).

Pure and exact: quantities and rates are ``Decimal``; each line total is quantity x rate rounded half-up to 0.01,
and the design total is the sum of the line totals (no float anywhere, test plan P6-E01 / P6-S02).

Rates never come from the run config or the survey (P6-S03): a ``RateCard`` is built by the worker from the
tenant's catalogue (cost items mapped to products, and the products linked to chamber and duct types) and
passed to the engine, which only reads it. A missing rate leaves its line unpriced and the total marked
incomplete; it is never guessed.

Item codes:
  CHAMBER:<type code>      each new chamber of that type (material)               ea
  DUCT:<type code>         new duct of that type, per metre (material)            m
  TRENCH_<METHOD>          civil works for new duct by installation method        m     (duct, blown, direct_buried)
  CROSSING_<METHOD>        a new road crossing by construction method             m     (hdd, open_cut)
  CHAMBER_INSTALL          installing each new chamber (labour)                   ea
  REUSE_CHAMBER            preparing an existing chamber that hosts a device      ea
  REUSE_DUCT               rodding / proving an existing duct a cable uses        m
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Dict, Iterable, List, Optional, Tuple

CENT = Decimal("0.01")

COST_ITEMS = {
    "TRENCH_DUCT": ("Trench and duct laying (pulled cable)", "m"),
    "TRENCH_BLOWN": ("Trench and duct laying (blown cable)", "m"),
    "TRENCH_DIRECT_BURIED": ("Direct burial trench", "m"),
    "CROSSING_HDD": ("Road crossing, horizontal directional drilling", "m"),
    "CROSSING_OPEN_CUT": ("Road crossing, open cut", "m"),
    "CHAMBER_INSTALL": ("Chamber installation", "ea"),
    "REUSE_CHAMBER": ("Existing chamber preparation", "ea"),
    "REUSE_DUCT": ("Existing duct rodding and proving", "m"),
}


def item_unit(code: str) -> Tuple[str, str]:
    """(description, unit) of an item code."""
    if code.startswith("CHAMBER:"):
        return f"Chamber {code.split(':', 1)[1]}", "ea"
    if code.startswith("DUCT:"):
        return f"Duct {code.split(':', 1)[1]}", "m"
    return COST_ITEMS.get(code, (code, ""))


@dataclass(frozen=True)
class RateCard:
    """Unit rates by item code, each with where it came from (e.g. the product code)."""
    rates: Dict[str, Tuple[Decimal, str]] = field(default_factory=dict)
    currency: str = ""

    def rate(self, code: str) -> Optional[Tuple[Decimal, str]]:
        return self.rates.get(code)


@dataclass(frozen=True)
class CostLine:
    code: str
    description: str
    quantity: Decimal
    unit: str
    rate: Optional[Decimal]
    total: Optional[Decimal]
    source: str


@dataclass
class CostResult:
    lines: List[CostLine]
    total: Decimal
    missing: List[str]
    currency: str
    served_homepasses: int = 0

    @property
    def complete(self) -> bool:
        return not self.missing

    @property
    def per_homepass(self) -> Optional[Decimal]:
        if not self.served_homepasses:
            return None
        return (self.total / Decimal(self.served_homepasses)).quantize(CENT, ROUND_HALF_UP)


def to_decimal(value, places: int = 3) -> Decimal:
    """A measured float (metres, counts) as an exact Decimal at the given precision."""
    return Decimal(str(round(float(value), places)))


def cost_design(quantities: Iterable[Tuple[str, Decimal]], card: RateCard, served_homepasses: int = 0) -> CostResult:
    """Price quantities (item code, quantity) with a rate card. Equal codes are added up first, so a shared
    item is one line (§16.3: shared trench and chambers counted once); lines come out sorted by code."""
    summed: Dict[str, Decimal] = {}
    for code, qty in quantities:
        if qty < 0:
            raise ValueError(f"negative quantity for {code}")
        summed[code] = summed.get(code, Decimal(0)) + qty
    lines, missing, total = [], [], Decimal(0)
    for code in sorted(summed):
        qty = summed[code]
        if qty == 0:
            continue
        description, unit = item_unit(code)
        found = card.rate(code)
        if found is None:
            missing.append(code)
            lines.append(CostLine(code, description, qty, unit, None, None, ""))
            continue
        rate, source = found
        line_total = (qty * rate).quantize(CENT, ROUND_HALF_UP)
        total += line_total
        lines.append(CostLine(code, description, qty, unit, rate, line_total, source))
    return CostResult(lines, total.quantize(CENT, ROUND_HALF_UP), missing, card.currency, served_homepasses)
