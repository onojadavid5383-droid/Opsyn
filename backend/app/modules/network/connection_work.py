"""Preview and confirm live connections using the recorded fibre and port inventory."""

from __future__ import annotations

import hashlib
import json
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, Field, PositiveInt, field_validator, model_validator
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.modules.network import fibre_paths, topology_service
from app.modules.network.asset_types import CONNECTION_TYPES
from app.modules.network.cascade import validate_cascade
from app.modules.network.lifecycle import LIVE_STATES
from app.modules.network.schemas import ConnectionCreate
from app.modules.network.topology import fibre_identity, sync_cable_connection

SPAN_DEVICES = {"ODF", "CABINET", "CLOSURE", "FDT"}


class ConnectionSelection(BaseModel):
    source_asset_id: UUID
    dest_asset_id: UUID
    cable_id: UUID | None = None


class EndpointAssignment(BaseModel):
    port_id: UUID | None = None
    patch_port_id: UUID | None = None
    tray_id: UUID | None = None
    position_no: PositiveInt | None = None
    splice_cable_id: UUID | None = None
    splice_fiber_no: PositiveInt | None = None
    preconnectorized: bool = False

    @model_validator(mode="after")
    def validate_fields(self):
        if (self.tray_id is None) != (self.position_no is None):
            raise ValueError("Choose both a tray and a position")
        if self.port_id is None and self.splice_cable_id is None:
            raise ValueError("Choose a port or a splice at each end")
        if self.preconnectorized and (self.tray_id or self.splice_cable_id):
            raise ValueError("A pre-connectorized end uses a port without a splice position")
        if self.splice_cable_id is not None:
            if self.splice_fiber_no is None or self.tray_id is None or self.port_id or self.patch_port_id:
                raise ValueError("A splice needs a continuation cable, core and tray position")
        elif self.splice_fiber_no is not None:
            raise ValueError("Choose the splice cable first")
        return self


class CoreAssignment(BaseModel):
    fiber_no: PositiveInt
    source: EndpointAssignment
    destination: EndpointAssignment


class ConnectionConfirmation(ConnectionSelection):
    operation_id: UUID
    connection_type: str
    assignments: list[CoreAssignment] = Field(default_factory=list, max_length=288)
    confirmed: Literal[True]

    @field_validator("connection_type")
    @classmethod
    def validate_link(cls, value):
        if value not in CONNECTION_TYPES:
            raise ValueError("Choose a link type from the network catalogue")
        return value


def conflict(message: str):
    raise HTTPException(409, message)


async def _assets(db, tid, body, *, lock=False):
    if body.source_asset_id == body.dest_asset_id:
        raise HTTPException(422, "Choose two different devices")
    assets = {}
    for asset_id in sorted((body.source_asset_id, body.dest_asset_id)):
        asset = await fibre_paths._asset(db, tid, asset_id, lock=lock)
        if asset.lifecycle_status not in LIVE_STATES:
            conflict(f"{asset.asset_code} is not in service")
        assets[asset_id] = asset
    source, dest = assets[body.source_asset_id], assets[body.dest_asset_id]
    validate_cascade(source.asset_type, dest.asset_type)
    return source, dest


async def _cable(db, tid, cable_id, *, lock=False):
    row = (await db.execute(text(f"""
        SELECT c.id, c.asset_code, c.fiber_count, c.fibres_per_tube, c.cable_category,
               c.source_asset_id, c.dest_asset_id, c.lifecycle_status, c.creation_method,
               c.attributes, c.endpoint_link_type,
               s.asset_code AS source_code, d.asset_code AS dest_code
        FROM net_cables c
        LEFT JOIN net_assets s ON s.id = c.source_asset_id AND s.tenant_id = c.tenant_id
        LEFT JOIN net_assets d ON d.id = c.dest_asset_id AND d.tenant_id = c.tenant_id
        WHERE c.id = :i AND c.tenant_id = :t AND c.design_id IS NULL AND c.deleted_at IS NULL
        {'FOR UPDATE OF c' if lock else ''}
    """), {"i": cable_id, "t": tid})).first()
    if row is None:
        raise HTTPException(404, "That cable is not in the live network")
    return row


