# ============================================================
# OPSYN — network/fibre_paths.py
# Chunk 5.3: fibre and port paths on the live network -- an OLT port, through cable fibres and the splices between
# them, to a FAT's ports -- recorded explicitly and followed hop by hop.
#
#   ports        made on first use from the device's type and capacity (OLT: PON 1..n; splitter: IN 1 + OUT 1..n;
#                FAT: IN 1 + OUT 1..n customer ports; FDT: IN 1 + OUT 1..n termination ports;
#                ODF: 1..n; ONU: PON 1); others have no ports (they splice)
#   fibre ends   a fibre is (cable, fibre no); side A is at the cable's source device, side B at its destination.
#                An end is either terminated on a port of that device (or of a device housed in it: a splitter in an
#                FDT) or joined in a splice there -- once (the database refuses a second use)
#   splices      two fibre ends joined at a device both cables end at, with an optional loss
#   trace        from a port: its fibre to the far end, then what is recorded there; a splitter's input fans out to
#                its outputs, an output leads back up through the input. An end with nothing recorded is reported
#                as open, never guessed. Branches give several paths; loops are cut.
# Recording needs network.edit and writes an audit entry on the device (who, before, after).
# ============================================================

from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.network.topology import fibre_identity
from app.modules.network import cabinet_layout
from app.modules.network.asset_types import CUSTOMER_TYPES

MAX_HOPS = 400
SPLITTER_IN, SPLITTER_OUT, FAT_OUT = "SPLITTER_IN", "SPLITTER_OUT", "FAT_OUT"
OUTPUTS = (SPLITTER_OUT, FAT_OUT)
DEFAULT_PORTS = {"OLT": 16, "SPLITTER": 8, "FAT": 8, "ODF": 24}


def _bad(msg: str, code: int = status.HTTP_422_UNPROCESSABLE_ENTITY) -> HTTPException:
    return HTTPException(code, msg)


def _id(v: Any, what: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(v))
    except (TypeError, ValueError):
        raise _bad(f"{what} is not a valid id") from None


def port_plan(asset_type: str, capacity: int | None, attributes: dict[str, Any] | None) -> list[tuple[str, int, str, str]]:
    """(label, number, port_type, direction) for each port a device of this type has."""
    at = attributes or {}
    if asset_type == "OLT":
        n = capacity or DEFAULT_PORTS["OLT"]
        return [(f"PON {i}", i, "PON", "OUT") for i in range(1, n + 1)]
    if asset_type in ("SPLITTER", "FAT"):
        n = int(at.get("output_ports") or capacity or DEFAULT_PORTS[asset_type])
        out = SPLITTER_OUT if asset_type == "SPLITTER" else FAT_OUT
        return [("IN 1", 1, SPLITTER_IN, "IN")] + [(f"OUT {i}", i, out, "OUT") for i in range(1, n + 1)]
    if asset_type == "FDT" and capacity and capacity > 0:
        # FDT terminations do not imply an optical split. Traces follow recorded
        # splices and the ports of splitters installed in the terminal.
        return [("IN 1", 1, "FDT_IN", "IN")] + [
            (f"OUT {i}", i, "FDT_OUT", "OUT") for i in range(1, capacity + 1)
        ]
    if asset_type == "ODF":
        n = capacity or DEFAULT_PORTS["ODF"]
        return [(str(i), i, "ODF", "BIDI") for i in range(1, n + 1)]
    if asset_type == "ONU":
        return [("PON 1", 1, "PON", "IN")]
    return []


async def _asset(db: AsyncSession, tid: Any, asset_id: Any, lock: bool = False) -> Any:
    r = (await db.execute(text(f"""
        SELECT id, asset_code, asset_type, capacity, attributes, parent_id, cabinet_module_size, lifecycle_status FROM net_assets
        WHERE id = :i AND tenant_id = :t AND design_id IS NULL AND deleted_at IS NULL {'FOR UPDATE' if lock else ''}
    """), {"i": _id(asset_id, "The device"), "t": tid})).first()
    if r is None:
        raise _bad("That device is not in the live network", status.HTTP_404_NOT_FOUND)
    return r


async def ensure_ports(db: AsyncSession, tid: Any, asset: Any) -> None:
    """Create the device's ports from its type and capacity -- only for a device that has none. Ports already recorded
    (seeded, imported, labelled in another way: "PON-1") are the device's ports; nothing is added beside them."""
    plan = port_plan(asset.asset_type, asset.capacity, asset.attributes)
    if not plan or (await db.execute(text("SELECT 1 FROM net_ports WHERE asset_id = :a LIMIT 1"), {"a": asset.id})).first():
        return
    await db.execute(text("""
        INSERT INTO net_ports (tenant_id, asset_id, port_label, port_no, port_type, direction, source_table)
        SELECT :t, :a, x.label, x.no, x.typ, x.dir, 'chunk-5.3'
        FROM jsonb_to_recordset(CAST(:plan AS jsonb)) AS x(label text, no int, typ text, dir text)
        ON CONFLICT (asset_id, port_label) DO NOTHING
    """), {"t": tid, "a": asset.id,
           "plan": json.dumps([{"label": lbl, "no": no, "typ": typ, "dir": d} for lbl, no, typ, d in plan])})


def _fibre(cable_code: str, n: int, width: int | None = None) -> dict[str, Any]:
    identity = fibre_identity(n, width)
    return {**identity, "label": f"{cable_code} fibre {n} ({identity['tube_colour']} tube, {identity['colour']})"}


