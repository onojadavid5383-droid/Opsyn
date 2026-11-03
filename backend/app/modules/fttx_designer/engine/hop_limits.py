"""Verbatim port of ``b2b_hop_limit`` and ``_b2b_endpoint`` from
``FTTx Designer — dual PON integrated.py`` — "[Fix 4] The one place any
box-to-box hop limit is decided", used by FDT borrow-candidate search, wing
chain repair, cable routing, and B2B validation alike. Its own docstring is
explicit that it reads the module global at CALL time, not import time,
because ``_apply_config_to_globals()`` rebinds ``MAX_BOX_TO_BOX_DISTANCE``
per run — exactly the runtime_config.py concern, so this reads
``runtime_config.MAX_BOX_TO_BOX_DISTANCE`` rather than a bare import.
Split into its own tiny module (like distance_oracle.py) because it is a
cross-cutting single-source-of-truth function with no natural single owner
among fdt_generation/repair/cable_routing/validation.
"""

from __future__ import annotations

from typing import Optional

from . import runtime_config as rc
from .config import (
    B2B_DETOUR_ABS_LIMIT,
    B2B_DETOUR_RATIO_LIMIT,
    MAX_FAT_TO_FAT_DISTANCE,
    STRICT_FAT_TO_FAT_HOP,
)
from .geometry_compat import QgsPointXY

# Below this straight-line separation the two endpoints are treated as
# coincident and the ratio is undefined; the final audit has always skipped
# such hops, so planning does too.
B2B_DETOUR_MIN_STRAIGHT_M = 0.01


def b2b_hop_limit(hop_index: int) -> float:
    """[Fix 4] The one place any box-to-box hop limit is decided.

    ``hop_index`` is 0 for the FDT->FAT-01 hop and >= 1 for FAT->FAT hops,
    matching ``core_info['hop_seq'] - 1`` on the emitted cable.

    Reads the module globals at CALL time rather than caching a derived
    constant at import time. _apply_config_to_globals() rebinds
    MAX_BOX_TO_BOX_DISTANCE from the GUI on every run, so a precomputed
    B2B_HOP_LIMIT_* would silently keep enforcing the default 250 m while the
    operator believed they had changed it.
    """
    if hop_index == 0:
        return float(rc.MAX_BOX_TO_BOX_DISTANCE)
    return float(MAX_FAT_TO_FAT_DISTANCE if STRICT_FAT_TO_FAT_HOP
                 else rc.MAX_BOX_TO_BOX_DISTANCE)


def is_b2b_detour(routed: float, straight: float,
                  ratio_limit: float = B2B_DETOUR_RATIO_LIMIT,
                  abs_limit: float = B2B_DETOUR_ABS_LIMIT) -> bool:
    """The one place a box-to-box hop is judged an implausible detour.

    A hop is a detour when BOTH hold (both bounds inclusive):
      routed / straight >= ratio_limit   (2.5x)
      routed            >= abs_limit     (120 m — the ratio is noisy below it)
    Hops whose endpoints are effectively coincident (straight <= 0.01 m) are
    never detours. ``routed`` is the cable-run length between the two
    ``_b2b_endpoint`` positions (stubs included) and ``straight`` the Euclidean
    distance between those same two points.

    Shared by wing-chain planning, the router's fallback trigger and the final
    audit, so a hop planning accepts is a hop validation accepts.
    """
    if straight <= B2B_DETOUR_MIN_STRAIGHT_M:
        return False
    return routed / straight >= ratio_limit and routed >= abs_limit


def b2b_detour_excess(routed: float, straight: float,
                      ratio_limit: float = B2B_DETOUR_RATIO_LIMIT,
                      abs_limit: float = B2B_DETOUR_ABS_LIMIT) -> float:
    """Metres a detour hop would have to lose to stop being a detour.

    0.0 exactly when ``is_b2b_detour`` is False, and strictly positive when it
    is True (a hop sitting exactly on the inclusive boundary still violates),
    so the result can be used directly as a hard-constraint excess alongside
    the hop-length excess.
    """
    if not is_b2b_detour(routed, straight, ratio_limit, abs_limit):
        return 0.0
    return max(0.0, routed - b2b_detour_allowed_length(straight, ratio_limit, abs_limit)) + 1e-6


def b2b_detour_allowed_length(straight: float,
                              ratio_limit: float = B2B_DETOUR_RATIO_LIMIT,
                              abs_limit: float = B2B_DETOUR_ABS_LIMIT) -> float:
    """Routed length at which a hop of this straight-line span becomes a
    detour (the hop must stay strictly below it)."""
    return max(ratio_limit * straight, abs_limit)


def _b2b_endpoint(device) -> Optional[QgsPointXY]:
    """[Fix 5] The point a box-to-box cable actually terminates on.

    route_fdt_to_fats() routes to ``fat.offset_geometry`` (the frontage-offset
    position the FAT dot is drawn at) but every upstream check measured to
    ``snapped_geometry`` (the on-centreline projection). That is a systematic
    bias on every single hop. One convention now, and it is the one the cable
    is built against.

    FDTs have no frontage offset, so ``offset_geometry`` is absent and this
    falls through to ``snapped_geometry`` exactly as route_fdt_to_fats does.
    """
    if device is None:
        return None
    return (getattr(device, 'offset_geometry', None)
            or getattr(device, 'snapped_geometry', None)
            or getattr(device, 'geometry', None))