def cable_problem(cable, source, dest):
    if cable.lifecycle_status not in LIVE_STATES or (cable.attributes or {}).get("map_placeholder"):
        return f"{cable.asset_code} is not an in-service cable with a recorded route"
    if cable.source_asset_id not in (None, source.id) or cable.dest_asset_id not in (None, dest.id):
        return (f"{cable.asset_code} is already assigned: {cable.source_code or 'unrecorded'} "
                f"→ {cable.dest_code or 'unrecorded'}. Use its recorded direction or choose another cable.")
    if cable.creation_method == "IMPORTED" and None in (cable.source_asset_id, cable.dest_asset_id):
        return f"Verify the imported endpoints of {cable.asset_code} before allocating cores"
    if not cable.fiber_count:
        return f"{cable.asset_code} has no core count recorded"
    if {source.asset_type, dest.asset_type} <= SPAN_DEVICES and not 4 <= cable.fiber_count <= 96:
        return "Choose a cable with 4 to 96 cores for this equipment span"
    if source.asset_type == "FDT" and dest.asset_type == "FAT" and cable.cable_category != "BOX_TO_BOX":
        return "Choose a Box-to-box cable for an FDT to FAT connection"
    return None


async def _span_problem(db, tid, cable, source, dest):
    problem = cable_problem(cable, source, dest)
    if problem:
        return problem
    conflicting = (await db.execute(text("""
        SELECT s.asset_code AS source_code, d.asset_code AS dest_code
        FROM net_connections n
        JOIN net_assets s ON s.id = n.source_asset_id AND s.tenant_id = n.tenant_id
        JOIN net_assets d ON d.id = n.dest_asset_id AND d.tenant_id = n.tenant_id
        WHERE n.tenant_id = :t AND n.via_cable_id = :c AND n.design_id IS NULL AND n.deleted_at IS NULL
            AND (n.source_asset_id <> :s OR n.dest_asset_id <> :d)
        LIMIT 1
    """), {"t": tid, "c": cable.id, "s": source.id, "d": dest.id})).first()
    if conflicting:
        return f"{cable.asset_code} is already linked to {conflicting.source_code} → {conflicting.dest_code}"
    if None in (cable.source_asset_id, cable.dest_asset_id):
        oriented = (await db.execute(text("""
            SELECT ST_Distance(ST_StartPoint(c.geom)::geography, s.geom::geography)
                 + ST_Distance(ST_EndPoint(c.geom)::geography, d.geom::geography)
                <= ST_Distance(ST_StartPoint(c.geom)::geography, d.geom::geography)
                 + ST_Distance(ST_EndPoint(c.geom)::geography, s.geom::geography)
            FROM net_cables c JOIN net_assets s ON s.id = :s AND s.tenant_id = :t
            JOIN net_assets d ON d.id = :d AND d.tenant_id = :t WHERE c.id = :c AND c.tenant_id = :t
        """), {"t": tid, "s": source.id, "d": dest.id, "c": cable.id})).scalar()
        if oriented is not True:
            return "The stored cable route runs in the opposite direction. Review its endpoint assignment."
    return None


