# ============================================================
# OPSYN — tests/unit/test_ug_phase05_switch.py
# Underground plan Phase 0.5, "switch and seam"
# (docs/plans/underground_aerial_integration_analysis.md §7-§8): a run chooses
# Aerial or Underground through deployment_type; aerial output is unchanged
# (test_aerial_golden_baseline.py), and underground ships dark behind
# FTTX_UNDERGROUND_ENABLED.
#
#   engine  an underground run designs the grid with no pole layer (INT-03)
#   INT-01  aerial with deployment_type omitted == aerial stated
#   INT-02  readiness follows the deployment type, on upload and on config change
#   INT-05  flag off: execute and rerun refused; capabilities hide underground
#   S3      execute refuses drainage/hybrid instead of queueing a doomed run
#   P0-S01  homepass cap on execute (test_ug_phase0_baseline.py)
#   P0-S02  task time limits from settings
#   C2      duct reserve is CEILING(ways x 25 %)
#
# Engine and endpoint functions only, with stub sessions; no database.
# ============================================================
import datetime
import uuid
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.modules.fttx_designer import router as fttx_router
from app.modules.fttx_designer.config_io import config_from_dict
from app.modules.fttx_designer.engine.domain import DuctRoute, HandholeStructure
from app.modules.fttx_designer.engine.pipeline import _get_strategy, run_fttx_design
from app.modules.fttx_designer.geojson_io import build_input_layers, layer_to_rows
from app.modules.fttx_designer.router import (
    LayerUploadIn,
    RunCreate,
    RunRerunIn,
    execute_run,
    get_capabilities,
    rerun_failed_run,
    update_run_config,
    upload_layer,
)
from tests.unit.test_aerial_golden_baseline import canonical, stored_output
from tests.unit.test_engine_dense_grid_regression import HOMES, LIVE_POLE, ROADS

GRID = {"coverage_pct": 100, "homepass_field_name": "customers"}
HOMEPASS_FC = {"type": "FeatureCollection", "features": HOMES}


def _design(config, with_pole):
    inputs = {"road": ROADS, "homepass": HOMEPASS_FC, **({"pole": LIVE_POLE} if with_pole else {})}
    layers, _crs = build_input_layers(inputs)
    return run_fttx_design(config=config_from_dict({**GRID, **config}), layers=layers)


# ── Engine: the underground strategy ───────────────────────────────────────

def test_underground_is_a_registered_strategy():
    assert type(_get_strategy(config_from_dict({"deployment_type": "underground"}))).__name__ == "UndergroundStrategy"


@pytest.fixture(scope="module")
def underground_grid():
    return _design({"deployment_type": "underground"}, with_pole=False)


def test_underground_designs_the_grid_without_any_pole_layer(underground_grid):
    result = underground_grid
    counts = {key: layer.featureCount() for key, layer in result.output_layers.items()}
    # Phase 4: customers are grouped per corridor (aerial: per road), so no FAT serves both sides of a street.
    # On this grid that takes 18 FATs (aerial 16) and so 3 single-PON FDTs (aerial 2).
    assert counts["fat"] == 18 and counts["fdt"] == 3 and counts["b2c"] == 120
    assert counts["pole_output"] == 0
    # With corridors no chamber is placed in the road (Phase 5 slice 2): every proposed chamber hosts a device
    # (FDT, FAT, closure), joins duct sections (junction) or splits a long or bendy one (pulling)
    hosting = {r["Chamber"] for r in layer_to_rows(result.output_layers["ug_device_hosting"])
               if r["Chamber_Status"] == "proposed"}
    chambers = layer_to_rows(result.output_layers["ug_handholes"])
    assert {r["Remarks"] for r in chambers if r["HH_ID"] not in hosting} <= {"junction chamber", "pulling chamber"}
    assert hosting <= {r["HH_ID"] for r in chambers}
    assert counts["ug_manholes"] == 0
    # every duct section runs between two of those chambers
    ends = {d["Start_Node"] for d in layer_to_rows(result.output_layers["ug_duct_routes"])} |            {d["End_Node"] for d in layer_to_rows(result.output_layers["ug_duct_routes"])}
    assert ends <= {r["HH_ID"] for r in chambers}
    assert {s.structure_type for s in result.structures} == {"handhole"}


def test_underground_boq_has_civil_rows_and_no_poles(underground_grid):
    rows = layer_to_rows(underground_grid.output_layers["boq"])
    civil = {r["street_name"].split(":")[0]: r for r in rows if r.get("level_type") == "UNDERGROUND"}
    assert set(civil) >= {"HDPE Duct (50mm)", "Proposed Handholes", "Duct Couplers", "End Caps"}
    handholes = underground_grid.output_layers["ug_handholes"].featureCount()
    assert civil["Proposed Handholes"]["street_name"] == f"Proposed Handholes: {handholes} no."
    assert civil["End Caps"]["street_name"] == f"End Caps: {handholes * 4} no."                # 4 ways each
    duct_m = sum(r["Length"] for r in layer_to_rows(underground_grid.output_layers["ug_duct_routes"]))
    assert abs(civil["HDPE Duct (50mm)"]["total_standard_length"] - duct_m) < 0.05
    others = [r for r in rows if r.get("level_type") != "UNDERGROUND"]
    assert all(not r.get("total_poles") for r in others)
    assert sum(float(r.get("total_structures") or 0) for r in others) > 0             # chambers hosting devices
    assert all(not r.get(k) for r in others for k in ("acc_total_pole", "acc_suspension_clamp", "acc_pole_bracket"))


