# ============================================================
# OPSYN — tests/unit/test_adapter_b2b_length_exception.py
# Decision DC-15 (docs/reports/module-restructuring/chunk-0.8.md): the FTTx
# engine keeps an over-length box-to-box hop as a documented, costed
# exception (length_exception=True + limit/excess/cost) that needs
# engineering sign-off. The adapter must carry those fields onto the cable
# -- it used to drop them, so OpSyn validation saw a plain over-length cable
# and blocked the design before any sign-off could happen (PF-3).
# ============================================================

from app.modules.design.adapters import adapt_engine_output


def b2b(name, *, exception=None):
    props = {"name": name, "start_device": "FAT-01A-01", "end_device": "FAT-01A-02", "fdt_id": "FDT-01",
             "cable_type": "12F", "cable_arch": "PCC"}
    if exception is not None:
        props.update(exception)
    return {"type": "Feature", "properties": props,
            "geometry": {"type": "LineString", "coordinates": [[3.40, 6.40], [3.4027, 6.40]]}}


def adapt(*features):
    out = adapt_engine_output({"b2b": {"type": "FeatureCollection", "features": list(features)}},
                              fdt_capacity=64, fat_ports=8, pon_architecture="single_pon", cascade="pcc")
    return {c.asset_code: c.attributes for c in out.cables}


def test_documented_exception_is_carried_onto_the_cable():
    attrs = adapt(b2b("B2B-X", exception={"length_exception": True, "length_limit_m": 250.0,
                                          "length_excess_m": 39.6863, "exception_cost_estimate": 2579.61}))["B2B-X"]
    assert attrs["length_exception"] is True
    assert attrs["length_limit_m"] == 250.0 and attrs["length_excess_m"] == 39.69
    assert attrs["exception_cost_estimate"] == 2579.61
    assert attrs["cable_arch"] == "PCC" and attrs["fdt_code"] == "FDT-01"      # existing attributes unchanged


def test_a_hop_within_its_limit_carries_no_exception_fields():
    attrs = adapt(b2b("B2B-OK", exception={"length_exception": False, "length_limit_m": 0.0,
                                           "length_excess_m": 0.0, "exception_cost_estimate": 0.0}),
                  b2b("B2B-PLAIN"))
    for code in ("B2B-OK", "B2B-PLAIN"):
        assert not {"length_exception", "length_limit_m", "length_excess_m", "exception_cost_estimate"} & set(attrs[code])
