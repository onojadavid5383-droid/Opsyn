# ============================================================
# OPSYN — tests/unit/test_boq_pricing.py
# Chunk 2.4, pure: the priced BOQ (app/modules/design/boq_pricing.price).
# Every expected number is worked out by hand in the test.
# ============================================================

import datetime
from decimal import Decimal

from app.modules.catalogue.rules import LengthClass, Mapping, TemplateItem
from app.modules.design import boq_lines
from app.modules.design.boq_pricing import Adjustment, Catalogue, Product, Template, price

DAY = datetime.datetime(2026, 11, 1, tzinfo=datetime.timezone.utc)


def prod(pid, rate, unit="each", active=True):
    return Product(pid, pid.upper(), f"{pid} item", unit, None if rate is None else Decimal(rate), DAY, active)


P = {p.id: p for p in [
    prod("fdt", "150000"), prod("fat8", "29547"), prod("fat9", "29547.50"), prod("b2b12", "350.25", "m"),
    prod("drop50", "4200"), prod("drop100", "6100"), prod("bracket", "1250"), prod("clamp", "75.5"), prod("tape", "12.345", "m"),
    prod("norate", None), prod("old", "10", active=False),
]}
MAPPINGS = [Mapping("m1", "asset", "FDT", "fdt"),
            Mapping("m2", "asset", "FAT", "fat8", attribute_match={"splitter_ratio": "1:8"}, order=1),
            Mapping("m3", "asset", "FAT", "fat9", attribute_match={"splitter_ratio": "1:9"}, order=2),
            Mapping("m4", "cable", "BOX_TO_BOX", "b2b12", fiber_count=12, order=3)]
CLASSES = [LengthClass("c50", "DROP", "drop50", Decimal(50), min_spare_m=Decimal(5)), LengthClass("c100", "DROP", "drop100", Decimal(100), min_spare_m=Decimal(5))]


def rows(cables=None, assets=None):
    assets = assets if assets is not None else [
        {"id": "a1", "lineage_id": "L1", "asset_type": "FDT", "attributes": {}},
        {"id": "a2", "lineage_id": "L2", "asset_type": "FAT", "attributes": {"splitter_ratio": "1:8"}},
        {"id": "a3", "lineage_id": "L3", "asset_type": "FAT", "attributes": {"splitter_ratio": "1:9"}},
        {"id": "a4", "lineage_id": "L4", "asset_type": "FAT", "attributes": {"splitter_ratio": "1:8"}},
        {"id": "a5", "lineage_id": "L5", "asset_type": "POLE", "attributes": {"existing": True}},   # standing: never bought
        {"id": "a6", "lineage_id": "L6", "asset_type": "CLOSURE", "attributes": {}},                  # no mapping
    ]
    cables = cables if cables is not None else [
        {"id": "c1", "lineage_id": "LC1", "cable_category": "BOX_TO_BOX", "fiber_count": 12, "route_length_m": "88.40",
         "installation_type": "AERIAL", "source_asset_id": "a1", "dest_asset_id": "a2"},
        {"id": "c2", "lineage_id": "LC2", "cable_category": "DROP", "fiber_count": None, "route_length_m": "41.00",
         "installation_type": "AERIAL", "source_asset_id": "a2", "dest_asset_id": None},
        {"id": "c3", "lineage_id": "LC3", "cable_category": "DROP", "fiber_count": None, "route_length_m": "46.00",
         "installation_type": "AERIAL", "source_asset_id": "a2", "dest_asset_id": None},
    ]
    allow = boq_lines.parse_allowances({"slack_per_end_m": {"FAT": 10}, "drop_service_loop_m": 5})
    return boq_lines.Rows(assets, cables, [], allow, {})


def run(r=None, loaded=(), adj=(), templates=None, classes=CLASSES):
    r = r or rows()
    cat = Catalogue(P, MAPPINGS, list(classes), templates or {})
    return price(r, r.lines(), cat, list(loaded), list(adj))


def by_key(priced):
    return {ln.key: ln for ln in priced.lines}


def test_design_features_are_priced_through_their_mapping():
    got = by_key(run())
    assert got["price|derived|fdt"].quantity == 1 and got["price|derived|fdt"].total == Decimal("150000.00")
    assert got["price|derived|fat8"].quantity == 2 and got["price|derived|fat8"].total == Decimal("59094.00")
    assert got["price|derived|fat9"].total == Decimal("29547.50")
    assert [s.feature_id for s in got["price|derived|fat8"].sources] == ["a2", "a4"]
    assert not any(s.feature_id == "a5" for ln in got.values() for s in ln.sources)          # surveyed pole: not bought


def test_a_mapped_cable_is_counted_in_engineering_metres():
    b2b = by_key(run())["price|derived|b2b12"]
    # route 88.40 + slack at its FAT end 10 (the FDT end has no slack set) = 98.40 m; x 350.25 = 34,464.60
    assert b2b.quantity == Decimal("98.40") and b2b.rule == "mapping:engineering_m"
    assert b2b.total == Decimal("34464.60")


def test_drops_take_the_smallest_length_class_that_fits_their_engineering_length():
    got = by_key(run())
    # c2: 41 + 5 loop = 46 -> 50 m class; c3: 46 + 5 = 51 -> 100 m class (never split)
    assert got["price|derived|drop50"].quantity == 1 and [s.feature_id for s in got["price|derived|drop50"].sources] == ["c2"]
    assert got["price|derived|drop100"].quantity == 1 and got["price|derived|drop100"].rule == "length_class:100"