async def ports(db: AsyncSession, tid: Any, asset_id: Any, *, materialize: bool = True) -> dict[str, Any]:
    """The device's ports, each with the fibre terminated on it (if any), and the cables that end at it or at a
    device it is housed in (what can be connected to its ports)."""
    a = await _asset(db, tid, asset_id)
    if materialize:
        await ensure_ports(db, tid, a)
    rows = (await db.execute(text("""
        SELECT p.id, p.port_label, p.port_no, p.port_type, p.direction, p.status,
               p.attributes->>'connector_type' AS connector_type,
               p.attributes->>'tray_label' AS tray_label,
               p.attributes->>'adapter_label' AS adapter_label,
               p.attributes->>'adapter_position' AS adapter_position,
               e.cable_id, e.fiber_no, e.side, c.asset_code AS cable_code, c.fibres_per_tube,
               peer.port_id AS patch_port_id, pp.port_label AS patch_port_label, claim.kind AS claim_kind
        FROM net_ports p
        LEFT JOIN net_fiber_ends e ON e.port_id = p.id
        LEFT JOIN net_cables c ON c.id = e.cable_id
        LEFT JOIN net_patch_ends patch ON patch.port_id = p.id
        LEFT JOIN net_patch_ends peer ON peer.tenant_id = patch.tenant_id AND peer.patch_id = patch.patch_id AND peer.side <> patch.side
        LEFT JOIN net_ports pp ON pp.id = peer.port_id
        LEFT JOIN net_capacity_claims claim ON claim.port_id = p.id AND claim.tenant_id = p.tenant_id
          AND claim.released_at IS NULL AND (claim.expires_at IS NULL OR claim.expires_at > now())
        WHERE p.asset_id = :a AND p.tenant_id = :t
        ORDER BY CASE WHEN p.port_type IN ('SPLITTER_IN', 'FDT_IN') THEN 0 ELSE 1 END,
                 p.port_no NULLS LAST, p.port_label
    """), {"a": a.id, "t": tid})).all()
    places = await _ancestors(db, a.id)
    cables = (await db.execute(text("""
        SELECT id, asset_code, fiber_count FROM net_cables
        WHERE tenant_id = :t AND design_id IS NULL AND deleted_at IS NULL
          AND (source_asset_id = ANY(:p) OR dest_asset_id = ANY(:p)) ORDER BY asset_code
    """), {"t": tid, "p": places})).all() if rows else []
    result = {"ports": [{"id": str(r.id), "label": r.port_label, "no": r.port_no, "type": r.port_type,
                       "direction": r.direction, "status": r.status,
                       "tray_label": r.tray_label, "adapter_label": r.adapter_label, "adapter_position": r.adapter_position,
                       "connector": (r.connector_type or (a.attributes or {}).get("connector"))
                                    if a.asset_type in ("CABINET", "ODF") else r.connector_type,
                       "patch": {"port_id": str(r.patch_port_id), "label": r.patch_port_label} if r.patch_port_id else None,
                       "fibre": {"cable_id": str(r.cable_id), "cable_code": r.cable_code, "side": r.side,
                                 **_fibre(r.cable_code, r.fiber_no, r.fibres_per_tube)} if r.cable_id else None} for r in rows],
            "cables": [{"id": str(c.id), "code": c.asset_code, "fiber_count": c.fiber_count} for c in cables]}
    if a.asset_type == "CABINET":
        ports_by_id = {port["id"]: port for port in result["ports"]}
        for port in result["ports"]:
            peer = ports_by_id.get(port["patch"]["port_id"]) if port["patch"] else None
            fibres = [port["fibre"], peer["fibre"] if peer else None]
            port["upstream_fibre"] = next((f for f in fibres if f and f["side"] == "B"), None)
            port["downstream_fibre"] = next((f for f in fibres if f and f["side"] == "A"), None)
        plan = (a.attributes or {}).get(cabinet_layout.CONFIGURATION_KEY)
        size = cabinet_layout.module_size(a.capacity, a.cabinet_module_size)
        result["cabinet"] = {
            "design_capacity": a.capacity,
            "module_size": plan["ports_per_tray"] if plan else size,
            "layout_recorded": bool(plan or a.cabinet_module_size is not None),
            "configuration": plan,
            "modules": cabinet_layout.configured_layout(a.id, plan) if plan else
                       cabinet_layout.layout(a.id, a.capacity, size) if size and a.capacity else [],
        }
        cabinet = result["cabinet"]
        states = dict.fromkeys(("available", "occupied", "reserved", "allocated", "faulty"), 0)
        for port, row in zip(result["ports"], rows, strict=True):
            state = ("faulty" if row.status == "FAULTY" else row.claim_kind.lower() if row.claim_kind else
                     "occupied" if row.cable_id or row.patch_port_id or row.status == "USED" else
                     "reserved" if row.status == "RESERVED" else "available")
            port["inventory_state"] = state.capitalize()
            states[state] += 1
        physically_used = {str(r.id) for r in rows if r.cable_id or r.patch_port_id or r.status == "USED"}
        installed = set(ports_by_id)
        for module in cabinet["modules"]:
            ids = {p["id"] for p in module["positions"]}
            module["occupied"] = len(ids & physically_used)
        splice = (await db.execute(text("""
            SELECT coalesce(sum(capacity), 0) AS capacity,
                   (SELECT count(*) FROM net_splices WHERE asset_id = :a AND tenant_id = :t AND tray_id IS NOT NULL) +
                   (SELECT count(*) FROM net_fiber_ends e JOIN net_splice_trays tr ON tr.id = e.termination_tray_id
                    WHERE tr.asset_id = :a AND e.tenant_id = :t) AS occupied
            FROM net_splice_trays WHERE asset_id = :a AND tenant_id = :t
        """), {"a": a.id, "t": tid})).one()
        cabinet["inventory"] = {**states, "design_capacity": a.capacity,
                                "installed": len(rows) if rows or cabinet["layout_recorded"] else None,
                                "termination_trays": len(cabinet["modules"]) if cabinet["layout_recorded"] else None,
                                "adapters": plan["total_adapters"] if plan else None,
                                "terminated": sum(bool(r.cable_id) for r in rows),
                                "patched": sum(bool(r.patch_port_id) for r in rows),
                                "uninstalled": sum(p["id"] not in installed for m in cabinet["modules"] for p in m["positions"])
                                               if cabinet["layout_recorded"] else None,
                                "splice_capacity": splice.capacity, "splice_occupied": splice.occupied,
                                "recorded_utilisation": round(100 * len(physically_used) / len(rows), 1) if rows else None}
    return result


