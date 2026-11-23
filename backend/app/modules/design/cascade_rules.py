# ============================================================
# OPSYN DESIGN CASCADE RULES — app/modules/design/cascade_rules.py
#
# How FATs are fed in a manual design, chosen when the design is created
# (engine_config.cascade_architecture, the same setting the auto design's
# engine reads):
#
#   "pcc"     SEQUENTIAL cascading (the auto design's PCC wings). An FDT's
#             splitter starts one wing per output — 1:2 → A, B; 1:2 dual and
#             1:4 → A–D; 1:4 dual → A–H — and each wing is a chain of FATs,
#             e.g. FDT → 1:9 → 1:9 → 1:9 → 1:8. A 1:9 has one cascade port
#             (8 local + 1 onward); a 1:8 (or 1:16) has none, so it ENDS the
#             wing and cannot feed another FAT. A wing holds at most
#             max_fat_per_wing FATs.
#   "legacy"  ONE TO MANY: every FAT is fed directly by its FDT; no FAT
#             feeds another FAT.
#
# check_feed() refuses a FEED that breaks the rules (before it is written);
# restamp() rewrites parent_fdt_code / wing / sequence for every FAT under
# the affected FDT — the whole chain, whatever order it was drawn in — so a
# hand-built cascade validates like an engine one. Validation reports the
# same rules for designs built before them (validation_service.py).
# ============================================================

from __future__ import annotations

import json
import re
import string
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.fttx_designer.engine.config import MAX_FAT_PER_WING

SEQUENTIAL = "pcc"
ONE_TO_MANY = "legacy"
MODE_LABEL = {SEQUENTIAL: "sequential cascading", ONE_TO_MANY: "one-to-many cascading"}
CASCADE_RATIO = 9           # the only FAT splitter with an onward (cascade) port


def mode(design: Any) -> str:
    m = str((getattr(design, "engine_config", None) or {}).get("cascade_architecture") or SEQUENTIAL).lower()
    return m if m in MODE_LABEL else SEQUENTIAL


def outputs(attrs: dict[str, Any] | None) -> int | None:
    """The splitter's output count from its ratio ('1:9', '1x9', '1x9 FAT'), or None when unknown."""
    a = attrs or {}
    for key in ("splitter_ratio", "split_ratio", "equipment_variant"):
        m = re.search(r"1\s*[x:]\s*(\d+)", str(a.get(key) or ""))
        if m:
            return int(m.group(1))
    return None


def ratio_label(attrs: dict[str, Any] | None) -> str:
    n = outputs(attrs)
    return f"1:{n}" if n else "FAT"


def ends_cascade(attrs: dict[str, Any] | None) -> bool:
    """A FAT whose splitter has no cascade port (1:8, 1:16). Unknown ratios are not blocked."""
    n = outputs(attrs)
    return n is not None and n != CASCADE_RATIO


def is_dual(attrs: dict[str, Any] | None) -> bool:
    a = attrs or {}
    return a.get("dual") is True or str(a.get("pon_architecture") or "").upper() in ("DUAL", "DUAL_PON")


def fdt_wings(attrs: dict[str, Any] | None, design: Any = None) -> list[str]:
    """Wing letters an FDT's splitter starts: 1:2 → A,B; 1:2 dual / 1:4 → A–D; 1:4 dual → A–H.
    An FDT with no ratio recorded (an engine one) follows the design's PON architecture."""
    n = outputs(attrs)
    if n is None:
        pon = str((getattr(design, "engine_config", None) or {}).get("pon_architecture") or "").lower()
        return list(string.ascii_uppercase[:4 if pon == "dual_pon" or is_dual(attrs) else 2])
    return list(string.ascii_uppercase[:n * (2 if is_dual(attrs) else 1)])


def engine_made(fdt: Any) -> bool:
    """An FDT the auto design placed. The engine records FDT → every FAT of its wings (wing and sequence as
    attributes), not the chain, so its FDTs keep the engine's own stamps and are not governed here."""
    return fdt is not None and str(getattr(fdt, "creation_method", "") or "MANUAL").upper() != "MANUAL"


def _int(v: Any) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _bad(msg: str, code: int = status.HTTP_422_UNPROCESSABLE_ENTITY) -> HTTPException:
    return HTTPException(code, msg)


async def _assets(db: AsyncSession, ids: list[Any]) -> dict[Any, Any]:
    if not ids:
        return {}
    rows = (await db.execute(text("""
        SELECT id, asset_code, asset_type, attributes, design_id, creation_method FROM net_assets WHERE id = ANY(:ids) AND deleted_at IS NULL
    """), {"ids": list(ids)})).all()
    return {r.id: r for r in rows}


