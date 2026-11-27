# ============================================================
# OPSYN — tests/unit/test_ug_phase0_baseline.py
# Underground plan, Phase 0 (docs/plans/underground_e2e_test_plan.md):
# characterisation of what the engine does TODAY, before any underground
# work changes it. Each later phase must change these assertions
# deliberately, and say why in its handover note.
#
#   P0-E02  an underground/drainage/hybrid run is refused cleanly, before
#           any road is processed or any ledger file is touched
#   P0-E05  the underground defaults the plan disagrees with (C1-C3 in
#           underground_aerial_integration_analysis.md), pinned
#   P0-S01  pre-existing gap: the standalone FTTx Designer execute route
#           does not apply FTTX_MAX_RUN_HOMEPASSES (auto design does).
#           Strict xfail: it starts passing, and so fails, once it is fixed.
#
# Engine and endpoint functions only; no database.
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
from app.modules.fttx_designer.engine import pipeline
from app.modules.fttx_designer.engine.config import DeploymentType, FTTXConfig
from app.modules.fttx_designer.router import execute_run


# ── P0-E02: non-aerial runs are refused, cleanly and early ─────────────────

# Phase 0.5 registered UndergroundStrategy (test_ug_phase05_switch.py); drainage and hybrid are still refused.
@pytest.mark.parametrize("kind", ["drainage", "hybrid"])
def test_non_aerial_runs_are_refused_before_any_work(kind, monkeypatch):
    touched = []
    monkeypatch.setattr(pipeline, "process_roads", lambda *a, **k: touched.append("roads"))
    monkeypatch.setattr(pipeline, "DuctOccupancyLedger", lambda *a, **k: touched.append("ledger"))
    with pytest.raises(NotImplementedError, match="not yet ported"):
        pipeline.run_fttx_design(config=config_from_dict({"deployment_type": kind}), layers={})
    assert touched == []


def test_aerial_is_the_default_strategy():
    assert FTTXConfig().deployment_type == DeploymentType.AERIAL
    assert type(pipeline._get_strategy(FTTXConfig())).__name__ == "AerialStrategy"


# ── P0-E05: underground defaults as they are today ─────────────────────────

# C1: the plan's default is conventional pulling; direct burial is never auto-chosen (§12.3).
# C2: the plan's reserve is ceil(25 %) of the duct ways (§10.3).
# C3: the plan's modes are existing / expansion / greenfield (§3), plus a separate profile (§4).
# C4: the existing-structure fields name desktop QGIS layers, not uploads.
TODAY = {
    "ug_infrastructure_type": "handhole",
    "ug_spacing_m": 80.0,
    "ug_routing_mode": "assisted",
    "ug_duct_type": "HDPE",
    "ug_duct_diameter_mm": 50,
    "ug_duct_ways": 4,
    "ug_installation_method": "duct",          # Phase 0.5 decision C1 (was "direct_buried")
    "ug_spare_capacity_pct": 25,               # Phase 0.5 decision C2 (was 20)
    "ug_existing_handholes_layer": None,
    "ug_existing_manholes_layer": None,
    "occupancy_gpkg_path": None,
    "occupancy_enabled": True,
}


def test_underground_defaults_are_pinned():
    config = FTTXConfig()
    assert {key: getattr(config, key) for key in TODAY} == TODAY


def test_the_plan_parameters_have_these_engine_constants_today():
    from app.modules.fttx_designer.engine import config as engine_config
    assert engine_config.CORRIDOR_ANGLE_THRESHOLD == 45.0      # plan §12.1: significant bend 45°
    assert engine_config.TOPOLOGY_SNAP_TOLERANCE == 1.5         # place_ug_structures dedups at 3x this (4.5 m)


# ── P0-S01: homepass cap on the standalone execute route ───────────────────

NOW = datetime.datetime(2026, 11, 27, tzinfo=datetime.timezone.utc)
TENANT = uuid.UUID("00000000-0000-0000-0000-00000000000a")
CALLER = SimpleNamespace(tenant_id=TENANT, id=uuid.uuid4())


