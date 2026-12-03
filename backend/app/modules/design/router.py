# ============================================================
# OPSYN DESIGN ROUTER — app/modules/design/router.py
#
#   GET    /projects/{project_id}/designs          a project's designs        network.view
#   POST   /projects/{project_id}/designs          create (with version 1)    design.edit
#   GET    /designs/{id}                           the design                 network.view
#   PATCH  /designs/{id}                           name, status, boundary…    design.edit
#   DELETE /designs/{id}                           soft delete                design.edit
#   POST   /designs/{id}/boundary/from-inputs      boundary around the inputs design.edit
#   GET    /designs/{id}/inputs                    input layers and counts    network.view
#   GET    /designs/{id}/inputs/{layer}            one layer as GeoJSON       network.view
#   POST   /designs/{id}/inputs/{layer}            upload (mode=replace|append) design.edit
#   DELETE /designs/{id}/inputs/{layer}            remove a layer             design.edit
#   GET    /designs/{id}/features                  working set as GeoJSON     network.view
#   GET    /designs/{id}/summary                   the summary strip          network.view
#   GET    /designs/{id}/boq                       quantities + street BOQ    network.view
#   POST   /designs/{id}/validate                  run the checks             design.edit
#   GET    /designs/{id}/validation                the stored issues          network.view
#   POST   /designs/{id}/route                     road-graph route           design.edit
#   POST   /designs/{id}/generate                  queue an auto design (P5)  design.edit
#   GET    /designs/{id}/generate/status           latest auto run, progress  network.view
#   GET    /designs/{id}/importable-runs           completed FTTx runs        network.view
#   POST   /designs/{id}/import-run                a run's output → version   design.edit
#   POST   /designs/{id}/operations                one manual edit (P6)       design.edit
#   POST   /designs/{id}/operations/undo|redo      server-side undo / redo    design.edit
#   GET    /designs/{id}/operations                the edit log + undo state  network.view
#   POST   /designs/{id}/snap                      where a click lands        network.view
#   GET    /designs/{id}/versions                  versions, current first    network.view
#   POST   /designs/{id}/versions                  save (name) the current    design.edit
#   GET    /designs/{id}/versions/{no}/features    a version's map features   network.view
#   GET    /designs/{id}/boq-priced               priced BOQ, amount, warnings network.view
#   GET    /designs/{id}/boq-choices              loaded templates, changes  network.view
#   POST   /designs/{id}/boq-templates            load a template (2.4)      design.edit
#   DELETE /designs/{id}/boq-templates/{tid}      unload it                  design.edit
#   POST   /designs/{id}/boq-adjustments          add an item / remove one   design.edit
#   DELETE /designs/{id}/boq-adjustments/{aid}    undo that change           design.edit
#   GET    /designs/{id}/boq-allowances           the BOQ allowance rules    network.view
#   PUT    /designs/{id}/boq-allowances           replace them (2.2)         design.edit
#   GET    /designs/{id}/compare?from=&to=         added/removed/moved/changed, plus  network.view
#                                                  live-asset refs and add/modify/reuse/remove (1.5d)
#   POST   /designs/{id}/versions/{no}/restore     back to a version (new one) design.edit
#   GET    /designs/{id}/history                   the design's audit trail   network.view
#   GET    /network/history/{entity_id}            one asset / cable's trail  network.view
#
# {success, data} envelope. 404 unknown / other-tenant design, 409 state,
# 422 bad input or no road route.
# ============================================================

from __future__ import annotations

from typing import Any

from pydantic import BaseModel
from fastapi import APIRouter, Body, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.dependencies.permissions import check_permission
from app.modules.design.audit import audited
from app.modules.design import (
    audit, auto_design, boq_service, operations, routing_service, service, snap, validation_service, versions,
)
from app.modules.design import import_keywords
from app.modules.design.inputs import parse_input_file
from app.modules.design.kmz import design_kmz
from app.modules.design.models import INPUT_LAYERS
from app.modules.design.schemas import (
    DesignCreate, DesignUpdate, GenerateRequest, ImportRunRequest, RouteRequest, SaveVersionRequest, SnapRequest,
)
from app.modules.staff.models import User

router = APIRouter()


class ImportKeywordsBody(BaseModel):
    attribute: str
    new_keywords: list[str] = []
    existing_keywords: list[str] = []
    code_attribute: str

MAX_INPUT_BYTES = 20 * 1024 * 1024


def _layer(layer_key: str) -> str:
    if layer_key not in INPUT_LAYERS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Unknown input layer '{layer_key}'")
    return layer_key


