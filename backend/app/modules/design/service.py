# ============================================================
# OPSYN DESIGN SERVICE — app/modules/design/service.py
#
# The design container: create (with version 1), read, update, soft delete;
# per-design inputs (save a parsed file as one batch, list, GeoJSON for the
# map, remove a layer); boundary from the inputs; the working set as
# GeoJSON; the summary strip. BOQ, validation and routing live in their own
# services. Tenant: every query filters tenant_id on top of RLS.
# ============================================================

from __future__ import annotations

import datetime
import json
import uuid
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.design.inputs import LAYER_LABELS, ParsedInputs
from app.modules.design.models import INPUT_LAYERS, LOCKED_STATUSES, Design, DesignInputUpload, DesignVersion
from app.modules.design.schemas import DesignCreate, DesignOut, DesignUpdate, VersionRef
from app.modules.infrastructure.audit_service import write_audit_entry

MAX_INPUT_FEATURES_RETURNED = 20_000


def _uuid_or_404(value: str, what: str = "Design") -> uuid.UUID:
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError):
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{what} not found")


def ensure_editable(design: Design) -> None:
    """Content changes are refused while the design is in review or later."""
    if design.status in LOCKED_STATUSES:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"The design is {design.status.replace('_', ' ').lower()}; its content can't be changed")


async def load_design(db: AsyncSession, tid: uuid.UUID, design_id: str) -> Design:
    design = await db.get(Design, _uuid_or_404(design_id))
    if design is None or design.tenant_id != tid or design.deleted_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Design not found")
    return design


async def _project(db: AsyncSession, tid: uuid.UUID, project_id: str) -> Any:
    row = (await db.execute(text("SELECT id, name FROM projects WHERE id = :id AND tenant_id = :tid"),
                            {"id": _uuid_or_404(project_id, "Project"), "tid": tid})).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    return row


async def design_out(db: AsyncSession, tid: uuid.UUID, design: Design) -> DesignOut:
    r = (await db.execute(text("""
        SELECT p.name AS project_name,
               ST_AsGeoJSON(d.boundary, 7) AS boundary,
               (SELECT ST_Extent(g) FROM (
                    SELECT d.boundary AS g
                    UNION ALL SELECT geom FROM design_inputs WHERE design_id = d.id
                    UNION ALL SELECT geom FROM net_assets WHERE design_id = d.id AND deleted_at IS NULL
                    UNION ALL SELECT geom FROM net_cables WHERE design_id = d.id AND deleted_at IS NULL
               ) x) AS ext,
               v.id AS v_id, v.version_no, v.label, v.creation_method, v.created_at AS v_created,
               EXISTS (SELECT 1 FROM design_versions ev WHERE ev.design_id = d.id
                       AND ev.creation_method IN ('AUTO', 'IMPORTED')) AS engine_based
        FROM designs d
        JOIN projects p ON p.id = d.project_id
        LEFT JOIN design_versions v ON v.id = d.current_version_id
        WHERE d.id = :id AND d.tenant_id = :tid
    """), {"id": design.id, "tid": tid})).one()
    counts = {k: 0 for k in INPUT_LAYERS}
    for c in (await db.execute(text(
            "SELECT layer_key, count(*) AS n FROM design_inputs WHERE design_id = :id GROUP BY 1"),
            {"id": design.id})).all():
        counts[c.layer_key] = int(c.n)
    bbox = None
    if r.ext:
        box = (await db.execute(text("SELECT ST_XMin(CAST(:e AS box2d)), ST_YMin(CAST(:e AS box2d)), "
                                     "ST_XMax(CAST(:e AS box2d)), ST_YMax(CAST(:e AS box2d))"), {"e": r.ext})).one()
        bbox = [float(v) for v in box]
    return DesignOut(
        id=str(design.id), project_id=str(design.project_id), project_name=r.project_name,
        name=design.name, description=design.description, status=design.status,
        boundary=json.loads(r.boundary) if r.boundary else None, bbox=bbox,
        method=design.selected_method or ("auto" if r.engine_based else "manual"),
        selected_method=design.selected_method,
        engine_config=design.engine_config or {},
        current_version=VersionRef(id=str(r.v_id), version_no=r.version_no, label=r.label,
                                   creation_method=r.creation_method, created_at=r.v_created.isoformat())
        if r.v_id else None,
        input_counts=counts, created_at=design.created_at.isoformat(), updated_at=design.updated_at.isoformat(),
    )


async def list_designs(db: AsyncSession, tid: uuid.UUID, project_id: str) -> list[DesignOut]:
    project = await _project(db, tid, project_id)
    ids = (await db.execute(text("""
        SELECT id FROM designs WHERE project_id = :p AND tenant_id = :tid AND deleted_at IS NULL
        ORDER BY created_at DESC
    """), {"p": project.id, "tid": tid})).scalars().all()
    return [await design_out(db, tid, await db.get(Design, i)) for i in ids]


