# ============================================================
# OPSYN — deployment/packages.py
# Chunk 4.4 (migration 0130): what goes into a construction package, how packages depend on each other, and the
# packages the system proposes.
#
#   items         DC-40. A release names devices, cables and proposed live-asset changes of the design that are not
#                 released yet -- or names nothing, which means all of them. A device brings what it contains (a FAT its
#                 splitters). An item is in one package only.
#   proposals     DC-40. One package per FDT area (the FDT and everything hanging off it through box-to-box and drop
#                 cables), and before them one for the feeder side (closures, feeder and distribution cables, anything
#                 else, and the proposed changes to live assets). The engineer may change the lists before releasing.
#   dependencies  DC-41. They follow the feed, upstream first: a cable's package depends on the package of the device
#                 the cable starts from (its source), and the package of the device a cable ends on (its
#                 destination) depends on the cable's package. So an FDT area waits for the feeder side that feeds it.
#                 Derived at every release, for all the design's packages. An engineer can add a dependency with a
#                 reason, never remove a derived one. No cycles: two packages that would each need the other first are
#                 refused, with the way out (put those items in one package).
#   handover      DC-42. `blocking()` lists the packages a package still waits for; handover is refused while any is
#                 not in service. Release, construction, inspection and acceptance are not held up.
# ============================================================

from __future__ import annotations

import uuid
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

AREA_CABLES = ("BOX_TO_BOX", "DROP")          # what hangs off an FDT


def _bad(msg: str, code: int = status.HTTP_422_UNPROCESSABLE_ENTITY) -> HTTPException:
    return HTTPException(code, msg)


def _uuid(v: Any, what: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(v))
    except (ValueError, TypeError):
        raise _bad(f"{what} is not a valid id") from None


# ── What is not released yet ─────────────────────────────────

async def unreleased(db: AsyncSession, design_id: Any) -> dict[str, list[Any]]:
    """The design's devices, cables and proposed live-asset changes that are in no package yet."""
    assets = list((await db.execute(text("""
        SELECT id, asset_code AS code, asset_type AS typ, parent_id, lifecycle_status FROM net_assets
        WHERE design_id = :d AND deleted_at IS NULL AND deployment_id IS NULL ORDER BY asset_code, id
    """), {"d": design_id})).all())
    cables = list((await db.execute(text("""
        SELECT id, asset_code AS code, cable_category AS typ, source_asset_id, dest_asset_id, lifecycle_status
        FROM net_cables WHERE design_id = :d AND deleted_at IS NULL AND deployment_id IS NULL ORDER BY asset_code, id
    """), {"d": design_id})).all())
    ducts = list((await db.execute(text("""
        SELECT id, asset_code AS code, 'DUCT' AS typ, from_asset_id, to_asset_id, lifecycle_status
        FROM net_ducts WHERE design_id = :d AND deleted_at IS NULL AND deployment_id IS NULL ORDER BY asset_code, id
    """), {"d": design_id})).all())
    changes = list((await db.execute(text("""
        SELECT r.id, a.asset_code AS code, r.change_kind AS typ FROM design_asset_refs r
        JOIN net_assets a ON a.id = r.asset_id WHERE r.design_id = :d AND r.deployment_id IS NULL ORDER BY a.asset_code, r.id
    """), {"d": design_id})).all())
    return {"asset": assets, "cable": cables, "duct": ducts, "change": changes}


async def choose(db: AsyncSession, design_id: Any, items: list[dict[str, Any]] | None) -> dict[str, list[uuid.UUID]]:
    """The ids a release takes: everything unreleased when `items` is None, else exactly the named items (each must be
    of this design and not released yet), plus what a chosen device contains."""
    pool = await unreleased(db, design_id)
    if items is None:
        return {k: [r.id for r in rows] for k, rows in pool.items()}
    if not items:
        raise _bad("Choose what this package contains")
    by_id = {k: {r.id: r for r in rows} for k, rows in pool.items()}
    out: dict[str, list[uuid.UUID]] = {"asset": [], "cable": [], "duct": [], "change": []}
    for it in items:
        kind = it.get("kind")
        if kind not in out:
            raise _bad("Each item needs kind asset, cable, duct or change")
        rid = _uuid(it.get("id"), "An item")
        if rid not in by_id[kind]:
            known = (await db.execute(text({
                "asset": "SELECT asset_code FROM net_assets WHERE id = :i AND (design_id = :d OR origin_design_id = :d)",
                "cable": "SELECT asset_code FROM net_cables WHERE id = :i AND (design_id = :d OR origin_design_id = :d)",
                "duct": "SELECT asset_code FROM net_ducts WHERE id = :i AND (design_id = :d OR origin_design_id = :d)",
                "change": "SELECT 'that change' FROM design_asset_refs WHERE id = :i AND design_id = :d",
            }[kind]), {"i": rid, "d": design_id})).scalar()
            if known is None:
                raise _bad("An item is not part of this design", status.HTTP_404_NOT_FOUND)
            raise _bad(f"{known} is already released in a package", status.HTTP_409_CONFLICT)
        if rid not in out[kind]:
            out[kind].append(rid)
    # a device brings what it contains (splitters in a FAT, ...), level by level
    chosen = set(out["asset"])
    grew = True
    while grew:
        grew = False
        for a in pool["asset"]:
            if a.parent_id in chosen and a.id not in chosen:
                chosen.add(a.id)
                out["asset"].append(a.id)
                grew = True
    return out


