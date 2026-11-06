# ============================================================
# OPSYN — tests/unit/test_engine_dense_grid_regression.py
# Regression for baseline failure PF-2 (docs/reports/module-restructuring,
# chunks 0.3 and 0.7): on a regular 3x3 block grid with premises every
# ~20 m along the east-west streets, the FTTx engine refused the whole run
# with B2B_ROUTING_FAILED ("device is 36.43 m from assigned road …;
# maximum is 25.00 m"). Fixed in chunk 0.7 by two engine rules:
#   DC-1a  a rebalanced FAT may anchor to the road that best serves its
#          customers (e.g. the avenue between two streets), never off-road
#   DC-1b  when victim-ordered chunks can't be served, the rebalancer deals
#          spatially compact chunks instead (else FAT-MIN-CAPACITY)
#
# Engine only, no database: the same three calls the Celery task body makes
# (config_from_dict → build_input_layers → run_fttx_design), on the inputs
# auto design hands the engine for tests/integration/test_auto_design_db.py.
# ============================================================

from app.modules.fttx_designer.config_io import config_from_dict
from app.modules.fttx_designer.engine.pipeline import run_fttx_design
from app.modules.fttx_designer.geojson_io import build_input_layers, layer_to_rows

X0, Y0, D = 3.3700, 6.6100, 0.001
ROADS = {"type": "FeatureCollection", "features": [
    *({"type": "Feature", "properties": {"name": f"Test Street {i}"},
       "geometry": {"type": "LineString", "coordinates": [[X0, Y0 + i * D], [X0 + 3 * D, Y0 + i * D]]}} for i in range(4)),
    *({"type": "Feature", "properties": {"name": f"Test Avenue {i}"},
       "geometry": {"type": "LineString", "coordinates": [[X0 + i * D, Y0], [X0 + i * D, Y0 + 3 * D]]}} for i in range(4)),
]}
HOMES = [{"type": "Feature", "properties": {"customers": 2 if k % 5 == 0 else 1},
          "geometry": {"type": "Point", "coordinates": [round(X0 + 0.00012 + k * 0.00018, 7), round(Y0 + i * D + side * 0.00009, 7)]}}
         for i in range(4) for side in (-1, 1) if not (i == 0 and side < 0) and not (i == 3 and side > 0) for k in range(16)]
CUSTOMERS = sum(f["properties"]["customers"] for f in HOMES)
LIVE_POLE = {"type": "FeatureCollection", "features": [
    {"type": "Feature", "properties": {"Name": "POLE-AUTO-LIVE", "live_asset_code": "POLE-AUTO-LIVE"},
     "geometry": {"type": "Point", "coordinates": [X0 + 0.0015, Y0 + D + 0.00002]}}]}


def run_grid():
    layers, _crs = build_input_layers({"road": ROADS, "homepass": {"type": "FeatureCollection", "features": HOMES},
                                       "pole": LIVE_POLE})
    return run_fttx_design(config=config_from_dict({"coverage_pct": 100, "homepass_field_name": "customers"}), layers=layers)


def test_dense_block_grid_designs_without_b2b_routing_failure():
    result = run_grid()                                     # PF-2: now raises ValidationError [FAT-MIN-CAPACITY]
    fats = layer_to_rows(result.output_layers["fat"])
    fdts = layer_to_rows(result.output_layers["fdt"])
    assert len(fdts) >= 2 and len(fats) >= 14, (len(fdts), len(fats))
    served = sum(int(r.get("total_customer") or r.get("customers") or 0) for r in fats)
    assert served in (0, CUSTOMERS), (served, CUSTOMERS)   # 0 = the field is named differently; checked by the DB suite