MAP_DESIGN_STAGE = """CASE WHEN :deployment THEN d.status = 'DEPLOYED' OR EXISTS (
    SELECT 1 FROM deployments dep WHERE dep.design_id = d.id AND dep.tenant_id = :tid
) ELSE d.status = 'APPROVED' END"""


async def map_projects(db: AsyncSession, tid: uuid.UUID, deployment: bool) -> list[dict[str, Any]]:
    rows = (await db.execute(text(f"""
        SELECT d.id::text AS design_id, d.name AS design_name, p.id::text AS project_id, p.name,
               p.abbreviation, p.ticket_number, p.description, locations.regions,
               ST_AsGeoJSON(d.boundary, 7) AS boundary,
               CASE WHEN ext.box IS NOT NULL THEN
                   ARRAY[ST_XMin(ext.box), ST_YMin(ext.box), ST_XMax(ext.box), ST_YMax(ext.box)]
               END AS bbox
        FROM designs d
        JOIN projects p ON p.id = d.project_id AND p.tenant_id = d.tenant_id
        CROSS JOIN LATERAL (
            SELECT ST_Extent(g) AS box FROM (
                SELECT d.boundary AS g
                UNION ALL SELECT geom FROM design_inputs WHERE design_id = d.id AND tenant_id = :tid
                UNION ALL SELECT geom FROM net_assets WHERE tenant_id = :tid AND deleted_at IS NULL
                    AND (design_id = d.id OR (:deployment AND origin_design_id = d.id AND design_id IS NULL))
                UNION ALL SELECT a.geom FROM design_asset_refs r
                    JOIN net_assets a ON a.id = r.asset_id AND a.tenant_id = r.tenant_id
                    WHERE r.design_id = d.id AND r.tenant_id = :tid AND r.change_kind = 'REUSE'
                      AND a.deleted_at IS NULL
                UNION ALL SELECT geom FROM net_cables WHERE tenant_id = :tid AND deleted_at IS NULL
                    AND (design_id = d.id OR (:deployment AND origin_design_id = d.id AND design_id IS NULL))
                UNION ALL SELECT geom FROM net_ducts WHERE tenant_id = :tid AND deleted_at IS NULL
                    AND (design_id = d.id OR (:deployment AND origin_design_id = d.id AND design_id IS NULL))
            ) geometry
        ) ext
        CROSS JOIN LATERAL (
            SELECT coalesce(array_agg(DISTINCT btrim(a.value) ORDER BY btrim(a.value)), ARRAY[]::text[]) AS regions
            FROM design_inputs i
            CROSS JOIN LATERAL jsonb_each_text(i.properties) AS a(key, value)
            WHERE i.design_id = d.id AND i.tenant_id = :tid
              AND lower(a.key) IN ('region', 'region_name', 'state', 'state_name', 'lga', 'lga_name', 'district', 'municipality')
              AND btrim(a.value) <> ''
        ) locations
        WHERE d.tenant_id = :tid AND d.deleted_at IS NULL
          AND {MAP_DESIGN_STAGE}
        ORDER BY p.name, p.id, d.id
    """), {"tid": tid, "deployment": deployment})).mappings().all()
    return [{**row, "boundary": json.loads(row["boundary"]) if row["boundary"] else None} for row in rows]


async def map_project_features(db: AsyncSession, tid: uuid.UUID, project_id: str, deployment: bool) -> dict[str, Any]:
    project = await _project(db, tid, project_id)
    ids = (await db.execute(text(f"""
        SELECT d.id FROM designs d
        WHERE d.project_id = :project AND d.tenant_id = :tid AND d.deleted_at IS NULL AND {MAP_DESIGN_STAGE}
    """), {"project": project.id, "tid": tid, "deployment": deployment})).scalars().all()
    return await _working_set_features(db, tid, list(ids), deployment=deployment, include_reused=True)


def _validate_engine_config(cfg: dict[str, Any]) -> None:
    from app.modules.fttx_designer.config_io import InvalidFttxConfigError, config_from_dict
    try:
        config_from_dict(cfg)
    except InvalidFttxConfigError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))


async def create_design(db: AsyncSession, tid: uuid.UUID, caller: Any, project_id: str, body: DesignCreate) -> DesignOut:
    project = await _project(db, tid, project_id)
    _validate_engine_config(body.engine_config)
    design = Design(tenant_id=tid, project_id=project.id, name=body.name, description=body.description,
                    selected_method=body.method,
                    engine_config=body.engine_config, created_by=caller.id, updated_by=caller.id)
    db.add(design)
    await db.flush()
    v1 = DesignVersion(tenant_id=tid, design_id=design.id, version_no=1, creation_method="INITIAL",
                       label="Created", created_by=caller.id)
    db.add(v1)
    await db.flush()
    design.current_version_id = v1.id
    await db.flush()
    await write_audit_entry(db, asset_type="design", asset_id=design.id, asset_key=design.name, action="create",
                            actor_user=caller, tenant_id=tid,
                            new_data={"project_id": str(project.id), "name": design.name, "method": body.method})
    await db.refresh(design)
    return await design_out(db, tid, design)


