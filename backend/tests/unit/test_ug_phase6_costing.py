# ============================================================
# OPSYN — tests/unit/test_ug_phase6_costing.py
# Underground plan Phase 6, slice 1: construction cost (no database).
#   P6-E01   known rates -> the total is the exact Decimal sum of line totals, each quantity x rate rounded
#            half-up to 0.01; shared items are one line, counted once
#   P6-E05   cost per served homepass = total / served homepasses; HIGH_COST_PER_HOMEPASS at the threshold
#   P6-E07   same inputs + same rates -> identical cost lines
#   P6-S03   costs come only from the rate card: nothing in the run config can set them
#   run      the cost quantities agree with the duct and chamber layers; missing rates are reported
# ============================================================
from decimal import Decimal

import pytest

from app.modules.fttx_designer.config_io import InvalidFttxConfigError, config_from_dict
from app.modules.fttx_designer.engine.civil.costing import RateCard, cost_design, to_decimal
from app.modules.fttx_designer.engine.pipeline import run_fttx_design
from app.modules.fttx_designer.geojson_io import build_input_layers, layer_to_rows
from tests.unit.test_engine_dense_grid_regression import HOMES, ROADS

D = Decimal


# ── the costing function ───────────────────────────────────────────────────────────────────────


def test_p6_e01_total_is_the_exact_sum_of_rounded_lines():
    card = RateCard({"TRENCH_DUCT": (D("45.50"), "P-TR"), "CHAMBER:DEF-HH-M": (D("320.00"), "P-HH"),
                     "CROSSING_HDD": (D("180.125"), "P-HDD")}, "NGN")
    result = cost_design([("TRENCH_DUCT", D("100.333")), ("CHAMBER:DEF-HH-M", D(3)), ("CROSSING_HDD", D("8.001")),
                          ("TRENCH_DUCT", D("50.000"))], card)
    by = {line.code: line for line in result.lines}
    assert by["TRENCH_DUCT"].quantity == D("150.333")                  # added up once (shared trench)
    assert by["TRENCH_DUCT"].total == D("6840.15")                     # 6840.1515 -> half-up
    assert by["CROSSING_HDD"].total == D("1441.18")                    # 1441.180125
    assert by["CHAMBER:DEF-HH-M"].total == D("960.00")
    assert result.total == D("6840.15") + D("1441.18") + D("960.00")
    assert result.complete and result.currency == "NGN"
    assert all(isinstance(line.total, Decimal) for line in result.lines)


def test_half_up_rounding_and_no_float_drift():
    card = RateCard({"REUSE_DUCT": (D("0.10"), "R")})
    result = cost_design([("REUSE_DUCT", D("0.05"))] * 3, card)        # 0.15 m x 0.10 = 0.015 -> 0.02
    assert result.total == D("0.02")
    assert sum((to_decimal(0.1) for _ in range(10)), D(0)) == D("1.0")


def test_a_missing_rate_is_unpriced_never_guessed():
    result = cost_design([("TRENCH_DUCT", D(10)), ("CROSSING_HDD", D(8))], RateCard({"TRENCH_DUCT": (D(5), "P")}))
    hdd = next(line for line in result.lines if line.code == "CROSSING_HDD")
    assert hdd.rate is None and hdd.total is None
    assert result.missing == ["CROSSING_HDD"] and not result.complete
    assert result.total == D("50.00")


def test_negative_quantities_are_refused():
    with pytest.raises(ValueError):
        cost_design([("TRENCH_DUCT", D(-1))], RateCard())


def test_p6_e05_cost_per_served_homepass():
    result = cost_design([("TRENCH_DUCT", D(100))], RateCard({"TRENCH_DUCT": (D("10.00"), "P")}), served_homepasses=3)
    assert result.per_homepass == D("333.33")
    assert cost_design([("TRENCH_DUCT", D(1))], RateCard(), 0).per_homepass is None


# ── in a run ───────────────────────────────────────────────────────────────────────────────────


def run(rates=None, **extra):
    layers, _crs = build_input_layers({"road": ROADS, "homepass": {"type": "FeatureCollection", "features": HOMES}})
    config = {"coverage_pct": 100, "homepass_field_name": "customers", "deployment_type": "underground", **extra}
    return run_fttx_design(config=config_from_dict(config), layers=layers, underground_rates=rates)


def full_card(result):
    """A rate for every item the run needs: 1.00 per unit, plus 0.01 per letter of the code (so lines differ)."""
    items = [r["Item"] for r in layer_to_rows(result.output_layers["ug_costs"]) if r["Item"] not in ("TOTAL", "PER_HOMEPASS")]
    return RateCard({code: (D("1.00") + D("0.01") * len(code), f"P-{code}") for code in items}, "NGN")


@pytest.fixture(scope="module")
def unpriced():
    return run()


@pytest.fixture(scope="module")
def priced(unpriced):
    return run(full_card(unpriced))


def costs(result):
    return {r["Item"]: r for r in layer_to_rows(result.output_layers["ug_costs"])}