# ── Dependencies ─────────────────────────────────────────────

async def derive_dependencies(db: AsyncSession, design_id: Any) -> None:
    """Connectivity dependencies between the design's packages (idempotent), following the feed: a cable's package
    depends on its source device's package; its destination device's package depends on the cable's package.
    Chunk 5.2: a cable's package depends on the packages of the ducts it runs through; a mounted box's on its pole's."""
    await db.execute(text("""
        INSERT INTO deployment_dependencies (tenant_id, deployment_id, depends_on_id, origin)
        SELECT DISTINCT x.tenant_id, x.waits, x.upstream, 'connectivity' FROM (
            SELECT c.tenant_id, c.deployment_id AS waits, a.deployment_id AS upstream
            FROM net_cables c JOIN net_assets a ON a.id = c.source_asset_id AND a.deleted_at IS NULL
            WHERE c.deleted_at IS NULL
            UNION ALL
            SELECT c.tenant_id, a.deployment_id, c.deployment_id
            FROM net_cables c JOIN net_assets a ON a.id = c.dest_asset_id AND a.deleted_at IS NULL
            WHERE c.deleted_at IS NULL
            UNION ALL       -- chunk 5.2: a cable waits for the ducts it runs through, a box for the pole it is mounted on
            SELECT c.tenant_id, c.deployment_id, u.deployment_id
            FROM net_cable_ducts x JOIN net_cables c ON c.id = x.cable_id AND c.deleted_at IS NULL
            JOIN net_ducts u ON u.id = x.duct_id AND u.deleted_at IS NULL
            UNION ALL
            SELECT a.tenant_id, a.deployment_id, h.deployment_id
            FROM net_supports s JOIN net_assets a ON a.id = s.asset_id AND a.deleted_at IS NULL
            JOIN net_assets h ON h.id = s.host_asset_id AND h.deleted_at IS NULL
        ) x
        JOIN deployments w ON w.id = x.waits AND w.design_id = :d
        JOIN deployments u ON u.id = x.upstream AND u.design_id = :d
        WHERE x.waits <> x.upstream
        ON CONFLICT (deployment_id, depends_on_id) DO NOTHING
    """), {"d": design_id})


async def _edges(db: AsyncSession, design_id: Any) -> list[Any]:
    return list((await db.execute(text("""
        SELECT x.deployment_id, x.depends_on_id, x.origin, x.reason, p.package_number AS package,
               u.package_number AS upstream, u.status AS upstream_status, u.label AS upstream_label
        FROM deployment_dependencies x
        JOIN deployments p ON p.id = x.deployment_id AND p.design_id = :d
        JOIN deployments u ON u.id = x.depends_on_id
        ORDER BY p.package_seq, u.package_seq
    """), {"d": design_id})).all())


async def find_cycle(db: AsyncSession, design_id: Any) -> list[str] | None:
    """Package numbers forming a dependency cycle, or None."""
    edges = await _edges(db, design_id)
    graph: dict[Any, list[Any]] = {}
    name: dict[Any, str] = {}
    for e in edges:
        graph.setdefault(e.deployment_id, []).append(e.depends_on_id)
        name[e.deployment_id], name[e.depends_on_id] = e.package, e.upstream
    state: dict[Any, int] = {}
    path: list[Any] = []

    def visit(n: Any) -> list[Any] | None:
        state[n] = 1
        path.append(n)
        for m in graph.get(n, []):
            if state.get(m) == 1:
                return path[path.index(m):] + [m]
            if state.get(m) is None:
                found = visit(m)
                if found:
                    return found
        path.pop()
        state[n] = 2
        return None

    for n in list(graph):
        if state.get(n) is None:
            found = visit(n)
            if found:
                return [name[x] for x in found]
    return None


async def refuse_cycle(db: AsyncSession, design_id: Any) -> None:
    cycle = await find_cycle(db, design_id)
    if cycle:
        raise _bad("These packages would each have to be in service before the other: " + " → ".join(cycle)
                   + ". Each feeds the other through a cable (or a dependency was added by hand): put those items "
                     "in one package", status.HTTP_409_CONFLICT)