async def update_design(db: AsyncSession, tid: uuid.UUID, caller: Any, design_id: str, body: DesignUpdate) -> DesignOut:
    design = await load_design(db, tid, design_id)
    sent = body.model_fields_set
    if sent & {"boundary", "engine_config", "status"}:
        ensure_editable(design)
    before = {"name": design.name, "status": design.status}
    if "name" in sent and body.name:
        design.name = body.name.strip()
    if "description" in sent:
        design.description = body.description
    if "status" in sent and body.status:
        design.status = body.status
    if "engine_config" in sent and body.engine_config is not None:
        _validate_engine_config(body.engine_config)
        from app.modules.design import cascade_rules
        was = cascade_rules.mode(design)
        design.engine_config = body.engine_config
        if cascade_rules.mode(design) != was:       # sequential ↔ one to many: re-derive wings, positions, issues
            from app.modules.design import validation_service
            await cascade_rules.restamp_all(db, design)
            await db.flush()
            await validation_service.validate(db, tid, design)
    if "boundary" in sent:
        if body.boundary is None:
            await db.execute(text("UPDATE designs SET boundary = NULL WHERE id = :id"), {"id": design.id})
        else:
            ok = (await db.execute(text("""
                SELECT ST_IsValid(g) AND NOT ST_IsEmpty(g) AND ST_Area(g::geography) > 1 AS ok,
                       ST_IsValidReason(g) AS reason
                FROM (SELECT ST_SetSRID(ST_GeomFromGeoJSON(:g), 4326) AS g) x
            """), {"g": json.dumps(body.boundary.model_dump())})).one()
            if not ok.ok:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                    f"The boundary is not a valid area ({ok.reason}). Redraw it without crossing edges.")
            await db.execute(text("""
                UPDATE designs SET boundary = ST_Multi(ST_SetSRID(ST_GeomFromGeoJSON(:g), 4326)) WHERE id = :id
            """), {"g": json.dumps(body.boundary.model_dump()), "id": design.id})
    design.updated_by = caller.id
    design.updated_at = datetime.datetime.now(datetime.timezone.utc)
    await db.flush()
    await write_audit_entry(db, asset_type="design", asset_id=design.id, asset_key=design.name, action="update",
                            actor_user=caller, tenant_id=tid, old_data=before,
                            new_data={"name": design.name, "status": design.status, "changed": sorted(sent)})
    await db.refresh(design)
    return await design_out(db, tid, design)


async def delete_design(db: AsyncSession, tid: uuid.UUID, caller: Any, design_id: str) -> None:
    design = await load_design(db, tid, design_id)
    if design.status in ("APPROVED", "DEPLOYED"):
        raise HTTPException(status.HTTP_409_CONFLICT, "An approved or deployed design cannot be deleted")
    design.deleted_at = datetime.datetime.now(datetime.timezone.utc)
    design.deleted_by = caller.id
    await db.flush()
    await write_audit_entry(db, asset_type="design", asset_id=design.id, asset_key=design.name,
                            action="soft_delete", actor_user=caller, tenant_id=tid)


async def boundary_from_inputs(db: AsyncSession, tid: uuid.UUID, caller: Any, design_id: str) -> DesignOut:
    """The convex outline of every input, widened by 30 m, as the boundary.

    Convex, not concave: ST_ConcaveHull is pathologically slow on road
    linework (55 s for a handful of segments on PostGIS 3.4), and a person
    can always redraw a tighter boundary by hand.
    """
    design = await load_design(db, tid, design_id)
    ensure_editable(design)
    g = (await db.execute(text("""
        SELECT ST_AsGeoJSON(ST_Multi(
                 ST_Buffer(ST_ConvexHull(ST_Collect(geom))::geography, 30)::geometry), 7)
        FROM design_inputs WHERE design_id = :d
    """), {"d": design.id})).scalar_one()
    if not g:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Upload some inputs first; the boundary is drawn around them.")
    from app.modules.design.schemas import BoundaryGeometry
    return await update_design(db, tid, caller, design_id, DesignUpdate(boundary=BoundaryGeometry(**json.loads(g))))


# ── Inputs ───────────────────────────────────────────────────

async def _checkpoint_if_layer(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design, layer: str,
                               reason: str) -> None:
    """Replacing or removing a layer with data first freezes a version (Phase 8: nothing is lost)."""
    from app.modules.design import versions
    if (await db.execute(text("SELECT 1 FROM design_inputs WHERE design_id = :d AND layer_key = :l LIMIT 1"),
                         {"d": design.id, "l": layer})).first():
        await versions.checkpoint(db, tid, design, reason, caller)