def test_underground_ignores_an_uploaded_pole_layer(underground_grid):
    # INT-03: poles are aerial support structures; uploading them changes nothing underground.
    with_pole = _design({"deployment_type": "underground"}, with_pole=True)
    assert canonical(stored_output(with_pole)) == canonical(stored_output(underground_grid))


def test_aerial_with_deployment_type_omitted_equals_aerial_stated():
    # INT-01 (the golden test covers "omitted" against the Phase 0 reference)
    assert canonical(stored_output(_design({}, True))) == canonical(stored_output(_design({"deployment_type": "aerial"}, True)))


def test_duct_reserve_rounds_up():
    a = HandholeStructure(id=0, geometry=None, status="proposed")
    def ways(n): return DuctRoute(start_structure=a, end_structure=a, geometry=None, length=1.0, duct_ways=n).spare_ways()
    assert (ways(2), ways(4), ways(6), ways(8)) == (1, 1, 2, 2)


# ── API stubs ──────────────────────────────────────────────────────────────

NOW = datetime.datetime(2026, 11, 27, tzinfo=datetime.timezone.utc)
TENANT = uuid.UUID("00000000-0000-0000-0000-00000000000a")
CALLER = SimpleNamespace(tenant_id=TENANT, id=uuid.uuid4())


def _run(status="ready", config=None):
    return SimpleNamespace(
        id=uuid.uuid4(), tenant_id=TENANT, name="switch", status=status, config=dict(config or {}),
        progress_pct=0, progress_message=None, error_message=None, celery_task_id=None, result_summary=None,
        created_by=None, created_at=NOW, updated_at=NOW, started_at=None, completed_at=None)


class _Session:
    """get -> the run; execute -> the homepass layer for scalar_one_or_none, the layers for scalars().all()."""

    def __init__(self, run, layers=(), homepass=None):
        self.run, self.layers, self.homepass, self.added, self.commits = run, list(layers), homepass, [], 0

    async def get(self, _model, _pk):
        return self.run

    async def execute(self, _statement):
        layers, homepass = self.layers, self.homepass
        return SimpleNamespace(scalar_one_or_none=lambda: homepass,
                               scalars=lambda: SimpleNamespace(all=lambda: layers))

    def add(self, obj):
        self.added.append(obj)

    async def flush(self):
        return None

    async def commit(self):
        self.commits += 1

    async def refresh(self, obj):
        # What the database defaults would fill in on a new row
        for attr in ("created_at", "updated_at", "uploaded_at"):
            if hasattr(type(obj), attr) and getattr(obj, attr, None) is None:
                setattr(obj, attr, NOW)
        if hasattr(type(obj), "id") and getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()
        if hasattr(type(obj), "progress_pct") and getattr(obj, "progress_pct", None) is None:
            obj.progress_pct = 0


def _layer(key, geojson=None):
    return SimpleNamespace(layer_key=key, original_filename=None, feature_count=1, geojson=geojson or {})


HOMEPASS = _layer("homepass", {"type": "FeatureCollection", "features": [
    {"type": "Feature", "geometry": {"type": "Point", "coordinates": [3.43, 6.45]}, "properties": {"Name": 3}}]})


@pytest.fixture
def underground_off(monkeypatch):
    monkeypatch.setattr(settings, "FTTX_UNDERGROUND_ENABLED", False)


@pytest.fixture
def underground_on(monkeypatch):
    monkeypatch.setattr(settings, "FTTX_UNDERGROUND_ENABLED", True)


# ── Capabilities ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_capabilities_follow_the_flag(underground_off):
    off = await get_capabilities(CALLER)
    assert off.available_deployments == ["aerial"]
    assert off.required_layers == {"aerial": ["homepass", "pole", "road"], "underground": ["homepass", "road"]}
    assert off.max_run_homepasses == settings.FTTX_MAX_RUN_HOMEPASSES


@pytest.mark.asyncio
async def test_capabilities_offer_underground_when_enabled(underground_on):
    assert (await get_capabilities(CALLER)).available_deployments == ["aerial", "underground"]


def test_the_flag_ships_off():
    from app.core.config import Settings
    assert Settings.model_fields["FTTX_UNDERGROUND_ENABLED"].default is False


# ── Execute and rerun gates (INT-05, S3) ───────────────────────────────────

