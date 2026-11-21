# ============================================================
# OPSYN — design/containment_ops.py
# Chunk 5.2 (DC-43): the design operations that record containment and support -- every one names what it relates;
# nothing is related because of where it is drawn.
#
#   ADD_DUCT          a duct between two structures (chamber, handhole, cabinet, building, pole riser), drawn straight,
#                     along the roads, or through given points; size, sub-ducts, ownership
#   EDIT_DUCT_GEOM    redraw a duct's line (its ends stay its end structures)
#   DELETE_DUCT       refused while a cable runs through it (name them; take the cables out first)
#   ROUTE_IN_DUCTS    the duct sections a cable of the design runs through, in order -- consecutive ducts must share a
#                     recorded end structure; a sub-duct within the duct's count; an empty list takes it out of ducts
#   MOUNT / UNMOUNT   a box of the design on a pole of the design or the live network
#   HOUSE             a device of the design housed in another (parent_id), or taken out (host_id null)
# Each goes through the operation log (undo/redo) like every other edit.
# ============================================================

from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi import status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.design.models import Design
from app.modules.network import containment
from app.modules.network.codes import format_code


async def _next_duct_code(db: AsyncSession, tid: uuid.UUID) -> str:
    """DCT-0001…: one past the highest used by the tenant (live, design, deleted, or only in the audit trail)."""
    prefix = containment.DUCT_PREFIX
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"netcode:{tid}:net_ducts:{prefix}"})
    pat = f"^{prefix}-([0-9]+)$"
    highest = (await db.execute(text("""
        SELECT coalesce(max(substring(code FROM :pat)::bigint), 0) FROM (
            SELECT asset_code AS code FROM net_ducts WHERE tenant_id = :t AND asset_code ~ :pat
            UNION ALL SELECT entity_code FROM network_audit_log WHERE tenant_id = :t AND entity_type = 'duct' AND entity_code ~ :pat
        ) used
    """), {"t": tid, "pat": pat})).scalar_one()
    return format_code(prefix, int(highest) + 1)