async def save_inputs(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design, layer: str,
                      filename: str, mode: str, parsed: ParsedInputs) -> dict[str, Any]:
    ensure_editable(design)
    if parsed.errors:
        return {"status": "rejected", "layer_key": layer, "feature_count": 0,
                "errors": parsed.errors, "warnings": parsed.warnings, "upload_id": None}
    if mode == "replace":
        await _checkpoint_if_layer(db, tid, caller, design, layer, f"Before replacing {LAYER_LABELS[layer].lower()}")
        await db.execute(text("DELETE FROM design_inputs WHERE design_id = :d AND layer_key = :l"),
                         {"d": design.id, "l": layer})
    upload = DesignInputUpload(tenant_id=tid, design_id=design.id, layer_key=layer, filename=filename,
                               file_hash=parsed.file_hash, feature_count=len(parsed.features), mode=mode,
                               uploaded_by=caller.id)
    db.add(upload)
    await db.flush()
    await db.execute(text("""
        INSERT INTO design_inputs (tenant_id, design_id, layer_key, geom, properties, upload_id)
        VALUES (:tid, :d, :l, ST_SetSRID(ST_GeomFromGeoJSON(:g), 4326), CAST(:p AS jsonb), :u)
    """), [{"tid": tid, "d": design.id, "l": layer, "g": json.dumps(f["geometry"]),
            "p": json.dumps(f["properties"]), "u": upload.id} for f in parsed.features])
    outside = 0
    if design.boundary is not None:
        outside = (await db.execute(text("""
            SELECT count(*) FROM design_inputs i JOIN designs d ON d.id = i.design_id
            WHERE i.upload_id = :u AND NOT ST_Intersects(d.boundary, i.geom)
        """), {"u": upload.id})).scalar_one()
    warnings = list(parsed.warnings)
    if outside:
        warnings.append(f"{outside} features lie outside the design boundary")
    if design.status == "GENERATED":
        design.status = "MODIFIED"
    design.updated_at = datetime.datetime.now(datetime.timezone.utc)
    await db.flush()
    await write_audit_entry(db, asset_type="design_input", asset_id=design.id, asset_key=f"{design.name}: {layer}",
                            action="upload", actor_user=caller, tenant_id=tid,
                            new_data={"layer": layer, "filename": filename, "mode": mode, "features": len(parsed.features)})
    return {"status": "saved", "layer_key": layer, "feature_count": len(parsed.features),
            "errors": [], "warnings": warnings, "upload_id": str(upload.id)}


async def list_inputs(db: AsyncSession, tid: uuid.UUID, design: Design) -> list[dict[str, Any]]:
    counts = {r.layer_key: int(r.n) for r in (await db.execute(text(
        "SELECT layer_key, count(*) AS n FROM design_inputs WHERE design_id = :d AND tenant_id = :tid GROUP BY 1"),
        {"d": design.id, "tid": tid})).all()}
    last = {r.layer_key: r for r in (await db.execute(text("""
        SELECT DISTINCT ON (layer_key) layer_key, filename, uploaded_at, mode, feature_count
        FROM design_input_uploads WHERE design_id = :d AND tenant_id = :tid
        ORDER BY layer_key, uploaded_at DESC
    """), {"d": design.id, "tid": tid})).all()}
    return [{
        "layer_key": k, "label": LAYER_LABELS[k], "feature_count": counts.get(k, 0),
        "last_upload": {"filename": last[k].filename, "uploaded_at": last[k].uploaded_at.isoformat(),
                        "mode": last[k].mode, "feature_count": last[k].feature_count} if k in last else None,
    } for k in INPUT_LAYERS]


async def input_features(db: AsyncSession, tid: uuid.UUID, design: Design, layer: str, *,
                         limit: int | None = MAX_INPUT_FEATURES_RETURNED) -> dict[str, Any]:
    rows = (await db.execute(text("""
        SELECT id, ST_AsGeoJSON(geom, 7) AS g, properties FROM design_inputs
        WHERE design_id = :d AND tenant_id = :tid AND layer_key = :l ORDER BY created_at, id LIMIT :cap
    """), {"d": design.id, "tid": tid, "l": layer, "cap": limit + 1 if limit is not None else None})).all()
    truncated = limit is not None and len(rows) > limit
    return {"type": "FeatureCollection", "truncated": truncated, "features": [
        {"type": "Feature", "id": str(r.id), "geometry": json.loads(r.g),
         "properties": {**(r.properties or {}), "layer_key": layer}}
        for r in rows[:limit]]}


async def delete_inputs(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design, layer: str) -> int:
    ensure_editable(design)
    await _checkpoint_if_layer(db, tid, caller, design, layer, f"Before removing {LAYER_LABELS[layer].lower()}")
    n = (await db.execute(text("DELETE FROM design_inputs WHERE design_id = :d AND tenant_id = :tid AND layer_key = :l"),
                          {"d": design.id, "tid": tid, "l": layer})).rowcount
    await write_audit_entry(db, asset_type="design_input", asset_id=design.id, asset_key=f"{design.name}: {layer}",
                            action="delete", actor_user=caller, tenant_id=tid, old_data={"layer": layer, "features": n})
    return n


# ── Working set & summary ────────────────────────────────────