async def set_patch(db: AsyncSession, tid: Any, caller: Any, port_id: Any, peer_id: Any, *,
                    return_inventory: bool = True) -> dict[str, Any] | None:
    """Record an internal patch between two installed cabinet or ODF ports."""
    pid = _id(port_id, "The port")
    peer = _id(peer_id, "The other port") if peer_id is not None else None
    aid = (await db.execute(text("SELECT asset_id FROM net_ports WHERE id = :p AND tenant_id = :t"),
                            {"p": pid, "t": tid})).scalar()
    if aid is None:
        raise _bad("That installed port is not recorded", status.HTTP_404_NOT_FOUND)
    asset = await _asset(db, tid, aid, lock=True)
    if asset.asset_type not in ("CABINET", "ODF") or asset.lifecycle_status == "RETIRED":
        raise _bad("Internal patch cords apply to live cabinets and ODFs")
    rows = (await db.execute(text("""
        SELECT p.id, p.port_label, p.port_type, p.status, p.attributes->>'connector_type' AS connector, e.patch_id
        FROM net_ports p LEFT JOIN net_patch_ends e ON e.port_id = p.id
        WHERE p.asset_id = :a AND p.tenant_id = :t AND p.id = ANY(:ids)
        ORDER BY p.id FOR UPDATE OF p
    """), {"a": aid, "t": tid, "ids": [pid] if peer is None else [pid, peer]})).all()
    by_id = {r.id: r for r in rows}
    port = by_id.get(pid)
    if port is None:
        raise _bad("That installed port is not recorded", status.HTTP_404_NOT_FOUND)
    if peer is None:
        if port.patch_id:
            labels = (await db.execute(text("""
                SELECT p.id, p.port_label FROM net_patch_ends e JOIN net_ports p ON p.id = e.port_id
                WHERE e.tenant_id = :t AND e.patch_id = :i ORDER BY e.side
            """), {"t": tid, "i": port.patch_id})).all()
            await db.execute(text("DELETE FROM net_patch_ends WHERE tenant_id = :t AND patch_id = :i"),
                             {"t": tid, "i": port.patch_id})
            await _audit(db, tid, caller, asset, "patch cord",
                         {"patch_id": str(port.patch_id), "ports": [{"id": str(r.id), "label": r.port_label} for r in labels]}, None)
        return await ports(db, tid, aid) if return_inventory else None
    other = by_id.get(peer)
    if peer == pid or other is None or any(r.port_type not in ("CABINET", "ODF") or r.status == "FAULTY" for r in rows):
        raise _bad("Choose two different, serviceable termination ports on this device")
    default_connector = (asset.attributes or {}).get("connector")
    a_connector = port.connector or default_connector
    b_connector = other.connector or default_connector
    if a_connector and b_connector and str(a_connector).casefold() != str(b_connector).casefold():
        raise _bad("The recorded connectors differ")
    if port.patch_id and port.patch_id == other.patch_id:
        return await ports(db, tid, aid) if return_inventory else None
    if port.patch_id or other.patch_id:
        raise _bad("One of these ports already has a patch cord", status.HTTP_409_CONFLICT)
    patch_id = uuid.uuid4()
    try:
        async with db.begin_nested():
            await db.execute(text("""
                INSERT INTO net_patch_ends (port_id, tenant_id, patch_id, side)
                VALUES (:p, :t, :i, 'A'), (:q, :t, :i, 'B')
            """), {"p": pid, "q": peer, "t": tid, "i": patch_id})
    except IntegrityError:
        raise _bad("One of these ports already has a patch cord", status.HTTP_409_CONFLICT) from None
    await _audit(db, tid, caller, asset, "patch cord", None,
                 {"patch_id": str(patch_id), "ports": [{"id": str(r.id), "label": r.port_label} for r in (port, other)]})
    return await ports(db, tid, aid) if return_inventory else None


async def _cable(db: AsyncSession, tid: Any, cable_id: Any) -> Any:
    r = (await db.execute(text("""
        SELECT id, asset_code, fiber_count, source_asset_id, dest_asset_id FROM net_cables
        WHERE id = :i AND tenant_id = :t AND design_id IS NULL AND deleted_at IS NULL FOR SHARE
    """), {"i": _id(cable_id, "The cable"), "t": tid})).first()
    if r is None:
        raise _bad("That cable is not in the live network", status.HTTP_404_NOT_FOUND)
    return r


async def _ancestors(db: AsyncSession, asset_id: Any) -> list[Any]:
    """The device and the devices it is housed in (a splitter in an FDT in a cabinet ...)."""
    return list((await db.execute(text("""
        WITH RECURSIVE up AS (SELECT id, parent_id, 0 AS depth FROM net_assets WHERE id = :a
                              UNION SELECT n.id, n.parent_id, up.depth + 1 FROM net_assets n JOIN up ON n.id = up.parent_id
                              WHERE up.depth < 10)
        SELECT id FROM up ORDER BY depth
    """), {"a": asset_id})).scalars())


async def _side_at(db: AsyncSession, cable: Any, asset_id: Any, fiber_no: int) -> str:
    """Which end of the cable is at this device (or at one it is housed in): A at the source, B at the destination."""
    if not cable.fiber_count or not 1 <= fiber_no <= cable.fiber_count:
        raise _bad(f"{cable.asset_code} has fibres 1 to {cable.fiber_count}" if cable.fiber_count
                   else f"{cable.asset_code} has no fibre count recorded")
    places = await _ancestors(db, asset_id)
    sides = [s for s, end in (("A", cable.source_asset_id), ("B", cable.dest_asset_id)) if end in places]
    if not sides:
        raise _bad(f"{cable.asset_code} doesn't end here: a fibre is connected only where its cable ends")
    if len(sides) == 2:
        raise _bad(f"Both ends of {cable.asset_code} are here: say which end is meant")
    return sides[0]


