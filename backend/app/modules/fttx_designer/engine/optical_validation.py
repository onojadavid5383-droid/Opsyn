"""Optical validation of a finished design, for aerial and underground alike (underground plan §13.3-13.5;
Phase 7, test plan P7-E04 / P7-E06).

check_optical_structure   the hierarchy and core plan the optical trace relies on (§13.3):
                          every FAT sits under an FDT and a PON; inside each closure's feed cable the core pairs
                          given to its FDTs are unique, coloured by the scheme generate_core_list() defines, within
                          the cable's capacity, and leave spare cores. Transit chambers can't add a splice: the trace
                          counts splices at devices only and never reads a chamber (§13.4; tested, not checked here).
build_optical_validation  the verdict stored with every run's optical summary: final or preliminary (confirmed
                          equipment specs or planning defaults, decided by the server), the customers over budget or
                          without a path, the structure findings, and whether the design is final-ready.
"""
from __future__ import annotations

from collections import Counter
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .config import WING_TO_PON

Finding = Tuple[str, str, str]          # (severity, code, message)

_PAIRS = (("buffer_color_active", "core_number_active", "core_color_active"),
          ("buffer_color_redundant", "core_number_redundant", "core_color_redundant"),
          ("pon2_buffer_color_active", "pon2_core_number_active", "pon2_core_color_active"),
          ("pon2_buffer_color_redundant", "pon2_core_number_redundant", "pon2_core_color_redundant"))


def check_optical_structure(fdts: Iterable[Any], closures: Iterable[Any], closure_cables: Iterable[Any],
                            profile: Any = None) -> List[Finding]:
    from .closures import generate_core_list
    out: List[Finding] = []
    fdt_names = {f.name for f in fdts}
    wings = set(getattr(profile, "wings", ()) or WING_TO_PON)
    for fdt in fdts:
        for fat in fdt.fats:
            if getattr(fat, "is_relay", False):
                continue
            if not fat.parent_fdt or fat.parent_fdt not in fdt_names:
                out.append(("critical", "FAT_WITHOUT_FDT",
                            f"{fat.name} has no upstream FDT in this design ({fat.parent_fdt or 'none'})."))
            if fat.wing not in wings or fat.wing not in WING_TO_PON:
                out.append(("critical", "FAT_WITHOUT_PON",
                            f"{fat.name} is on wing {fat.wing or 'none'}, which feeds no PON in this architecture."))
    by_closure: Dict[str, List[Any]] = {}
    for cable in closure_cables:
        name = (cable.core_info or {}).get("closure_name")
        if name:
            by_closure.setdefault(name, []).append(cable)
    for closure in closures:
        capacity = getattr(closure, "feed_capacity", 0) or 0
        cables = by_closure.get(closure.name, [])
        if not capacity or not cables:
            continue
        try:
            scheme = {(b, n): c for b, n, c in generate_core_list(capacity)}
        except Exception:                           # an unsupported capacity is the closure generator's finding
            continue
        used = []
        for cable in cables:
            ci = cable.core_info or {}
            for buf_key, num_key, col_key in _PAIRS:
                buffer, number, colour = ci.get(buf_key), ci.get(num_key), ci.get(col_key)
                if buffer is None or number is None:
                    continue
                used.append((buffer, number))
                if (buffer, number) not in scheme:
                    out.append(("critical", "CORE_OVER_CAPACITY",
                                f"{cable.name}: core {buffer}-{number} is outside the {capacity}-core feed of "
                                f"{closure.name}."))
                elif colour is not None and scheme[(buffer, number)] != colour:
                    out.append(("critical", "CORE_COLOUR_MISMATCH",
                                f"{cable.name}: core {buffer}-{number} is coloured {colour}, the scheme says "
                                f"{scheme[(buffer, number)]}."))
        for (buffer, number), n in sorted(Counter(used).items()):
            if n > 1:
                out.append(("critical", "CORE_DUPLICATE",
                            f"{closure.name}: core {buffer}-{number} is given to {n} FDT cable positions."))
        spare = capacity - len(set(used))
        if spare <= 0:
            out.append(("warning", "NO_SPARE_CORES",
                        f"{closure.name}: all {capacity} cores of its feed are used; none are spare (§13.3)."))
    return out


def build_optical_validation(result: Any, confirmed: bool, structure: List[Finding],
                             specs_source: Optional[str] = None) -> Dict[str, Any]:
    """The verdict stored with the run's optical summary (aerial and underground)."""
    from .optical import evaluate_optical_design
    overview = evaluate_optical_design(result) if result is not None else None
    failed = overview["failed_customers"] if overview else None
    invalid = overview["invalid_customers"] if overview else None
    criticals = [f for f in structure if f[0] == "critical"]
    ready = bool(overview) and confirmed and not failed and not invalid and not criticals
    if overview is None:
        reason = "the optical trace is turned off for this run"
    elif not confirmed:
        reason = "preliminary: equipment specs not confirmed"
    elif ready:
        reason = "final-ready"
    else:
        reason = "over the optical budget, with invalid paths or with core plan faults"
    return {
        "mode": "final" if confirmed else "preliminary",
        "specs": specs_source if confirmed else "planning defaults",
        "failed_customers": failed, "invalid_customers": invalid,
        "structure_findings": [{"severity": s, "code": c, "message": m} for s, c, m in structure],
        "final_ready": ready, "reason": reason,
    }