async def working_set_features(db: AsyncSession, tid: uuid.UUID, design: Design,
                               asset_ids: list[uuid.UUID] | None = None,
                               cable_ids: list[uuid.UUID] | None = None,
                               duct_ids: list[uuid.UUID] | None = None) -> dict[str, Any]:
    """The design's assets and cables as GeoJSON with the same properties the tiles carry.
    With ids, only those rows (the features an edit changed, Phase 7)."""
    return await _working_set_features(db, tid, [design.id], asset_ids, cable_ids, duct_ids)


async def _working_set_features(db: AsyncSession, tid: uuid.UUID, design_ids: list[uuid.UUID],
                                asset_ids: list[uuid.UUID] | None = None,
                                cable_ids: list[uuid.UUID] | None = None,
                                duct_ids: list[uuid.UUID] | None = None,
                                *, deployment: bool = False, include_reused: bool = False) -> dict[str, Any]:
    if not design_ids:
        return {"type": "FeatureCollection", "features": []}
    only = asset_ids is not None or cable_ids is not None or duct_ids is not None
    p = {"designs": design_ids, "tid": tid, "aids": list(asset_ids or []), "cids": list(cable_ids or []),
         "uids": list(duct_ids or []), "deployment": deployment, "include_reused": include_reused}
    assets = (await db.execute(text("""
        SELECT id, asset_code, asset_type, coalesce(name, '') AS name, lifecycle_status, creation_method,
               capacity, used_capacity, attributes, ST_AsGeoJSON(geom, 7) AS g
        FROM net_assets a WHERE tenant_id = :tid AND deleted_at IS NULL
          AND (design_id = ANY(:designs) OR (:deployment AND design_id IS NULL AND origin_design_id = ANY(:designs))
               OR (:include_reused AND EXISTS (
                  SELECT 1 FROM design_asset_refs r WHERE r.tenant_id = :tid AND r.design_id = ANY(:designs)
                    AND r.asset_id = a.id AND r.change_kind = 'REUSE'
               )))
    """ + ("AND id = ANY(:aids)" if only else "")), p)).all()
    # Older pole routes included a short approach from each device to its
    # mounting pole. Trim those verified vertices in the map geometry.
    cables = (await db.execute(text("""
        SELECT c.id, c.asset_code, c.cable_category, coalesce(c.name, '') AS name,
               c.lifecycle_status, c.fiber_count, c.length_m::float8 AS length_m, c.route_method,
               c.source_asset_id, c.dest_asset_id, source_box.asset_code AS source_code, dest_box.asset_code AS dest_code,
               ST_X(ST_StartPoint(c.geom)) AS start_lng, ST_Y(ST_StartPoint(c.geom)) AS start_lat,
               ST_X(ST_EndPoint(c.geom)) AS end_lng, ST_Y(ST_EndPoint(c.geom)) AS end_lat,
               ST_AsGeoJSON(
                   CASE WHEN stub.at_start THEN ST_RemovePoint(trimmed.geom, 1)
                        ELSE trimmed.geom END, 7
               ) AS g
        FROM net_cables c
        LEFT JOIN net_assets source_box ON source_box.id = c.source_asset_id AND source_box.tenant_id = c.tenant_id
        LEFT JOIN net_assets dest_box ON dest_box.id = c.dest_asset_id AND dest_box.tenant_id = c.tenant_id
        LEFT JOIN LATERAL (
            SELECT bool_or(e.at_start) AS at_start, bool_or(NOT e.at_start) AS at_end
            FROM (VALUES
                (true, c.source_asset_id, ST_StartPoint(c.geom), ST_PointN(c.geom, 2)),
                (false, c.dest_asset_id, ST_EndPoint(c.geom), ST_PointN(c.geom, -2))
            ) AS e(at_start, asset_id, endpoint, waypoint)
            JOIN net_assets a ON a.id = e.asset_id AND a.tenant_id = c.tenant_id
                AND a.deleted_at IS NULL AND a.asset_type IN ('FAT', 'FDT')
            WHERE c.attributes->>'route_mode' = 'pole' AND ST_NPoints(c.geom) > 2
              AND ST_DWithin(a.geom::geography, e.endpoint::geography, 0.03)
              AND ST_DWithin(a.geom::geography, e.waypoint::geography, 5)
              AND EXISTS (
                  SELECT 1 FROM net_assets pole
                  WHERE pole.tenant_id = c.tenant_id AND pole.deleted_at IS NULL
                    AND pole.asset_type = 'POLE'
                    AND (pole.design_id = c.design_id OR pole.design_id IS NULL)
                    AND pole.asset_code = a.attributes->>'structure_name'
                    AND ST_DWithin(pole.geom::geography, e.waypoint::geography, 0.03)
              )
        ) stub ON true
        CROSS JOIN LATERAL (
            SELECT CASE WHEN stub.at_end AND (NOT coalesce(stub.at_start, false) OR ST_NPoints(c.geom) > 3)
                        THEN ST_RemovePoint(c.geom, ST_NPoints(c.geom) - 2)
                        ELSE c.geom END AS geom
        ) trimmed
        WHERE c.tenant_id = :tid AND c.deleted_at IS NULL
          AND (c.design_id = ANY(:designs) OR (:deployment AND c.design_id IS NULL AND c.origin_design_id = ANY(:designs)))
    """ + ("AND c.id = ANY(:cids)" if only else "")), p)).all()
    feats = [{"type": "Feature", "geometry": json.loads(a.g), "properties": {
        "kind": "asset", "id": str(a.id), "asset_code": a.asset_code, "asset_type": a.asset_type, "name": a.name,
        "lifecycle_status": a.lifecycle_status, "creation_method": a.creation_method,
        "capacity": a.capacity, "used_capacity": a.used_capacity, "attributes": a.attributes or {}}} for a in assets]
    feats += [{"type": "Feature", "geometry": json.loads(c.g), "properties": {
        "kind": "cable", "id": str(c.id), "asset_code": c.asset_code, "cable_category": c.cable_category,
        "name": c.name, "lifecycle_status": c.lifecycle_status, "fiber_count": c.fiber_count,
        "length_m": c.length_m, "route_method": c.route_method,
        "source_asset_id": str(c.source_asset_id) if c.source_asset_id else None, "source_code": c.source_code,
        "dest_asset_id": str(c.dest_asset_id) if c.dest_asset_id else None, "dest_code": c.dest_code,
        "start_lng": c.start_lng, "start_lat": c.start_lat, "end_lng": c.end_lng, "end_lat": c.end_lat}} for c in cables]
    # chunk 5.2: the design's ducts
    from app.modules.design.versions import duct_properties
    ducts = (await db.execute(text("""
        SELECT to_jsonb(t) - 'geom' - 'design_geom' - 'asbuilt_geom' AS row, ST_AsGeoJSON(geom, 7) AS g
        FROM net_ducts t WHERE tenant_id = :tid AND deleted_at IS NULL
          AND (design_id = ANY(:designs) OR (:deployment AND design_id IS NULL AND origin_design_id = ANY(:designs)))
    """ + ("AND id = ANY(:uids)" if only else "")), p)).all()
    feats += [{"type": "Feature", "geometry": json.loads(d.g), "properties": duct_properties(d.row)} for d in ducts]
    return {"type": "FeatureCollection", "features": feats}


