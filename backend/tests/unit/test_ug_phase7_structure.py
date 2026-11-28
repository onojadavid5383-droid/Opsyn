# ============================================================
# OPSYN — tests/unit/test_ug_phase7_structure.py
# Underground plan Phase 7, slice 3 (no database):
#   P7-E04   hierarchy and core plan: every FAT under an FDT and a PON; core pairs unique per closure feed, coloured
#            by the scheme, within capacity, with spare cores; transit chambers add no splice
#   P7-E06   aerial runs carry the same optical verdict (optical_loss_summary.validation); the aerial golden
#            references were regenerated for that key only (every other byte identical, checked when regenerated)
# ============================================================
from types import SimpleNamespace as NS

import pytest

from app.modules.fttx_designer.engine.closures import generate_core_list
from app.modules.fttx_designer.engine.optical_specs import OPTICAL_SPEC_FIELDS, OpticalSpecs
from app.modules.fttx_designer.engine.optical_validation import build_optical_validation, check_optical_structure
from tests.unit import test_aerial_golden_baseline as golden
from tests.unit.test_ug_phase7_optical import CONFIRMED, DEFAULTS, run


def fdt(name, *fats):
    return NS(name=name, fats=[NS(name=f, parent_fdt=p, wing=w, is_relay=False) for f, p, w in fats])


def cable(name, closure, *pairs, capacity=24):
    scheme = {(b, n): c for b, n, c in generate_core_list(capacity)}
    keys = (("buffer_color_active", "core_number_active", "core_color_active"),
            ("buffer_color_redundant", "core_number_redundant", "core_color_redundant"))
    ci = {"closure_name": closure}
    for (bk, nk, ck), pair in zip(keys, pairs):
        buffer, number, colour = (pair + (None,))[:3]
        ci.update({bk: buffer, nk: number, ck: colour if colour is not None else scheme.get((buffer, number))})
    return NS(name=name, core_info=ci)


def codes(findings):
    return sorted(c for _s, c, _m in findings)


# ── P7-E04 ─────────────────────────────────────────────────────────────────────────────────────


def test_a_clean_plan_has_no_findings():
    fdts = [fdt("FDT-1", ("F1", "FDT-1", "A"), ("F2", "FDT-1", "B"))]
    closures = [NS(name="C1", feed_capacity=24)]
    cables = [cable("C1-FDT-1", "C1", ("Blue", 1), ("Blue", 2))]
    assert check_optical_structure(fdts, closures, cables) == []


def test_fats_without_an_fdt_or_a_pon():
    fdts = [fdt("FDT-1", ("F1", "", "A"), ("F2", "FDT-9", "B"), ("F3", "FDT-1", "Z"))]
    assert codes(check_optical_structure(fdts, [], [])) == ["FAT_WITHOUT_FDT", "FAT_WITHOUT_FDT", "FAT_WITHOUT_PON"]


def test_relay_fats_carry_no_customers_and_are_not_checked():
    relay = NS(name="R1", parent_fdt="", wing="", is_relay=True)
    assert check_optical_structure([NS(name="FDT-1", fats=[relay])], [], []) == []


def test_core_faults_in_a_closure_feed():
    closures = [NS(name="C1", feed_capacity=24)]
    cables = [cable("C1-FDT-1", "C1", ("Blue", 1), ("Blue", 2)),
              cable("C1-FDT-2", "C1", ("Blue", 2), ("Orange", 3, "Pink")),        # Blue-2 again; wrong colour
              cable("C1-FDT-3", "C1", ("Green", 1))]                               # no Green buffer in a 24-core
    assert codes(check_optical_structure([], closures, cables)) == [
        "CORE_COLOUR_MISMATCH", "CORE_DUPLICATE", "CORE_OVER_CAPACITY"]


def test_a_feed_with_no_spare_core_is_flagged():
    closures = [NS(name="C1", feed_capacity=24)]
    all_cores = [(b, n) for b, n, _c in generate_core_list(24)]
    cables = [cable(f"C1-FDT-{i}", "C1", all_cores[2 * i], all_cores[2 * i + 1]) for i in range(12)]
    found = check_optical_structure([], closures, cables)
    assert codes(found) == ["NO_SPARE_CORES"] and found[0][0] == "warning"


@pytest.fixture(scope="module")
def underground():
    return run(CONFIRMED)


def test_the_engine_s_own_plans_are_clean(underground):
    verdict = underground.optical_loss_summary["validation"]
    assert verdict["structure_findings"] == []
    from app.modules.fttx_designer.geojson_io import layer_to_rows
    found = {r["Code"] for r in layer_to_rows(underground.output_layers["ug_survey_issues"])}
    assert not found & {"FAT_WITHOUT_FDT", "FAT_WITHOUT_PON", "CORE_DUPLICATE", "CORE_COLOUR_MISMATCH",
                        "CORE_OVER_CAPACITY"}


def test_p7_e04_transit_chambers_add_no_splice(underground):
    # many more chambers (20 m pulling sections) along the same cables: every customer's splices are unchanged
    chambered = run(CONFIRMED, ug_max_section_m=20)
    from app.modules.fttx_designer.geojson_io import layer_to_rows
    pulling = sum(1 for r in layer_to_rows(chambered.output_layers["ug_handholes"]) if r["Remarks"] == "pulling chamber")
    assert pulling > 10
    splices = lambda res: {(p.customer_id, p.wavelength): p.splice_count for p in res.optical_result.paths}  # noqa: E731
    assert splices(chambered) == splices(underground)


# ── P7-E06: aerial ─────────────────────────────────────────────────────────────────────────────


def test_p7_e06_aerial_runs_carry_the_optical_verdict():
    verdict = golden._run({}).optical_loss_summary["validation"]
    assert verdict["mode"] == "preliminary" and verdict["specs"] == "planning defaults"
    assert verdict["final_ready"] is False and verdict["structure_findings"] == []


def test_p7_e06_aerial_with_confirmed_specs_is_final():
    from app.modules.fttx_designer.config_io import config_from_dict
    from app.modules.fttx_designer.engine.pipeline import run_fttx_design
    from app.modules.fttx_designer.geojson_io import build_input_layers
    from tests.unit.test_engine_dense_grid_regression import HOMES, LIVE_POLE, ROADS
    layers, _crs = build_input_layers({"road": ROADS, "homepass": {"type": "FeatureCollection", "features": HOMES},
                                       "pole": LIVE_POLE})
    result = run_fttx_design(config=config_from_dict(golden.BASE_CONFIG), layers=layers, optical_specs=CONFIRMED)
    verdict = result.optical_loss_summary["validation"]
    assert verdict["mode"] == "final" and verdict["specs"] == CONFIRMED.source
    assert verdict["final_ready"] == (verdict["failed_customers"] == 0 and verdict["invalid_customers"] == 0)


def test_the_verdict_function_on_its_own():
    v = build_optical_validation(None, True, [])
    assert v["final_ready"] is False and "turned off" in v["reason"]
    assert OpticalSpecs({k: getattr(DEFAULTS, k) for k in OPTICAL_SPEC_FIELDS})
