# ============================================================
# OPSYN DESIGN CORE PLAN — app/modules/design/core_plan.py
# The auto run's core distribution (fttx_designer/engine/closures.py),
# applied to cables drawn by hand (operations.DRAW_CABLE):
#
#   CLOSURE_FDT  a closure → FDT cable takes the closure's next free core
#                block: cores_per_fdt cores (2 Single-PON: active +
#                redundant; 4 Dual-PON: + PON2's pair), four FDTs per 8-core
#                group — the engine's stride. The cable's cores are its feed
#                (24C, 48C…), in 12-core buffer tubes coloured Blue, Orange,
#                Green, Brown… and each core by the 12-colour code.
#   FEEDER       a feeder into a closure carries what the closure's FDTs
#                use: active = FDTs × cores_per_fdt / 2, redundant = active,
#                total, and the FDT → core map. Refreshed whenever a
#                closure → FDT cable is drawn, so the order of drawing does
#                not matter (and undo restores it: the caller tracks rows).
#   other        their cable type from the core count (12C…)
#
# Written into net_cables.attributes with the engine's core_info names, so
# a hand-drawn closure looks like a generated one in the popup and the BOQ.
# ============================================================

from __future__ import annotations

import json
import math
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.fttx_designer.engine.config import CORE_COLOR_CODE

CLOSURES = ("CLOSURE", "ENCLOSURE")
CORES_PER_BUFFER = 12
DEFAULT_FEED = 24


def core_list(capacity: int) -> list[tuple[str, int, str]]:
    """(buffer colour, core number in its buffer, core colour) for every core, in order: 12 to a buffer tube."""
    out = []
    for b in range(math.ceil(capacity / CORES_PER_BUFFER)):
        buffer = CORE_COLOR_CODE[b % len(CORE_COLOR_CODE)]
        for n in range(1, min(CORES_PER_BUFFER, capacity - b * CORES_PER_BUFFER) + 1):
            out.append((buffer, n, CORE_COLOR_CODE[(n - 1) % len(CORE_COLOR_CODE)]))
    return out


