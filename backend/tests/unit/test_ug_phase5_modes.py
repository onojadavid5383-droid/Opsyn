# ============================================================
# OPSYN — tests/unit/test_ug_phase5_modes.py
# Underground plan Phase 5, slice 2b: design modes and reuse of surveyed ducts (no database).
# Fixture F13-like: one 300 m street, surveyed chambers and ducts along its north side only, customers on
# both sides (12 north, so two FATs a box-to-box hop apart along the survey, and 8 south).
#   P5-E01   existing mode: nothing proposed; the south customers are unserved with NO_EXISTING_INFRASTRUCTURE
#   P5-E02   expansion mode: the north survey is reused (chambers host, ducts carry cables), new chambers and
#            ducts only where the survey has none, crossings few
#   P5-E03   greenfield mode: the survey is ignored, everything proposed
#   P5-E11   all three modes run; mandatory constraints hold in each (no drop crossing, nothing fabricated)
#   graph    a surveyed duct is preferred and gives up a way per cable; existing-only routing uses nothing else
#   config   ug_design_mode accepts the three modes and "" only
# ============================================================
import pytest
from shapely.geometry import LineString

from app.modules.fttx_designer.config_io import InvalidFttxConfigError, config_from_dict
from app.modules.fttx_designer.engine.roads.corridor_graph import CorridorGraph, crossing_reach
from app.modules.fttx_designer.engine.roads.corridors import build_corridors
from app.modules.fttx_designer.geojson_io import layer_to_rows
from tests.unit.test_ug_phase4_allocation import X0, Y0, run, street_fixture

M_PER_DEG_LAT = 110_574.0
NORTH_CORRIDOR_M = 4.0                       # default 6 m road: 3 m half width + 1 m setback


def north(x_m):
    import math
    return (round(X0 + x_m / (111_320.0 * math.cos(math.radians(Y0))), 9), round(Y0 + NORTH_CORRIDOR_M / M_PER_DEG_LAT, 9))


SURVEY = [(f"HH-R01-L-{k + 1:03d}", "SIZE=LARGE WAYS=4", north(20 + 40 * k)) for k in range(7)]   # 20 .. 260 m


@pytest.fixture(scope="module")
def street():
    return street_fixture(12, 8)


@pytest.fixture(scope="module")
def modes(street):
    road, homes = street
    return {mode: run(road, homes, survey=SURVEY, ug_design_mode=mode)
            for mode in ("existing", "expansion", "greenfield")}


def rows(result, key):
    return layer_to_rows(result.output_layers[key])


def codes(result):
    return [r["Code"] for r in rows(result, "ug_survey_issues")]


# ── P5-E01 existing ────────────────────────────────────────────────────────────────────────────


def test_p5_e01_existing_mode_proposes_nothing(modes):
    result = modes["existing"]
    assert {r["Status"] for r in rows(result, "ug_handholes")} == {"existing"}
    assert {r["Status"] for r in rows(result, "ug_duct_routes")} <= {"existing"}
    assert "Proposed Road Crossings" not in " ".join(r["street_name"] for r in rows(result, "boq"))


def test_p5_e01_south_customers_are_unserved_with_a_reason(modes):
    result = modes["existing"]
    issue = [r for r in rows(result, "ug_survey_issues") if r["Code"] == "NO_EXISTING_INFRASTRUCTURE"]
    assert len(issue) == 1
    hosting = {r["Device"]: r for r in rows(result, "ug_device_hosting")}
    unhosted = [r for r in hosting.values() if r["Device_Type"] == "FAT" and not r["Chamber"]]
    assert unhosted and sum(r["Customers"] for r in unhosted) == 8           # the south side
    assert issue[0]["Message"].startswith("8 customer(s)") or " customer(s)" in issue[0]["Message"]


# ── P5-E02 expansion ───────────────────────────────────────────────────────────────────────────


def test_p5_e02_expansion_reuses_the_north_survey(modes):
    result = modes["expansion"]
    hosting = rows(result, "ug_device_hosting")
    assert any(r["Reused"] for r in hosting)                                  # a surveyed chamber hosts
    reused_ducts = [r for r in rows(result, "ug_duct_routes") if r["Status"] == "existing" and r["Cables"]]
    assert reused_ducts                                                       # surveyed ducts carry cables
    for r in reused_ducts:
        # the survey's own counts stay as surveyed; this design's cables fit in its usable ways
        assert r["Design_Cables"] == len(r["Cables"].split(","))
        assert r["Design_Cables"] <= r["Usable_New"]