@pytest.mark.asyncio
async def test_execute_refuses_underground_when_off(underground_off):
    run = _run(config={"deployment_type": "underground"})
    with patch.object(fttx_router.run_fttx_design_task, "apply_async") as queue:
        with pytest.raises(HTTPException) as exc:
            await execute_run(run.id, _Session(run, homepass=HOMEPASS), CALLER)
    assert exc.value.status_code == 409 and "not enabled" in exc.value.detail
    assert not queue.called and run.status == "ready"


@pytest.mark.asyncio
async def test_execute_queues_underground_when_on(underground_on):
    run = _run(config={"deployment_type": "underground"})
    with patch.object(fttx_router.run_fttx_design_task, "apply_async") as queue:
        out = await execute_run(run.id, _Session(run, homepass=HOMEPASS), CALLER)
    assert out.status == "queued" and queue.called


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["drainage", "hybrid"])
async def test_execute_refuses_deployments_the_engine_cannot_run(kind, underground_on):
    run = _run(config={"deployment_type": kind})
    with patch.object(fttx_router.run_fttx_design_task, "apply_async") as queue:
        with pytest.raises(HTTPException) as exc:
            await execute_run(run.id, _Session(run, homepass=HOMEPASS), CALLER)
    assert exc.value.status_code == 409 and "not available yet" in exc.value.detail
    assert not queue.called


@pytest.mark.asyncio
async def test_aerial_execute_is_unchanged_with_the_flag_off(underground_off):
    run = _run(config={})
    with patch.object(fttx_router.run_fttx_design_task, "apply_async") as queue:
        out = await execute_run(run.id, _Session(run, homepass=HOMEPASS), CALLER)
    assert out.status == "queued" and queue.called


@pytest.mark.asyncio
async def test_rerun_refuses_underground_when_off(underground_off):
    source = _run(status="failed", config={"deployment_type": "underground"})
    session = _Session(source, layers=[_layer("road"), HOMEPASS])
    with pytest.raises(HTTPException) as exc:
        await rerun_failed_run(source.id, RunRerunIn(), session, CALLER)
    assert exc.value.status_code == 409
    assert session.added == [] and session.commits == 0


@pytest.mark.asyncio
async def test_rerun_of_underground_needs_no_poles(underground_on):
    source = _run(status="failed", config={"deployment_type": "underground"})
    session = _Session(source, layers=[_layer("road"), HOMEPASS])
    with patch.object(fttx_router.run_fttx_design_task, "apply_async") as queue:
        out = await rerun_failed_run(source.id, RunRerunIn(), session, CALLER)
    assert out.status == "queued" and queue.called


# ── Readiness follows the deployment type (INT-02, S2) ─────────────────────

class _KeySession(_Session):
    """For upload/config: _uploaded_layer_keys reads scalars().all() as plain keys."""

    async def execute(self, _statement):
        keys = [layer.layer_key for layer in self.layers]
        return SimpleNamespace(scalar_one_or_none=lambda: None, scalars=lambda: SimpleNamespace(all=lambda: keys))


ROAD_FC = {"type": "FeatureCollection", "features": [
    {"type": "Feature", "properties": {}, "geometry": {"type": "LineString", "coordinates": [[3.43, 6.45], [3.431, 6.45]]}}]}


@pytest.mark.asyncio
@pytest.mark.parametrize("deployment, expected", [("aerial", "layers_pending"), ("underground", "ready")])
async def test_road_and_homepass_make_only_an_underground_run_ready(deployment, expected):
    run = _run(status="layers_pending", config={"deployment_type": deployment})
    session = _KeySession(run, layers=[_layer("road")])
    body = LayerUploadIn(layer_key="homepass", geojson=HOMEPASS.geojson)
    await upload_layer(run.id, "homepass", body, session, CALLER)
    assert run.status == expected


@pytest.mark.asyncio
async def test_switching_deployment_type_recomputes_readiness():
    run = _run(status="layers_pending", config={"deployment_type": "aerial"})
    session = _KeySession(run, layers=[_layer("road"), _layer("homepass")])
    await update_run_config(run.id, RunCreate(config={"deployment_type": "underground"}), session, CALLER)
    assert run.status == "ready"
    await update_run_config(run.id, RunCreate(config={"deployment_type": "aerial"}), session, CALLER)
    assert run.status == "layers_pending"


@pytest.mark.asyncio
async def test_a_draft_without_uploads_stays_a_draft_when_switched():
    run = _run(status="draft", config={})
    await update_run_config(run.id, RunCreate(config={"deployment_type": "underground"}), _KeySession(run), CALLER)
    assert run.status == "draft"


# ── P0-S02: time limits ────────────────────────────────────────────────────

def test_the_design_task_has_time_limits():
    from app.tasks.fttx_design_run import run_fttx_design_task
    assert run_fttx_design_task.soft_time_limit == settings.FTTX_RUN_SOFT_TIME_LIMIT_S
    assert run_fttx_design_task.time_limit == settings.FTTX_RUN_SOFT_TIME_LIMIT_S + 120