def test_beyond_every_class_without_a_bulk_product_is_a_warning_not_a_guess():
    long = rows(cables=[{"id": "c9", "lineage_id": None, "cable_category": "DROP", "fiber_count": None,
                         "route_length_m": "180", "installation_type": "AERIAL", "source_asset_id": None,
                         "dest_asset_id": None}])
    got = run(long)
    assert not [ln for ln in got.lines if ln.key.startswith("price|derived|drop")]
    assert [w["code"] for w in got.warnings if w["code"] == "BEYOND_LENGTH_CLASSES"] == ["BEYOND_LENGTH_CLASSES"]


def test_unmapped_features_are_named_not_dropped_silently():
    w = [w for w in run().warnings if w["code"] == "UNMAPPED"]
    assert [(x["feature_type"], x["count"]) for x in w] == [("CLOSURE", 1)]
    assert "1 Closure in the design has no product mapping" in w[0]["message"]


def test_a_linked_template_brings_every_item_per_feature_minus_the_removed_ones():
    tpl = Template("t-fat", "FAT kit", "asset", "FAT", True,
                   (TemplateItem("bracket", Decimal(1)), TemplateItem("clamp", Decimal(4)), TemplateItem("tape", Decimal("2.5"))))
    excl = Adjustment("x1", "exclude", "tape", "t-fat", None, "Tape comes with the FAT")
    got = by_key(run(loaded=["t-fat"], adj=[excl], templates={"t-fat": tpl}))
    # 3 FATs in the design: bracket 3, clamps 12; tape removed
    assert got["price|template|t-fat|bracket"].quantity == 3 and got["price|template|t-fat|bracket"].total == Decimal("3750.00")
    assert got["price|template|t-fat|clamp"].quantity == 12 and got["price|template|t-fat|clamp"].total == Decimal("906.00")
    assert "price|template|t-fat|tape" not in got
    assert [s.feature_id for s in got["price|template|t-fat|clamp"].sources] == ["a2", "a3", "a4"]


def test_an_unlinked_template_loads_once_and_manual_items_carry_their_reason():
    tpl = Template("t-site", "Site kit", None, None, True, (TemplateItem("tape", Decimal("3.333")),))
    add = Adjustment("a1", "add", "clamp", None, Decimal(7), "River crossing needs extra clamps")
    got = by_key(run(loaded=["t-site"], adj=[add], templates={"t-site": tpl}))
    assert got["price|template|t-site|tape"].quantity == Decimal("3.333")
    assert got["price|template|t-site|tape"].total == Decimal("41.15")            # 3.333 x 12.345 = 41.145885 -> 41.15
    manual = got["price|manual|a1"]
    assert (manual.quantity, manual.total, manual.note, manual.origin) == (7, Decimal("528.50"), "River crossing needs extra clamps", "manual")


def test_the_amount_is_the_exact_sum_and_missing_rates_are_named():
    add = Adjustment("a2", "add", "norate", None, Decimal(2), "Quote pending")
    old = Adjustment("a3", "add", "old", None, Decimal(1), "Left-over stock")
    got = run(adj=[add, old])
    lines = by_key(got)
    assert lines["price|manual|a2"].total is None
    assert got.amount == sum((ln.total for ln in got.lines if ln.total is not None), Decimal(0))
    # 150000 + 59094 + 29547.50 + 34464.60 + 4200 + 6100 + 10 (old) = 283,416.10
    assert got.amount == Decimal("283416.10")
    codes = sorted(w["code"] for w in got.warnings)
    assert "NO_RATE" in codes and "RETIRED_PRODUCT" in codes
    assert got.as_dict("NGN")["unpriced_lines"] == 1 and got.as_dict("NGN")["amount"] == "283416.10"


def test_without_a_catalogue_nothing_is_priced_and_everything_is_named():
    r = rows()
    got = price(r, r.lines(), Catalogue({}, [], [], {}), [], [])
    assert got.lines == [] and got.amount == 0
    assert {w["feature_type"] for w in got.warnings if w["code"] == "UNMAPPED"} == {"FDT", "FAT", "CLOSURE", "BOX_TO_BOX", "DROP"}


def test_class_allowance_replaces_engineering_allowance():
    got = by_key(run(classes=[LengthClass("c50", "DROP", "drop50", Decimal(50))]))
    assert got["price|derived|drop50"].quantity == 2  # 41 and 46 both fit; engineering loops are not added


def test_bulk_fallback_uses_route_plus_its_spare_and_notifies():
    classes = [LengthClass("small", "BOX_TO_BOX", "drop50", Decimal(50)),
               LengthClass("bulk", "BOX_TO_BOX", "b2b12", None, min_spare_m=Decimal(3))]
    got = run(classes=classes)
    line = by_key(got)["price|derived|b2b12"]
    assert line.quantity == Decimal("91.40")  # 88.40 route + 3 spare, not the design's 10 m slack
    assert line.total == Decimal("32012.85")
    assert any(w["code"] == "CABLE_BULK_FALLBACK" for w in got.warnings)


def test_wrong_class_unit_is_not_priced():
    got = run(classes=[LengthClass("wrong", "DROP", "b2b12", Decimal(100))])
    assert sum(w["code"] == "INVALID_CABLE_UNIT" for w in got.warnings) == 2
    assert not any(s.feature_id in ("c2", "c3") for ln in got.lines for s in ln.sources)


def test_asbuilt_prices_installed_length_without_adding_design_allowances():
    actual = rows(cables=[{"id": "c1", "cable_category": "BOX_TO_BOX", "fiber_count": 12,
                           "route_length_m": "80", "installed_length_m": "94.49",
                           "source_asset_id": "a2", "installation_type": "AERIAL"}])
    actual.installed = True
    assert not any(ln.origin == "allowance" for ln in actual.lines())
    line = by_key(run(actual))["price|derived|b2b12"]
    assert line.quantity == Decimal("94.49")
    assert line.total == Decimal("33095.12")  # 94.49 * 350.25, rounded to cents
