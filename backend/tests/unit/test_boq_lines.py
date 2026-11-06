# ============================================================
# OPSYN — tests/unit/test_boq_lines.py
# Chunk 2.1, pure: the shared BOQ rules (boq_lines.aggregate).
#   - lines carry their features; counts and lengths are exact Decimals
#   - the result does not depend on row order (deterministic keys, sorted
#     sources, the same content hash)
#   - the drawer/payload shape (as_quantity) keeps its old form
# ============================================================

import random
from decimal import Decimal

from app.modules.design.boq_lines import aggregate, content_hash


def asset(i, t, existing=False):
    return {"id": f"a{i}", "lineage_id": f"L-a{i}", "asset_type": t, "attributes": {"existing": True} if existing else {}}


def cable(i, cat, length, fibres=None):
    return {"id": f"c{i}", "lineage_id": f"L-c{i}", "cable_category": cat, "fiber_count": fibres, "length_m": length}


ASSETS = [asset(1, "FDT"), asset(2, "FAT"), asset(3, "FAT"), asset(4, "POLE"), asset(5, "POLE", existing=True)]
# 0.1 + 0.2 is not 0.3 in floats; in the BOQ it must be
CABLES = [cable(1, "BOX_TO_BOX", "0.10", 12), cable(2, "BOX_TO_BOX", "0.20", 12), cable(3, "DROP", 41.37),
          cable(4, "BOX_TO_BOX", None, 24)]
REFS = [{"asset_id": "live1", "lineage_id": "L-live1", "asset_type": "POLE", "change_kind": "REUSE"},
        {"asset_id": "live2", "lineage_id": "L-live2", "asset_type": "MANHOLE", "change_kind": "RETIRE"}]


def test_lines_with_their_features_and_exact_quantities():
    lines = {ln.key: ln for ln in aggregate(ASSETS, CABLES, REFS)}
    assert set(lines) == {"asset|FDT", "asset|FAT", "asset|POLE", "asset|POLE|surveyed", "cable|BOX_TO_BOX|12",
                          "cable|BOX_TO_BOX|24", "cable|DROP|", "ref|REUSE|POLE", "ref|RETIRE|MANHOLE"}
    b2b = lines["cable|BOX_TO_BOX|12"]
    assert b2b.quantity == Decimal("0.30") and b2b.pieces == 2 and b2b.rule == "route_length"
    assert [(s.feature_id, s.lineage_id, s.quantity) for s in b2b.sources] == [
        ("c1", "L-c1", Decimal("0.10")), ("c2", "L-c2", Decimal("0.20"))]
    assert lines["cable|BOX_TO_BOX|24"].quantity == 0                         # a cable without a length counts 0 m, not an error
    assert lines["asset|FAT"].quantity == 2 and [s.feature_id for s in lines["asset|FAT"].sources] == ["a2", "a3"]
    assert lines["asset|POLE|surveyed"].purchase is False and lines["asset|POLE"].purchase is True
    retire = lines["ref|RETIRE|MANHOLE"]
    assert (retire.group, retire.purchase, retire.sources[0].kind) == ("To be retired", False, "live_asset")


def test_row_order_does_not_matter():
    base = aggregate(ASSETS, CABLES, REFS)
    for seed in range(5):
        rnd = random.Random(seed)
        a, c, r = ASSETS[:], CABLES[:], REFS[:]
        rnd.shuffle(a), rnd.shuffle(c), rnd.shuffle(r)
        again = aggregate(a, c, r)
        assert [ln.key for ln in again] == [ln.key for ln in base]
        assert content_hash(again) == content_hash(base)


def test_a_changed_feature_changes_the_hash():
    other = CABLES[:-1] + [cable(4, "BOX_TO_BOX", "1.00", 24)]
    assert content_hash(aggregate(ASSETS, other, REFS)) != content_hash(aggregate(ASSETS, CABLES, REFS))


