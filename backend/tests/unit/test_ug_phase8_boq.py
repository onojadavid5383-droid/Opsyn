# ============================================================
# OPSYN — tests/unit/test_ug_phase8_boq.py
# Underground plan Phase 8, slice 1: the underground BOQ (ug_boq), no database.
#   P8-E01   trench counted once per section; duct-way length = length x ways; each chamber once; route length and
#            total cable length both shown, and different
#   P8-E02   reused chambers and ducts are "reused" lines, proposed ones apart; nothing in both
#   P8-E03   quantities resting on assumed or inferred survey data are "estimated", the rest "verified"
#   P8-E04   the same run gives the same lines, with unique deterministic keys
#   optical  splitters by ratio and level, closures, cable length by kind with slack, drops and terminations
# ============================================================
import pytest

from app.modules.fttx_designer.geojson_io import layer_to_rows
from tests.unit.test_ug_phase4_allocation import run, street_fixture
from tests.unit.test_ug_phase5_modes import SURVEY
from tests.unit.test_ug_phase6_costing import run as grid_run


def boq(result):
    return {r["Line_Key"]: r for r in layer_to_rows(result.output_layers["ug_boq"])}


def rows(result, key):
    return layer_to_rows(result.output_layers[key])


@pytest.fixture(scope="module")
def grid():
    return grid_run()


@pytest.fixture(scope="module")
def surveyed():
    return run(*street_fixture(12, 8), survey=SURVEY, ug_design_mode="expansion")


# ── P8-E01 ─────────────────────────────────────────────────────────────────────────────────────


def test_p8_e01_trench_and_duct_ways(grid):
    lines = boq(grid)
    proposed = [d for d in rows(grid, "ug_duct_routes") if d["Status"] == "proposed"]
    trench = sum(d["Length"] for d in proposed if not d["Crossing"])
    assert lines["civil:proposed:trench"]["Quantity"] == pytest.approx(trench, abs=0.01)
    for d_key, line in lines.items():
        if d_key.startswith("civil:proposed:duct:"):
            code = d_key.split(":", 3)[3]
            ways_line = lines[f"civil:proposed:duct-ways:{code}"]
            ways = int(line["Item"].rsplit("(", 1)[1].split("-")[0])
            assert ways_line["Quantity"] == pytest.approx(line["Quantity"] * ways, abs=0.01)
    duct_m = sum(line["Quantity"] for k, line in lines.items() if k.startswith("civil:proposed:duct:"))
    assert duct_m == pytest.approx(sum(d["Length"] for d in proposed), abs=0.05)      # each section once


def test_p8_e01_each_chamber_once(grid):
    lines = boq(grid)
    counted = sum(line["Quantity"] for k, line in lines.items() if k.startswith("civil:proposed:chamber:"))
    assert counted == sum(1 for r in rows(grid, "ug_handholes") if r["Status"] == "proposed")


def test_p8_e01_route_length_and_cable_length_are_both_shown(grid):
    lines = boq(grid)
    route = lines["optical:proposed:route"]["Quantity"]
    cable = sum(line["Quantity"] for k, line in lines.items() if k.startswith("optical:proposed:cable:"))
    assert route > 0 and cable > 0 and abs(route - cable) > 1.0


# ── P8-E02 / E03 ───────────────────────────────────────────────────────────────────────────────


def test_p8_e02_reused_apart_from_proposed(surveyed):
    lines = boq(surveyed)
    assert lines["civil:reused:reuse-chamber"]["Status"] == "reused"
    assert lines["civil:reused:reuse-duct"]["Quantity"] > 0
    keys = [k.split(":", 2)[2] for k in lines]
    assert len(keys) == len(set(keys))                                     # nothing listed as both
    new_chambers = sum(line["Quantity"] for k, line in lines.items() if k.startswith("civil:proposed:chamber:"))
    assert new_chambers == sum(1 for r in rows(surveyed, "ug_handholes") if r["Status"] == "proposed")
    costs = {r["Item"]: r for r in rows(surveyed, "ug_costs")}
    assert not any(k.startswith("CHAMBER:") and "R01" in k for k in costs)    # reused chambers are never bought


def test_p8_e03_estimated_where_the_survey_is_assumed(surveyed):
    lines = boq(surveyed)
    # the survey's links are inferred (only CONFIRMED placemarks confirm one): the reused duct is an estimate
    assert lines["civil:reused:reuse-duct"]["Basis"] == "estimated"
    assert "inferred" in lines["civil:reused:reuse-duct"]["Note"]
    # every surveyed chamber has a SIZE: the reused chambers are verified
    assert lines["civil:reused:reuse-chamber"]["Basis"] == "verified"
    assert lines["civil:proposed:reinstatement"]["Basis"] == "estimated"


def test_p8_e03_an_unsized_reused_chamber_is_an_estimate():
    unsized = [(name, desc.replace("SIZE=LARGE", ""), pos) for name, desc, pos in SURVEY]
    lines = boq(run(*street_fixture(12, 8), survey=unsized, ug_design_mode="expansion"))
    if "civil:reused:reuse-chamber" in lines:                              # unsized chambers host nothing ...
        assert lines["civil:reused:reuse-chamber"]["Basis"] == "estimated"
    else:                                                                  # ... so usually none is reused
        assert all(line["Status"] != "reused" or k.endswith("reuse-duct") for k, line in lines.items())


# ── P8-E04 ─────────────────────────────────────────────────────────────────────────────────────


def test_p8_e04_deterministic_lines(grid):
    again = grid_run()
    assert rows(again, "ug_boq") == rows(grid, "ug_boq")
    keys = [r["Line_Key"] for r in rows(grid, "ug_boq")]
    assert len(keys) == len(set(keys))


# ── optical ────────────────────────────────────────────────────────────────────────────────────


def test_optical_lines(grid):
    lines = boq(grid)
    hosting = rows(grid, "ug_device_hosting")
    fdts = sum(1 for r in hosting if r["Device_Type"] == "FDT")
    fats = sum(1 for r in hosting if r["Device_Type"] == "FAT")
    assert lines["optical:proposed:splitter:1x2:L1"]["Quantity"] == fdts                  # single PON
    level2 = sum(line["Quantity"] for k, line in lines.items() if k.endswith(":L2"))
    assert level2 == fats
    assert lines["optical:proposed:closure"]["Quantity"] == sum(1 for r in hosting if r["Device_Type"] == "CLOSURE")
    drops = rows(grid, "b2c")
    assert lines["optical:proposed:termination"]["Quantity"] == len(drops)
    assert lines["optical:proposed:drop"]["Quantity"] == pytest.approx(
        sum(d.get("cable_length") or d.get("length") or 0 for d in drops), abs=0.5)
    for k, line in lines.items():
        if k.startswith("optical:proposed:slack:"):
            cable = lines[k.replace(":slack:", ":cable:")]
            assert line["Quantity"] == pytest.approx(cable["Quantity"] * 0.05, abs=0.01)
            assert line["Basis"] == "estimated"


def test_dual_pon_doubles_the_level_1_splitters():
    result = grid_run(pon_architecture="dual_pon")
    fdts = sum(1 for r in rows(result, "ug_device_hosting") if r["Device_Type"] == "FDT")
    assert boq(result)["optical:proposed:splitter:1x2:L1"]["Quantity"] == 2 * fdts