def test_p5_e02_new_works_only_where_the_survey_has_none(modes):
    result = modes["expansion"]
    proposed = [f for f in result.output_layers["ug_duct_routes"].getFeatures() if f.attribute("Status") == "proposed"]
    # no new duct runs along the surveyed north corridor beside a surveyed duct
    survey_lines = [f.geometry()._geom for f in result.output_layers["ug_duct_routes"].getFeatures()
                    if f.attribute("Status") == "existing"]
    for f in proposed:
        line = f.geometry()._geom
        overlap = sum(line.intersection(s.buffer(0.5)).length for s in survey_lines)
        assert overlap < 2.0, (f.attribute("Route_ID"), overlap)        # only where it leaves a chamber
    crossings = sum(1 for f in proposed if f.attribute("Crossing"))
    assert crossings <= 2
    total_new = sum(f.geometry()._geom.length for f in proposed)
    assert total_new < 300.0 * 1.5                                            # not the whole street twice


# ── P5-E03 greenfield ──────────────────────────────────────────────────────────────────────────


def test_p5_e03_greenfield_ignores_the_survey(modes):
    result = modes["greenfield"]
    assert {r["Status"] for r in rows(result, "ug_handholes")} == {"proposed"}
    assert {r["Status"] for r in rows(result, "ug_duct_routes")} == {"proposed"}
    assert "SURVEY_IGNORED_GREENFIELD" in codes(result)


# ── P5-E11 constraints in every mode ───────────────────────────────────────────────────────────


@pytest.mark.parametrize("mode", ["existing", "expansion", "greenfield"])
def test_p5_e11_mandatory_constraints_hold(modes, mode):
    result = modes[mode]
    assert not any(r["Crosses_Road"] for r in rows(result, "ug_drop_checks"))
    # nothing fabricated: every existing chamber is a surveyed one, nothing proposed claims to be confirmed
    survey_codes = {name for name, _d, _p in SURVEY}
    assert {r["HH_ID"] for r in rows(result, "ug_handholes") if r["Status"] == "existing"} <= survey_codes
    assert all(r["Connectivity"] != "confirmed" for r in rows(result, "ug_duct_routes") if r["Status"] == "proposed")


# ── the graph ──────────────────────────────────────────────────────────────────────────────────


@pytest.fixture()
def plain_street():
    return build_corridors([(1, LineString([(0, 0), (300, 0)]), 6.0)], 1.0)


def test_a_surveyed_duct_is_preferred_and_gives_up_a_way(plain_street):
    a, b = (50, 4), (200, 4)
    g = CorridorGraph(plain_street, [a, b], reach_m=crossing_reach([6.0], 1.0))
    edge = g.add_existing(a, b, [a, b], 150.0, 2, ref="survey")
    first = g.route(a, b)
    assert [e.kind for e in first.edges] == ["existing"]
    g.route(a, b)
    assert edge.capacity == 0
    third = g.route(a, b)                                                     # full: back to a new duct
    assert third.reused == [] and third.length == pytest.approx(150.0, abs=0.01)


def test_existing_only_routing_uses_surveyed_ducts_only(plain_street):
    a, b, c = (50, 4), (200, 4), (250, 4)
    g = CorridorGraph(plain_street, [a, b, c], reach_m=crossing_reach([6.0], 1.0))
    g.add_existing(a, b, [a, b], 150.0, 3)
    assert g.route(a, b, existing_only=True).reused
    assert g.route(a, c, existing_only=True) is None                          # 200 -> 250 has no survey


# ── config ─────────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("good", ["", "existing", "expansion", "greenfield", None])
def test_design_mode_values(good):
    assert config_from_dict({"ug_design_mode": good}).ug_design_mode == (good or "")


@pytest.mark.parametrize("bad", ["EXISTING", "strict", 1, "greenfield "])
def test_design_mode_refuses_anything_else(bad):
    with pytest.raises(InvalidFttxConfigError):
        config_from_dict({"ug_design_mode": bad})
