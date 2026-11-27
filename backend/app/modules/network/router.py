# ============================================================
# OPSYN NETWORK ROUTER — app/modules/network/router.py
#
#   GET    /network/assets                 paged list (type/status/bbox filters)
#   POST   /network/assets                 create a live asset       network.edit
#   GET    /network/assets/{id}            full detail for the inspector
#   PATCH  /network/assets/{id}            change fields / lifecycle network.edit
#   DELETE /network/assets/{id}            soft delete               network.edit
#   GET    /network/search                 code/name search, live assets only
#   POST   /network/assets/sync-uploaded   re-mirror uploaded OLT/cabinet/
#                                          splitter rows (the upload commit
#                                          also does this since Phase 2)
#   GET    /network/catalogue              types, code prefixes, attribute specs
#   GET    /network/codes/next             preview the next generated code
#   GET    /network/cables                 paged list (category/status/q)
#   POST   /network/cables                 create (as-built or hand-drawn)  network.edit
#   GET    /network/cables/{id}            full detail for the inspector
#   PATCH  /network/cables/{id}            change fields / lifecycle / line network.edit
#   DELETE /network/cables/{id}            soft delete                      network.edit
#   GET    /network/assets/{id}/connections  fed from / feeds (Phase 3)
#   GET    /network/assets/{id}/trace        ?direction=upstream|downstream
#   GET    /network/assets/{id}/utilisation  capacity, used, basis
#   POST   /network/connections            link two assets by hand          network.edit
#   DELETE /network/connections/{id}       remove a hand-made link          network.edit
#   GET    /network/cables/{id}/fibers     TIA-598 fibre list
#   PATCH  /network/cables/{id}/fibers/{n} record a fibre status            network.edit
#
# Responses use the standard {success, data} envelope (the frontend reads
# r.data.data). Errors: 404 unknown/other-tenant id, 409 duplicate code or
# illegal lifecycle move, 422 bad input.
# ============================================================

from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, Body, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from fastapi import HTTPException

from app.core.database import get_db
from app.dependencies.permissions import check_permission
from app.modules.design.audit import audited
from app.modules.network import cable_service, connection_work, containment, service, topology_service
from app.modules.network.asset_types import ASSET_TYPES, CABLE_CATEGORIES
from app.modules.network.backfill import run_backfill
from app.modules.network.catalogue import build_catalogue
from app.modules.network.codes import next_codes
from app.modules.network.schemas import (
    AssetCreate, AssetUpdate, BackfillOut, CableCreate, CableUpdate, ConnectionCreate, FibreUpdate,
)
from app.modules.staff.models import User

router = APIRouter()


def _csv(value: Optional[str]) -> list[str] | None:
    if not value:
        return None
    return [v.strip().upper() for v in value.split(",") if v.strip()]


@router.get("/network/utilisation")
async def live_utilisation(
    db:     AsyncSession = Depends(get_db),
    caller: User         = Depends(check_permission("network.view")),
):
    """Port utilisation of each live device with serving ports, most used first (6.2: replaces the legacy
    /infrastructure/utilisation for the dashboard): used = allocated serving ports, total = serving ports."""
    from app.modules.network.live_metrics import device_utilisation
    return {"success": True, "data": await device_utilisation(db, caller.tenant_id)}