async def _audit(db: AsyncSession, tid: Any, caller: Any, asset: Any, field: str, old: Any, new: Any) -> None:
    from app.modules.design.audit import actor_label
    await db.execute(text("""
        INSERT INTO network_audit_log (tenant_id, entity_type, entity_id, entity_code, design_id, action, actor_id,
                                       actor_label, changed_fields, old_data, new_data)
        VALUES (:t, 'asset', :i, :c, NULL, 'update', :a, :l, ARRAY[CAST(:f AS text)], CAST(:o AS jsonb), CAST(:n AS jsonb))
    """), {"t": tid, "i": asset.id, "c": asset.asset_code, "a": getattr(caller, "id", None), "l": actor_label(caller),
           "f": field, "o": json.dumps({field: old}), "n": json.dumps({field: new})})


async def _end_in_use(db: AsyncSession, cable: Any, fiber_no: int, side: str) -> None:
    used = (await db.execute(text("""
        SELECT e.port_id, p.port_label, a.asset_code FROM net_fiber_ends e
        LEFT JOIN net_ports p ON p.id = e.port_id
        LEFT JOIN net_splices s ON s.id = e.splice_id LEFT JOIN net_assets a ON a.id = coalesce(p.asset_id, s.asset_id)
        WHERE e.cable_id = :c AND e.fiber_no = :n AND e.side = :s
    """), {"c": cable.id, "n": fiber_no, "s": side})).first()
    if used:
        where = f"port {used.port_label} of {used.asset_code}" if used.port_id else f"a splice in {used.asset_code}"
        raise _bad(f"{cable.asset_code} fibre {fiber_no} is already connected here, to {where}: disconnect it first",
                   status.HTTP_409_CONFLICT)


async def set_port_fibre(db: AsyncSession, tid: Any, caller: Any, port_id: Any, cable_id: Any,
                         fiber_no: int | None, *, return_inventory: bool = True) -> dict[str, Any] | None:
    """Terminate a fibre on a port (cable_id None: disconnect the port)."""
    p = (await db.execute(text("""
        SELECT p.id, p.port_label, p.asset_id FROM net_ports p JOIN net_assets a ON a.id = p.asset_id
        WHERE p.id = :i AND p.tenant_id = :t AND a.design_id IS NULL AND a.deleted_at IS NULL FOR UPDATE OF p
    """), {"i": _id(port_id, "The port"), "t": tid})).first()
    if p is None:
        raise _bad("That port is not in the live network", status.HTTP_404_NOT_FOUND)
    asset = await _asset(db, tid, p.asset_id)
    if cable_id is not None and asset.asset_type == "CABINET" and asset.lifecycle_status == "RETIRED":
        raise _bad("A fibre cannot be attached to a retired cabinet", status.HTTP_409_CONFLICT)
    old = (await db.execute(text("""
        SELECT c.id AS cable_id, c.asset_code, e.fiber_no
        FROM net_fiber_ends e JOIN net_cables c ON c.id = e.cable_id WHERE e.port_id = :p
    """), {"p": p.id})).first()
    new = None
    if cable_id is not None and type(fiber_no) is not int:
        raise _bad("Say which fibre (its number)")
    if cable_id is not None and old and old.cable_id == _id(cable_id, "The cable") and old.fiber_no == fiber_no:
        return await ports(db, tid, asset.id) if return_inventory else None
    try:
        async with db.begin_nested():
            await db.execute(text("DELETE FROM net_fiber_ends WHERE port_id = :p"), {"p": p.id})
            if cable_id is not None:
                cable = await _cable(db, tid, cable_id)
                side = await _side_at(db, cable, p.asset_id, fiber_no)
                await _end_in_use(db, cable, fiber_no, side)
                await db.execute(text("""
                    INSERT INTO net_fiber_ends (tenant_id, cable_id, fiber_no, side, port_id, created_by)
                    VALUES (:t, :c, :n, :s, :p, :by)
                """), {"t": tid, "c": cable.id, "n": fiber_no, "s": side, "p": p.id, "by": getattr(caller, "id", None)})
                new = f"{cable.asset_code} fibre {fiber_no}"
    except IntegrityError:
        raise _bad("The fibre end was just connected elsewhere", status.HTTP_409_CONFLICT) from None
    old_s = f"{old.asset_code} fibre {old.fiber_no}" if old else None
    if old_s != new:
        await _audit(db, tid, caller, asset, f"port {p.port_label}", old_s, new)
    await db.execute(text("UPDATE net_ports SET status = CASE WHEN :used THEN 'USED' ELSE 'FREE' END, updated_at = now() "
                          "WHERE id = :p AND status IN ('FREE', 'USED')"), {"p": p.id, "used": new is not None})
    return await ports(db, tid, asset.id) if return_inventory else None