async def _core_usage(db, tid, cable):
    rows = (await db.execute(text("""
        SELECT n.fiber_no, f.status, claim.kind, coalesce(ends.ports, '{}'::jsonb) AS ends
        FROM generate_series(1, :count) AS n(fiber_no)
        LEFT JOIN net_fibers f ON f.cable_id = :c AND f.tenant_id = :t AND f.fiber_no = n.fiber_no
        LEFT JOIN net_capacity_claims claim ON claim.cable_id = :c AND claim.tenant_id = :t
            AND claim.fiber_no = n.fiber_no AND claim.released_at IS NULL
            AND (claim.kind <> 'RESERVED' OR claim.expires_at > clock_timestamp())
        LEFT JOIN LATERAL (
            SELECT jsonb_object_agg(e.side, e.port_id) AS ports FROM net_fiber_ends e
            WHERE e.tenant_id = :t AND e.cable_id = :c AND e.fiber_no = n.fiber_no
        ) ends ON true
        ORDER BY n.fiber_no
    """), {"t": tid, "c": cable.id, "count": cable.fiber_count or 0})).all()
    cores = []
    counts = dict(total=len(rows), available=0, used=0, reserved=0, unavailable=0)
    for row in rows:
        state, reason = core_state(row.status, row.kind, len(row.ends))
        counts[state] += 1
        reusable = next(iter(row.ends.values()), None) if (
            len(row.ends) == 1 and row.kind is None and row.status in (None, "FREE", "USED")
        ) else None
        cores.append({**fibre_identity(row.fiber_no, cable.fibres_per_tube), "state": state, "reason": reason,
                      "ends": row.ends, "reusable": bool(reusable), "status": row.status, "claim": row.kind})
    return cores, counts


def core_state(status, claim, ends):
    if status in ("FAULTY", "DARK"):
        return "unavailable", f"Marked {status.lower()}"
    if ends or status == "USED" or claim == "ALLOCATED":
        return "used", f"{ends} recorded ends" if ends else "Already allocated or marked in use"
    if status == "RESERVED" or claim == "RESERVED":
        return "reserved", "Reserved"
    return "available", None


async def _inventory(db, tid, asset, direction):
    port_list = await fibre_paths.ports(db, tid, asset.id, materialize=False)
    claimed = set((await db.execute(text("""
        SELECT claim.port_id FROM net_capacity_claims claim
        JOIN net_ports p ON p.id = claim.port_id AND p.tenant_id = claim.tenant_id
        WHERE claim.tenant_id = :t AND p.asset_id = :a AND claim.released_at IS NULL
          AND (claim.kind <> 'RESERVED' OR claim.expires_at > clock_timestamp())
    """), {"t": tid, "a": asset.id})).scalars().all())
    ports = []
    for port in port_list["ports"]:
        reason = (
            "Claimed" if UUID(port["id"]) in claimed else
            port["status"].capitalize() if port["status"] in ("FAULTY", "RESERVED") else
            "Already patched" if port["patch"] else
            "Already terminated" if port["fibre"] else
            port["status"].capitalize() if port["status"] != "FREE" else None
        )
        ports.append({**port, "reason": reason, "eligible": not reason and port["direction"] in (direction, "BIDI")})

    trays = (await db.execute(text("""
        SELECT t.id, t.tray_no, t.capacity, ARRAY(
            SELECT position_no FROM net_splices s WHERE s.tray_id = t.id AND s.tenant_id = :t
            UNION
            SELECT termination_position FROM net_fiber_ends e
            WHERE e.termination_tray_id = t.id AND e.tenant_id = :t
        ) AS occupied
        FROM net_splice_trays t WHERE t.tenant_id = :t AND t.asset_id = :a ORDER BY t.tray_no
    """), {"t": tid, "a": asset.id})).all()
    tray_options = [{"id": str(t.id), "no": t.tray_no, "capacity": t.capacity,
                     "positions": [n for n in range(1, t.capacity + 1) if n not in t.occupied]} for t in trays]
    continuation = (await db.execute(text("""
        SELECT id, asset_code, fiber_count FROM net_cables
        WHERE tenant_id = :t AND design_id IS NULL AND deleted_at IS NULL AND lifecycle_status = ANY(:states)
          AND (source_asset_id = :a OR dest_asset_id = :a) AND fiber_count > 0 ORDER BY asset_code
    """), {"t": tid, "a": asset.id, "states": list(LIVE_STATES)})).all()
    return {"asset_code": asset.asset_code, "asset_type": asset.asset_type, "ports": ports, "trays": tray_options,
            "continuations": [{"id": str(c.id), "code": c.asset_code, "fiber_count": c.fiber_count} for c in continuation]}