async def _feeders(db: AsyncSession, design_id: Any, fat_id: Any) -> list[Any]:
    """FDTs / FATs / splitters that FEED this FAT."""
    return list((await db.execute(text("""
        SELECT s.id, s.asset_code, s.asset_type, s.attributes, s.creation_method
        FROM net_connections k JOIN net_assets s ON s.id = k.source_asset_id AND s.deleted_at IS NULL
        WHERE k.dest_asset_id = :f AND k.deleted_at IS NULL AND k.connection_type = 'FEED'
          AND (k.design_id = :d OR k.design_id IS NULL)
        ORDER BY k.created_at, k.id
    """), {"f": fat_id, "d": design_id})).all())


async def _fed(db: AsyncSession, design_id: Any, src_id: Any) -> list[Any]:
    """FATs this asset FEEDs, in the order they were linked."""
    return list((await db.execute(text("""
        SELECT t.id, t.asset_code, t.asset_type, t.attributes, t.creation_method
        FROM net_connections k JOIN net_assets t ON t.id = k.dest_asset_id AND t.deleted_at IS NULL
        WHERE k.source_asset_id = :s AND k.deleted_at IS NULL AND k.connection_type = 'FEED'
          AND t.asset_type = 'FAT' AND t.design_id = :d
        ORDER BY k.created_at, k.id
    """), {"s": src_id, "d": design_id})).all())


async def _downstream(db: AsyncSession, design_id: Any, fat_id: Any) -> list[Any]:
    """The FAT and every FAT cascaded after it (cycle-safe)."""
    seen: list[Any] = [fat_id]
    i = 0
    while i < len(seen):
        for r in await _fed(db, design_id, seen[i]):
            if r.id not in seen:
                seen.append(r.id)
        i += 1
    return seen


async def _upstream(db: AsyncSession, design_id: Any, asset_id: Any) -> tuple[list[Any], Any]:
    """Walk feeders up from an asset: (FATs passed, the FDT heading the chain or None)."""
    path: list[Any] = []
    cur = asset_id
    while True:
        feeders = await _feeders(db, design_id, cur)
        fdt = next((f for f in feeders if f.asset_type == "FDT"), None)
        if fdt is not None:
            return path, fdt
        nxt = next((f for f in feeders if f.asset_type == "FAT" and f.id not in path and f.id != asset_id), None)
        if nxt is None:
            return path, None
        path.append(nxt.id)
        cur = nxt.id


async def check_feed(db: AsyncSession, design: Any, src: Any, dst: Any) -> None:
    """Refuse a FEED src → dst that breaks the design's cascading rules (only FDT/FAT → FAT is governed)."""
    if dst.asset_type != "FAT" or src.asset_type not in ("FDT", "FAT"):
        return
    m = mode(design)
    head = src if src.asset_type == "FDT" else (await _upstream(db, design.id, src.id))[1]
    if engine_made(head):
        return
    others = [f for f in await _feeders(db, design.id, dst.id) if f.id != src.id and f.asset_type in ("FDT", "FAT", "SPLITTER")]
    if others:
        raise _bad(f"{dst.asset_code} is already fed by {others[0].asset_code}; a FAT takes one feed. "
                   f"Remove that link first.", status.HTTP_409_CONFLICT)
    if src.asset_type == "FAT":
        if m == ONE_TO_MANY:
            raise _bad(f"This design uses one-to-many cascading: every FAT is fed directly by its FDT, "
                       f"so {src.asset_code} can't feed {dst.asset_code}.")
        if ends_cascade(src.attributes):
            raise _bad(f"{src.asset_code} is a {ratio_label(src.attributes)} FAT: it ends the cascade and can't "
                       f"feed another FAT. Only a 1:9 cascades onward.")
        if src.id in await _downstream(db, design.id, dst.id):
            raise _bad(f"{src.asset_code} is already after {dst.asset_code} in the cascade; the link would make a loop.")
        onward = [f for f in await _fed(db, design.id, src.id) if f.id != dst.id]
        if onward:
            raise _bad(f"{src.asset_code} already cascades to {onward[0].asset_code}; a 1:9 has one cascade port.",
                       status.HTTP_409_CONFLICT)
        before, fdt = await _upstream(db, design.id, src.id)
        length = len(before) + 1 + len(await _downstream(db, design.id, dst.id))
        if fdt is not None and length > MAX_FAT_PER_WING:
            raise _bad(f"That would put {length} FATs in one wing of {fdt.asset_code}; a wing holds at most "
                       f"{MAX_FAT_PER_WING} (e.g. 1:9 → 1:9 → 1:9 → 1:8).")
    elif m == SEQUENTIAL:   # FDT → wing head
        wings = fdt_wings(src.attributes, design)
        heads = [f for f in await _fed(db, design.id, src.id) if f.id != dst.id]
        if len(heads) >= len(wings):
            raise _bad(f"{src.asset_code} ({ratio_label(src.attributes)}{' dual' if is_dual(src.attributes) else ''}) "
                       f"starts {len(wings)} wings ({wings[0]}–{wings[-1]}), all in use. Cascade the FAT from the end "
                       f"of a wing instead.", status.HTTP_409_CONFLICT)


