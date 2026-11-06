# ============================================================
# OPSYN — tests/unit/test_catalogue_rules.py
# Chunk 2.3, pure: catalogue rules (app/modules/catalogue/rules.py).
#   - mapping: the most specific matching rule wins, then priority, then age
#   - length classes (DC-23): smallest class that fits the engineering
#     length (+ min spare); never split; beyond the largest -> bulk or none;
#     exact-fibre classes before any-fibre classes; none configured -> none
#   - templates (DC-21): linked = items x feature count; unlinked = x 1
# ============================================================

from decimal import Decimal

from app.modules.catalogue.rules import (
    LengthClass, Mapping, TemplateItem, classify_length, expand_template, resolve_mapping,
)

M = [
    Mapping("any-fat", "asset", "FAT", "p-fat-generic", order=1),
    Mapping("fat-1-8", "asset", "FAT", "p-fat-8", attribute_match={"splitter_ratio": "1:8"}, order=2),
    Mapping("fat-1-9", "asset", "FAT", "p-fat-9", attribute_match={"splitter_ratio": "1:9"}, order=3),
    Mapping("b2b-any", "cable", "BOX_TO_BOX", "p-b2b", order=4),
    Mapping("b2b-12", "cable", "BOX_TO_BOX", "p-b2b-12", fiber_count=12, order=5),
    Mapping("b2b-12-hi", "cable", "BOX_TO_BOX", "p-b2b-12-alt", fiber_count=12, priority=5, order=6),
]


def test_the_most_specific_mapping_wins():
    assert resolve_mapping("asset", "FAT", None, {"splitter_ratio": "1:8"}, M).id == "fat-1-8"
    assert resolve_mapping("asset", "FAT", None, {"splitter_ratio": "1:16"}, M).id == "any-fat"   # falls back
    assert resolve_mapping("asset", "FAT", None, None, M).id == "any-fat"
    assert resolve_mapping("cable", "BOX_TO_BOX", 24, {}, M).id == "b2b-any"
    assert resolve_mapping("cable", "BOX_TO_BOX", 12, {}, M).id == "b2b-12-hi"                   # same specificity: priority
    assert resolve_mapping("asset", "FDT", None, {}, M) is None                                   # unmapped
    assert resolve_mapping("cable", "FAT", None, {}, M) is None                                   # kind must match too


def test_equal_rules_break_ties_by_age():
    a = Mapping("old", "asset", "POLE", "p1", order=1)
    b = Mapping("new", "asset", "POLE", "p2", order=2)
    assert resolve_mapping("asset", "POLE", None, {}, [b, a]).id == "old"


C = [LengthClass(f"drop-{m}", "DROP", f"p-drop-{m}", Decimal(m)) for m in (50, 100, 150)] + [
    LengthClass("b2b-50", "BOX_TO_BOX", "p-50", Decimal(50), min_spare_m=Decimal(3)),
    LengthClass("b2b-100", "BOX_TO_BOX", "p-100", Decimal(100), min_spare_m=Decimal(3)),
    LengthClass("b2b-bulk", "BOX_TO_BOX", "p-bulk", None),
    LengthClass("b2b-24-80", "BOX_TO_BOX", "p-24-80", Decimal(80), fiber_count=24),
]


def test_the_smallest_class_that_fits_the_engineering_length():
    got = classify_length("DROP", None, Decimal("40.0"), C)
    assert got.length_class.id == "drop-50" and not got.bulk and "40.0 m -> 50 m class" in got.reason
    assert classify_length("DROP", None, Decimal("50.00"), C).length_class.id == "drop-50"         # exactly fits
    assert classify_length("DROP", None, Decimal("50.01"), C).length_class.id == "drop-100"


def test_min_spare_counts():
    assert classify_length("BOX_TO_BOX", 12, Decimal(47), C).length_class.id == "b2b-50"           # 47 + 3 = 50
    assert classify_length("BOX_TO_BOX", 12, Decimal("47.5"), C).length_class.id == "b2b-100"      # 50.5 > 50


def test_never_split_beyond_the_largest_class():
    got = classify_length("BOX_TO_BOX", 12, Decimal(240), C)
    assert got.length_class.id == "b2b-bulk" and got.bulk and "bulk cable per metre" in got.reason
    none = classify_length("DROP", None, Decimal(180), C)                                          # no bulk drop class
    assert none.length_class is None and not none.bulk and "no bulk product" in none.reason


def test_exact_fibre_classes_take_precedence_and_nothing_configured_means_nothing():
    assert classify_length("BOX_TO_BOX", 24, Decimal(70), C).length_class.id == "b2b-24-80"
    assert classify_length("BOX_TO_BOX", 24, Decimal(90), C).length_class is None                 # only the 24F pool counts
    assert classify_length("FEEDER", 48, Decimal(10), C).reason == "no length classes for this cable"
    assert classify_length("DROP", None, Decimal(10), []).length_class is None                     # DC-23: empty by default


def test_templates_bring_every_item_times_the_feature_count():
    items = [TemplateItem("pole", Decimal(1)), TemplateItem("clamp", Decimal(2)), TemplateItem("tape-m", Decimal("1.5"))]
    assert expand_template(items, 5) == [("pole", 5), ("clamp", 10), ("tape-m", Decimal("7.5"))]
    assert expand_template(items, None) == [("pole", 1), ("clamp", 2), ("tape-m", Decimal("1.5"))]   # not linked
    assert expand_template(items, 0) == [("pole", 0), ("clamp", 0), ("tape-m", 0)]