async def splices(db: AsyncSession, tid: Any, asset_id: Any) -> dict[str, Any]:
    """The splices made in a device, and the cables that end there (what can be spliced)."""
    a = await _asset(db, tid, asset_id)
    rows = (await db.execute(text("""
        SELECT s.id, s.loss_db::float8 AS loss_db, s.note, s.created_at, s.tray_id, s.position_no,
               e.cable_id, c.asset_code, c.fibres_per_tube, e.fiber_no, e.side
        FROM net_splices s JOIN net_fiber_ends e ON e.splice_id = s.id JOIN net_cables c ON c.id = e.cable_id
        WHERE s.asset_id = :a AND s.tenant_id = :t ORDER BY s.created_at, s.id, e.created_at   -- each splice: as recorded
    """), {"a": a.id, "t": tid})).all()
    out: dict[Any, dict[str, Any]] = {}
    for r in rows:
        sp = out.setdefault(r.id, {"id": str(r.id), "loss_db": r.loss_db, "note": r.note, "ends": [],
                                   "tray_id": str(r.tray_id) if r.tray_id else None, "position_no": r.position_no})
        sp["ends"].append({"cable_id": str(r.cable_id), "cable_code": r.asset_code, "side": r.side,
                           **_fibre(r.asset_code, r.fiber_no, r.fibres_per_tube)})
    cables = (await db.execute(text("""
        SELECT id, asset_code, fiber_count FROM net_cables
        WHERE tenant_id = :t AND design_id IS NULL AND deleted_at IS NULL AND (source_asset_id = :a OR dest_asset_id = :a)
        ORDER BY asset_code
    """), {"a": a.id, "t": tid})).all()
    trays = (await db.execute(text("""
        SELECT tr.id, tr.tray_no, tr.capacity, count(s.id) +
            (SELECT count(*) FROM net_fiber_ends e WHERE e.termination_tray_id = tr.id AND e.tenant_id = :t) AS occupied
        FROM net_splice_trays tr LEFT JOIN net_splices s ON s.tray_id = tr.id AND s.tenant_id = tr.tenant_id
        WHERE tr.tenant_id = :t AND tr.asset_id = :i
        GROUP BY tr.id ORDER BY tr.tray_no
    """), {"t": tid, "i": a.id})).all()
    plan = (a.attributes or {}).get(cabinet_layout.CONFIGURATION_KEY)
    terminations = (await db.execute(text("""
        SELECT e.termination_tray_id, e.termination_position, p.id, p.port_label,
               c.asset_code, c.id AS cable_id, c.fibres_per_tube, e.fiber_no, e.side
        FROM net_fiber_ends e JOIN net_ports p ON p.id = e.port_id JOIN net_cables c ON c.id = e.cable_id
        JOIN net_splice_trays tr ON tr.id = e.termination_tray_id
        WHERE tr.asset_id = :a AND tr.tenant_id = :t ORDER BY e.termination_position
    """), {"a": a.id, "t": tid})).all() if trays else []
    by_tray: dict[Any, list] = {}
    for r in terminations:
        by_tray.setdefault(r.termination_tray_id, []).append({
            "position_no": r.termination_position, "port_id": str(r.id), "port_label": r.port_label,
            "fibre": {"cable_id": str(r.cable_id), "cable_code": r.asset_code, "side": r.side,
                      **_fibre(r.asset_code, r.fiber_no, r.fibres_per_tube)},
        })
    return {"splices": list(out.values()),
            "trays": [{"id": str(r.id), "no": r.tray_no, "capacity": r.capacity, "occupied": r.occupied,
                       "terminations": by_tray.get(r.id, []),
                       **({"label": f"ST{r.tray_no:02d}",
                           "termination_tray_label": f"T{r.tray_no:02d}" if plan["arrangement"] == "integrated"
                           and r.tray_no <= min(plan["termination_trays"], plan["distribution_trays"]) else None} if plan else {})}
                      for r in trays],
            "cables": [{"id": str(c.id), "code": c.asset_code, "fiber_count": c.fiber_count} for c in cables]}


async def add_splice_tray(db: AsyncSession, tid: Any, caller: Any, asset_id: Any,
                          tray_no: Any, capacity: Any) -> dict[str, Any]:
    asset = await _asset(db, tid, asset_id, lock=True)
    if asset.asset_type not in ("CABINET", "CLOSURE", "FDT") or asset.lifecycle_status == "RETIRED":
        raise _bad("Splice trays apply to live cabinets, closures and FDTs")
    if type(tray_no) is not int or not 1 <= tray_no <= 9999:
        raise _bad("Tray number must be a whole number from 1 to 9999")
    if type(capacity) is not int or not 1 <= capacity <= 288:
        raise _bad("Tray capacity must be a whole number from 1 to 288")
    tray = (await db.execute(text("""
        INSERT INTO net_splice_trays (tenant_id, asset_id, tray_no, capacity, created_by)
        VALUES (:t, :a, :n, :cap, :by)
        ON CONFLICT (tenant_id, asset_id, tray_no) DO NOTHING RETURNING id
    """), {"t": tid, "a": asset.id, "n": tray_no, "cap": capacity, "by": getattr(caller, "id", None)})).scalar()
    if tray is None:
        raise _bad("A splice tray with this number is already recorded", status.HTTP_409_CONFLICT)
    await _audit(db, tid, caller, asset, "splice trays", None,
                 {"id": str(tray), "tray_no": tray_no, "capacity": capacity})
    return await splices(db, tid, asset.id)


