# ============================================================
# OPSYN DESIGN AS-BUILT CHAIN — app/modules/design/asbuilt_chain.py
# Field collection & as-built capture, phase 6 (spec: "Topology, cascade and box-to-box cables").
#
# An accepted ADDED capture becomes a box in the design, placed in its wing's chain (FDT 1:2 → 1:9 → … → 1:8):
#   plan()   where it goes: the chain of the box it connects to (the collector's linked box), the gap on that chain
#            with the least detour that has the linked box at one end -- or the end of the chain when the last box is a
#            1:9. Its ratio comes from the position: inside the chain 1:9, closing the wing 1:8. Positions use the as-built
#            points (a staged capture's asbuilt_geom, else the designed geom), so a 1:8 moved out (ADJUSTED) leaves the
#            gap the field filled.
#   apply()  the box (its field id is its code, C.9; a design code in proposed_code), the cable between its neighbours
#            retired (kept, soft-deleted, with the capture that retired it) and two new cables named by the auto-design
#            naming (device_codes); the feed links follow cascade_rules.check_feed, and restamp() renumbers the wing.
#   Anything outside the topology -- a reverse feed, a wing already holding 3 × 1:9 + 1:8, a gap that does not exist --
#   is flagged on the capture for the reviewer and not applied. Poles and handholes carry no cable in this phase;
#   closures and FDTs are placed as boxes and flagged for their cables to be drawn by hand.
# Called on the as-built design approval (phase 7); plan() is also the reviewer's preview.
# Every box keeps its field id (never changes) and its position-derived stamps (wing, sequence: restamped on any
# chain change). Design codes are counters, not positions, so a box keeps its code when its position changes.
# ============================================================

from __future__ import annotations

import json
import math
import uuid
from typing import Any

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.design import cascade_rules
from app.modules.design.models import Design
from app.modules.fttx_designer.engine.config import MAX_FAT_PER_WING

BOX_CABLES = ("BOX_TO_BOX", "DISTRIBUTION")
CASCADING, CLOSING = "1:9", "1:8"