class _Session:
    def __init__(self, run, homepass):
        self.run, self.homepass, self.commits = run, homepass, 0

    async def get(self, _model, _pk):
        return self.run

    async def execute(self, _statement):
        homepass = self.homepass
        return SimpleNamespace(scalar_one_or_none=lambda: homepass)

    async def commit(self):
        self.commits += 1

    async def refresh(self, _obj):
        return None


# P0-S01, fixed in Phase 0.5 (was a strict xfail).
@pytest.mark.asyncio
async def test_standalone_execute_refuses_more_homepasses_than_the_cap(monkeypatch):
    monkeypatch.setattr(settings, "FTTX_MAX_RUN_HOMEPASSES", 100)
    features = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [3.43, 6.45]},
                 "properties": {"Name": 1}} for _ in range(101)]
    homepass = SimpleNamespace(layer_key="homepass", geojson={"type": "FeatureCollection", "features": features})
    run = SimpleNamespace(
        id=uuid.uuid4(), tenant_id=TENANT, name="cap", status="ready", config={"homepass_field_name": "Name"},
        progress_pct=0, progress_message=None, error_message=None, celery_task_id=None, result_summary=None,
        created_by=None, created_at=NOW, updated_at=NOW, started_at=None, completed_at=None)
    with patch.object(fttx_router.run_fttx_design_task, "apply_async") as queue:
        with pytest.raises(HTTPException) as exc:
            await execute_run(run.id, _Session(run, homepass), CALLER)
    assert exc.value.status_code == 422 and "101 homepasses" in exc.value.detail
    assert not queue.called and run.status == "ready"


# ── P0-E03: the ported place_ug_structures, as it behaves today ────────────
#
# The 3x3 block grid of test_engine_dense_grid_regression.py: 4 streets and 4
# avenues, each 0.003 deg (about 331 m) long at lat 6.61. With 80 m spacing,
# trigger 1 puts points at 80, 160, 240 and 320 m on every road: 4 x 8 = 32.
# No two of them are within the 4.5 m dedup distance (the nearest pair is the
# 320 m point on a street and the avenue 10 m beyond it).

from app.modules.fttx_designer.engine.domain import HandholeStructure, ManholeStructure  # noqa: E402
from app.modules.fttx_designer.engine.perf_logger import PerformanceLogger  # noqa: E402
from app.modules.fttx_designer.engine.spatial_utils import DistanceCalculator, SpatialIndexManager  # noqa: E402
from app.modules.fttx_designer.engine.strategies.underground import place_ug_structures  # noqa: E402
from app.modules.fttx_designer.engine.topology import process_roads  # noqa: E402
from app.modules.fttx_designer.geojson_io import build_input_layers  # noqa: E402
from tests.unit.test_engine_dense_grid_regression import ROADS  # noqa: E402

SPACING_POINTS = 32


def _grid_roads():
    layers, _crs = build_input_layers({"road": ROADS})
    road_layer = layers["road"]
    dist_calc = DistanceCalculator(road_layer.crs())
    logger = PerformanceLogger()
    roads, topo = process_roads(road_layer, SpatialIndexManager(), logger, dist_calc=dist_calc)
    return roads, topo, dist_calc, logger


def test_road_lengths_are_what_the_hand_count_assumes():
    roads, _topo, _dc, _lg = _grid_roads()
    lengths = sorted(round(r.geometry.length()) for r in roads.values())
    assert len(lengths) == 8 and all(320 < length < 340 for length in lengths), lengths


def test_without_topology_only_the_spacing_trigger_fires():
    # This is how the desktop UndergroundStrategy.load_structures calls it (topo=None),
    # so intersections and bends (triggers 2-3) never fire there.
    roads, _topo, dist_calc, logger = _grid_roads()
    placed = place_ug_structures(roads, None, [], [], config_from_dict({}), dist_calc, logger)
    assert len(placed) == SPACING_POINTS
    assert all(isinstance(s, HandholeStructure) and s.status == "proposed" for s in placed)
    assert [s.hh_id for s in placed] == [f"HH-{i:04d}" for i in range(1, SPACING_POINTS + 1)]
    assert [s.id for s in placed] == list(range(SPACING_POINTS))


