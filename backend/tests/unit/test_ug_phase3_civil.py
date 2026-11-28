# ============================================================
# OPSYN — tests/unit/test_ug_phase3_civil.py
# Underground plan Phase 3: existing civil infrastructure (test plan §6 Phase 3), no database.
#   P3-E01  duct ways: total 4, occupied 1, blocked 1 -> available 2, reserved 1, usable for new 1
#   P3-E03  unknown capacity / size: verification warnings, never confirmed capacity
#   P3-E04  SIZE resolves to a catalogue type; the 25 % reserve is kept free; a tenant catalogue is used
#   P3-E05  a chamber hosting more than it holds is flagged (critical for an existing one)
#   P3-E06  duct fill against the permissible fill; an unknown diameter is preliminary, never a pass
#   P3-E07  FULL / TRANSIT chambers host nothing; DAMAGED is flagged
#   bodies  catalogue API bodies refuse unknown fields and impossible values (P3-S05)
# Expected values are worked by hand from the rules in engine/civil/catalogue.py.
# ============================================================
import math

import pytest
from pydantic import ValidationError

from app.modules.fttx_designer.civil_catalogue import ChamberTypeIn, DuctTypeIn, DuctTypePatch
from app.modules.fttx_designer.config_io import config_from_dict
from app.modules.fttx_designer.engine.civil import (
    CivilCatalogue, DuctType, duct_capacity, duct_fill, reserved_ways,
)
from app.modules.fttx_designer.engine.pipeline import run_fttx_design
from app.modules.fttx_designer.engine.strategies.underground import ALLOCATION_ISSUE_CODES
from app.modules.fttx_designer.engine.strategies.underground import UndergroundStrategy
from app.modules.fttx_designer.engine.survey import read_survey, survey_to_geojson
from app.modules.fttx_designer.geojson_io import build_input_layers, layer_to_rows
from tests.unit.test_engine_dense_grid_regression import HOMES, ROADS
from tests.unit.test_ug_phase1_survey import kml

M_PER_DEG_LAT = 110_574.0
M_PER_DEG_LON = 111_320.0 * math.cos(math.radians(6.611))


def at(x_m, y_m=4.0):
    return round(3.37 + x_m / M_PER_DEG_LON, 9), round(6.611 + y_m / M_PER_DEG_LAT, 9)


def run(survey, catalogue=None):
    layers, _crs = build_input_layers({"road": ROADS, "homepass": {"type": "FeatureCollection", "features": HOMES},
                                       "survey": survey_to_geojson(read_survey(kml(survey)))})
    return run_fttx_design(config=config_from_dict({"coverage_pct": 100, "homepass_field_name": "customers",
                                                     "deployment_type": "underground"}),
                           layers=layers, underground_catalogue=catalogue)


def rows(result, key):
    return layer_to_rows(result.output_layers[key])


def codes(result):
    # The Phase 4 allocation findings are tested in test_ug_phase4_allocation.py; this file asserts its own
    return sorted(r["Code"] for r in rows(result, "ug_survey_issues") if r["Code"] not in ALLOCATION_ISSUE_CODES)


# ── Capacity arithmetic ────────────────────────────────────────────────────

@pytest.mark.parametrize("total, reserved", [(1, 1), (2, 1), (4, 1), (5, 2), (6, 2), (8, 2), (9, 3), (12, 3)])
def test_reserve_is_ceiling_of_a_quarter(total, reserved):
    assert reserved_ways(total) == reserved


def test_p3_e01_available_reserved_usable():
    assert duct_capacity(4, 1, 1) == {"available": 2, "reserved": 1, "usable_new": 1}
    assert duct_capacity(4, 0, 0) == {"available": 4, "reserved": 1, "usable_new": 3}
    assert duct_capacity(4, 3, 1) == {"available": 0, "reserved": 1, "usable_new": 0}     # blocked is never spare


@pytest.mark.parametrize("total, occupied, blocked", [(4, 3, 2), (4, -1, 0), (0, 0, 0), (4, 0, -2)])
def test_impossible_counts_are_never_negative_capacity(total, occupied, blocked):
    assert duct_capacity(total, occupied, blocked) == {"available": None, "reserved": None, "usable_new": None}