def ops(h: Any) -> dict[str, Any]:
    """The operations, built on operations.py's helpers (`h` is that module: _bad, _uuid, _asset, _cable, _point, …)."""

    async def duct(db: AsyncSession, design: Design, duct_id: Any, *, live_ok: bool = False) -> Any:
        did = h._uuid(duct_id, "The duct")
        r = (await db.execute(text("""
            SELECT id, asset_code, design_id, from_asset_id, to_asset_id, subduct_count FROM net_ducts
            WHERE id = :id AND tenant_id = :t AND deleted_at IS NULL AND (design_id = :d OR (:live AND design_id IS NULL))
        """), {"id": did, "t": design.tenant_id, "d": design.id, "live": live_ok})).first()
        if r is None:
            raise h._bad("That duct is not in this design" + (" or the live network" if live_ok else ""),
                         status.HTTP_404_NOT_FOUND)
        return r

    async def end(db: AsyncSession, design: Design, ref: Any, label: str) -> Any:
        if not isinstance(ref, dict) or not ref.get("asset_id"):
            raise h._bad(f"Give the duct's {label}: a chamber, handhole, cabinet, building or pole")
        a = await h._asset(db, design, ref["asset_id"], live_ok=True)
        if why := containment.why_not_duct_end(a.asset_type):
            raise h._bad(why)
        return a

    def size_fields(p: dict[str, Any]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        if "size_mm" in p:
            v = p["size_mm"]
            if v is not None and (not isinstance(v, int) or not 10 <= v <= 2000):
                raise h._bad("size_mm must be a whole number from 10 to 2000")
            out["size_mm"] = v
        if "subduct_count" in p:
            v = p["subduct_count"]
            if not isinstance(v, int) or not 1 <= v <= 48:
                raise h._bad("subduct_count must be a whole number from 1 to 48")
            out["subduct_count"] = v
        if "ownership" in p:
            v = p["ownership"]
            if v is not None and v not in containment.OWNERSHIP:
                raise h._bad(f"ownership must be one of {', '.join(containment.OWNERSHIP)}")
            out["ownership"] = v
        return out

    def line(coords: Any) -> list[list[float]]:
        if not isinstance(coords, list):
            raise h._bad("coordinates must be a list of [lng, lat]")
        return h._dedupe([list(h._point({"lng": x[0], "lat": x[1]})) for x in coords
                          if isinstance(x, (list, tuple)) and len(x) >= 2])

    async def add_duct(db: AsyncSession, design: Design, tr: Any, p: dict[str, Any], actor: Any) -> dict[str, Any]:
        a = await end(db, design, p.get("from"), "start")
        b = await end(db, design, p.get("to"), "end")
        if a.id == b.id:
            raise h._bad("A duct runs between two different structures")
        pa, pb = (float(a.lng), float(a.lat)), (float(b.lng), float(b.lat))
        route = p.get("route") or "straight"
        if p.get("coordinates") is not None:
            coords = line(p["coordinates"])
            coords[0], coords[-1] = list(pa), list(pb)          # its ends are its end structures
        elif route == "road":
            coords = await h._road_line(db, design, pa, pb)
        elif route == "straight":
            coords = [list(pa), list(pb)]
        else:
            raise h._bad("route must be road or straight")
        coords = h._dedupe(coords)
        fields = {"size_mm": None, "subduct_count": 1, "ownership": "OWNED", **size_fields(p)}
        code = (p.get("asset_code") or "").strip() or await _next_duct_code(db, design.tenant_id)
        if (await db.execute(text("SELECT 1 FROM net_ducts WHERE design_id = :d AND asset_code = :c AND deleted_at IS NULL"),
                             {"d": design.id, "c": code})).first():
            raise h._bad(f"{code} is already used in this design", status.HTTP_409_CONFLICT)
        did = uuid.uuid4()
        await db.execute(text("""
            INSERT INTO net_ducts (id, tenant_id, design_id, project_id, asset_code, name, geom, length_m, size_mm,
                                   subduct_count, ownership, from_asset_id, to_asset_id, lifecycle_status, creation_method,
                                   attributes, created_by)
            SELECT :id, :t, :d, :p, :code, :name, g, round(ST_Length(g::geography)::numeric, 2), :size, :subs, :own,
                   :a, :b, :life, 'MANUAL', CAST(:attrs AS jsonb), :by
            FROM (SELECT ST_SetSRID(ST_GeomFromGeoJSON(:g), 4326) AS g) x
        """), {"id": did, "t": design.tenant_id, "d": design.id, "p": design.project_id, "code": code,
               "name": p.get("name") or None, "g": json.dumps({"type": "LineString", "coordinates": coords}),
               "size": fields["size_mm"], "subs": fields["subduct_count"], "own": fields["ownership"], "a": a.id,
               "b": b.id, "life": h.LIFECYCLE, "attrs": json.dumps(p.get("attributes") or {}),
               "by": getattr(actor, "id", None)})
        tr.made("net_ducts", did)
        length = (await db.execute(text("SELECT length_m::float8 FROM net_ducts WHERE id = :id"), {"id": did})).scalar_one()
        return {"label": f"Add duct {code}", "duct_id": str(did), "asset_code": code, "length_m": length}

    async def edit_duct_geom(db: AsyncSession, design: Design, tr: Any, p: dict[str, Any], actor: Any) -> dict[str, Any]:
        d = await duct(db, design, p.get("id"))
        coords = line(p.get("coordinates"))
        ends = (await db.execute(text("""
            SELECT ST_X(a.geom) AS ax, ST_Y(a.geom) AS ay, ST_X(b.geom) AS bx, ST_Y(b.geom) AS by
            FROM net_assets a, net_assets b WHERE a.id = :a AND b.id = :b
        """), {"a": d.from_asset_id, "b": d.to_asset_id})).first()
        if ends is not None:
            coords[0], coords[-1] = [ends.ax, ends.ay], [ends.bx, ends.by]
        await tr.touch("net_ducts", [d.id])
        await db.execute(text("""
            UPDATE net_ducts SET geom = g, length_m = round(ST_Length(g::geography)::numeric, 2), updated_at = now()
            FROM (SELECT ST_SetSRID(ST_GeomFromGeoJSON(:g), 4326) AS g) x WHERE id = :id
        """), {"g": json.dumps({"type": "LineString", "coordinates": h._dedupe(coords)}), "id": d.id})
        return {"label": f"Redraw duct {d.asset_code}"}

    async def delete_duct(db: AsyncSession, design: Design, tr: Any, p: dict[str, Any], actor: Any) -> dict[str, Any]:
        d = await duct(db, design, p.get("id"))
        users = list((await db.execute(text("""
            SELECT c.asset_code FROM net_cable_ducts x JOIN net_cables c ON c.id = x.cable_id
            WHERE x.duct_id = :id ORDER BY c.asset_code
        """), {"id": d.id})).scalars())
        if users:
            raise h._bad(f"Cables run through {d.asset_code}: {', '.join(users)}. Take them out of it first",
                         status.HTTP_409_CONFLICT)
        await tr.touch("net_ducts", [d.id])
        await db.execute(text("DELETE FROM net_ducts WHERE id = :id"), {"id": d.id})
        return {"label": f"Delete duct {d.asset_code}"}

    async def route_in_ducts(db: AsyncSession, design: Design, tr: Any, p: dict[str, Any], actor: Any) -> dict[str, Any]:
        c = await h._cable(db, design, p.get("cable_id"))
        wanted = p.get("ducts")
        if not isinstance(wanted, list):
            raise h._bad("ducts must be a list of {duct_id, subduct} in the order the cable runs")
        rows = []
        for i, w in enumerate(wanted, start=1):
            w = w if isinstance(w, dict) else {"duct_id": w}
            d = await duct(db, design, w.get("duct_id"), live_ok=True)
            sub = w.get("subduct")
            if sub is not None and (not isinstance(sub, int) or not 1 <= sub <= d.subduct_count):
                raise h._bad(f"{d.asset_code} has sub-ducts 1 to {d.subduct_count}")
            if any(r[0].id == d.id for r in rows):
                raise h._bad(f"The cable passes {d.asset_code} once")
            rows.append((d, sub, i))
        if gap := containment.chain_gap([r[0] for r in rows]):
            raise h._bad(f"{gap[0]} and {gap[1]} don't meet at a recorded chamber or structure: list the ducts in the "
                         "order the cable runs, without gaps")
        old = list((await db.execute(text("SELECT id FROM net_cable_ducts WHERE cable_id = :c"), {"c": c.id})).scalars())
        await tr.touch("net_cable_ducts", old)
        await db.execute(text("DELETE FROM net_cable_ducts WHERE cable_id = :c"), {"c": c.id})
        for d, sub, seq in rows:
            rid = uuid.uuid4()
            await db.execute(text("""
                INSERT INTO net_cable_ducts (id, tenant_id, cable_id, duct_id, seq, subduct, created_by)
                VALUES (:id, :t, :c, :d, :s, :sub, :by)
            """), {"id": rid, "t": design.tenant_id, "c": c.id, "d": d.id, "s": seq, "sub": sub,
                   "by": getattr(actor, "id", None)})
            tr.made("net_cable_ducts", rid)
        codes = [r[0].asset_code for r in rows]
        return {"label": f"Run {c.asset_code} through {', '.join(codes)}" if codes else f"Take {c.asset_code} out of ducts",
                "cable_id": str(c.id), "ducts": codes}

    async def mount(db: AsyncSession, design: Design, tr: Any, p: dict[str, Any], actor: Any) -> dict[str, Any]:
        a = await h._asset(db, design, p.get("asset_id"))
        host = await h._asset(db, design, p.get("host_id"), live_ok=True)
        if a.id == host.id:
            raise h._bad("A device isn't mounted on itself")
        if why := containment.why_not_mount(a.asset_type, host.asset_type):
            raise h._bad(why)
        old = list((await db.execute(text("SELECT id FROM net_supports WHERE asset_id = :a"), {"a": a.id})).scalars())
        await tr.touch("net_supports", old)
        await db.execute(text("DELETE FROM net_supports WHERE asset_id = :a"), {"a": a.id})
        sid = uuid.uuid4()
        await db.execute(text("""
            INSERT INTO net_supports (id, tenant_id, asset_id, host_asset_id, kind, created_by)
            VALUES (:id, :t, :a, :h, 'MOUNTED_ON', :by)
        """), {"id": sid, "t": design.tenant_id, "a": a.id, "h": host.id, "by": getattr(actor, "id", None)})
        tr.made("net_supports", sid)
        return {"label": f"Mount {a.asset_code} on {host.asset_code}", "asset_id": str(a.id), "host_id": str(host.id)}

    async def unmount(db: AsyncSession, design: Design, tr: Any, p: dict[str, Any], actor: Any) -> dict[str, Any]:
        a = await h._asset(db, design, p.get("asset_id"))
        old = list((await db.execute(text("SELECT id FROM net_supports WHERE asset_id = :a"), {"a": a.id})).scalars())
        if not old:
            raise h._bad(f"{a.asset_code} isn't mounted on anything", status.HTTP_404_NOT_FOUND)
        await tr.touch("net_supports", old)
        await db.execute(text("DELETE FROM net_supports WHERE asset_id = :a"), {"a": a.id})
        return {"label": f"Unmount {a.asset_code}", "asset_id": str(a.id)}

    async def house(db: AsyncSession, design: Design, tr: Any, p: dict[str, Any], actor: Any) -> dict[str, Any]:
        a = await h._asset(db, design, p.get("asset_id"))
        host = None
        if p.get("host_id") is not None:
            host = await h._asset(db, design, p["host_id"], live_ok=True)
            if host.id == a.id:
                raise h._bad("A device isn't housed in itself")
            if why := containment.why_not_housed(a.asset_type, host.asset_type):
                raise h._bad(why)
            cycle = (await db.execute(text("""
                WITH RECURSIVE up AS (SELECT id, parent_id FROM net_assets WHERE id = :h
                                      UNION SELECT n.id, n.parent_id FROM net_assets n JOIN up ON n.id = up.parent_id)
                SELECT 1 FROM up WHERE id = :a
            """), {"h": host.id, "a": a.id})).first()
            if cycle:
                raise h._bad(f"{host.asset_code} is inside {a.asset_code}")
        await tr.touch("net_assets", [a.id])
        await db.execute(text("UPDATE net_assets SET parent_id = :h, updated_at = now() WHERE id = :a"),
                         {"h": host.id if host else None, "a": a.id})
        return {"label": f"House {a.asset_code} in {host.asset_code}" if host else f"Take {a.asset_code} out of its housing",
                "asset_id": str(a.id), "host_id": str(host.id) if host else None}

    return {"ADD_DUCT": add_duct, "EDIT_DUCT_GEOM": edit_duct_geom, "DELETE_DUCT": delete_duct,
            "ROUTE_IN_DUCTS": route_in_ducts, "MOUNT": mount, "UNMOUNT": unmount, "HOUSE": house}