def test_without_rates_the_lines_are_quantities_only(unpriced):
    rows = costs(unpriced)
    assert rows["TOTAL"]["Total"] == "0.00"
    assert all(r["Rate"] is None for k, r in rows.items() if k not in ("TOTAL", "PER_HOMEPASS"))
    codes = {r["Code"] for r in layer_to_rows(unpriced.output_layers["ug_survey_issues"])}
    assert "COSTS_NOT_CONFIGURED" in codes


def test_quantities_agree_with_the_design_layers(unpriced):
    rows = costs(unpriced)
    ducts = [r for r in layer_to_rows(unpriced.output_layers["ug_duct_routes"]) if r["Status"] == "proposed"]
    trench = sum((to_decimal(r["Length"]) for r in ducts if not r["Crossing"]), D(0))
    crossing = sum((to_decimal(r["Length"]) for r in ducts if r["Crossing"]), D(0))
    assert D(rows["TRENCH_DUCT"]["Quantity"]) == trench
    assert D(rows["CROSSING_HDD"]["Quantity"]) == crossing
    duct_material = sum((D(r["Quantity"]) for k, r in rows.items() if k.startswith("DUCT:")), D(0))
    assert duct_material == trench + crossing                          # each section's duct, once
    chambers = [r for r in layer_to_rows(unpriced.output_layers["ug_handholes"]) if r["Status"] == "proposed"]
    assert D(rows["CHAMBER_INSTALL"]["Quantity"]) == len(chambers)
    assert sum((D(r["Quantity"]) for k, r in rows.items() if k.startswith("CHAMBER:")), D(0)) == len(chambers)


def test_p6_e01_the_run_total_is_the_sum_of_its_lines(priced):
    rows = costs(priced)
    lines = [r for k, r in rows.items() if k not in ("TOTAL", "PER_HOMEPASS")]
    assert all(r["Total"] is not None and r["Currency"] == "NGN" and r["Source"] == f"P-{r['Item']}" for r in lines)
    assert D(rows["TOTAL"]["Total"]) == sum((D(r["Total"]) for r in lines), D(0))
    for r in lines:
        from decimal import ROUND_HALF_UP
        assert D(r["Total"]) == (D(r["Quantity"]) * D(r["Rate"])).quantize(D("0.01"), ROUND_HALF_UP)
    codes = {r["Code"] for r in layer_to_rows(priced.output_layers["ug_survey_issues"])}
    assert not codes & {"COSTS_NOT_CONFIGURED", "COST_RATE_MISSING"}


def test_p6_e05_per_homepass_and_the_alert(priced, unpriced):
    rows = costs(priced)
    served = int(rows["PER_HOMEPASS"]["Quantity"])
    assert served == len(HOMES)                                        # every homepass is served on the grid
    assert D(rows["PER_HOMEPASS"]["Total"]) == (D(rows["TOTAL"]["Total"]) / served).quantize(D("0.01"))
    below = float(D(rows["PER_HOMEPASS"]["Total"]) + 1)
    above = float(D(rows["PER_HOMEPASS"]["Total"]) - 1)
    card = full_card(unpriced)
    quiet = run(card, ug_cost_alert_per_homepass=below)
    loud = run(card, ug_cost_alert_per_homepass=above)
    assert "HIGH_COST_PER_HOMEPASS" not in {r["Code"] for r in layer_to_rows(quiet.output_layers["ug_survey_issues"])}
    assert "HIGH_COST_PER_HOMEPASS" in {r["Code"] for r in layer_to_rows(loud.output_layers["ug_survey_issues"])}


def test_a_partial_card_reports_the_missing_items(unpriced):
    card = full_card(unpriced)
    partial = RateCard({k: v for k, v in card.rates.items() if not k.startswith("CROSSING_")}, "NGN")
    result = run(partial)
    issues = [r for r in layer_to_rows(result.output_layers["ug_survey_issues"]) if r["Code"] == "COST_RATE_MISSING"]
    assert len(issues) == 1 and "CROSSING_HDD" in issues[0]["Message"]
    assert "incomplete" in costs(result)["TOTAL"]["Description"]


def test_p6_e07_deterministic(priced, unpriced):
    again = run(full_card(unpriced))
    assert layer_to_rows(again.output_layers["ug_costs"]) == layer_to_rows(priced.output_layers["ug_costs"])


@pytest.mark.parametrize("key", ["rates", "unit_rates", "cost_catalogue", "ug_rates"])
def test_p6_s03_costs_cant_come_from_the_run_config(key):
    with pytest.raises(InvalidFttxConfigError):
        config_from_dict({key: {"TRENCH_DUCT": "0.01"}})


@pytest.mark.parametrize("bad", [-1, float("nan"), "100", True, 1e12])
def test_the_alert_threshold_is_bounded(bad):
    with pytest.raises(InvalidFttxConfigError):
        config_from_dict({"ug_cost_alert_per_homepass": bad})
