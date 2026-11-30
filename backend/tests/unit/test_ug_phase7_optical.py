# ============================================================
# OPSYN — tests/unit/test_ug_phase7_optical.py
# Underground plan Phase 7, slice 1: optical validation of underground designs (no database).
#   P7-E01   one customer's budget by hand: splitters + fibre km x dB/km + splices + connectors = the physical loss;
#            launch - physical = the expected power; budget - (physical + margin) = the available margin, all
#            within 0.01 dB; the fibre runs along the ducts
#   P7-E02   over budget with confirmed specs -> OPTICAL_BUDGET_EXCEEDED critical, not final-ready;
#            with planning defaults -> a warning, design kept
#   P7-E03   no confirmed equipment specs -> every optical result is preliminary, final validation blocked
#   P7-E05   an alternative over the optical budget is a violation, never selected while one within exists
#   specs    OpticalSpecs refuses unknown fields
# ============================================================
import pytest

from app.modules.fttx_designer.config_io import config_from_dict
from app.modules.fttx_designer.engine.optical_specs import OPTICAL_SPEC_FIELDS, OpticalSpecs
from app.modules.fttx_designer.engine.pipeline import run_fttx_design
from app.modules.fttx_designer.geojson_io import build_input_layers, layer_to_rows
from tests.unit.test_engine_dense_grid_regression import HOMES, ROADS

DEFAULTS = config_from_dict({})
CONFIRMED = OpticalSpecs({k: getattr(DEFAULTS, k) for k in OPTICAL_SPEC_FIELDS}, source="test-catalogue")


def run(specs=None, **extra):
    layers, _crs = build_input_layers({"road": ROADS, "homepass": {"type": "FeatureCollection", "features": HOMES}})
    config = {"coverage_pct": 100, "homepass_field_name": "customers", "deployment_type": "underground", **extra}
    return run_fttx_design(config=config_from_dict(config), layers=layers, optical_specs=specs)


def weaker(by_db):
    """Confirmed specs with a bigger engineering margin: pass/fail is the loss against the budget class (the
    launch power only moves the expected power), so a larger margin is what puts customers over."""
    values = {k: getattr(DEFAULTS, k) for k in OPTICAL_SPEC_FIELDS}
    values["optical_engineering_margin_db"] = DEFAULTS.optical_engineering_margin_db + by_db
    return OpticalSpecs(values, source="strict-margin")


def verdict(result):
    return layer_to_rows(result.output_layers["ug_optical_validation"])[0]


def issues(result):
    return {(r["Code"], r["Severity"]) for r in layer_to_rows(result.output_layers["ug_survey_issues"])}


@pytest.fixture(scope="module")
def preliminary():
    return run()


@pytest.fixture(scope="module")
def confirmed():
    return run(CONFIRMED)


@pytest.fixture(scope="module")
def failing():
    return run(weaker(6.0))


# ── P7-E01 ─────────────────────────────────────────────────────────────────────────────────────


def test_p7_e01_one_customer_by_hand(confirmed):
    paths = [p for p in confirmed.optical_result.paths if p.status in ("PASS", "MARGINAL", "FAIL")]
    assert paths
    p = max(paths, key=lambda q: q.fiber_length_m)                    # the longest one
    atten = DEFAULTS.optical_fiber_atten_db_per_km[p.wavelength]
    assert p.fiber_loss_db == pytest.approx(p.fiber_length_m / 1000.0 * atten, abs=0.01)
    assert p.splice_loss_db == pytest.approx(p.splice_count * DEFAULTS.optical_splice_loss_db, abs=0.01)
    assert p.connector_loss_db == pytest.approx(p.connector_count * DEFAULTS.optical_connector_loss_db, abs=0.01)
    physical = p.splitter_loss_db + p.fiber_loss_db + p.splice_loss_db + p.connector_loss_db
    assert p.expected_power_dbm == pytest.approx(DEFAULTS.olt_launch_power_dbm - physical, abs=0.01)
    assert p.available_margin_db == pytest.approx(p.optical_budget_db - physical - p.engineering_margin_db, abs=0.01)