@router.get("/projects/{project_id}/designs")
async def list_designs(project_id: str, db: AsyncSession = Depends(get_db),
                       caller: User = Depends(check_permission("network.view"))):
    designs = await service.list_designs(db, caller.tenant_id, project_id)
    return {"success": True, "data": [d.model_dump() for d in designs]}


@router.get("/design-map/projects")
async def design_map_projects(deployment: bool = False, db: AsyncSession = Depends(get_db),
                              caller: User = Depends(check_permission("network.view"))):
    return {"success": True, "data": await service.map_projects(db, caller.tenant_id, deployment)}


@router.get("/design-map/projects/{project_id}/features")
async def design_map_features(project_id: str, deployment: bool = False, db: AsyncSession = Depends(get_db),
                              caller: User = Depends(check_permission("network.view"))):
    return {"success": True, "data": await service.map_project_features(db, caller.tenant_id, project_id, deployment)}


@router.post("/projects/{project_id}/designs", status_code=status.HTTP_201_CREATED)
async def create_design(project_id: str, body: DesignCreate, db: AsyncSession = Depends(get_db),
                        caller: User = Depends(audited("design.edit"))):
    design = await service.create_design(db, caller.tenant_id, caller, project_id, body)
    return {"success": True, "data": design.model_dump()}


@router.post("/projects/{project_id}/designs/from-run", status_code=status.HTTP_201_CREATED)
async def attach_design_run(project_id: str, body: DesignCreate, run_id: str, db: AsyncSession = Depends(get_db),
                            caller: User = Depends(audited("design.edit"))):
    created = await service.create_design(db, caller.tenant_id, caller, project_id, body)
    design = await service.load_design(db, caller.tenant_id, str(created.id))
    await auto_design.import_run(db, caller.tenant_id, caller, design, run_id, replace=False)
    return {"success": True, "data": (await service.design_out(db, caller.tenant_id, design)).model_dump()}