class ConnectionPreviewRequest(ConnectionSelection):
    fiber_nos: list[PositiveInt] = Field(default_factory=list, max_length=288)
    preferred_source_tray: UUID | None = None
    preferred_destination_tray: UUID | None = None


def suggest_positions(trays, count, preferred=None, matching_no=None):
    matching = [t for t in trays if t["id"] == preferred or (preferred is None and t["no"] == matching_no)]
    preferred_set = {t["id"] for t in matching}
    ordered = matching + [t for t in trays if t["id"] not in preferred_set]
    if count and (not matching or len(matching[0]["positions"]) < count):
        together = next((t for t in ordered if len(t["positions"]) >= count), None)
        if together:
            ordered = [together] + [t for t in ordered if t["id"] != together["id"]]
    return [{"tray_id": t["id"], "tray_no": t["no"], "position_no": p}
            for t in ordered for p in t["positions"]][:count]


def _port_suggestions(left, right, cores):
    remaining = [[port for port in end["ports"] if port["eligible"]] for end in (left, right)]
    for core in cores:
        choices = []
        for side, inventory, candidates in zip(("A", "B"), (left, right), remaining, strict=True):
            recorded = core["ends"].get(side)
            if recorded:
                choices.append(_find(inventory["ports"], recorded))
                continue
            matching_no = choices[0]["no"] if choices and choices[0] else None
            match = next((p for p in candidates if p["no"] == matching_no and matching_no is not None), None)
            choice = match or (candidates[0] if candidates else None)
            if choice:
                candidates.remove(choice)
            choices.append(choice)
        yield tuple(port["id"] if port else None for port in choices)


async def preview(db, tid, body: ConnectionPreviewRequest):
    source, dest = await _assets(db, tid, body)
    left = await _inventory(db, tid, source, "OUT")
    right = await _inventory(db, tid, dest, "IN")
    cable = await _cable(db, tid, body.cable_id) if body.cable_id else None
    cores, usage = await _core_usage(db, tid, cable) if cable else ([], None)
    current = {core["fiber_no"]: core for core in cores if core["state"] == "available" or core["reusable"]}
    numbers = [n for n in dict.fromkeys(body.fiber_nos) if n in current]
    ports = list(_port_suggestions(left, right, (current[n] for n in numbers)))
    left_positions = suggest_positions(left["trays"], len(numbers), str(body.preferred_source_tray) if body.preferred_source_tray else None)
    matching = left_positions[0]["tray_no"] if left_positions else None
    right_positions = suggest_positions(right["trays"], len(numbers),
                                        str(body.preferred_destination_tray) if body.preferred_destination_tray else None, matching)
    return {"source": left, "destination": right, "cores": cores, "usage": usage,
            "cable_required": dest.asset_type != "ONU",
            "default_category": "BOX_TO_BOX" if source.asset_type == "FDT" and dest.asset_type == "FAT" else None,
            "cable_problem": await _span_problem(db, tid, cable, source, dest) if cable else None,
            "cable_link_type": cable.endpoint_link_type if cable else None,
            "cable_endpoints": {"source": cable.source_code, "destination": cable.dest_code} if cable else None,
            "proposals": [{"fiber_no": n,
                           "source": left_positions[i] if i < len(left_positions) else None,
                           "destination": right_positions[i] if i < len(right_positions) else None,
                           "source_port_id": ports[i][0] if i >= len(left_positions) or current[n]["ends"].get("A") else None,
                           "destination_port_id": ports[i][1] if i >= len(right_positions) or current[n]["ends"].get("B") else None}
                          for i, n in enumerate(numbers)]}


async def _lock_graph(db, tid):
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
                     {"key": f"network-connections:{tid}"})