async def add_dependency(db: AsyncSession, tid: Any, caller: Any, design: Any, package_id: Any, depends_on_id: Any,
                         reason: str | None) -> dict[str, Any]:
    """A dependency an engineer adds by hand (DC-41): needs a reason; both packages are of this design; no cycle."""
    from app.modules.design import audit
    reason = (reason or "").strip()
    if not reason:
        raise _bad("Say why this package has to wait for the other")
    a, b = _uuid(package_id, "The package"), _uuid(depends_on_id, "The package it depends on")
    if a == b:
        raise _bad("A package can't depend on itself")
    rows = {r.id: r for r in (await db.execute(text(
        "SELECT id, package_number, status FROM deployments WHERE design_id = :d AND id = ANY(:ids) FOR UPDATE"),
        {"d": design.id, "ids": [a, b]})).all()}
    if len(rows) != 2:
        raise _bad("Both packages must be of this design", status.HTTP_404_NOT_FOUND)
    if rows[a].status == "PROMOTED":
        raise _bad(f"{rows[a].package_number} is already in service", status.HTTP_409_CONFLICT)
    async with db.begin_nested():
        await db.execute(text("""
            INSERT INTO deployment_dependencies (tenant_id, deployment_id, depends_on_id, origin, reason, created_by)
            VALUES (:t, :a, :b, 'manual', :r, :by)
            ON CONFLICT (deployment_id, depends_on_id) DO NOTHING
        """), {"t": tid, "a": a, "b": b, "r": reason, "by": getattr(caller, "id", None)})
        await refuse_cycle(db, design.id)
    await audit.summary(db, tid, design.id, "package_dependency_added", caller, None,
                        {"package": rows[a].package_number, "depends_on": rows[b].package_number, "reason": reason})
    return {"package": rows[a].package_number, "depends_on": rows[b].package_number, "origin": "manual", "reason": reason}


async def dependencies(db: AsyncSession, design_id: Any) -> dict[Any, list[dict[str, Any]]]:
    """Per package id: what it depends on."""
    out: dict[Any, list[dict[str, Any]]] = {}
    for e in await _edges(db, design_id):
        out.setdefault(e.deployment_id, []).append({
            "package_id": str(e.depends_on_id), "package_number": e.upstream, "label": e.upstream_label,
            "status": e.upstream_status, "in_service": e.upstream_status == "PROMOTED", "origin": e.origin, "reason": e.reason})
    return out


async def blocking(db: AsyncSession, deployment_id: Any) -> list[str]:
    """The packages this one still waits for before it can be handed over (DC-42)."""
    return list((await db.execute(text("""
        SELECT u.package_number FROM deployment_dependencies x JOIN deployments u ON u.id = x.depends_on_id
        WHERE x.deployment_id = :p AND u.status <> 'PROMOTED' ORDER BY u.package_seq
    """), {"p": deployment_id})).scalars())


# ── Proposals ────────────────────────────────────────────────

async def propose(db: AsyncSession, design_id: Any) -> list[dict[str, Any]]:
    """Packages suggested for what is not released yet (DC-40): the feeder side first, then one per FDT area."""
    pool = await unreleased(db, design_id)
    assets = {a.id: a for a in pool["asset"]}
    root: dict[Any, Any] = {i: i for i in assets}

    def find(i: Any) -> Any:
        while root[i] != i:
            root[i] = root[root[i]]
            i = root[i]
        return i

    def join(i: Any, j: Any) -> None:
        if i in root and j in root:
            root[find(i)] = find(j)

    for a in assets.values():
        if a.parent_id is not None:
            join(a.id, a.parent_id)
    for c in pool["cable"]:
        if c.typ in AREA_CABLES:
            join(c.source_asset_id, c.dest_asset_id)
    groups: dict[Any, list[Any]] = {}
    for i in assets:
        groups.setdefault(find(i), []).append(assets[i])
    areas = {r: g for r, g in groups.items() if any(a.typ == "FDT" for a in g)}
    area_of = {a.id: r for r, g in areas.items() for a in g}

    def item(kind: str, r: Any) -> dict[str, Any]:
        return {"kind": kind, "id": str(r.id), "code": r.code, "type": r.typ}

    feeder = [item("asset", a) for g_root, g in groups.items() if g_root not in areas for a in g]
    by_area: dict[Any, list[dict[str, Any]]] = {r: [item("asset", a) for a in g] for r, g in areas.items()}
    for c in pool["cable"]:
        area = None
        if c.typ in AREA_CABLES:
            area = area_of.get(c.dest_asset_id) or area_of.get(c.source_asset_id)
        (by_area[area] if area is not None else feeder).append(item("cable", c))
    feeder += [item("change", r) for r in pool["change"]]

    out = []
    if feeder:
        out.append({"label": "Feeder side", "items": feeder})
    for r, g in sorted(areas.items(), key=lambda kv: sorted(a.code for a in kv[1] if a.typ == "FDT")):
        fdts = sorted(a.code for a in g if a.typ == "FDT")
        out.append({"label": " + ".join(fdts) + " area", "items": by_area[r]})
    for p in out:
        p["counts"] = {k: sum(1 for i in p["items"] if i["kind"] == k) for k in ("asset", "cable", "change")}
    return out