async def _stamp(db: AsyncSession, tr: Any, row: Any, values: dict[str, Any]) -> None:
    """Set (value) or remove (None) the given attributes on a FAT, only when they change."""
    attrs = dict(row.attributes or {})
    new = dict(attrs)
    for k, v in values.items():
        if v is None:
            new.pop(k, None)
        else:
            new[k] = v
    if new == attrs:
        return
    if tr is not None:
        await tr.touch("net_assets", [row.id])
    await db.execute(text("UPDATE net_assets SET attributes = CAST(:a AS jsonb), updated_at = now() WHERE id = :id"),
                     {"a": json.dumps(new), "id": row.id})


async def restamp_fdt(db: AsyncSession, design: Any, tr: Any, fdt: Any) -> None:
    """parent_fdt_code, wing and sequence for every FAT under this FDT, from its links."""
    m = mode(design)
    letters = fdt_wings(fdt.attributes, design)
    # Heads in their recorded order first (link time alone ties inside one transaction), then newly linked ones
    heads = await _fed(db, design.id, fdt.id)
    heads.sort(key=lambda h: _int((h.attributes or {}).get("sequence")) or 10 ** 6
               if m == ONE_TO_MANY or not (h.attributes or {}).get("wing")
               else 0)
    # A head keeps its wing letter (an engine wing stays A or B); new heads take the free letters in order
    wing_of: dict[Any, str] = {}
    for h in heads:
        w = str((h.attributes or {}).get("wing") or "")
        if w in letters and w not in wing_of.values():
            wing_of[h.id] = w
    free = [w for w in letters if w not in wing_of.values()]
    for i, h in enumerate(heads):
        if h.id not in wing_of:
            wing_of[h.id] = free.pop(0) if free else f"X{i + 1}"
    # One to many: a FAT keeps its port number; newly linked ones take the free numbers in order
    port_of: dict[Any, int] = {}
    for h in heads:
        n = _int((h.attributes or {}).get("sequence"))
        if m == ONE_TO_MANY and n and n not in port_of.values() and not (h.attributes or {}).get("wing"):
            port_of[h.id] = n
    free_ports = (n for n in range(1, 10 ** 6) if n not in port_of.values())
    for h in heads:
        if h.id not in port_of:
            port_of[h.id] = next(free_ports)
    for head in heads:
        if m == ONE_TO_MANY:
            await _stamp(db, tr, head, {"parent_fdt_code": fdt.asset_code, "wing": None, "sequence": port_of[head.id]})
            for rid in (await _downstream(db, design.id, head.id))[1:]:   # FATs wrongly cascaded: reported by validation
                row = (await _assets(db, [rid]))[rid]
                await _stamp(db, tr, row, {"parent_fdt_code": fdt.asset_code, "wing": None, "sequence": None})
            continue
        wing = wing_of[head.id]
        chain = await _downstream(db, design.id, head.id)
        rows = await _assets(db, chain)
        for seq, rid in enumerate(chain, start=1):
            if rid in rows:
                await _stamp(db, tr, rows[rid], {"parent_fdt_code": fdt.asset_code, "wing": wing, "sequence": seq})


async def restamp(db: AsyncSession, design: Any, tr: Any, asset_ids: list[Any]) -> None:
    """Re-derive the cascade stamps around these assets after a link was added or removed."""
    done: set[Any] = set()
    for aid in asset_ids:
        a = (await _assets(db, [aid])).get(aid)
        if a is None or a.design_id != design.id:      # live assets are never restamped
            continue
        if a.asset_type == "FDT":
            fdt = a
        elif a.asset_type == "FAT":
            _, fdt = await _upstream(db, design.id, a.id)
        else:
            continue
        if engine_made(fdt):     # pass the engine FDT down a hand-drawn extension, as before
            for rid in await _downstream(db, design.id, a.id) if a.asset_type == "FAT" else []:
                row = (await _assets(db, [rid])).get(rid)
                if row is not None and row.design_id == design.id and engine_made(row) is False:
                    await _stamp(db, tr, row, {"parent_fdt_code": fdt.asset_code})
            continue
        if fdt is not None:
            if fdt.id not in done:
                done.add(fdt.id)
                await restamp_fdt(db, design, tr, fdt)
            continue
        # No FDT heads this chain any more: it carries no FDT, wing or position
        rows = await _assets(db, await _downstream(db, design.id, a.id))
        for r in rows.values():
            if r.asset_type == "FAT":
                await _stamp(db, tr, r, {"parent_fdt_code": None, "wing": None, "sequence": None})


async def restamp_all(db: AsyncSession, design: Any, tr: Any = None) -> None:
    """Every FDT in the design (after the cascading mode changed)."""
    ids = list((await db.execute(text("""
        SELECT id FROM net_assets WHERE design_id = :d AND asset_type = 'FDT' AND deleted_at IS NULL
    """), {"d": design.id})).scalars())
    await restamp(db, design, tr, ids)