async def summary(db: AsyncSession, tid: uuid.UUID, design: Design) -> dict[str, Any]:
    p = {"d": design.id, "tid": tid}
    r = (await db.execute(text("""
        SELECT
          (SELECT count(*) FROM design_inputs WHERE design_id = :d AND layer_key = 'homepass') AS homepasses,
          (SELECT coalesce(sum(CASE WHEN properties->>'customers' ~ '^[0-9]+$' THEN (properties->>'customers')::int ELSE 1 END), 0)
             FROM design_inputs WHERE design_id = :d AND layer_key = 'homepass') AS customers,
          (SELECT count(*) FROM net_assets WHERE design_id = :d AND deleted_at IS NULL AND asset_type = 'FDT') AS fdt,
          (SELECT count(*) FROM net_assets WHERE design_id = :d AND deleted_at IS NULL AND asset_type = 'FAT') AS fat,
          (SELECT count(*) FROM net_assets WHERE design_id = :d AND deleted_at IS NULL AND asset_type = 'SPLITTER') AS splitters,
          (SELECT count(*) FROM net_assets WHERE design_id = :d AND deleted_at IS NULL AND asset_type = 'CLOSURE') AS closures,
          (SELECT count(*) FROM net_assets WHERE design_id = :d AND deleted_at IS NULL AND asset_type = 'POLE') AS poles,
          (SELECT coalesce(sum(length_m), 0)::float8 FROM net_cables WHERE design_id = :d AND deleted_at IS NULL) AS cable_m,
          (SELECT count(*) FILTER (WHERE severity = 'ERROR') FROM design_validation_issues WHERE design_id = :d) AS errors,
          (SELECT count(*) FILTER (WHERE severity = 'WARNING') FROM design_validation_issues WHERE design_id = :d) AS warnings,
          (SELECT v.validation_summary->>'validated_at' FROM designs d JOIN design_versions v ON v.id = d.current_version_id
             WHERE d.id = :d) AS validated_at
    """), p)).one()
    return {
        "homepasses": int(r.homepasses), "customers": int(r.customers), "fdt": int(r.fdt), "fat": int(r.fat),
        "splitters": int(r.splitters), "closures": int(r.closures), "poles": int(r.poles),
        "cable_km": round(float(r.cable_m) / 1000.0, 3), "errors": int(r.errors or 0), "warnings": int(r.warnings or 0),
        "validated_at": r.validated_at,
    }


