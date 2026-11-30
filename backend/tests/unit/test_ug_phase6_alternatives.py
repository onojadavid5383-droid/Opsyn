# ============================================================
# OPSYN — tests/unit/test_ug_phase6_alternatives.py
# Underground plan Phase 6, slice 2: duct-network alternatives and optimisation profiles (no database).
#   P6-E02   on F13 (survey on one side): minimum_cost's total <= maximum_reuse's; maximum_reuse reuses at least
#            as much surveyed duct; balanced sits between them on both, or is one of them
#   P6-E03   >= 2 alternatives stored, each with its figures; the selected one is the best under the profile;
#            nothing claims a global optimum
#   P6-E04   an alternative that breaks a mandatory constraint is never selected, even as the cheapest
#   P6-E07   same inputs -> the same alternatives in the same order with the same figures
#   trials   evaluating the alternatives leaves nothing behind: the built design equals building the selected
#            alternative alone
# ============================================================
from decimal import Decimal

import pytest

from app.modules.fttx_designer.config_io import InvalidFttxConfigError, config_from_dict
from app.modules.fttx_designer.engine.strategies import underground as U
from app.modules.fttx_designer.geojson_io import layer_to_geojson, layer_to_rows
from tests.unit.test_ug_phase4_allocation import run, street_fixture
from tests.unit.test_ug_phase5_modes import SURVEY
from tests.unit.test_ug_phase6_costing import run as grid_run


def alternatives(result):
    return layer_to_rows(result.output_layers["ug_alternatives"])


@pytest.fixture(scope="module")
def grid():
    return grid_run()


@pytest.fixture(scope="module")
def street():
    return street_fixture(12, 8)


@pytest.fixture(scope="module")
def by_profile(street):
    return {p: run(*street, survey=SURVEY, ug_optimisation_profile=p)
            for p in ("minimum_cost", "maximum_reuse", "balanced")}


# ── P6-E03 ─────────────────────────────────────────────────────────────────────────────────────


def test_p6_e03_every_alternative_is_stored_with_its_figures(grid):
    rows = alternatives(grid)
    assert len(rows) == len(U.NETWORK_ALTERNATIVES) >= 2
    assert [r["Rank"] for r in rows] == list(range(1, len(rows) + 1))
    assert sum(r["Selected"] for r in rows) == 1 and rows[0]["Selected"]
    for r in rows:
        assert r["Total"] is not None and r["Cost_Basis"] in ("priced", "length proxy")
        assert r["New_Duct_m"] >= 0 and r["Crossings"] >= 0 and r["New_Chambers"] >= 0
    text = " ".join(str(v) for r in rows for v in r.values())
    assert "optimal" not in text.lower()


def test_the_built_network_is_the_selected_alternative(grid):
    chosen = alternatives(grid)[0]
    ducts = layer_to_rows(grid.output_layers["ug_duct_routes"])
    proposed = [d for d in ducts if d["Status"] == "proposed"]
    assert round(sum(d["Length"] for d in proposed if not d["Crossing"]), 1) == round(chosen["New_Duct_m"], 1)
    assert sum(d["Crossing"] for d in proposed) == chosen["Crossings"]
    assert sum(1 for r in layer_to_rows(grid.output_layers["ug_handholes"]) if r["Status"] == "proposed") \
        == chosen["New_Chambers"]


# ── P6-E04 ─────────────────────────────────────────────────────────────────────────────────────


def trial(name, total, reused, feasible=True):
    return {"Alternative": name, "_total": Decimal(total), "Reused_Duct_m": reused, "Feasible": feasible}


@pytest.mark.parametrize("profile", ["minimum_cost", "maximum_reuse", "balanced"])
def test_p6_e04_a_constraint_breaker_is_never_selected(profile):
    trials = [trial("ok_dear", "500", 10.0), trial("cheap_but_crossing", "1", 99.0, feasible=False),
              trial("ok_cheap", "400", 5.0)]
    order = U._rank_alternatives(trials, profile)
    assert order[0] != 1 and order[-1] == 1


def test_p6_e04_on_the_grid_the_infeasible_alternative_ranks_last(grid):
    rows = alternatives(grid)
    infeasible = [r for r in rows if not r["Feasible"]]
    assert infeasible and all(not r["Selected"] for r in infeasible)
    assert rows[-len(infeasible):] == infeasible and all(r["Violations"] for r in infeasible)


def test_profiles_order_by_their_own_measure():
    trials = [trial("a", "300", 50.0), trial("b", "200", 0.0), trial("c", "250", 40.0)]
    assert U._rank_alternatives(trials, "minimum_cost")[0] == 1
    assert U._rank_alternatives(trials, "maximum_reuse")[0] == 0
    # balanced: a = 1 + 0, b = 0 + 1, c = 0.5 + 0.2 (scaled distance from the best total and the most reuse)
    assert U._rank_alternatives(trials, "balanced")[0] == 2


# ── P6-E02 on F13 ──────────────────────────────────────────────────────────────────────────────


def selected(result):
    return next(r for r in alternatives(result) if r["Selected"])


def test_p6_e02_min_cost_vs_max_reuse(by_profile):
    cheap, reuse, mid = (selected(by_profile[p]) for p in ("minimum_cost", "maximum_reuse", "balanced"))
    assert Decimal(cheap["Total"]) <= Decimal(reuse["Total"])
    assert reuse["Reused_Duct_m"] >= cheap["Reused_Duct_m"]
    lo, hi = sorted((Decimal(cheap["Total"]), Decimal(reuse["Total"])))
    assert lo <= Decimal(mid["Total"]) <= hi
    assert min(cheap["Reused_Duct_m"], reuse["Reused_Duct_m"]) <= mid["Reused_Duct_m"] <= max(
        cheap["Reused_Duct_m"], reuse["Reused_Duct_m"])
    for result in by_profile.values():                              # mandatory constraints in every profile
        assert not any(r["Crosses_Road"] for r in layer_to_rows(result.output_layers["ug_drop_checks"]))
        assert selected(result)["Feasible"]


def test_p6_e02_every_profile_sees_the_same_alternatives(by_profile):
    figures = [sorted((r["Alternative"], r["Total"], r["Reused_Duct_m"]) for r in alternatives(res))
               for res in by_profile.values()]
    assert figures[0] == figures[1] == figures[2]


# ── P6-E07 and the trials ──────────────────────────────────────────────────────────────────────


def test_p6_e07_deterministic(grid):
    assert alternatives(grid_run()) == alternatives(grid)


@pytest.mark.parametrize("key", ["ug_duct_routes", "ug_handholes", "ug_device_hosting", "b2b", "closure_cable",
                                 "ug_costs", "ug_survey_issues"])
def test_evaluating_alternatives_leaves_nothing_behind(grid, monkeypatch, key):
    chosen = next(a for a in U.NETWORK_ALTERNATIVES if a[0] == alternatives(grid)[0]["Alternative"])
    monkeypatch.setattr(U, "NETWORK_ALTERNATIVES", (chosen,))
    alone = grid_run()
    assert layer_to_geojson(alone.output_layers[key]) == layer_to_geojson(grid.output_layers[key])


@pytest.mark.parametrize("bad", ["cheapest", "", None, "MINIMUM_COST", 1])
def test_the_profile_setting_refuses_anything_else(bad):
    with pytest.raises(InvalidFttxConfigError):
        config_from_dict({"ug_optimisation_profile": bad})