def test_the_drawer_shape_is_unchanged():
    q = {ln.key: ln.as_quantity() for ln in aggregate(ASSETS, CABLES, REFS)}
    cab = q["cable|BOX_TO_BOX|12"]
    assert set(cab) == {"group", "item", "code", "unit", "purchase", "quantity", "pieces", "fiber_count"}
    assert (cab["group"], cab["code"], cab["unit"], cab["purchase"], cab["pieces"], cab["fiber_count"]) == (
        "Cable", "BOX_TO_BOX", "m", True, 2, 12)
    assert cab["quantity"] == 0.3 and isinstance(cab["quantity"], float) and cab["item"].endswith(", 12 fibres")
    fat = q["asset|FAT"]
    assert set(fat) == {"group", "item", "code", "unit", "purchase", "quantity"}
    assert (fat["group"], fat["code"], fat["unit"], fat["purchase"], fat["quantity"]) == ("Devices", "FAT", "each", True, 2)
    assert isinstance(fat["quantity"], int)


# ── Allowances (chunk 2.2) ───────────────────────────────────

def test_allowances_by_hand():
    from app.modules.design.boq_lines import parse_allowances
    allow = parse_allowances({"slack_per_end_m": {"FAT": 10, "CLOSURE": "20"}, "drop_service_loop_m": 5,
                              "aerial_sag_pct": 2.5})
    assert allow.as_json() == {"slack_per_end_m": {"CLOSURE": "20.00", "FAT": "10.00"}, "drop_service_loop_m": "5.00",
                               "aerial_sag_pct": "2.50"}
    assets = [asset(1, "FAT"), asset(2, "FAT")]
    cables = [
        {**cable(1, "BOX_TO_BOX", "100.00", 12), "source_asset_id": "a1", "dest_asset_id": "a2",
         "installation_type": "AERIAL"},                                    # two FAT ends: 2 x 10; sag 2.5 % of 100
        {**cable(2, "BOX_TO_BOX", "40.00", 12), "source_asset_id": "live9", "dest_asset_id": "a1",
         "installation_type": "UNDERGROUND"},                               # live closure end 20 + FAT end 10; no sag
        {**cable(3, "DROP", "33.33"), "source_asset_id": "a2", "dest_asset_id": None,
         "installation_type": "AERIAL"},                                    # loop 5, sag 0.83; no end slack on a drop
    ]
    lines = {ln.key: ln for ln in aggregate(assets, cables, [], allow, end_types={"live9": "CLOSURE"})}
    fat = lines["allow|slack_per_end:FAT|BOX_TO_BOX|12"]
    assert fat.quantity == 30 and [(s.feature_id, s.quantity) for s in fat.sources] == [("c1", 20), ("c2", 10)]
    assert lines["allow|slack_per_end:CLOSURE|BOX_TO_BOX|12"].quantity == 20
    assert lines["allow|aerial_sag|BOX_TO_BOX|12"].quantity == Decimal("2.50")             # only the aerial one
    assert lines["allow|drop_service_loop|DROP|"].quantity == 5
    assert lines["allow|aerial_sag|DROP|"].quantity == Decimal("0.83")                     # 2.5 % of 33.33, half-up
    assert "allow|slack_per_end:FAT|DROP|" not in lines
    assert lines["cable|BOX_TO_BOX|12"].quantity == Decimal("140.00")                      # the route line is untouched
    assert all(ln.origin == "allowance" for k, ln in lines.items() if k.startswith("allow|"))


def test_no_allowance_rules_means_no_allowance_lines():
    from app.modules.design.boq_lines import parse_allowances
    assert parse_allowances({}).as_json() == {} and parse_allowances(None).as_json() == {}
    zero = parse_allowances({"slack_per_end_m": {"FAT": 0}, "aerial_sag_pct": 0})
    assert zero.as_json() == {}
    lines = aggregate(ASSETS, [{**c, "installation_type": "AERIAL", "source_asset_id": "a2", "dest_asset_id": "a3"}
                               for c in CABLES], REFS, zero)
    assert not [ln for ln in lines if ln.origin == "allowance"]