async def reuses(db: AsyncSession, tid: uuid.UUID, design: Design) -> list[dict[str, Any]]:
    """The live assets this design reuses (design_asset_refs, chunks 1.4/1.5b): nothing is created or bought for them."""
    rows = (await db.execute(text("""
        SELECT a.id::text AS asset_id, a.asset_code, a.asset_type, a.lifecycle_status, r.match_method,
               r.match_distance_m::float8 AS match_distance_m
        FROM design_asset_refs r JOIN net_assets a ON a.id = r.asset_id
        WHERE r.design_id = :d AND r.tenant_id = :t AND r.change_kind = 'REUSE'
        ORDER BY a.asset_code
    """), {"d": design.id, "t": tid})).all()
    return [dict(r._mapping) for r in rows]


async def asset_changes(db: AsyncSession, tid: uuid.UUID, design: Design) -> list[dict[str, Any]]:
    """Everything the design does with live assets (chunk 1.5c): reuse, proposed change, proposed retirement.
    `current` holds the live values a MODIFY would replace, so the proposal reads as before -> after."""
    rows = (await db.execute(text("""
        SELECT a.id::text AS asset_id, a.asset_code, a.asset_type, a.lifecycle_status, r.change_kind, r.match_method,
               r.match_distance_m::float8 AS match_distance_m, r.proposed, r.reason, r.base_updated_at,
               jsonb_build_object('name', a.name, 'description', a.description, 'capacity', a.capacity,
                                  'attributes', a.attributes) AS current
        FROM design_asset_refs r JOIN net_assets a ON a.id = r.asset_id
        WHERE r.design_id = :d AND r.tenant_id = :t
        ORDER BY a.asset_code
    """), {"d": design.id, "t": tid})).all()
    return [dict(r._mapping) for r in rows]


# ── BOQ allowances (chunk 2.2) ───────────────────────────────

async def boq_allowances(design: Design) -> dict[str, Any]:
    from app.modules.design import boq_lines
    return {"allowances": boq_lines.parse_allowances(design.boq_allowances).as_json(), "rules": {
        k: v for k, v in boq_lines.RULES.items() if k in ("slack_per_end", "drop_service_loop", "aerial_sag")}}


async def set_boq_allowances(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design,
                             raw: dict[str, Any]) -> dict[str, Any]:
    """Replace the design's allowance rules ({} = none). Validated; stored canonically; audited. Frozen versions keep
    the rules they were frozen with (versions.take), so this changes only the working set's BOQ."""
    from app.modules.design import audit, boq_lines
    ensure_editable(design)
    try:
        new = boq_lines.parse_allowances(raw).as_json()
    except boq_lines.AllowanceError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from None
    old = boq_lines.parse_allowances(design.boq_allowances).as_json()
    if new != old:
        design.boq_allowances = new
        design.updated_at = datetime.datetime.now(datetime.timezone.utc)
        await db.flush()
        await audit.summary(db, tid, design.id, "boq_allowances_changed", caller, old, new)
    return await boq_allowances(design)


# ── Priced BOQ choices (chunk 2.4): templates loaded, items added or excluded ──

async def boq_choices(db: AsyncSession, tid: uuid.UUID, design: Design) -> dict[str, Any]:
    p = {"d": design.id, "t": tid}
    loaded = [dict(r._mapping) for r in (await db.execute(text("""
        SELECT b.template_id::text AS template_id, t.name, t.feature_kind, t.feature_type, t.is_active, b.loaded_at
        FROM design_boq_templates b JOIN product_templates t ON t.id = b.template_id
        WHERE b.design_id = :d AND b.tenant_id = :t ORDER BY b.loaded_at, b.id
    """), p)).all()]
    adj = [dict(r._mapping) for r in (await db.execute(text("""
        SELECT a.id::text AS id, a.kind, a.product_id::text AS product_id, p.product_code, p.product_name, p.unit,
               a.template_id::text AS template_id, a.quantity, a.reason, a.created_at
        FROM design_boq_adjustments a JOIN products p ON p.id = a.product_id
        WHERE a.design_id = :d AND a.tenant_id = :t ORDER BY a.created_at, a.id
    """), p)).all()]
    for a in adj:
        a["quantity"] = None if a["quantity"] is None else str(a["quantity"])
    return {"templates": loaded, "adjustments": adj}


async def _choice_changed(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design, action: str,
                          detail: dict[str, Any]) -> dict[str, Any]:
    from app.modules.design import audit
    design.updated_at = datetime.datetime.now(datetime.timezone.utc)
    await db.flush()
    await audit.summary(db, tid, design.id, action, caller, None, detail)
    return await boq_choices(db, tid, design)


async def load_boq_template(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design, template_id: Any) -> dict[str, Any]:
    ensure_editable(design)
    tpl = (await db.execute(text("SELECT id, name, is_active FROM product_templates WHERE id = :id AND tenant_id = :t"),
                            {"id": _uuid_or_404(str(template_id), "Template"), "t": tid})).first()
    if tpl is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such template")
    if not tpl.is_active:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Template {tpl.name} is retired")
    if (await db.execute(text("SELECT 1 FROM design_boq_templates WHERE design_id = :d AND template_id = :tpl"),
                         {"d": design.id, "tpl": tpl.id})).first():
        raise HTTPException(status.HTTP_409_CONFLICT, f"Template {tpl.name} is already loaded")
    await db.execute(text(
        "INSERT INTO design_boq_templates (tenant_id, design_id, template_id, loaded_by) VALUES (:t, :d, :tpl, :by)"),
        {"t": tid, "d": design.id, "tpl": tpl.id, "by": getattr(caller, "id", None)})
    return await _choice_changed(db, tid, caller, design, "boq_template_loaded", {"template": tpl.name})