async def add_splice(db: AsyncSession, tid: Any, caller: Any, asset_id: Any, a_end: dict[str, Any],
                     b_end: dict[str, Any], loss_db: Any = None, note: str | None = None, *,
                     tray_id: Any = None, position_no: Any = None,
                     return_inventory: bool = True) -> dict[str, Any] | None:
    asset = await _asset(db, tid, asset_id, lock=True)
    tray, tray_uuid = None, None
    if tray_id is not None or position_no is not None:
        if type(position_no) is not int or not 1 <= position_no <= 288:
            raise _bad("Choose a position within a recorded splice tray on this device")
        tray_uuid = _id(tray_id, "The splice tray")
        tray = (await db.execute(text("""
            SELECT tr.tray_no, tr.capacity, coalesce(s.id, e.id) AS occupant
            FROM net_splice_trays tr LEFT JOIN net_splices s ON s.tray_id = tr.id AND s.position_no = :n
            LEFT JOIN net_fiber_ends e ON e.termination_tray_id = tr.id AND e.termination_position = :n
            WHERE tr.id = :i AND tr.tenant_id = :t AND tr.asset_id = :a
        """), {"i": tray_uuid, "n": position_no, "t": tid, "a": asset.id})).first()
        if not tray or position_no > tray.capacity:
            raise _bad("Choose a position within a recorded splice tray on this device")
        if tray.occupant:
            raise _bad("This splice position is already occupied", status.HTTP_409_CONFLICT)
    ends = []
    for e in (a_end, b_end):
        if not isinstance(e, dict) or type(e.get("fiber_no")) is not int:
            raise _bad("Each side of a splice names a cable and a fibre number")
        cable = await _cable(db, tid, e.get("cable_id"))
        if asset.id not in (cable.source_asset_id, cable.dest_asset_id):
            raise _bad(f"{cable.asset_code} doesn't end at {asset.asset_code}: fibres are spliced where cables end")
        side = await _side_at(db, cable, asset.id, e["fiber_no"])
        ends.append((cable, e["fiber_no"], side))
    if (ends[0][0].id, ends[0][1], ends[0][2]) == (ends[1][0].id, ends[1][1], ends[1][2]):
        raise _bad("A fibre isn't spliced to itself")
    for cable, n, side in ends:
        await _end_in_use(db, cable, n, side)
    if loss_db is not None and (not isinstance(loss_db, (int, float)) or not 0 <= loss_db <= 30):
        raise _bad("loss_db is a measured loss from 0 to 30 dB")
    sid = (await db.execute(text("""
        INSERT INTO net_splices (tenant_id, asset_id, loss_db, note, created_by, tray_id, position_no)
        VALUES (:t, :a, :l, :n, :by, :tray, :pos) RETURNING id
    """), {"t": tid, "a": asset.id, "l": loss_db, "n": (note or "").strip() or None, "by": getattr(caller, "id", None),
           "tray": tray_uuid, "pos": position_no})).scalar_one()
    for cable, n, side in ends:
        await db.execute(text("""
            INSERT INTO net_fiber_ends (tenant_id, cable_id, fiber_no, side, splice_id, created_by, created_at)
            VALUES (:t, :c, :n, :s, :sp, :by, clock_timestamp())
        """), {"t": tid, "c": cable.id, "n": n, "s": side, "sp": sid, "by": getattr(caller, "id", None)})
    label = " to ".join(f"{c.asset_code} fibre {n}" for c, n, _ in ends)
    location = f" at tray {tray.tray_no} position {position_no}" if tray else ""
    await _audit(db, tid, caller, asset, "splices", None, f"spliced {label}{location}")
    return await splices(db, tid, asset.id) if return_inventory else None


async def update_splice(db: AsyncSession, tid: Any, caller: Any, splice_id: Any,
                        loss: Any, note: Any) -> dict[str, Any]:
    row = (await db.execute(text("""
        SELECT id, asset_id, loss_db::float8 AS loss_db, note FROM net_splices
        WHERE id = :i AND tenant_id = :t
    """), {"i": _id(splice_id, "The splice"), "t": tid})).first()
    if row is None:
        raise _bad("That splice is not recorded", status.HTTP_404_NOT_FOUND)
    asset = await _asset(db, tid, row.asset_id, lock=True)
    if asset.lifecycle_status == "RETIRED":
        raise _bad("A retired device cannot be edited")
    if loss is not None and (type(loss) not in (float, int) or not 0 <= loss <= 30):
        raise _bad("Splice loss must be between 0 and 30 dB")
    if note is not None and (not isinstance(note, str) or len(note) > 1000):
        raise _bad("Splice notes must be text up to 1000 characters")
    before = (await db.execute(text("""
        SELECT loss_db::float8 AS loss_db, note FROM net_splices WHERE id = :i AND tenant_id = :t FOR UPDATE
    """), {"i": row.id, "t": tid})).first()
    if before is None:
        raise _bad("That splice is no longer recorded", status.HTTP_404_NOT_FOUND)
    changed = (await db.execute(text("""
        UPDATE net_splices SET loss_db = :loss, note = :note WHERE id = :i AND tenant_id = :t RETURNING id
    """), {"loss": loss, "note": note, "i": row.id, "t": tid})).scalar()
    if changed is None:
        raise _bad("That splice is no longer recorded", status.HTTP_404_NOT_FOUND)
    await _audit(db, tid, caller, asset, "splice measurements",
                 {"splice_id": str(row.id), "loss_db": before.loss_db, "note": before.note},
                 {"splice_id": str(row.id), "loss_db": loss, "note": note})
    return await splices(db, tid, asset.id)


async def remove_splice(db: AsyncSession, tid: Any, caller: Any, splice_id: Any) -> dict[str, Any]:
    s = (await db.execute(text("SELECT id, asset_id FROM net_splices WHERE id = :i AND tenant_id = :t"),
                          {"i": _id(splice_id, "The splice"), "t": tid})).first()
    if s is None:
        raise _bad("That splice is not recorded", status.HTTP_404_NOT_FOUND)
    asset = await _asset(db, tid, s.asset_id, lock=True)
    ends = (await db.execute(text("""
        SELECT c.asset_code, e.fiber_no, tr.tray_no, s.position_no
        FROM net_fiber_ends e JOIN net_cables c ON c.id = e.cable_id JOIN net_splices s ON s.id = e.splice_id
        LEFT JOIN net_splice_trays tr ON tr.id = s.tray_id
        WHERE e.splice_id = :s ORDER BY c.asset_code, e.fiber_no
    """), {"s": s.id})).all()
    await db.execute(text("DELETE FROM net_splices WHERE id = :s"), {"s": s.id})       # its ends go with it
    label = " to ".join(f"{e.asset_code} fibre {e.fiber_no}" for e in ends)
    if ends and ends[0].tray_no is not None:
        label += f" at tray {ends[0].tray_no} position {ends[0].position_no}"
    await _audit(db, tid, caller, asset, "splices", label, None)
    return await splices(db, tid, asset.id)


# ── Trace ────────────────────────────────────────────────────