def test_with_topology_the_grid_corners_are_bends():
    # Fixed P0-F02/F03 (was a strict xfail: the port crashed on topo._node_degree()). On the grid the only
    # shared endpoints are the 4 outer corners, where a street and an avenue meet at 90 deg: 4 bend points.
    # The interior crossings are not nodes (no T-junction splitting yet, P0-F05), so no junction points.
    roads, topo, dist_calc, logger = _grid_roads()
    with_topo = place_ug_structures(roads, topo, [], [], config_from_dict({}), dist_calc, logger)
    assert len(with_topo) == SPACING_POINTS + 4
    corners = [n["point"] for n in topo._nodes.values() if len(n["edges"]) == 2]
    assert len(corners) == 4
    for point in corners:
        assert min(dist_calc.distance_points(point, s.geometry) for s in with_topo) < 0.01


# Hand-built triggers 2-3. Every road is 60 m, under the 80 m spacing, so trigger 1 adds nothing and
# each placed structure is one junction or bend. Shapes sit 300 m apart (beyond the 2 m gap healing).
#   A  a straight road split in two         0 deg   -> nothing
#   B  an L corner                          90 deg  -> 1 bend
#   C  a gentle kink                        30 deg  -> nothing (not over 45)
#   D  a kink                               50 deg  -> 1 bend
#   E  four roads meeting at one point      degree 4 -> 1 junction
import math  # noqa: E402

LAT0, LON0 = 6.50, 3.50
M_PER_DEG_LAT = 110_574.0
M_PER_DEG_LON = 111_320.0 * math.cos(math.radians(LAT0))


def _ll(x_m, y_m):
    return [round(LON0 + x_m / M_PER_DEG_LON, 9), round(LAT0 + y_m / M_PER_DEG_LAT, 9)]


def _kink(ox, degrees):
    a = math.radians(degrees)
    return [[(ox, 0), (ox + 60, 0)], [(ox + 60, 0), (ox + 60 + 60 * math.cos(a), 60 * math.sin(a))]]


SHAPES = {
    "A": [[(0, 0), (60, 0)], [(60, 0), (120, 0)]],
    "B": [[(300, 0), (360, 0)], [(360, 0), (360, 60)]],
    "C": _kink(600, 30),
    "D": _kink(900, 50),
    "E": [[(1260, 0), (1200, 0)], [(1260, 0), (1320, 0)], [(1260, 0), (1260, 60)], [(1260, 0), (1260, -60)]],
}
EXPECTED_POINTS = {"B": (360, 0), "D": (960, 0), "E": (1260, 0)}


def test_junction_and_bend_triggers_on_hand_built_shapes():
    features = [{"type": "Feature", "properties": {"name": f"{key}{i}"},
                 "geometry": {"type": "LineString", "coordinates": [_ll(*p) for p in line]}}
                for key, lines in SHAPES.items() for i, line in enumerate(lines)]
    layers, _crs = build_input_layers({"road": {"type": "FeatureCollection", "features": features}})
    dist_calc = DistanceCalculator(layers["road"].crs())
    logger = PerformanceLogger()
    roads, topo = process_roads(layers["road"], SpatialIndexManager(), logger, dist_calc=dist_calc)
    placed = place_ug_structures(roads, topo, [], [], config_from_dict({}), dist_calc, logger)

    # The shared nodes, west to east, are the A..E joins (the shapes are laid out in that order).
    joins = sorted((n["point"] for n in topo._nodes.values() if len(n["edges"]) >= 2), key=lambda p: p.x())
    assert len(joins) == len(SHAPES)
    by_shape = dict(zip(sorted(SHAPES), joins))
    near = {key: min(dist_calc.distance_points(pt, s.geometry) for s in placed) for key, pt in by_shape.items()}
    assert len(placed) == len(EXPECTED_POINTS), near
    assert {key for key, d in near.items() if d < 0.01} == set(EXPECTED_POINTS), near


def test_manhole_type_and_wider_spacing_follow_config():
    roads, _topo, dist_calc, logger = _grid_roads()
    cfg = config_from_dict({"ug_infrastructure_type": "manhole", "ug_spacing_m": 160.0})
    placed = place_ug_structures(roads, None, [], [], cfg, dist_calc, logger)
    assert len(placed) == 2 * 8                     # 160 and 320 m on each road
    assert all(isinstance(s, ManholeStructure) for s in placed)
    assert placed[0].mh_id == "MH-0001"