@router.get("/designs/{design_id}")
async def get_design(design_id: str, db: AsyncSession = Depends(get_db),
                     caller: User = Depends(check_permission("network.view"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": (await service.design_out(db, caller.tenant_id, design)).model_dump()}


@router.patch("/designs/{design_id}")
async def update_design(design_id: str, body: DesignUpdate, db: AsyncSession = Depends(get_db),
                        caller: User = Depends(audited("design.edit"))):
    design = await service.update_design(db, caller.tenant_id, caller, design_id, body)
    return {"success": True, "data": design.model_dump()}


@router.delete("/designs/{design_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_design(design_id: str, db: AsyncSession = Depends(get_db),
                        caller: User = Depends(audited("design.edit"))):
    await service.delete_design(db, caller.tenant_id, caller, design_id)


@router.post("/designs/{design_id}/boundary/from-inputs")
async def boundary_from_inputs(design_id: str, db: AsyncSession = Depends(get_db),
                               caller: User = Depends(audited("design.edit"))):
    design = await service.boundary_from_inputs(db, caller.tenant_id, caller, design_id)
    return {"success": True, "data": design.model_dump()}


@router.get("/designs/{design_id}/inputs")
async def list_inputs(design_id: str, db: AsyncSession = Depends(get_db),
                      caller: User = Depends(check_permission("network.view"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await service.list_inputs(db, caller.tenant_id, design)}


@router.get("/designs/{design_id}/inputs/{layer_key}")
async def input_layer(design_id: str, layer_key: str, db: AsyncSession = Depends(get_db),
                      caller: User = Depends(check_permission("network.view"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await service.input_features(db, caller.tenant_id, design, _layer(layer_key))}


@router.post("/designs/{design_id}/inputs/{layer_key}")
async def upload_inputs(
    design_id: str, layer_key: str,
    file: UploadFile = File(..., description="GeoJSON FeatureCollection or Excel (.xlsx)"),
    mode: str = Query("replace", pattern="^(replace|append)$"),
    db: AsyncSession = Depends(get_db),
    caller: User = Depends(audited("design.edit")),
):
    layer = _layer(layer_key)
    design = await service.load_design(db, caller.tenant_id, design_id)
    data = await file.read(MAX_INPUT_BYTES + 1)
    if len(data) > MAX_INPUT_BYTES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "The file is larger than 20 MB; split it into smaller files")
    from fastapi.concurrency import run_in_threadpool
    rule = await import_keywords.rule_for(db, caller.tenant_id, layer)          # C.7: the tenant's keywords, if set
    parsed = await run_in_threadpool(parse_input_file, layer, file.filename or "upload.geojson", data, rule)
    await import_keywords.resolve_existing(db, caller.tenant_id, layer, parsed)
    result = await service.save_inputs(db, caller.tenant_id, caller, design, layer,
                                       file.filename or "upload", mode, parsed)
    return {"success": True, "data": result}


@router.get("/design-import-keywords")
async def list_import_keywords(db: AsyncSession = Depends(get_db),
                               caller: User = Depends(check_permission("network.view"))):
    """The tenant's import keywords per structure layer (C.7, DC-32)."""
    return {"success": True, "data": await import_keywords.listing(db, caller.tenant_id)}


@router.put("/design-import-keywords/{layer_key}")
async def save_import_keywords(layer_key: str, body: ImportKeywordsBody, db: AsyncSession = Depends(get_db),
                               caller: User = Depends(audited("catalogue.manage"))):
    """Set what the layer's imports say for NEW and EXISTING structures (managed like the product catalogue)."""
    data = await import_keywords.save(db, caller.tenant_id, caller, layer_key, body.model_dump())
    return {"success": True, "data": data}


@router.delete("/design-import-keywords/{layer_key}")
async def delete_import_keywords(layer_key: str, db: AsyncSession = Depends(get_db),
                                 caller: User = Depends(audited("catalogue.manage"))):
    return {"success": True, "data": {"removed": await import_keywords.remove(db, caller.tenant_id, layer_key)}}


@router.delete("/designs/{design_id}/inputs/{layer_key}")
async def delete_inputs(design_id: str, layer_key: str, db: AsyncSession = Depends(get_db),
                        caller: User = Depends(audited("design.edit"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    removed = await service.delete_inputs(db, caller.tenant_id, caller, design, _layer(layer_key))
    return {"success": True, "data": {"removed": removed}}


@router.get("/designs/{design_id}/reuses")
async def reuses(design_id: str, db: AsyncSession = Depends(get_db),
                 caller: User = Depends(check_permission("network.view"))):
    """Live assets the design reuses instead of creating (REUSE_ASSET / auto design)."""
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await service.reuses(db, caller.tenant_id, design)}


@router.get("/designs/{design_id}/asset-changes")
async def asset_changes(design_id: str, db: AsyncSession = Depends(get_db),
                        caller: User = Depends(check_permission("network.view"))):
    """What the design does with live assets: REUSE, MODIFY (proposed values) or RETIRE (with the reason)."""
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await service.asset_changes(db, caller.tenant_id, design)}


@router.get("/designs/{design_id}/boq-allowances")
async def get_boq_allowances(design_id: str, db: AsyncSession = Depends(get_db),
                             caller: User = Depends(check_permission("network.view"))):
    """The design's BOQ allowance rules (chunk 2.2): {} = none."""
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await service.boq_allowances(design)}


@router.put("/designs/{design_id}/boq-allowances")
async def put_boq_allowances(design_id: str, body: dict[str, Any] = Body(..., examples=[{
                                 "slack_per_end_m": {"FDT": 15, "FAT": 10}, "drop_service_loop_m": 5, "aerial_sag_pct": 2}]),
                             db: AsyncSession = Depends(get_db), caller: User = Depends(audited("design.edit"))):
    """Replace the design's BOQ allowance rules; each allowance becomes its own BOQ line."""
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await service.set_boq_allowances(db, caller.tenant_id, caller, design, body)}


@router.get("/designs/{design_id}/boq-priced")
async def boq_priced(design_id: str, db: AsyncSession = Depends(get_db),
                     caller: User = Depends(check_permission("network.view"))):
    """The working set's priced BOQ (2.4): product lines with today's rates, the amount and named warnings."""
    from app.modules.design import boq_pricing
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await boq_pricing.priced_working_set(db, caller.tenant_id, design.id)}


@router.get("/designs/{design_id}/boq-choices")
async def boq_choices(design_id: str, db: AsyncSession = Depends(get_db),
                      caller: User = Depends(check_permission("network.view"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await service.boq_choices(db, caller.tenant_id, design)}


@router.post("/designs/{design_id}/boq-templates")
async def load_boq_template(design_id: str, body: dict[str, Any] = Body(..., examples=[{"template_id": "…"}]),
                            db: AsyncSession = Depends(get_db), caller: User = Depends(audited("design.edit"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await service.load_boq_template(db, caller.tenant_id, caller, design,
                                                                     body.get("template_id"))}


@router.delete("/designs/{design_id}/boq-templates/{template_id}")
async def unload_boq_template(design_id: str, template_id: str, db: AsyncSession = Depends(get_db),
                              caller: User = Depends(audited("design.edit"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await service.unload_boq_template(db, caller.tenant_id, caller, design, template_id)}


@router.post("/designs/{design_id}/boq-adjustments")
async def add_boq_adjustment(design_id: str, body: dict[str, Any] = Body(..., examples=[
                                 {"kind": "add", "product_id": "…", "quantity": "2", "reason": "Spare for the river crossing"},
                                 {"kind": "exclude", "template_id": "…", "product_id": "…", "reason": "Poles are concrete"}]),
                             db: AsyncSession = Depends(get_db), caller: User = Depends(audited("design.edit"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await service.add_boq_adjustment(db, caller.tenant_id, caller, design, body)}


@router.delete("/designs/{design_id}/boq-adjustments/{adjustment_id}")
async def delete_boq_adjustment(design_id: str, adjustment_id: str, db: AsyncSession = Depends(get_db),
                                caller: User = Depends(audited("design.edit"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await service.delete_boq_adjustment(db, caller.tenant_id, caller, design, adjustment_id)}


@router.get("/designs/{design_id}/features")
async def features(design_id: str, db: AsyncSession = Depends(get_db),
                   caller: User = Depends(check_permission("network.view"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await service.working_set_features(db, caller.tenant_id, design)}


@router.get("/designs/{design_id}/export.kmz")
async def export_kmz(design_id: str, db: AsyncSession = Depends(get_db),
                     caller: User = Depends(check_permission("network.view"))):
    tenant_id = caller.tenant_id
    design = await service.load_design(db, tenant_id, design_id)
    design_info = await service.design_out(db, tenant_id, design)
    layers = {}
    if design_info.boundary:
        layers["Design boundary"] = [{"geometry": design_info.boundary}]
    for layer in await service.list_inputs(db, tenant_id, design):
        if layer["feature_count"]:
            features = await service.input_features(db, tenant_id, design, layer["layer_key"], limit=None)
            layers[f'Inputs · {layer["label"]}'] = features["features"]
    working_set = await service.working_set_features(db, tenant_id, design)
    for feature in working_set["features"]:
        props = feature["properties"]
        if props["kind"] == "asset":
            label = props["asset_type"]
        elif props["kind"] == "cable":
            label = f'{props["cable_category"]} cables'
        else:
            label = "Ducts"
        layers.setdefault(label, []).append(feature)
    archive = await run_in_threadpool(design_kmz, design.name, layers)
    return Response(archive, media_type="application/vnd.google-earth.kmz",
                    headers={"Content-Disposition": f'attachment; filename="design-{design.id}.kmz"'})


@router.get("/designs/{design_id}/summary")
async def summary(design_id: str, db: AsyncSession = Depends(get_db),
                  caller: User = Depends(check_permission("network.view"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await service.summary(db, caller.tenant_id, design)}


@router.get("/designs/{design_id}/boq")
async def boq(design_id: str, db: AsyncSession = Depends(get_db),
              caller: User = Depends(check_permission("network.view"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await boq_service.compute_boq(db, caller.tenant_id, design)}


@router.post("/designs/{design_id}/validate")
async def validate(design_id: str, db: AsyncSession = Depends(get_db),
                   caller: User = Depends(audited("design.edit"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await validation_service.validate(db, caller.tenant_id, design)}


@router.get("/designs/{design_id}/validation")
async def validation(design_id: str, db: AsyncSession = Depends(get_db),
                     caller: User = Depends(check_permission("network.view"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    issues = await validation_service.stored_issues(db, caller.tenant_id, design.id)
    findings = await validation_service.engine_findings(db, design.current_version_id)
    return {"success": True, "data": {"issues": issues, "summary": validation_service.summarise(issues),
                                      "engine_findings": findings}}


@router.post("/designs/{design_id}/route")
async def route(design_id: str, body: RouteRequest, db: AsyncSession = Depends(get_db),
                caller: User = Depends(audited("design.edit"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    how = routing_service.route_poles if body.mode == "pole" else routing_service.route
    result = await how(db, caller.tenant_id, design, body.start.model_dump(), body.end.model_dump())
    return {"success": True, "data": result}


# ── Auto design (Phase 5) ────────────────────────────────────

@router.post("/designs/{design_id}/generate", status_code=status.HTTP_202_ACCEPTED)
async def generate(design_id: str, body: GenerateRequest, db: AsyncSession = Depends(get_db),
                   caller: User = Depends(audited("design.edit"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    data = await auto_design.queue_generate(db, caller.tenant_id, caller, design, body.engine_config, body.replace)
    return {"success": True, "data": data}


@router.get("/designs/{design_id}/generate/status")
async def generate_status(design_id: str, db: AsyncSession = Depends(get_db),
                          caller: User = Depends(check_permission("network.view"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await auto_design.run_status(db, caller.tenant_id, design)}


@router.post("/designs/{design_id}/generate/cancel")
async def cancel_generate(design_id: str, db: AsyncSession = Depends(get_db),
                          caller: User = Depends(audited("design.edit"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await auto_design.cancel_generate(db, caller.tenant_id, design)}


@router.get("/designs/{design_id}/importable-runs")
async def importable_runs(design_id: str, db: AsyncSession = Depends(get_db),
                          caller: User = Depends(check_permission("network.view"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await auto_design.importable_runs(db, caller.tenant_id, design)}


@router.post("/designs/{design_id}/import-run")
async def import_run(design_id: str, body: ImportRunRequest, db: AsyncSession = Depends(get_db),
                     caller: User = Depends(audited("design.edit"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    data = await auto_design.import_run(db, caller.tenant_id, caller, design, body.run_id, body.replace)
    return {"success": True, "data": data}


# ── Manual design (Phase 6) ──────────────────────────────────

@router.post("/designs/{design_id}/operations")
async def apply_operation(design_id: str, body: dict[str, Any] = Body(..., examples=[{"op": "ADD_ASSET", "asset_type": "FAT", "lng": 3.35, "lat": 6.6}]),
                          db: AsyncSession = Depends(get_db), caller: User = Depends(audited("design.edit"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await operations.apply_operation(db, caller.tenant_id, caller, design, body)}


@router.post("/designs/{design_id}/operations/undo")
async def undo(design_id: str, db: AsyncSession = Depends(get_db),
               caller: User = Depends(audited("design.edit"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await operations.undo(db, caller.tenant_id, caller, design)}


@router.post("/designs/{design_id}/operations/redo")
async def redo(design_id: str, db: AsyncSession = Depends(get_db),
               caller: User = Depends(audited("design.edit"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await operations.redo(db, caller.tenant_id, caller, design)}


@router.get("/designs/{design_id}/operations")
async def operation_log(design_id: str, db: AsyncSession = Depends(get_db),
                        caller: User = Depends(check_permission("network.view"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await operations.history(db, caller.tenant_id, design)}


@router.post("/designs/{design_id}/snap")
async def snap_point(design_id: str, body: SnapRequest, db: AsyncSession = Depends(get_db),
                     caller: User = Depends(check_permission("network.view"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await snap.snap(db, caller.tenant_id, design, body.lng, body.lat,
                                                     body.radius_m, body.targets)}


# ── Versions and audit (Phase 8) ─────────────────────────────

@router.get("/designs/{design_id}/versions")
async def list_versions(design_id: str, db: AsyncSession = Depends(get_db),
                        caller: User = Depends(check_permission("network.view"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await versions.list_versions(db, caller.tenant_id, design)}


@router.post("/designs/{design_id}/versions", status_code=status.HTTP_201_CREATED)
async def save_version(design_id: str, body: SaveVersionRequest, db: AsyncSession = Depends(get_db),
                       caller: User = Depends(audited("design.edit"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await versions.save(db, caller.tenant_id, caller, design, body.label)}


@router.get("/designs/{design_id}/versions/{version_no}/features")
async def version_features(design_id: str, version_no: int, db: AsyncSession = Depends(get_db),
                           caller: User = Depends(check_permission("network.view"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await versions.version_features(db, caller.tenant_id, design, version_no)}


@router.get("/designs/{design_id}/compare")
async def compare(design_id: str, from_: int = Query(..., alias="from"), to: int = Query(...),
                  db: AsyncSession = Depends(get_db), caller: User = Depends(check_permission("network.view"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await versions.compare(db, caller.tenant_id, design, from_, to)}


@router.post("/designs/{design_id}/versions/{version_no}/restore")
async def restore_version(design_id: str, version_no: int, db: AsyncSession = Depends(get_db),
                          caller: User = Depends(audited("design.edit"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await versions.restore(db, caller.tenant_id, caller, design, version_no)}


@router.get("/designs/{design_id}/history")
async def design_history(design_id: str, db: AsyncSession = Depends(get_db),
                         caller: User = Depends(check_permission("network.view"))):
    design = await service.load_design(db, caller.tenant_id, design_id)
    return {"success": True, "data": await audit.design_history(db, caller.tenant_id, design.id)}


@router.get("/network/history/{entity_id}")
async def entity_history(entity_id: str, db: AsyncSession = Depends(get_db),
                         caller: User = Depends(check_permission("network.view"))):
    import uuid as _uuid
    try:
        eid = _uuid.UUID(entity_id)
    except ValueError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found") from None
    return {"success": True, "data": await audit.entity_history(db, caller.tenant_id, eid)}