async def _port_row(db: AsyncSession, tid: Any, port_id: Any) -> Any:
    return (await db.execute(text("""
        SELECT p.id, p.port_label, p.port_type, p.asset_id, a.asset_code, a.asset_type,
               t.tray_no, e.termination_position
        FROM net_ports p JOIN net_assets a ON a.id = p.asset_id
        LEFT JOIN net_fiber_ends e ON e.port_id = p.id
        LEFT JOIN net_splice_trays t ON t.id = e.termination_tray_id
        WHERE p.id = :p AND p.tenant_id = :t AND a.tenant_id = :t AND a.design_id IS NULL AND a.deleted_at IS NULL
    """), {"p": port_id, "t": tid})).first()


def _port_hop(p: Any) -> dict[str, Any]:
    return {"kind": "port", "asset_id": str(p.asset_id), "asset_code": p.asset_code, "asset_type": p.asset_type,
            "port_id": str(p.id), "port": p.port_label, "port_type": p.port_type,
            **({"tray_no": p.tray_no, "position_no": p.termination_position} if p.tray_no is not None else {})}


async def trace(db: AsyncSession, tid: Any, port_id: Any, direction: str | None = None) -> dict[str, Any]:
    """Every path from this port: a list of paths, each a list of hops (port, fibre, splice, splitter, open)."""
    start = (await db.execute(text("""
        SELECT p.id FROM net_ports p JOIN net_assets a ON a.id = p.asset_id
        WHERE p.id = :i AND p.tenant_id = :t AND a.design_id IS NULL AND a.deleted_at IS NULL
    """), {"i": _id(port_id, "The port"), "t": tid})).scalar()
    if start is None:
        raise _bad("That port is not in the live network", status.HTTP_404_NOT_FOUND)
    return await _trace(db, tid, direction, start=start)


async def trace_core(db: AsyncSession, tid: Any, cable_id: Any, fiber_no: int, direction: str) -> dict[str, Any]:
    cable = await _cable(db, tid, cable_id)
    if not cable.fiber_count or not 1 <= fiber_no <= cable.fiber_count:
        raise _bad("That fibre is outside the recorded cable capacity", status.HTTP_404_NOT_FOUND)
    return await _trace(db, tid, direction, core=(cable.id, fiber_no))