DUCT = DuctType("T-41", "HDPE", 41.0, 50.0, 1, 40)


def test_p3_e06_duct_fill():
    two = duct_fill([12.0, 12.0], DUCT)            # 2 x 144 / 1681 = 17.1 %
    assert (two.fill_pct, two.allowed) == (17.1, True)
    three = duct_fill([16.0, 16.0, 16.0], DUCT)    # 3 x 256 / 1681 = 45.7 %
    assert (three.fill_pct, three.allowed) == (45.7, False)
    unknown = duct_fill([12.0, None], DUCT)
    assert (unknown.fill_pct, unknown.allowed) == (None, None) and "verify" in unknown.reason


def test_p3_e04_size_resolves_and_reserve_is_kept():
    defaults = CivilCatalogue.defaults()
    medium = defaults.chamber_for("handhole", "MEDIUM")
    assert (medium.code, medium.device_slots, medium.hostable) == ("DEF-HH-M", 4, 3)      # floor(4 x 0.75)
    assert defaults.chamber_for("handhole", "UNKNOWN") is None
    assert defaults.chamber_for("handhole", None) is None
    assert defaults.chamber_for("manhole", "SMALL").kind == "handhole"                   # same size, other kind
    tenant = CivilCatalogue.from_rows(
        [dict(code="ACME-M", kind="handhole", size_class="MEDIUM", internal_length_mm=1000, internal_width_mm=1000,
              internal_depth_mm=900, device_slots=8, duct_entries=6, reserve_pct=25)], [])
    assert tenant.source == "tenant" and tenant.chamber_for("handhole", "MEDIUM").hostable == 6
    assert CivilCatalogue.from_rows([], []).source == "default"


# ── In a run ───────────────────────────────────────────────────────────────

def test_p3_e01_e04_survey_capacity_in_the_run():
    survey = [("HH-R01-L-001", "SIZE=MEDIUM WAYS=4", at(15)),
              ("HH-R01-L-002", "SIZE=LARGE OCCUPIED=1 BLOCKED=1", at(35)),
              ("HH-R01-L-003", "SIZE=SMALL", at(55))]
    result = run(survey)
    ducts = {(r["Start_Node"], r["End_Node"]): r for r in rows(result, "ug_duct_routes") if r["Status"] == "existing"}
    d = ducts[("HH-R01-L-002", "HH-R01-L-003")]
    assert (d["Number_of_Ways"], d["Occupied"], d["Blocked"], d["Available"], d["Reserved"], d["Usable_New"]) == \
           (4, 1, 1, 2, 1, 1)
    chambers = {r["HH_ID"]: r for r in rows(result, "ug_handholes")}
    assert [(chambers[c]["Chamber_Type"], chambers[c]["Hostable"]) for c in ("HH-R01-L-001", "HH-R01-L-002", "HH-R01-L-003")] \
        == [("DEF-HH-M", 3), ("DEF-HH-L", 6), ("DEF-HH-S", 1)]
    assert {chambers[c]["Catalogue_Source"] for c in chambers} == {"default"}
    assert codes(result) == []


def test_a_tenant_catalogue_is_used_by_the_run():
    tenant = CivilCatalogue.from_rows(
        [dict(code="ACME-M", kind="handhole", size_class="MEDIUM", internal_length_mm=1000, internal_width_mm=1000,
              internal_depth_mm=900, device_slots=8, duct_entries=6, reserve_pct=50)], [])
    result = run([("HH-R01-L-001", "SIZE=MEDIUM WAYS=4", at(15)), ("HH-R01-L-002", "SIZE=MEDIUM", at(35))], tenant)
    chambers = [r for r in rows(result, "ug_handholes") if r["Status"] == "existing"]
    assert {(r["Chamber_Type"], r["Hostable"], r["Catalogue_Source"]) for r in chambers} == {("ACME-M", 4, "tenant")}


