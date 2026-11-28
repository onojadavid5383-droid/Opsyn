"""Chamber and duct types, and the capacity rules that use them (plan §9.4, §10, §15; Phase 3).

A run uses the tenant's own catalogue (tables ``ug_chamber_types`` and ``ug_duct_types``, migration 0145),
loaded by the worker for that tenant only. When a tenant has none, the planning defaults below apply, and
every result that depends on them says so (``catalogue_source="default"``).

Capacity rules:
- **Chamber hosting** (§9.4): a chamber hosts at most ``floor(device_slots x (1 - reserve_pct/100))``
  devices (FDT, FAT, closure: one slot each until device dimensions exist, Phase 7). The 25 % reserve
  never replaces a physical layout check; ``device_slots`` is that check's planning stand-in.
- **Duct ways** (§10.1, §10.3): available = total - occupied - blocked. Reserved = CEILING(total x 25 %).
  Blocked ways are never spare. Usable for new cable = max(0, available - reserved).
- **Duct fill** (§10.4): sum of cable cross-sections / internal cross-section, at most
  ``permissible_fill_pct``. An unknown cable diameter makes the answer preliminary, never a pass.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

SIZE_CLASSES = ("SMALL", "MEDIUM", "LARGE")


@dataclass(frozen=True)
class ChamberType:
    code: str
    kind: str                 # "handhole" | "manhole"
    size_class: str
    internal_length_mm: int
    internal_width_mm: int
    internal_depth_mm: int
    device_slots: int
    duct_entries: int
    reserve_pct: int = 25

    @property
    def hostable(self) -> int:
        return math.floor(self.device_slots * (100 - self.reserve_pct) / 100)


@dataclass(frozen=True)
class DuctType:
    code: str
    material: str
    internal_diameter_mm: float
    external_diameter_mm: float
    ways: int
    permissible_fill_pct: int = 40


# Planning defaults when a tenant has no catalogue (configurable estimates, not standards)
DEFAULT_CHAMBERS: Tuple[ChamberType, ...] = (
    ChamberType("DEF-HH-S", "handhole", "SMALL", 600, 600, 600, 2, 4),
    ChamberType("DEF-HH-M", "handhole", "MEDIUM", 900, 900, 900, 4, 6),
    ChamberType("DEF-HH-L", "handhole", "LARGE", 1200, 1200, 1000, 8, 8),
    ChamberType("DEF-MH-M", "manhole", "MEDIUM", 1500, 1200, 1500, 8, 8),
    ChamberType("DEF-MH-L", "manhole", "LARGE", 2400, 1500, 1800, 16, 12),
)
DEFAULT_DUCTS: Tuple[DuctType, ...] = (
    DuctType("DEF-HDPE-50", "HDPE", 41.0, 50.0, 1),
    DuctType("DEF-HDPE-110-4", "HDPE", 94.0, 110.0, 4),
    # Multi-way configurations for dynamic sizing (plan §10.2); planning estimates until a tenant defines its own
    DuctType("DEF-HDPE-2W", "HDPE", 41.0, 50.0, 2),
    DuctType("DEF-HDPE-6W", "HDPE", 41.0, 50.0, 6),
    DuctType("DEF-HDPE-8W", "HDPE", 41.0, 50.0, 8),
    DuctType("DEF-HDPE-12W", "HDPE", 41.0, 50.0, 12),
)


@dataclass
class CivilCatalogue:
    chambers: List[ChamberType] = field(default_factory=list)
    ducts: List[DuctType] = field(default_factory=list)
    source: str = "default"   # "tenant" | "default"

    @classmethod
    def from_rows(cls, chamber_rows: Iterable[Mapping], duct_rows: Iterable[Mapping]) -> "CivilCatalogue":
        chambers = [ChamberType(r["code"], r["kind"], r["size_class"], int(r["internal_length_mm"]),
                                int(r["internal_width_mm"]), int(r["internal_depth_mm"]), int(r["device_slots"]),
                                int(r["duct_entries"]), int(r["reserve_pct"])) for r in chamber_rows]
        ducts = [DuctType(r["code"], r["material"], float(r["internal_diameter_mm"]), float(r["external_diameter_mm"]),
                          int(r["ways"]), int(r["permissible_fill_pct"])) for r in duct_rows]
        if not chambers and not ducts:
            return cls.defaults()
        return cls(chambers or list(DEFAULT_CHAMBERS), ducts or list(DEFAULT_DUCTS), "tenant")

    @classmethod
    def defaults(cls) -> "CivilCatalogue":
        return cls(list(DEFAULT_CHAMBERS), list(DEFAULT_DUCTS), "default")

    def chamber_for(self, kind: str, size_class: Optional[str]) -> Optional[ChamberType]:
        """The type a surveyed SIZE resolves to: same kind and size class, else the same size class, else None.
        No size (or SIZE=UNKNOWN) resolves to nothing: an unverified size is never assumed to be confirmed."""
        if size_class not in SIZE_CLASSES:
            return None
        same = sorted((c for c in self.chambers if c.size_class == size_class), key=lambda c: c.code)
        return next((c for c in same if c.kind == kind), same[0] if same else None)

    def default_chamber(self, kind: str) -> ChamberType:
        """For proposed chambers: the MEDIUM of that kind (or any MEDIUM, or the first)."""
        return (self.chamber_for(kind, "MEDIUM") or next((c for c in self.chambers if c.kind == kind), None)
                or self.chambers[0])


def reserved_ways(total: int, reserve_pct: int = 25) -> int:
    return max(0, math.ceil(total * reserve_pct / 100 - 1e-9))


def duct_capacity(total: int, occupied: int, blocked: int, reserve_pct: int = 25) -> Dict[str, Optional[int]]:
    """§10.1 / §10.3. Impossible counts (occupied + blocked > total, negatives) give None, never a negative."""
    if total < 1 or occupied < 0 or blocked < 0 or occupied + blocked > total:
        return {"available": None, "reserved": None, "usable_new": None}
    available = total - occupied - blocked
    reserved = reserved_ways(total, reserve_pct)
    return {"available": available, "reserved": reserved, "usable_new": max(0, available - reserved)}


@dataclass
class FillResult:
    fill_pct: Optional[float]
    allowed: Optional[bool]       # None: preliminary (a cable diameter is unknown)
    reason: str


def duct_fill(cable_diameters_mm: Sequence[Optional[float]], duct: DuctType) -> FillResult:
    """§10.4: share one way among cables; unknown diameters make it preliminary."""
    if any(d is None for d in cable_diameters_mm):
        return FillResult(None, None, "a cable diameter is unknown: verify before final approval")
    if any(d <= 0 for d in cable_diameters_mm):
        return FillResult(None, False, "a cable diameter is not positive")
    fill = sum(d * d for d in cable_diameters_mm) / (duct.internal_diameter_mm ** 2) * 100
    ok = fill <= duct.permissible_fill_pct + 1e-9
    return FillResult(round(fill, 1), ok,
                      f"{fill:.1f} % fill {'within' if ok else 'over'} the {duct.permissible_fill_pct} % limit")