async def validate_logical_link(db, tid, body: ConnectionCreate):
    """Keep the older logical-link endpoint subject to the same cable policy."""
    await _lock_graph(db, tid)
    selection = ConnectionSelection(source_asset_id=fibre_paths._id(body.source_asset_id, "Source device"),
                                    dest_asset_id=fibre_paths._id(body.dest_asset_id, "Destination device"),
                                    cable_id=fibre_paths._id(body.via_cable_id, "The cable") if body.via_cable_id else None)
    source, dest = await _assets(db, tid, selection, lock=True)
    if not selection.cable_id:
        if dest.asset_type != "ONU":
            raise HTTPException(422, "Choose a cable for this connection")
        return
    cable = await _cable(db, tid, selection.cable_id, lock=True)
    problem = await _span_problem(db, tid, cable, source, dest)
    if problem:
        conflict(problem)
    if (cable.source_asset_id, cable.dest_asset_id) != (source.id, dest.id):
        conflict("Use Add connection to confirm the cable's two endpoints")
    links = await topology_service.list_connections(db, tid, str(source.id))
    existing = next((link for link in links.downstream if link.peer.id == str(dest.id)
                     and link.via_cable and link.via_cable.id == str(cable.id)), None)
    if existing is None or existing.connection_type != body.connection_type:
        conflict("Use Add connection to confirm this cable relationship and its physical ends")
    return existing


async def _lock_selected_ports(db, tid, assignments):
    ids = {p for core in assignments for end in (core.source, core.destination)
           for p in (end.port_id, end.patch_port_id) if p}
    if ids:
        await db.execute(text("""
            SELECT id FROM net_ports WHERE tenant_id = :t AND id = ANY(:ids)
            ORDER BY id FOR UPDATE
        """), {"t": tid, "ids": sorted(ids)})


def _find(items, item_id):
    return next((item for item in items if item["id"] == str(item_id)), None)


def _check_endpoint(end, inventory, used_ports, used_positions, needs_patch, existing_port=None):
    label = inventory["asset_code"]
    if existing_port and end.tray_id:
        raise HTTPException(422, f"The recorded tray position on {label} stays with the existing termination")
    if end.tray_id:
        tray = _find(inventory["trays"], end.tray_id)
        position = (end.tray_id, end.position_no)
        if tray is None or end.position_no not in tray["positions"] or position in used_positions:
            conflict(f"A selected tray position on {label} is unavailable. Review the current allocation.")
        used_positions.add(position)
    if end.splice_cable_id:
        if not _find(inventory["continuations"], end.splice_cable_id):
            conflict(f"The continuation cable does not end at {label}")
        if needs_patch:
            raise HTTPException(422, f"Choose a panel port and patch cord on {label} for this cross-connect")
        return

    port = _find(inventory["ports"], end.port_id)
    if existing_port and str(end.port_id) != existing_port:
        conflict(f"Keep the recorded port for the existing termination on {label}")
    reusable = existing_port and port and port["reason"] in ("Already terminated", "Already patched")
    if port is None or (not port["eligible"] and not reusable) or end.port_id in used_ports:
        conflict(f"A selected termination port on {label} is unavailable. Review the current allocation.")
    used_ports.add(end.port_id)
    if needs_patch and not end.patch_port_id:
        raise HTTPException(422, f"Choose a patch cord port on {label}")
    if end.patch_port_id:
        patch = _find(inventory["ports"], end.patch_port_id)
        existing_patch = bool(reusable and port["patch"] and port["patch"]["port_id"] == str(end.patch_port_id))
        if (patch is None or patch["reason"] not in (None, "Already terminated", "Already patched")
                or (patch["patch"] and not existing_patch) or end.patch_port_id in used_ports):
            conflict(f"The patch port on {label} is unavailable")
        if port["type"] not in ("CABINET", "ODF") or patch["type"] not in ("CABINET", "ODF"):
            raise HTTPException(422, f"Choose compatible cabinet or ODF patch ports on {label}")
        if not port["connector"] or not patch["connector"]:
            raise HTTPException(422, f"Record the connector types on both patch ports on {label}")
        if port["connector"].casefold() != patch["connector"].casefold():
            raise HTTPException(422, f"The recorded patch port connectors on {label} differ")
        used_ports.add(end.patch_port_id)