def _metres(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Equirectangular distance; enough to compare detours a few hundred metres long."""
    lat = math.radians((a[1] + b[1]) / 2)
    return 6371000 * math.hypot(math.radians(b[0] - a[0]) * math.cos(lat), math.radians(b[1] - a[1]))


async def _box(db: AsyncSession, design: Design, asset_id: Any) -> Any:
    return (await db.execute(text("""
        SELECT id, asset_code, proposed_code, asset_type, design_id, attributes, creation_method,
               ST_X(coalesce(asbuilt_geom, geom)) AS lng, ST_Y(coalesce(asbuilt_geom, geom)) AS lat
        FROM net_assets WHERE id = :i AND design_id = :d AND deleted_at IS NULL
    """), {"i": asset_id, "d": design.id})).first()


async def _chain(db: AsyncSession, design: Design, fdt_code: str, wing: str) -> list[Any]:
    rows = (await db.execute(text("""
        SELECT id, asset_code, proposed_code, asset_type, design_id, attributes, creation_method,
               ST_X(coalesce(asbuilt_geom, geom)) AS lng, ST_Y(coalesce(asbuilt_geom, geom)) AS lat
        FROM net_assets WHERE design_id = :d AND deleted_at IS NULL AND asset_type = 'FAT'
          AND capture_status IS DISTINCT FROM 'NOT_INSTALLED'
          AND attributes->>'parent_fdt_code' = :f AND attributes->>'wing' = :w
    """), {"d": design.id, "f": fdt_code, "w": wing})).all()
    return sorted(rows, key=lambda r: int((r.attributes or {}).get("sequence") or 10 ** 6))


async def _fdt(db: AsyncSession, design: Design, code: str) -> Any:
    return (await db.execute(text("""
        SELECT id, asset_code, proposed_code, asset_type, design_id, attributes, creation_method,
               ST_X(coalesce(asbuilt_geom, geom)) AS lng, ST_Y(coalesce(asbuilt_geom, geom)) AS lat
        FROM net_assets WHERE design_id = :d AND deleted_at IS NULL AND asset_type = 'FDT'
          AND (asset_code = :c OR proposed_code = :c)
        ORDER BY (asset_code = :c) DESC LIMIT 1
    """), {"d": design.id, "c": code})).first()


async def _cable_between(db: AsyncSession, design: Design, a: Any, b: Any) -> Any:
    return (await db.execute(text("""
        SELECT id, asset_code, cable_category, fiber_count, route_method, attributes FROM net_cables
        WHERE design_id = :d AND deleted_at IS NULL AND cable_category = ANY(:cats)
          AND ((source_asset_id = :a AND dest_asset_id = :b) OR (source_asset_id = :b AND dest_asset_id = :a))
        LIMIT 1
    """), {"d": design.id, "cats": list(BOX_CABLES), "a": a.id, "b": b.id})).first()


def _flag(code: str, message: str) -> dict[str, Any]:
    return {"code": code, "message": message}


async def plan(db: AsyncSession, design: Design, capture: Any) -> dict[str, Any]:
    """Where an accepted ADDED capture goes. → {applicable, new_type, ratio, between: [a_id, b_id|None], cable_id,
    position, flags}."""
    p = capture.payload
    new_type = p.get("new_type")
    x = tuple((p.get("moved_geometry") or p["geometry"])["coordinates"][:2])
    out: dict[str, Any] = {"applicable": True, "new_type": new_type, "ratio": None, "between": None, "cable_id": None,
                           "position": None, "flags": []}
    if new_type in ("POLE", "HANDHOLE"):
        return out                                                   # optional structures: no cable in this phase
    linked = await _box(db, design, p.get("linked_box_id")) if p.get("linked_box_id") else None
    if linked is None:
        return {**out, "applicable": False, "flags": [_flag("outside_topology", "The box it connects to is gone")]}
    if new_type in ("FDT", "CLOSURE"):
        if new_type == "FDT" and linked.asset_type == "FAT":
            return {**out, "applicable": False,
                    "flags": [_flag("outside_topology", "An FDT fed from a FAT reverses the feed (1:2 → 1:9 → 1:8 only)")]}
        return {**out, "flags": [_flag("cables_by_hand",
                                       f"A new {new_type} is placed; draw its cable to {linked.asset_code} by hand")]}
    # a FAT: its wing is the linked FAT's, or a new wing of the linked FDT
    if linked.asset_type == "FDT":
        code = linked.proposed_code or linked.asset_code
        used = {str((h.attributes or {}).get("wing")) for h in (await db.execute(text("""
            SELECT attributes FROM net_assets WHERE design_id = :d AND deleted_at IS NULL AND asset_type = 'FAT'
              AND attributes->>'parent_fdt_code' = :f
        """), {"d": design.id, "f": code})).all()}
        free = [w for w in cascade_rules.fdt_wings(linked.attributes, design) if w not in used]
        if free:                                                     # the head of a new wing, closing it alone
            return {**out, "ratio": CLOSING, "between": [str(linked.id), None], "fdt_id": str(linked.id),
                    "position": {"wing": free[0], "sequence": 1, "fdt_code": code}}
        return {**out, "applicable": False,
                "flags": [_flag("outside_topology", f"{code} has no free wing; connect the new FAT to a FAT of a wing")]}
    if linked.asset_type != "FAT":
        return {**out, "applicable": False,
                "flags": [_flag("outside_topology", f"A FAT is fed by an FDT or a FAT, not a {linked.asset_type}")]}
    attrs = linked.attributes or {}
    fdt_code, wing = attrs.get("parent_fdt_code"), attrs.get("wing")
    if not fdt_code or not wing:
        return {**out, "applicable": False, "flags": [_flag("outside_topology", f"{linked.asset_code} is in no wing")]}
    fdt = await _fdt(db, design, fdt_code)
    chain = await _chain(db, design, fdt_code, wing)
    if len(chain) >= MAX_FAT_PER_WING:
        return {**out, "applicable": False,
                "flags": [_flag("wing_over_limit", f"Wing {wing} of {fdt_code} already holds {len(chain)} FATs "
                                                   f"(at most three 1:9s and one 1:8)")]}
    nodes = ([fdt] if fdt is not None else []) + chain
    best = None
    for i in range(len(nodes) - 1):                                  # a gap with the linked box at one end
        a, b = nodes[i], nodes[i + 1]
        if linked.id not in (a.id, b.id):
            continue
        detour = _metres((a.lng, a.lat), x) + _metres(x, (b.lng, b.lat)) - _metres((a.lng, a.lat), (b.lng, b.lat))
        if best is None or detour < best[0]:
            best = (detour, a, b, i + 1)
    last = nodes[-1]
    if last.id == linked.id and last.asset_type == "FAT" and not cascade_rules.ends_cascade(last.attributes):
        detour = _metres((last.lng, last.lat), x)                    # the end of a wing whose last box is a 1:9
        if best is None or detour < best[0]:
            best = (detour, last, None, len(nodes))
    if best is None:
        return {**out, "applicable": False,
                "flags": [_flag("outside_topology", f"{linked.asset_code} closes its wing (1:8): a new FAT goes before "
                                                    f"it, between it and the box feeding it")]}
    _, a, b, seq = best
    cable = await _cable_between(db, design, a, b) if b is not None else None
    if b is not None and cable is None:
        return {**out, "applicable": False,
                "flags": [_flag("outside_topology", f"No box-to-box cable joins {a.asset_code} and {b.asset_code}")]}
    return {**out, "ratio": CASCADING if b is not None else CLOSING, "between": [str(a.id), str(b.id) if b else None],
            "cable_id": str(cable.id) if cable else None, "fdt_id": str(fdt.id) if fdt is not None else None,
            "position": {"wing": wing, "sequence": seq, "fdt_code": fdt_code}}


async def apply(db: AsyncSession, design: Design, capture: Any, actor: Any) -> dict[str, Any]:
    """Place one accepted ADDED capture. → the plan, plus what was made; a plan that is not applicable is flagged on
    the capture and nothing changes."""
    from app.modules.design import device_codes, operations, streets
    planned = await plan(db, design, capture)
    if planned["applicable"] and capture.payload.get("placed"):
        return {**planned, "placed": capture.payload["placed"], "reused": True}
    if not planned["applicable"]:
        await _flag_capture(db, capture, planned["flags"])
        return planned
    p = capture.payload
    clash = (await db.execute(text("""
        SELECT asset_code, design_id IS NULL AS live FROM net_assets
        WHERE tenant_id = :t AND asset_type = :k AND asset_code = :c AND deleted_at IS NULL
          AND (design_id IS NULL OR design_id = :d) LIMIT 1
    """), {"t": design.tenant_id, "k": planned["new_type"], "c": p["field_id"], "d": design.id})).first()
    if clash is not None:
        flags = [_flag("field_id_clash", f"{p['field_id']} is already the code of another device "
                                         f"{'in the live network' if clash.live else 'in this design'}")]
        await _flag_capture(db, capture, flags)
        return {**planned, "applicable": False, "flags": planned["flags"] + flags}
    point = (p.get("moved_geometry") or p["geometry"])["coordinates"]
    tr = operations.Tracker(db)
    try:
        async with db.begin_nested():
            design_code = await device_codes.next_code(db, design, "asset", planned["new_type"])
            attrs = {"as_built_added": str(capture.id), **({"splitter_ratio": planned["ratio"]} if planned["ratio"] else {})}
            made = await operations._add_asset(db, design, tr, {"asset_type": planned["new_type"], "lng": point[0],
                                                               "lat": point[1], "asset_code": p["field_id"],
                                                               "attributes": attrs}, actor)
            box = uuid.UUID(made["asset_id"])
            await db.execute(text("""
                UPDATE net_assets SET proposed_code = :pc, capture_status = 'ADDED', lifecycle_status = 'CONSTRUCTION',
                       deployment_id = :dep, asbuilt_geom = geom, design_geom = NULL, updated_at = now()
                WHERE id = :i
            """), {"pc": design_code, "dep": capture.deployment_id, "i": box})
            retired, cables = None, []
            if planned["between"]:
                a_id, b_id = planned["between"]
                old = None
                if planned["cable_id"]:
                    old = (await db.execute(text("SELECT * FROM net_cables WHERE id = :i"), {"i": planned["cable_id"]})).one()
                    await db.execute(text("""
                        UPDATE net_cables SET deleted_at = now(), updated_at = now(),
                               attributes = attributes || jsonb_build_object('retired_by_capture', CAST(:s AS text))
                        WHERE id = :i
                    """), {"i": old.id, "s": str(capture.id)})
                    await db.execute(text("""
                        UPDATE net_connections SET deleted_at = now(), deleted_by = :by, updated_at = now()
                        WHERE design_id = :d AND deleted_at IS NULL
                          AND ((source_asset_id = :a AND dest_asset_id = :b) OR (source_asset_id = :b AND dest_asset_id = :a))
                    """), {"d": design.id, "a": a_id, "b": b_id, "by": getattr(actor, "id", None)})
                    retired = {"id": str(old.id), "code": old.asset_code}
                for src, dst in ((a_id, str(box)), (str(box), b_id)) if b_id else ((a_id, str(box)),):
                    cables.append(await _draw(db, design, tr, src, dst, old, capture, actor))
            await _stamp_engine_wing(db, design, planned, box)
            await streets.attribute(db, design.id, [box])
    except HTTPException as error:                                   # the cascade rules refused: flag, change nothing
        flags = [_flag("outside_topology", str(error.detail))]
        await _flag_capture(db, capture, flags)
        return {**planned, "applicable": False, "flags": planned["flags"] + flags}
    placed = {"asset_id": str(box), "design_code": design_code, "retired_cable": retired, "cables": cables}
    await db.execute(text("""
        UPDATE field_submissions SET target_kind = 'asset', target_id = :a,
               payload = payload || jsonb_build_object('placed', CAST(:pl AS jsonb))
        WHERE id = :s
    """), {"a": box, "pl": json.dumps(placed), "s": capture.id})
    if planned["flags"]:
        await _flag_capture(db, capture, planned["flags"])
    return {**planned, "placed": placed, "reused": False}


async def _draw(db: AsyncSession, design: Design, tr: Any, src: str, dst: str, old: Any, capture: Any, actor: Any) -> dict[str, Any]:
    from app.modules.design import operations
    body = {"cable_category": old.cable_category if old else "BOX_TO_BOX", "fiber_count": old.fiber_count if old else 12,
            "from": {"asset_id": src}, "to": {"asset_id": dst},
            "route": "road" if old is None or old.route_method == "ROAD_GRAPH" else "straight",
            "attributes": {"as_built_added": str(capture.id)}}
    try:
        async with db.begin_nested():
            made = await operations._draw_cable(db, design, tr, body, actor)
    except HTTPException as error:
        if body["route"] != "road" or error.status_code == 409:
            raise
        made = await operations._draw_cable(db, design, tr, {**body, "route": "straight"}, actor)   # no road: a straight line
    await db.execute(text("""
        UPDATE net_cables SET lifecycle_status = 'CONSTRUCTION', deployment_id = :dep, updated_at = now() WHERE id = :i
    """), {"dep": capture.deployment_id, "i": made["cable_id"]})
    await db.execute(text("UPDATE net_connections SET lifecycle_status = 'CONSTRUCTION' WHERE via_cable_id = :i"),
                     {"i": made["cable_id"]})
    return {"id": made["cable_id"], "code": made["asset_code"], "length_m": made["length_m"]}


async def _stamp_engine_wing(db: AsyncSession, design: Design, planned: dict[str, Any], box: uuid.UUID) -> None:
    """restamp() leaves an engine FDT's wings to the engine's stamps; an inserted box still takes its place there:
    it gets the wing and position, and the boxes after it move one place on."""
    if planned["new_type"] != "FAT" or not planned.get("fdt_id"):
        return
    fdt = await _box(db, design, planned["fdt_id"])
    if not cascade_rules.engine_made(fdt):
        return                                                       # restamp_fdt() already renumbered the wing
    pos = planned["position"]
    await db.execute(text("""
        UPDATE net_assets SET attributes = jsonb_set(attributes, '{sequence}', to_jsonb((attributes->>'sequence')::int + 1)),
               updated_at = now()
        WHERE design_id = :d AND deleted_at IS NULL AND asset_type = 'FAT' AND id <> :b
          AND attributes->>'parent_fdt_code' = :f AND attributes->>'wing' = :w
          AND (attributes->>'sequence') ~ '^[0-9]+$' AND (attributes->>'sequence')::int >= :s
    """), {"d": design.id, "b": box, "f": pos["fdt_code"], "w": pos["wing"], "s": pos["sequence"]})
    await db.execute(text("""
        UPDATE net_assets SET attributes = attributes || jsonb_build_object('parent_fdt_code', CAST(:f AS text),
               'wing', CAST(:w AS text), 'sequence', CAST(:s AS int)), updated_at = now() WHERE id = :b
    """), {"b": box, "f": pos["fdt_code"], "w": pos["wing"], "s": pos["sequence"]})


async def _flag_capture(db: AsyncSession, capture: Any, flags: list[dict[str, Any]]) -> None:
    have = {f.get("code") + f.get("message", "") for f in (capture.flags or [])}
    new = [f for f in flags if f["code"] + f["message"] not in have]
    if new:
        await db.execute(text("UPDATE field_submissions SET flags = flags || CAST(:f AS jsonb) WHERE id = :s"),
                         {"f": json.dumps(new), "s": capture.id})


async def pending(db: AsyncSession, design: Design, package_id: Any) -> list[Any]:
    """Accepted ADDED captures of a package not placed yet, oldest first."""
    return (await db.execute(text("""
        SELECT * FROM field_submissions WHERE design_id = :d AND deployment_id = :p AND kind = 'ASBUILT_CAPTURE'
          AND status = 'ACCEPTED' AND payload->>'status' = 'ADDED' AND NOT (payload ? 'placed')
        ORDER BY submitted_at
    """), {"d": design.id, "p": package_id})).all()


async def apply_package(db: AsyncSession, design: Design, package_id: Any, actor: Any) -> list[dict[str, Any]]:
    out = []
    for capture in await pending(db, design, package_id):
        out.append({"submission_id": str(capture.id), **await apply(db, design, capture, actor)})
    return out