async def unload_boq_template(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design, template_id: Any) -> dict[str, Any]:
    """Unload a template, with the exclusions made against it."""
    ensure_editable(design)
    tpl = _uuid_or_404(str(template_id), "Template")
    gone = (await db.execute(text("DELETE FROM design_boq_templates WHERE design_id = :d AND template_id = :tpl RETURNING id"),
                             {"d": design.id, "tpl": tpl})).first()
    if gone is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "That template isn't loaded in this design")
    await db.execute(text("DELETE FROM design_boq_adjustments WHERE design_id = :d AND template_id = :tpl"),
                     {"d": design.id, "tpl": tpl})
    return await _choice_changed(db, tid, caller, design, "boq_template_unloaded", {"template_id": str(tpl)})


async def add_boq_adjustment(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design,
                             body: dict[str, Any]) -> dict[str, Any]:
    """kind add: a manual item (product, quantity, reason). kind exclude: an item of a loaded template that isn't
    needed (template, product, reason). Both need a reason and survive regeneration."""
    from decimal import Decimal, InvalidOperation
    ensure_editable(design)
    kind = body.get("kind")
    if kind not in ("add", "exclude"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "kind must be add or exclude")
    reason = body.get("reason")
    reason = reason.strip() if isinstance(reason, str) else ""
    if not reason:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Say why")
    if len(reason) > 1000:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "The reason is longer than 1000 characters")
    prod = (await db.execute(text("SELECT id, product_code, is_active FROM products WHERE id = :id AND tenant_id = :t"),
                             {"id": _uuid_or_404(str(body.get("product_id")), "Product"), "t": tid})).first()
    if prod is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such product")
    params: dict[str, Any] = {"t": tid, "d": design.id, "k": kind, "p": prod.id, "r": reason,
                              "by": getattr(caller, "id", None), "tpl": None, "q": None}
    if kind == "add":
        if not prod.is_active:
            raise HTTPException(status.HTTP_409_CONFLICT, f"{prod.product_code} is retired")
        raw = body.get("quantity")
        try:
            q = Decimal(str(raw))
        except (InvalidOperation, ValueError):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "The quantity must be a number") from None
        if isinstance(raw, bool) or not q.is_finite() or q <= 0 or q != q.quantize(Decimal("0.001")):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                "The quantity must be more than 0, with at most 3 decimal places")
        params["q"] = q
    else:
        tpl = _uuid_or_404(str(body.get("template_id")), "Template")
        if not (await db.execute(text("SELECT 1 FROM design_boq_templates WHERE design_id = :d AND template_id = :tpl"),
                                 {"d": design.id, "tpl": tpl})).first():
            raise HTTPException(status.HTTP_409_CONFLICT, "That template isn't loaded in this design")
        if not (await db.execute(text("SELECT 1 FROM product_template_items WHERE template_id = :tpl AND product_id = :p"),
                                 {"tpl": tpl, "p": prod.id})).first():
            raise HTTPException(status.HTTP_409_CONFLICT, f"{prod.product_code} isn't in that template")
        if (await db.execute(text(
                "SELECT 1 FROM design_boq_adjustments WHERE design_id = :d AND kind = 'exclude' AND template_id = :tpl "
                "AND product_id = :p"), {"d": design.id, "tpl": tpl, "p": prod.id})).first():
            raise HTTPException(status.HTTP_409_CONFLICT, f"{prod.product_code} is already removed")
        params["tpl"] = tpl
    await db.execute(text("""
        INSERT INTO design_boq_adjustments (tenant_id, design_id, kind, product_id, template_id, quantity, reason, created_by)
        VALUES (:t, :d, :k, :p, :tpl, :q, :r, :by)
    """), params)
    action = "boq_item_added" if kind == "add" else "boq_item_removed"
    return await _choice_changed(db, tid, caller, design, action,
                                 {"product": prod.product_code, "reason": reason,
                                  "quantity": None if params["q"] is None else str(params["q"])})


async def delete_boq_adjustment(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design,
                                adjustment_id: Any) -> dict[str, Any]:
    """Undo an addition or a removal."""
    ensure_editable(design)
    gone = (await db.execute(text(
        "DELETE FROM design_boq_adjustments WHERE id = :id AND design_id = :d RETURNING kind, product_id"),
        {"id": _uuid_or_404(str(adjustment_id), "BOQ change"), "d": design.id})).first()
    if gone is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such BOQ change in this design")
    return await _choice_changed(db, tid, caller, design, "boq_change_undone",
                                 {"kind": gone.kind, "product_id": str(gone.product_id)})