def test_p3_e03_unknown_size_and_capacity_need_verification():
    result = run([("HH-R01-L-001", "", at(15)), ("HH-R01-L-002", "SIZE=UNKNOWN", at(35))])
    found = set(codes(result))
    assert {"CAPACITY_ASSUMED", "CHAMBER_SIZE_UNVERIFIED"} <= found
    # a device that snapped onto one of these unsized chambers is reported too, and nothing else is
    assert found <= {"CAPACITY_ASSUMED", "CHAMBER_SIZE_UNVERIFIED", "CHAMBER_CAPACITY_UNKNOWN"}
    duct = [r for r in rows(result, "ug_duct_routes") if r["Status"] == "existing"][0]
    assert duct["Capacity_Status"] == "assumed"                                           # never "surveyed"
    assert {r["Hostable"] for r in rows(result, "ug_handholes") if r["Status"] == "existing"} == {None}


def test_damaged_is_flagged():
    result = run([("HH-R01-L-001", "SIZE=MEDIUM WAYS=4 DAMAGED", at(15)), ("HH-R01-L-002", "SIZE=MEDIUM", at(35))])
    assert codes(result) == ["DAMAGED_INFRASTRUCTURE"]


# ── Hosting rules (white-box: no fixture forces devices onto a given chamber) ──

def strategy_with(info):
    s = UndergroundStrategy(config_from_dict({"deployment_type": "underground"}))
    s._chamber_info = info
    return s


MEDIUM = CivilCatalogue.defaults().chamber_for("handhole", "MEDIUM")      # hosts 3


def test_p3_e05_over_capacity_is_flagged():
    s = strategy_with({"HH-1": {"type": MEDIUM, "flags": set(), "size": "MEDIUM", "hosted": 4},
                       "HH-2": {"type": MEDIUM, "flags": set(), "size": "MEDIUM", "hosted": 3}})
    found = s._capacity_issues()
    assert [(sev, code, chamber) for sev, code, _m, chamber in found] == [("warning", "CHAMBER_CAPACITY_EXCEEDED", "HH-1")]


def test_p3_e07_full_and_transit_host_nothing():
    s = strategy_with({"HH-F": {"type": MEDIUM, "flags": {"FULL"}, "size": "MEDIUM", "hosted": 1},
                       "HH-T": {"type": MEDIUM, "flags": {"TRANSIT"}, "size": "MEDIUM", "hosted": 1},
                       "HH-U": {"type": None, "flags": set(), "size": None, "hosted": 1},
                       "HH-E": {"type": MEDIUM, "flags": {"FULL"}, "size": "MEDIUM", "hosted": 0}})
    assert sorted((code, chamber) for _s, code, _m, chamber in s._capacity_issues()) == [
        ("CHAMBER_CANNOT_HOST", "HH-F"), ("CHAMBER_CANNOT_HOST", "HH-T"), ("CHAMBER_CAPACITY_UNKNOWN", "HH-U")]


# ── API bodies (P3-S05) ────────────────────────────────────────────────────

GOOD_CHAMBER = dict(code="ACME-M", name="Acme medium", kind="handhole", size_class="MEDIUM", internal_length_mm=900,
                    internal_width_mm=900, internal_depth_mm=900, device_slots=4, duct_entries=6)


@pytest.mark.parametrize("change", [
    {"tenant_id": "00000000-0000-0000-0000-00000000000b"}, {"id": "x"}, {"device_slots": 100}, {"reserve_pct": 95},
    {"kind": "pit"}, {"size_class": "HUGE"}, {"code": "../x"}, {"code": ""}, {"internal_length_mm": 50},
])
def test_chamber_bodies_refuse_bad_input(change):
    with pytest.raises(ValidationError):
        ChamberTypeIn(**{**GOOD_CHAMBER, **change})


def test_duct_bodies_refuse_bad_input():
    good = dict(code="D-41", name="HDPE 50", material="HDPE", internal_diameter_mm=41, external_diameter_mm=50, ways=1)
    DuctTypeIn(**good)
    for change in ({"external_diameter_mm": 40}, {"ways": 0}, {"permissible_fill_pct": 0}, {"material": "steel"},
                   {"tenant_id": "x"}):
        with pytest.raises(ValidationError):
            DuctTypeIn(**{**good, **change})
    with pytest.raises(ValidationError):
        DuctTypePatch(ways=8)                     # ways is physical: not editable on an existing type