async def _confirm_endpoint(db, tid, caller, asset, cable_id, fiber_no, end, *, reuse=False):
    if end.splice_cable_id:
        await fibre_paths.add_splice(
            db, tid, caller, asset.id, {"cable_id": cable_id, "fiber_no": fiber_no},
            {"cable_id": end.splice_cable_id, "fiber_no": end.splice_fiber_no},
            tray_id=end.tray_id, position_no=end.position_no, return_inventory=False,
        )
        return
    if not reuse:
        await fibre_paths.set_port_fibre(db, tid, caller, end.port_id, cable_id, fiber_no, return_inventory=False)
    if end.tray_id:
        await db.execute(text("""
            UPDATE net_fiber_ends SET termination_tray_id = :tray, termination_position = :pos
            WHERE tenant_id = :t AND port_id = :port
        """), {"t": tid, "port": end.port_id, "tray": end.tray_id, "pos": end.position_no})
    if end.patch_port_id:
        await fibre_paths.set_patch(db, tid, caller, end.port_id, end.patch_port_id, return_inventory=False)


async def _confirm_span(db, tid, caller, body, source, dest):
    if not body.assignments:
        raise HTTPException(422, "Select at least one cable core and confirm both ends")
    await _lock_selected_ports(db, tid, body.assignments)
    cable_ids = {body.cable_id} | {end.splice_cable_id for core in body.assignments
                                  for end in (core.source, core.destination) if end.splice_cable_id}
    cables = {cid: await _cable(db, tid, cid, lock=True) for cid in sorted(cable_ids)}
    cable = cables[body.cable_id]
    problem = await _span_problem(db, tid, cable, source, dest)
    if problem:
        conflict(problem)
    if cable.endpoint_link_type and cable.endpoint_link_type != body.connection_type:
        conflict(f"{cable.asset_code} already uses the {cable.endpoint_link_type} link type")
    reverse = (await db.execute(text("""
        WITH RECURSIVE downstream(id) AS (
            SELECT CAST(:d AS uuid)
            UNION
            SELECT n.dest_asset_id FROM downstream w JOIN net_connections n ON n.source_asset_id = w.id
            WHERE n.tenant_id = :t AND n.design_id IS NULL AND n.deleted_at IS NULL
        )
        SELECT 1 FROM downstream WHERE id = :s
    """), {"t": tid, "s": source.id, "d": dest.id})).scalar()
    if reverse:
        conflict(f"{dest.asset_code} already feeds {source.asset_code}; this would create a loop")

    left = await _inventory(db, tid, source, "OUT")
    right = await _inventory(db, tid, dest, "IN")
    core_states = {}
    for cid, record in cables.items():
        cores, _ = await _core_usage(db, tid, record)
        core_states[cid] = {core["fiber_no"]: core for core in cores}
    used_ports, used_positions, used_cores, used_splice_ends = set(), set(), set(), set()
    cabinet_pair = source.asset_type == dest.asset_type == "CABINET"
    for core in body.assignments:
        n = core.fiber_no
        core_info = core_states[cable.id].get(n)
        if n in used_cores or not core_info or not (core_info["state"] == "available" or core_info["reusable"]):
            conflict(f"{cable.asset_code} core {n} is already used, reserved or unavailable")
        used_cores.add(n)
        paired_trays = cabinet_pair and (core.source.tray_id or core.destination.tray_id)
        for end, inventory, asset, side in ((core.source, left, source, "A"), (core.destination, right, dest, "B")):
            needs_patch = asset.asset_type in ("CABINET", "ODF") and (
                body.connection_type == "PATCH" or (cabinet_pair and end.port_id is not None)
            )
            existing_port = core_info["ends"].get(side)
            if paired_trays and not (end.tray_id or end.preconnectorized or existing_port):
                raise HTTPException(422, f"Choose an available tray position or confirm a pre-connectorized end on {asset.asset_code}")
            if existing_port and end.splice_cable_id:
                conflict(f"Keep the recorded termination on {asset.asset_code}")
            _check_endpoint(end, inventory, used_ports, used_positions, needs_patch, existing_port)
            if end.splice_cable_id:
                splice_end = (asset.id, end.splice_cable_id, end.splice_fiber_no)
                continuation = cables[end.splice_cable_id]
                continuation_core = core_states[continuation.id].get(end.splice_fiber_no)
                continuation_side = "A" if continuation.source_asset_id == asset.id else "B"
                if (end.splice_cable_id == cable.id or splice_end in used_splice_ends
                        or not continuation_core or continuation_side in continuation_core["ends"]
                        or continuation_core["claim"]
                        or continuation_core["status"] in ("RESERVED", "DARK", "FAULTY")
                        or (continuation_core["status"] == "USED" and not continuation_core["ends"])):
                    conflict(f"A selected continuation core at {asset.asset_code} is already used, reserved or unavailable")
                used_splice_ends.add(splice_end)

    await db.execute(text("""
        UPDATE net_cables SET source_asset_id = :s, dest_asset_id = :d, endpoint_link_type = :link,
            updated_at = now(), updated_by = :actor WHERE id = :c AND tenant_id = :t
    """), {"t": tid, "s": source.id, "d": dest.id, "c": cable.id, "link": body.connection_type, "actor": caller.id})
    for core in body.assignments:
        ends = core_states[cable.id][core.fiber_no]["ends"]
        await _confirm_endpoint(db, tid, caller, source, cable.id, core.fiber_no, core.source, reuse="A" in ends)
        await _confirm_endpoint(db, tid, caller, dest, cable.id, core.fiber_no, core.destination, reuse="B" in ends)
    await sync_cable_connection(db, tid, cable.id)
    return (await db.execute(text("""
        SELECT id FROM net_connections
        WHERE tenant_id = :t AND source_table = 'net_cables' AND source_id = :c AND deleted_at IS NULL
    """), {"t": tid, "c": cable.id})).scalar_one()