async def _trace(db: AsyncSession, tid: Any, direction: str | None, *,
                 start: uuid.UUID | None = None, core: tuple[uuid.UUID, int] | None = None) -> dict[str, Any]:
    paths: list[list[dict[str, Any]]] = []
    budget = [MAX_HOPS]

    async def other_ports(asset_id: Any, types: tuple[str, ...]) -> list[Any]:
        return list((await db.execute(text("""
            SELECT p.id FROM net_ports p WHERE p.asset_id = :a AND p.port_type = ANY(:ty) ORDER BY p.port_no, p.port_label
        """), {"a": asset_id, "ty": list(types)})).scalars())

    initial_side = {"upstream": "B", "downstream": "A"}.get(direction)

    async def at_port(pid: Any, path: list[dict[str, Any]], via_fibre: bool, required_side: str | None = None) -> None:
        """At a port: arrived through a fibre (via_fibre) or started / reached inside a splitter."""
        budget[0] -= 1
        if budget[0] <= 0:
            paths.append(path + [{"kind": "limit", "detail": "Trace traversal limit reached"}])
            return
        p = await _port_row(db, tid, pid)
        if p is None:
            paths.append(path + [{"kind": "open", "detail": "A connected port is missing from the live network"}])
            return
        if any(h.get("port_id") == str(p.id) for h in path):
            paths.append(path + [_port_hop(p), {"kind": "loop", "detail": "This path returns to a port already on it"}])
            return
        here = path + [_port_hop(p)]

        async def follow_patch(side: str | None = None) -> bool:
            patch = (await db.execute(text("""
                SELECT peer.port_id, e.patch_id FROM net_patch_ends e
                JOIN net_patch_ends peer ON peer.tenant_id = e.tenant_id AND peer.patch_id = e.patch_id AND peer.side <> e.side
                WHERE e.port_id = :p AND e.tenant_id = :t
            """), {"p": pid, "t": tid})).first()
            if patch is None:
                return False
            await at_port(patch.port_id, here + [{"kind": "patch", "asset_code": p.asset_code,
                                                 "patch_id": str(patch.patch_id)}], via_fibre=False, required_side=side)
            return True

        async def fan_out() -> None:                     # a splitter's input feeds every output
            outs = await other_ports(p.asset_id, OUTPUTS)
            split = here + [{"kind": "splitter", "asset_code": p.asset_code, "detail": f"1 to {len(outs)}"}]
            if not outs:
                paths.append(split)
            for o in outs:
                await at_port(o, split, via_fibre=False)
                if budget[0] <= 0:
                    break

        async def up_through_input() -> bool:            # an output is fed through the splitter's input
            ins = await other_ports(p.asset_id, (SPLITTER_IN,))
            if ins:
                await at_port(ins[0], here + [{"kind": "splitter", "asset_code": p.asset_code, "detail": "fed through its input"}],
                              via_fibre=False)
            return bool(ins)

        if via_fibre:
            if p.port_type == SPLITTER_IN and direction != "upstream":
                await fan_out()
            elif p.port_type in OUTPUTS and direction != "downstream" and await up_through_input():
                pass
            elif p.port_type in ("CABINET", "ODF") and await follow_patch():
                pass
            else:
                expected = ((direction == "upstream" and p.asset_type == "OLT")
                            or (direction == "downstream" and p.asset_type in CUSTOMER_TYPES))
                if direction and not expected:
                    here.append({"kind": "open", "detail": f"No further {direction} connection recorded at {p.asset_code} {p.port_label}"})
                paths.append(here)
            return
        end = await _fibre_at(p.id)
        if end and required_side and end.side != required_side:
            if not path and await follow_patch(required_side):
                return
            paths.append(here + [{"kind": "open", "detail": f"No {direction} fibre recorded on this port"}])
            return
        if end is not None:
            await along(end.cable_id, end.fiber_no, end.side, here)
        elif not path and p.port_type in ("CABINET", "ODF") and await follow_patch(required_side):
            pass
        elif not path and p.port_type == SPLITTER_IN and direction != "upstream":
            await fan_out()                              # started at an input with nothing upstream recorded: go down
        elif not path and p.port_type in OUTPUTS and direction != "downstream" and await up_through_input():
            pass                                         # started at a free output: go up
        elif path and p.port_type in OUTPUTS:
            paths.append(here + [{"kind": "free", "detail": "Free port: no fibre on it"}])
        else:
            paths.append(here + [{"kind": "open", "detail": f"No fibre recorded on {p.asset_code} {p.port_label}"}])

    async def _fibre_at(pid: Any) -> Any:
        return (await db.execute(text("SELECT cable_id, fiber_no, side FROM net_fiber_ends WHERE port_id = :p"),
                                 {"p": pid})).first()

    async def along(cable_id: Any, n: int, from_side: str, path: list[dict[str, Any]]) -> None:
        """Along a fibre from one end to the other, then on."""
        budget[0] -= 1
        if budget[0] <= 0:
            paths.append(path + [{"kind": "limit", "detail": "Trace traversal limit reached"}])
            return
        c = (await db.execute(text("""
            SELECT c.asset_code, c.fibres_per_tube, c.source_asset_id, c.dest_asset_id, s.asset_code AS src, d.asset_code AS dst
            FROM net_cables c LEFT JOIN net_assets s ON s.id = c.source_asset_id LEFT JOIN net_assets d ON d.id = c.dest_asset_id
            WHERE c.id = :c AND c.tenant_id = :t AND c.design_id IS NULL AND c.deleted_at IS NULL
        """), {"c": cable_id, "t": tid})).first()
        if c is None:
            paths.append(path + [{"kind": "open", "detail": "The connected cable is missing from the live network"}])
            return
        if any(h.get("cable_id") == str(cable_id) and h.get("fiber_no") == n for h in path):
            paths.append(path + [{"kind": "loop", "detail": f"{c.asset_code} fibre {n} is already on this path"}])
            return
        far = "B" if from_side == "A" else "A"
        far_code = c.dst if far == "B" else c.src
        here = path + [{"kind": "fibre", "cable_id": str(cable_id), "cable_code": c.asset_code, "from_side": from_side,
                        "to": far_code, **_fibre(c.asset_code, n, c.fibres_per_tube)}]
        end = (await db.execute(text("""
            SELECT port_id, splice_id FROM net_fiber_ends WHERE cable_id = :c AND fiber_no = :n AND side = :s
        """), {"c": cable_id, "n": n, "s": far})).first()
        if end is None:
            paths.append(here + [{"kind": "open", "detail": f"Nothing recorded at {far_code or 'the far end'} for {c.asset_code} fibre {n}"}])
            return
        if end.port_id:
            await at_port(end.port_id, here, via_fibre=True)
            return
        other = (await db.execute(text("""
            SELECT e.cable_id, e.fiber_no, e.side, s.loss_db::float8 AS loss_db, a.asset_code, tr.tray_no, s.position_no
            FROM net_fiber_ends e JOIN net_splices s ON s.id = e.splice_id JOIN net_assets a ON a.id = s.asset_id
            LEFT JOIN net_splice_trays tr ON tr.id = s.tray_id
            WHERE e.splice_id = :sp AND NOT (e.cable_id = :c AND e.fiber_no = :n AND e.side = :s)
        """), {"sp": end.splice_id, "c": cable_id, "n": n, "s": far})).first()
        if other is None:
            paths.append(here + [{"kind": "open", "detail": "A splice with one side recorded"}])
            return
        await along(other.cable_id, other.fiber_no, other.side,
                    here + [{"kind": "splice", "asset_code": other.asset_code, "splice_id": str(end.splice_id),
                             "loss_db": other.loss_db, "tray_no": other.tray_no, "position_no": other.position_no}])

    if core is not None:
        await along(*core, "B" if direction == "upstream" else "A", [])
    else:
        await at_port(start, [], via_fibre=False, required_side=initial_side)
    complete = all(path[-1]["kind"] not in ("open", "loop", "limit") for path in paths)
    terminal_kinds = {path[-1]["kind"] for path in paths}
    if "loop" in terminal_kinds:
        completion = "invalid_topology"
    elif complete:
        completion = "complete"
    elif all(len(path) == 2 and path[-1]["kind"] == "open" for path in paths):
        completion = "disconnected"
    else:
        completion = "partial"
    routes = {}
    cable_ids = {uuid.UUID(h["cable_id"]) for path in paths for h in path if h["kind"] == "fibre"}
    if direction and cable_ids:
        route_rows = (await db.execute(text("""
            SELECT id, ST_AsGeoJSON(geom, 7) AS geom FROM net_cables
            WHERE tenant_id = :t AND id = ANY(:ids) AND deleted_at IS NULL AND design_id IS NULL
              AND route_method IN ('MANUAL_GEOMETRY', 'IMPORTED')
              AND GeometryType(geom) IN ('LINESTRING', 'MULTILINESTRING') AND NOT ST_IsEmpty(geom)
        """), {"t": tid, "ids": list(cable_ids)})).all()
        routes = {str(r.id): json.loads(r.geom) for r in route_rows}
    return {"trace_id": str(uuid.uuid4()), "port_id": str(start) if start else None,
            "start_core": {"cable_id": str(core[0]), "fiber_no": core[1]} if core else None,
            "direction": direction, "routes": routes,
            "paths": paths, "complete": complete, "completion": completion,
            "loss_db": [round(sum(h.get("loss_db") or 0 for h in p if h["kind"] == "splice"), 3) for p in paths]}