def test_p7_e01_the_fibre_is_measured_along_the_ducts(confirmed):
    # every B2B cable in the trace has its duct-path length (U53): no centreline length is left anywhere
    drawn = {r["name"]: r["cable_length"] for r in layer_to_rows(confirmed.output_layers["b2b"])}
    for f in confirmed.output_layers["b2b"].getFeatures():
        assert abs(f.geometry()._geom.length - drawn[f.attribute("name")]) < 0.05


# ── P7-E03 / E02 ───────────────────────────────────────────────────────────────────────────────


def test_p7_e03_without_confirmed_specs_everything_is_preliminary(preliminary):
    v = verdict(preliminary)
    assert v["Mode"] == "preliminary" and v["Final_Ready"] is False and v["Specs_Source"] == "planning defaults"
    assert ("OPTICAL_VALIDATION_PRELIMINARY", "warning") in issues(preliminary)


def test_confirmed_specs_within_budget_are_final_ready(confirmed):
    v = verdict(confirmed)
    assert v["Mode"] == "final" and v["Failed"] == 0 and v["Invalid"] == 0 and v["Final_Ready"] is True
    assert not {c for c, _s in issues(confirmed)} & {"OPTICAL_VALIDATION_PRELIMINARY", "OPTICAL_BUDGET_EXCEEDED"}
    assert v["Customers"] > 0


def test_p7_e02_over_budget_with_confirmed_specs_is_critical(failing):
    v = verdict(failing)
    assert v["Mode"] == "final" and v["Failed"] > 0 and v["Final_Ready"] is False
    assert ("OPTICAL_BUDGET_EXCEEDED", "critical") in issues(failing)
    assert layer_to_rows(failing.output_layers["ug_duct_routes"])                # the design is still produced


def test_p7_e02_over_budget_by_planning_defaults_is_a_warning():
    result = run(optical_engineering_margin_db=DEFAULTS.optical_engineering_margin_db + 6.0)
    assert ("OPTICAL_BUDGET_EXCEEDED", "warning") in issues(result)
    assert verdict(result)["Mode"] == "preliminary"


# ── P7-E05 ─────────────────────────────────────────────────────────────────────────────────────


def test_p7_e05_alternatives_carry_their_optical_result(confirmed, failing):
    ok = layer_to_rows(confirmed.output_layers["ug_alternatives"])
    assert all(r["Optical_Failed"] is not None for r in ok)
    assert ok[0]["Optical_Failed"] == 0 and ok[0]["Feasible"]
    bad = layer_to_rows(failing.output_layers["ug_alternatives"])
    assert all("OPTICAL_BUDGET_EXCEEDED" in r["Violations"] for r in bad if r["Optical_Failed"])
    assert all(not r["Feasible"] for r in bad if r["Optical_Failed"])


def test_p7_e05_an_optically_failing_alternative_is_never_chosen_over_one_within_budget(confirmed, monkeypatch):
    # On this grid every alternative traces the same (the worst loss is splitter loss), so make the one normally
    # selected fail optically, the way _measure records a real failure (test above), and check the choice moves.
    from app.modules.fttx_designer.engine.strategies import underground as U
    usual = next(r["Alternative"] for r in layer_to_rows(confirmed.output_layers["ug_alternatives"]) if r["Selected"])
    real = U.UndergroundStrategy._measure

    def measure(self, config, params, new_issues):
        row = real(self, config, params, new_issues)
        if params[0] == usual:
            row.update(Optical_Failed=3, Feasible=False,
                       Violations=",".join(sorted(set(filter(None, row["Violations"].split(","))) | {"OPTICAL_BUDGET_EXCEEDED"})))
        return row

    monkeypatch.setattr(U.UndergroundStrategy, "_measure", measure)
    rows = layer_to_rows(run(CONFIRMED).output_layers["ug_alternatives"])
    chosen = next(r for r in rows if r["Selected"])
    assert chosen["Alternative"] != usual and chosen["Feasible"]
    assert next(r for r in rows if r["Alternative"] == usual)["Rank"] > chosen["Rank"]


# ── specs ──────────────────────────────────────────────────────────────────────────────────────


def test_optical_specs_refuse_unknown_fields():
    with pytest.raises(ValueError):
        OpticalSpecs({"olt_launch_power_dbm": 3.0, "approved": True})