async def confirm(db, tid, caller, body: ConnectionConfirmation):
    await _lock_graph(db, tid)
    payload = body.model_dump(mode="json")
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    key = {"t": tid, "i": body.operation_id}
    saved = (await db.execute(text("""
        SELECT actor_id, request_hash, result FROM net_connection_operations WHERE tenant_id = :t AND operation_id = :i
    """), key)).first()
    if saved:
        if saved.actor_id != caller.id or saved.request_hash != digest:
            conflict("This confirmation ID has already been used for a different connection")
        return saved.result

    link = ConnectionCreate(source_asset_id=str(body.source_asset_id), dest_asset_id=str(body.dest_asset_id),
                            connection_type=body.connection_type)
    source, dest = await _assets(db, tid, body, lock=True)
    try:
        async with db.begin_nested():
            if body.cable_id:
                connection_id = await _confirm_span(db, tid, caller, body, source, dest)
            else:
                if dest.asset_type != "ONU" or body.assignments:
                    raise HTTPException(422, "Choose a cable for this connection")
                connection_id = (await topology_service.create_connection(db, tid, caller, link)).id
            result = {**payload, "connection_id": str(connection_id)}
            for asset in (source, dest):
                await fibre_paths._audit(db, tid, caller, asset, "connection confirmation", None, result)
            await db.execute(text("""
                INSERT INTO net_connection_operations (tenant_id, operation_id, actor_id, request_hash, result)
                VALUES (:t, :i, :actor, :digest, CAST(:result AS jsonb))
            """), {**key, "actor": caller.id, "digest": digest, "result": json.dumps(result)})
    except IntegrityError as exc:
        if not any(key in str(exc.orig) for key in ("uq_net_fiber_ends", "uq_net_splices_tray_position", "net_patch_ends")):
            raise
        conflict("An endpoint became occupied during confirmation. Reload availability and review both ends.")
    except DBAPIError as exc:
        if getattr(exc.orig, "sqlstate", None) not in ("40001", "40P01"):
            raise
        conflict("Another inventory update conflicted with this confirmation. Reload availability and retry.")
    return result