def block_start(index: int, cores_per_fdt: int) -> int:
    """First core of the index-th FDT's block: the engine's stride, four FDTs (Single-PON) per 8-core group."""
    per_group = max(1, 8 // cores_per_fdt)
    return (index // per_group) * 8 + (index % per_group) * cores_per_fdt


def cores_per_fdt(fdt: Any) -> int:
    a = fdt.attributes or {}
    dual = a.get("dual") is True or str(a.get("pon_architecture", "")).upper() == "DUAL" or a.get("cores_per_fdt") == 4
    return 4 if dual else 2


def _pair(a: Any, b: Any, first: tuple[str, ...], second: tuple[str, ...]) -> tuple[Any, Any] | None:
    for x, y in ((a, b), (b, a)):
        if x is not None and y is not None and x.asset_type in first and y.asset_type in second:
            return x, y
    return None


def _cores(prefix: str, core: tuple[str, int, str]) -> dict[str, Any]:
    buffer, number, colour = core
    return {f"{prefix}buffer_color": buffer, f"{prefix}core_number": number, f"{prefix}core_color": colour}


async def _closure_cables(db: AsyncSession, design: Any, closure_code: str) -> list[Any]:
    return (await db.execute(text("""
        SELECT id, attributes FROM net_cables
        WHERE design_id = :d AND deleted_at IS NULL AND cable_category = 'CLOSURE_FDT'
          AND attributes->>'closure_name' = :c
    """), {"d": design.id, "c": closure_code})).all()


async def plan(db: AsyncSession, design: Any, category: str, a: Any, b: Any, fibres: int | None) -> dict[str, Any]:
    """The core attributes of a cable about to be drawn between assets a and b (either may be None: a spot)."""
    if category == "CLOSURE_FDT":
        ends = _pair(a, b, CLOSURES, ("FDT",))
        if ends:
            closure, fdt = ends
            feed = fibres or DEFAULT_FEED
            members = await _closure_cables(db, design, closure.asset_code)
            # one PON architecture per closure, as in the auto run: mixing block sizes would overlap blocks
            cpf = next((int(c.attributes["cores_per_fdt"]) for c in members if (c.attributes or {}).get("cores_per_fdt")),
                       cores_per_fdt(fdt))
            used = {int(c.attributes["core_block"]) for c in members if (c.attributes or {}).get("core_block") is not None}
            # an auto-run cable does not say which block it holds: it holds one of the lowest free ones
            for _ in range(sum(1 for c in members if (c.attributes or {}).get("core_block") is None)):
                used.add(next(i for i in range(len(used) + 1) if i not in used))
            index = next(i for i in range(len(used) + 1) if i not in used)
            base = block_start(index, cpf)
            cores = core_list(feed)
            if base + cpf > len(cores):
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                    f"{closure.asset_code}'s {feed}-core feed has no {cpf} free cores for {fdt.asset_code}: "
                                    f"draw it with more cores (it serves {len(used)} FDTs already)")
            out = {"cable_type": f"{feed}C", "feed_capacity": feed, "closure_name": closure.asset_code,
                   "fdt_code": fdt.asset_code, "cores_per_fdt": cpf, "core_block": index,
                   **{f"{k}_active": v for k, v in _cores("", cores[base]).items()},
                   **{f"{k}_redundant": v for k, v in _cores("", cores[base + 1]).items()}}
            if cpf >= 4:
                out.update({f"pon2_{k}_active": v for k, v in _cores("", cores[base + 2]).items()})
                out.update({f"pon2_{k}_redundant": v for k, v in _cores("", cores[base + 3]).items()})
            return out
    if category == "FEEDER":
        closure = next((x for x in (b, a) if x is not None and x.asset_type in CLOSURES), None)
        if closure is not None:
            return {**({"cable_type": f"{fibres}C"} if fibres else {}), **await feeder_cores(db, design, closure.asset_code, fibres)}
    return {"cable_type": f"{fibres}C"} if fibres else {}


async def feeder_cores(db: AsyncSession, design: Any, closure_code: str, fibres: int | None) -> dict[str, Any]:
    """What a feeder into this closure carries: its FDTs' active and redundant cores, and which core goes where."""
    members = sorted(await _closure_cables(db, design, closure_code),
                     key=lambda c: ((c.attributes or {}).get("core_block", 0), (c.attributes or {}).get("fdt_code", "")))
    active = sum(int((c.attributes or {}).get("cores_per_fdt", 2)) // 2 for c in members)
    total = active * 2
    entries = []
    for c in members:
        x = c.attributes or {}
        if not x.get("buffer_color_active"):
            entries.append(f"{x.get('fdt_code') or '?'}: cores set by the auto run")
            continue
        entry = (f"{x.get('fdt_code')}: {x.get('buffer_color_active')}-{x.get('core_number_active')}({x.get('core_color_active')}) active / "
                 f"{x.get('buffer_color_redundant')}-{x.get('core_number_redundant')}({x.get('core_color_redundant')}) redundant")
        if x.get("pon2_buffer_color_active"):
            entry += (f" | PON2: {x.get('pon2_buffer_color_active')}-{x.get('pon2_core_number_active')}"
                      f"({x.get('pon2_core_color_active')}) active / {x.get('pon2_buffer_color_redundant')}-"
                      f"{x.get('pon2_core_number_redundant')}({x.get('pon2_core_color_redundant')}) redundant")
        entries.append(entry)
    out: dict[str, Any] = {"closure_name": closure_code, "total_core": total, "active_core": active, "redundant_core": active,
                           "fdt_core_map": "; ".join(entries)}
    out["core_shortfall"] = max(0, total - fibres) if fibres else 0
    return out


async def refresh_feeders(db: AsyncSession, design: Any, tr: Any, closure: Any) -> None:
    """A closure's FDT cables changed: its feeders' core counts follow (rows tracked, so undo restores them)."""
    feeders = (await db.execute(text("""
        SELECT id, fiber_count FROM net_cables
        WHERE design_id = :d AND deleted_at IS NULL AND cable_category = 'FEEDER'
          AND (source_asset_id = :c OR dest_asset_id = :c)
    """), {"d": design.id, "c": closure.id})).all()
    if not feeders:
        return
    await tr.touch("net_cables", [f.id for f in feeders])
    for f in feeders:
        cores = await feeder_cores(db, design, closure.asset_code, f.fiber_count)
        await db.execute(text("UPDATE net_cables SET attributes = attributes || CAST(:a AS jsonb), updated_at = now() WHERE id = :id"),
                         {"a": json.dumps(cores), "id": f.id})


async def refresh_feeders_of(db: AsyncSession, design: Any, tr: Any, closure_code: str | None) -> None:
    """The same, from a closure's code (a closure → FDT cable was deleted: its block is free again)."""
    if not closure_code:
        return
    closure = (await db.execute(text("""
        SELECT id, asset_code FROM net_assets WHERE design_id = :d AND asset_code = :c AND deleted_at IS NULL
    """), {"d": design.id, "c": closure_code})).first()
    if closure is not None:
        await refresh_feeders(db, design, tr, closure)