@router.get("/network/assets")
async def list_assets(
    type:   Optional[str] = Query(None, description="Comma-separated asset types"),
    status_: Optional[str] = Query(None, alias="status", description="Comma-separated lifecycle states"),
    bbox:   Optional[str] = Query(None, description="minLng,minLat,maxLng,maxLat"),
    q:      Optional[str] = Query(None, max_length=100, description="Code or name contains"),
    page:   int           = Query(1, ge=1),
    size:   int           = Query(50, ge=1, le=service.MAX_PAGE_SIZE),
    sort:   Literal["asset_code", "lifecycle_status", "installed", "occupied", "available", "utilization", "updated_at"] | None = None,
    descending: bool = False,
    db:     AsyncSession  = Depends(get_db),
    caller: User          = Depends(check_permission("network.view")),
):
    items, total = await service.list_assets(
        db, caller.tenant_id, types=_csv(type), statuses=_csv(status_),
        bbox=service.parse_bbox(bbox), page=page, size=size, q=q, sort=sort, descending=descending,
    )
    return {"success": True, "data": {
        "items": [i.model_dump(exclude={"cabinet"} if i.cabinet is None else None) for i in items],
        "total": total, "page": page, "size": size,
        "total_pages": max(1, -(-total // size)),
    }}


@router.get("/network/search")
async def search_assets(
    q:      str           = Query(..., min_length=1, max_length=100),
    field:  str           = Query("any", pattern="^(any|code|name)$"),
    type:   Optional[str] = Query(None),
    limit:  int           = Query(20, ge=1, le=service.MAX_SEARCH_RESULTS),
    db:     AsyncSession  = Depends(get_db),
    caller: User          = Depends(check_permission("network.view")),
):
    results = await service.search_assets(
        db, caller.tenant_id, q, field=field,
        asset_type=type.upper() if type else None, limit=limit,
    )
    return {"success": True, "data": [r.model_dump() for r in results]}


@router.post("/network/assets/sync-uploaded")
async def sync_uploaded_assets(
    db:     AsyncSession = Depends(get_db),
    caller: User         = Depends(audited("network.edit")),
):
    result = await run_backfill(db, caller.tenant_id)
    return {"success": True, "data": BackfillOut(mirrored=result.mirrored, skipped=result.skipped).model_dump()}


@router.post("/network/assets", status_code=status.HTTP_201_CREATED)
async def create_asset(
    body:   AssetCreate,
    db:     AsyncSession = Depends(get_db),
    caller: User         = Depends(audited("network.edit")),
):
    asset = await service.create_asset(db, caller.tenant_id, caller, body)
    return {"success": True, "data": asset.model_dump()}


@router.get("/network/assets/{asset_id}")
async def get_asset(
    asset_id: str,
    db:       AsyncSession = Depends(get_db),
    caller:   User         = Depends(check_permission("network.view")),
):
    asset = await service.get_asset(db, caller.tenant_id, asset_id)
    return {"success": True, "data": asset.model_dump()}


@router.get("/network/{kind}s/{item_id}/timeline")
async def item_timeline(
    kind:    str,
    item_id: str,
    db:      AsyncSession = Depends(get_db),
    caller:  User         = Depends(check_permission("network.view")),
):
    """Chunk 5.1: an asset's or cable's history from construction to maintenance (network/timeline.py)."""
    from app.modules.network import timeline
    if kind not in ("asset", "cable", "duct"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return {"success": True, "data": await timeline.timeline(db, caller.tenant_id, kind, item_id)}


# ── Containment and support (chunk 5.2, DC-43): recorded, never inferred ──

@router.get("/network/assets/{asset_id}/support")
async def get_asset_support(asset_id: str, db: AsyncSession = Depends(get_db),
                            caller: User = Depends(check_permission("network.view"))):
    """What it is mounted on, what is mounted on it, and the ducts that end at it."""
    return {"success": True, "data": await containment.asset_support(db, caller.tenant_id, asset_id)}


@router.put("/network/assets/{asset_id}/mount")
async def set_asset_mount(asset_id: str, body: dict = Body(...), db: AsyncSession = Depends(get_db),
                          caller: User = Depends(audited("network.edit"))):
    """Record the live pole this live box is mounted on ({"host_id": null}: not mounted)."""
    return {"success": True, "data": await containment.set_mount(db, caller.tenant_id, caller, asset_id,
                                                                  body.get("host_id"))}


@router.get("/network/cables/{cable_id}/ducts")
async def get_cable_ducts(cable_id: str, db: AsyncSession = Depends(get_db),
                          caller: User = Depends(check_permission("network.view"))):
    return {"success": True, "data": await containment.cable_ducts(db, caller.tenant_id, cable_id)}


@router.put("/network/cables/{cable_id}/ducts")
async def set_cable_ducts(cable_id: str, body: dict = Body(...), db: AsyncSession = Depends(get_db),
                          caller: User = Depends(audited("network.edit"))):
    """Record the live ducts this live cable runs through, in order ({"ducts": []}: in none)."""
    return {"success": True, "data": await containment.set_cable_ducts(db, caller.tenant_id, caller, cable_id,
                                                                        body.get("ducts"))}


# ── Fibre and port paths (chunk 5.3): terminations, splices, trace ──

@router.get("/network/assets/{asset_id}/ports")
async def get_asset_ports(asset_id: str, db: AsyncSession = Depends(get_db),
                          caller: User = Depends(check_permission("network.view"))):
    """The device's ports (made from its type and capacity on first use), each with the fibre on it."""
    from app.modules.network import fibre_paths
    return {"success": True, "data": await fibre_paths.ports(db, caller.tenant_id, asset_id)}


@router.put("/network/ports/{port_id}/fibre")
async def set_port_fibre(port_id: str, body: dict = Body(...), db: AsyncSession = Depends(get_db),
                         caller: User = Depends(audited("network.edit"))):
    """Terminate a fibre on this port: {"cable_id", "fiber_no"}; {"cable_id": null} disconnects it."""
    from app.modules.network import fibre_paths
    return {"success": True, "data": await fibre_paths.set_port_fibre(db, caller.tenant_id, caller, port_id,
                                                                       body.get("cable_id"), body.get("fiber_no"))}


@router.get("/network/ports/{port_id}/path")
async def get_port_path(port_id: str, direction: Literal["upstream", "downstream"] | None = None,
                        db: AsyncSession = Depends(get_db),
                        caller: User = Depends(check_permission("network.view"))):
    from app.modules.network import fibre_paths
    return {"success": True, "data": await fibre_paths.trace(db, caller.tenant_id, port_id, direction)}


@router.put("/network/ports/{port_id}/patch")
async def set_port_patch(port_id: str, body: dict = Body(...), db: AsyncSession = Depends(get_db),
                         caller: User = Depends(audited("network.edit"))):
    from app.modules.network import fibre_paths
    if "peer_port_id" not in body:
        # the record first (U36, as U33): another tenant's port is "not found", not "bad input"
        from sqlalchemy import text as _sql
        known = (await db.execute(_sql("SELECT 1 FROM net_ports WHERE id = :p AND tenant_id = :t"),
                                  {"p": fibre_paths._id(port_id, "The port"), "t": caller.tenant_id})).scalar()
        if not known:
            raise HTTPException(404, "That installed port is not recorded")
        raise HTTPException(422, "Supply the other port ID or null to disconnect")
    return {"success": True, "data": await fibre_paths.set_patch(db, caller.tenant_id, caller, port_id, body["peer_port_id"])}


@router.get("/network/cables/{cable_id}/fibres/{fiber_no}/path")
async def get_core_path(cable_id: str, fiber_no: int, direction: Literal["upstream", "downstream"],
                        db: AsyncSession = Depends(get_db),
                        caller: User = Depends(check_permission("network.view"))):
    from app.modules.network import fibre_paths
    return {"success": True, "data": await fibre_paths.trace_core(db, caller.tenant_id, cable_id, fiber_no, direction)}


@router.get("/network/assets/{asset_id}/splices")
async def get_asset_splices(asset_id: str, db: AsyncSession = Depends(get_db),
                            caller: User = Depends(check_permission("network.view"))):
    from app.modules.network import fibre_paths
    return {"success": True, "data": await fibre_paths.splices(db, caller.tenant_id, asset_id)}


@router.post("/network/assets/{asset_id}/splices", status_code=status.HTTP_201_CREATED)
async def add_asset_splice(asset_id: str, body: dict = Body(...), db: AsyncSession = Depends(get_db),
                           caller: User = Depends(audited("network.edit"))):
    """{"a": {"cable_id", "fiber_no"}, "b": {...}, "loss_db"?, "note"?}"""
    from app.modules.network import fibre_paths
    return {"success": True, "data": await fibre_paths.add_splice(db, caller.tenant_id, caller, asset_id, body.get("a"),
                                                                   body.get("b"), body.get("loss_db"), body.get("note"),
                                                                   tray_id=body.get("tray_id"), position_no=body.get("position_no"))}


@router.post("/network/assets/{asset_id}/splice-trays", status_code=status.HTTP_201_CREATED)
async def add_asset_splice_tray(asset_id: str, body: dict = Body(...), db: AsyncSession = Depends(get_db),
                                caller: User = Depends(audited("network.edit"))):
    from app.modules.network import fibre_paths
    return {"success": True, "data": await fibre_paths.add_splice_tray(
        db, caller.tenant_id, caller, asset_id, body.get("tray_no"), body.get("capacity"))}


@router.patch("/network/splices/{splice_id}")
async def update_splice(splice_id: str, body: dict = Body(...), db: AsyncSession = Depends(get_db),
                        caller: User = Depends(audited("network.edit"))):
    from app.modules.network import fibre_paths      # U45: was missing (NameError, every edit answered 500)
    return {"success": True, "data": await fibre_paths.update_splice(
        db, caller.tenant_id, caller, splice_id, body.get("loss_db"), body.get("note"))}


@router.delete("/network/splices/{splice_id}")
async def remove_splice(splice_id: str, db: AsyncSession = Depends(get_db),
                        caller: User = Depends(audited("network.edit"))):
    from app.modules.network import fibre_paths
    return {"success": True, "data": await fibre_paths.remove_splice(db, caller.tenant_id, caller, splice_id)}


# ── Capacity measures and reservations (chunk 5.4) ──

@router.get("/network/assets/{asset_id}/capacity")
async def get_asset_capacity(asset_id: str, db: AsyncSession = Depends(get_db),
                             caller: User = Depends(check_permission("network.view"))):
    """Design, installed, reserved, allocated and observed -- each with its source."""
    from app.modules.network import capacity
    return {"success": True, "data": await capacity.asset_capacity(db, caller.tenant_id, asset_id)}


@router.get("/network/cables/{cable_id}/capacity")
async def get_cable_capacity(cable_id: str, db: AsyncSession = Depends(get_db),
                             caller: User = Depends(check_permission("network.view"))):
    from app.modules.network import capacity
    return {"success": True, "data": await capacity.cable_capacity(db, caller.tenant_id, cable_id)}


@router.get("/network/assets/{asset_id}/claims")
async def get_port_claims(asset_id: str, db: AsyncSession = Depends(get_db),
                          caller: User = Depends(check_permission("network.view"))):
    from app.modules.network import capacity
    return {"success": True, "data": await capacity.port_claims(db, caller.tenant_id, asset_id)}


@router.get("/network/cables/{cable_id}/claims")
async def get_fibre_claims(cable_id: str, db: AsyncSession = Depends(get_db),
                           caller: User = Depends(check_permission("network.view"))):
    from app.modules.network import capacity
    return {"success": True, "data": {str(k): v for k, v in (await capacity.fibre_claims(db, caller.tenant_id, cable_id)).items()}}


@router.post("/network/claims", status_code=status.HTTP_201_CREATED)
async def create_claim(body: dict = Body(...), db: AsyncSession = Depends(get_db),
                       caller: User = Depends(audited("network.edit"))):
    """Reserve or allocate: {"port_id"} or {"cable_id", "fiber_no"}, "kind" RESERVED|ALLOCATED, "owner", "purpose"?,
    "expires_at" (a reservation)."""
    from app.modules.network import capacity
    target = {k: body.get(k) for k in ("port_id", "cable_id", "fiber_no")}
    return {"success": True, "data": await capacity.claim(db, caller.tenant_id, caller, target, body.get("kind"),
                                                           body.get("owner"), body.get("purpose"), body.get("expires_at"))}


@router.delete("/network/claims/{claim_id}")
async def release_claim(claim_id: str, db: AsyncSession = Depends(get_db),
                        caller: User = Depends(audited("network.edit"))):
    from app.modules.network import capacity
    await capacity.release(db, caller.tenant_id, caller, claim_id)
    return {"success": True}


@router.post("/network/{kind}s/{item_id}/observations", status_code=status.HTTP_201_CREATED)
async def record_observation(kind: str, item_id: str, body: dict = Body(...), db: AsyncSession = Depends(get_db),
                             caller: User = Depends(audited("network.edit"))):
    """{"value", "source": field|nms|import, "observed_at"?, "note"?}: a measured / reported 'in use' figure."""
    from app.modules.network import capacity
    if kind not in ("asset", "cable"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    await capacity.observe(db, caller.tenant_id, caller, {f"{kind}_id": item_id}, body.get("value"), body.get("source"),
                           body.get("observed_at"), body.get("note"))
    return {"success": True}


# ── Maintenance change sets (chunk 5.5, DC-44..46) ──

@router.get("/network/change-sets")
async def list_change_sets(status_: Optional[str] = Query(None, alias="status"), task_id: Optional[str] = None,
                           record_id: Optional[str] = None, db: AsyncSession = Depends(get_db),
                           caller: User = Depends(check_permission("network.view"))):
    from app.modules.network import change_sets
    return {"success": True, "data": await change_sets.listing(db, caller.tenant_id, status_, task_id, record_id)}


@router.post("/network/change-sets", status_code=status.HTTP_201_CREATED)
async def open_change_set(body: dict = Body(...), db: AsyncSession = Depends(get_db),
                          caller: User = Depends(audited("network.edit"))):
    """{"ticket": ticket number or task id, "title"}"""
    from app.modules.network import change_sets
    return {"success": True, "data": await change_sets.open_set(db, caller.tenant_id, caller, body.get("ticket"),
                                                                 body.get("title"))}


@router.get("/network/change-sets/{set_id}")
async def get_change_set(set_id: str, db: AsyncSession = Depends(get_db),
                         caller: User = Depends(check_permission("network.view"))):
    from app.modules.network import change_sets
    return {"success": True, "data": await change_sets.get(db, caller.tenant_id, set_id)}


@router.post("/network/change-sets/{set_id}/items", status_code=status.HTTP_201_CREATED)
async def add_change_item(set_id: str, body: dict = Body(...), db: AsyncSession = Depends(get_db),
                          caller: User = Depends(audited("network.edit"))):
    """{"target": asset|cable, "id", "kind": MOVE|STATUS|CAPACITY|TYPE|RETIRE, "proposed": {...}, "reason"}"""
    from app.modules.network import change_sets
    return {"success": True, "data": await change_sets.add_item(
        db, caller.tenant_id, caller, set_id, body.get("target"), body.get("id"), body.get("kind"),
        body.get("proposed"), body.get("reason"))}


@router.delete("/network/change-sets/{set_id}/items/{item_id}")
async def remove_change_item(set_id: str, item_id: str, db: AsyncSession = Depends(get_db),
                             caller: User = Depends(audited("network.edit"))):
    from app.modules.network import change_sets
    return {"success": True, "data": await change_sets.remove_item(db, caller.tenant_id, caller, set_id, item_id)}


@router.post("/network/change-sets/{set_id}/{step}")
async def change_set_step(set_id: str, step: str, body: dict = Body(default={}), db: AsyncSession = Depends(get_db),
                          caller: User = Depends(audited("network.edit"))):
    """submit | decide {"decision": APPROVE|REJECT, "note"} | publish | withdraw"""
    from app.modules.network import change_sets
    t = caller.tenant_id
    if step == "submit":
        out = await change_sets.submit(db, t, caller, set_id)
    elif step == "decide":
        out = await change_sets.decide(db, t, caller, set_id, (body or {}).get("decision"), (body or {}).get("note"))
    elif step == "publish":
        out = await change_sets.publish(db, t, caller, set_id)
    elif step == "withdraw":
        out = await change_sets.withdraw(db, t, caller, set_id)
    else:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return {"success": True, "data": out}


@router.get("/network/ducts")
async def search_ducts(q: str = Query("", max_length=100), db: AsyncSession = Depends(get_db),
                       caller: User = Depends(check_permission("network.view"))):
    return {"success": True, "data": await containment.search_ducts(db, caller.tenant_id, q)}


@router.get("/network/ducts/{duct_id}")
async def get_duct(duct_id: str, db: AsyncSession = Depends(get_db),
                   caller: User = Depends(check_permission("network.view"))):
    return {"success": True, "data": await containment.duct(db, caller.tenant_id, duct_id)}


@router.patch("/network/assets/{asset_id}")
async def update_asset(
    asset_id: str,
    body:     AssetUpdate,
    db:       AsyncSession = Depends(get_db),
    caller:   User         = Depends(audited("network.edit")),
):
    asset = await service.update_asset(db, caller.tenant_id, caller, asset_id, body)
    return {"success": True, "data": asset.model_dump()}


@router.delete("/network/assets/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_asset(
    asset_id: str,
    db:       AsyncSession = Depends(get_db),
    caller:   User         = Depends(audited("network.edit")),
):
    await service.delete_asset(db, caller.tenant_id, caller, asset_id)


# ── Catalogue & codes ────────────────────────────────────────

@router.get("/network/catalogue")
async def get_catalogue(caller: User = Depends(check_permission("network.view"))):
    return {"success": True, "data": build_catalogue()}


@router.get("/network/codes/next")
async def preview_next_code(
    kind:   str          = Query(..., pattern="^(asset|cable)$"),
    type:   str          = Query(..., description="Asset type or cable category"),
    db:     AsyncSession = Depends(get_db),
    caller: User         = Depends(check_permission("network.view")),
):
    key = type.upper()
    if key not in (ASSET_TYPES if kind == "asset" else CABLE_CATEGORIES):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"unknown {kind} type '{type}'")
    # A preview only: another writer may take this code before it is used
    code = (await next_codes(db, caller.tenant_id, kind, key, lock=False))[0]
    return {"success": True, "data": {"code": code}}


# ── Cables ───────────────────────────────────────────────────

@router.get("/network/cables")
async def list_cables(
    category: Optional[str] = Query(None, description="Comma-separated cable categories"),
    status_:  Optional[str] = Query(None, alias="status"),
    q:        Optional[str] = Query(None, max_length=100),
    page:     int           = Query(1, ge=1),
    size:     int           = Query(50, ge=1, le=service.MAX_PAGE_SIZE),
    db:       AsyncSession  = Depends(get_db),
    caller:   User          = Depends(check_permission("network.view")),
):
    items, total = await cable_service.list_cables(
        db, caller.tenant_id, categories=_csv(category), statuses=_csv(status_), q=q, page=page, size=size,
    )
    return {"success": True, "data": {
        "items": [i.model_dump() for i in items], "total": total, "page": page, "size": size,
        "total_pages": max(1, -(-total // size)),
    }}


@router.post("/network/cables", status_code=status.HTTP_201_CREATED)
async def create_cable(
    body:   CableCreate,
    db:     AsyncSession = Depends(get_db),
    caller: User         = Depends(audited("network.edit")),
):
    cable = await cable_service.create_cable(db, caller.tenant_id, caller, body)
    return {"success": True, "data": cable.model_dump()}


@router.get("/network/cables/{cable_id}")
async def get_cable(
    cable_id: str,
    db:       AsyncSession = Depends(get_db),
    caller:   User         = Depends(check_permission("network.view")),
):
    cable = await cable_service.get_cable(db, caller.tenant_id, cable_id)
    return {"success": True, "data": cable.model_dump()}


@router.patch("/network/cables/{cable_id}")
async def update_cable(
    cable_id: str,
    body:     CableUpdate,
    db:       AsyncSession = Depends(get_db),
    caller:   User         = Depends(audited("network.edit")),
):
    cable = await cable_service.update_cable(db, caller.tenant_id, caller, cable_id, body)
    return {"success": True, "data": cable.model_dump()}


@router.delete("/network/cables/{cable_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_cable(
    cable_id: str,
    db:       AsyncSession = Depends(get_db),
    caller:   User         = Depends(audited("network.edit")),
):
    await cable_service.delete_cable(db, caller.tenant_id, caller, cable_id)


# ── Topology (Phase 3) ───────────────────────────────────────

@router.get("/network/assets/{asset_id}/connections")
async def get_asset_connections(
    asset_id: str,
    db:       AsyncSession = Depends(get_db),
    caller:   User         = Depends(check_permission("network.view")),
):
    result = await topology_service.list_connections(db, caller.tenant_id, asset_id)
    return {"success": True, "data": result.model_dump()}


@router.get("/network/assets/{asset_id}/trace")
async def trace_asset(
    asset_id:  str,
    direction: str          = Query("upstream", pattern="^(upstream|downstream)$"),
    db:        AsyncSession = Depends(get_db),
    caller:    User         = Depends(check_permission("network.view")),
):
    result = await topology_service.trace(db, caller.tenant_id, asset_id, direction)
    return {"success": True, "data": result.model_dump()}


@router.get("/network/assets/{asset_id}/utilisation")
async def asset_utilisation(
    asset_id: str,
    db:       AsyncSession = Depends(get_db),
    caller:   User         = Depends(check_permission("network.view")),
):
    result = await topology_service.utilisation(db, caller.tenant_id, asset_id)
    return {"success": True, "data": result.model_dump()}


@router.post("/network/connections", status_code=status.HTTP_201_CREATED)
async def create_connection(
    body:   ConnectionCreate,
    db:     AsyncSession = Depends(get_db),
    caller: User         = Depends(audited("network.edit")),
):
    result = await connection_work.validate_logical_link(db, caller.tenant_id, body)
    if result is None:
        result = await topology_service.create_connection(db, caller.tenant_id, caller, body)
    return {"success": True, "data": result.model_dump()}


@router.post("/network/connections/preview")
async def preview_connection(
    body: connection_work.ConnectionPreviewRequest,
    db: AsyncSession = Depends(get_db),
    caller: User = Depends(check_permission("network.view")),
):
    return {"success": True, "data": await connection_work.preview(db, caller.tenant_id, body)}


@router.post("/network/connections/confirm", status_code=status.HTTP_201_CREATED)
async def confirm_connection(
    body: connection_work.ConnectionConfirmation,
    db: AsyncSession = Depends(get_db),
    caller: User = Depends(audited("network.edit")),
):
    return {"success": True, "data": await connection_work.confirm(db, caller.tenant_id, caller, body)}


@router.delete("/network/connections/{connection_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_connection(
    connection_id: str,
    db:            AsyncSession = Depends(get_db),
    caller:        User         = Depends(audited("network.edit")),
):
    await topology_service.delete_connection(db, caller.tenant_id, caller, connection_id)


@router.get("/network/cables/{cable_id}/fibers")
async def list_cable_fibres(
    cable_id: str,
    db:       AsyncSession = Depends(get_db),
    caller:   User         = Depends(check_permission("network.view")),
):
    fibres = await topology_service.list_fibres(db, caller.tenant_id, cable_id)
    return {"success": True, "data": [f.model_dump() for f in fibres]}


@router.patch("/network/cables/{cable_id}/fibers/{fiber_no}")
async def update_cable_fibre(
    cable_id: str,
    fiber_no: int,
    body:     FibreUpdate,
    db:       AsyncSession = Depends(get_db),
    caller:   User         = Depends(audited("network.edit")),
):
    fibre = await topology_service.set_fibre_status(db, caller.tenant_id, caller, cable_id, fiber_no, body.status)
    return {"success": True, "data": fibre.model_dump()}
