# ============================================================
# OPSYN — tests/unit/test_hydrator_road_zero.py
# Regression for PF-4 (docs/reports/module-restructuring/chunk-1.1a.md):
# road ids are 0-based engine feature ids, and the hydrator assigned a FAT
# its road with `nearest_road_id(pt) or -1` -- so a FAT whose nearest road
# happened to be feature 0 lost its road ("UNASSIGNED" in the street BOQ).
# Input order follows random row ids, so which road got id 0 changed every
# run: the intermittent test_design_db failure.
# ============================================================

import types

from app.modules.design.engine_bridge import build_context
from app.modules.design.hydrator import hydrate

X0, Y0 = 3.4200, 6.4400
ROADS = {"type": "FeatureCollection", "features": [
    {"type": "Feature", "properties": {"name": "First Street"},           # feature 0, the FAT's road
     "geometry": {"type": "LineString", "coordinates": [[X0, Y0], [X0 + 0.003, Y0]]}},
    {"type": "Feature", "properties": {"name": "Far Street"},
     "geometry": {"type": "LineString", "coordinates": [[X0, Y0 + 0.002], [X0 + 0.003, Y0 + 0.002]]}},
]}


def fat_row(lng, lat):
    return types.SimpleNamespace(id="fat-1", asset_code="FAT-01", asset_type="FAT", lng=lng, lat=lat,
                                 capacity=8, used_capacity=4, attributes={"wing": "A"})


def test_a_fat_on_road_zero_keeps_road_zero():
    ctx = build_context({"road": ROADS}, {})
    near_first = ctx.to_utm(X0 + 0.0010, Y0 + 0.00003)
    assert ctx.nearest_road_id(near_first) == 0                          # the case that used to break
    h = hydrate(ctx, {"assets": [fat_row(X0 + 0.0010, Y0 + 0.00003)], "cables": [], "links": []}, None)
    assert [f.road_id for f in h.fats] == [0]


def test_a_fat_on_another_road_keeps_its_id():
    ctx = build_context({"road": ROADS}, {})
    h = hydrate(ctx, {"assets": [fat_row(X0 + 0.0010, Y0 + 0.00197)], "cables": [], "links": []}, None)
    assert [f.road_id for f in h.fats] == [1]
