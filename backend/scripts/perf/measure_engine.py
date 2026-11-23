#!/usr/bin/env python3
# ============================================================
# OPSYN — scripts/perf/measure_engine.py   (chunk 6.5, DC-12 targets 1 and 4)
# Runs the FTTx engine itself (the code the Celery task runs) on synthetic
# survey inputs of a given size, and reports wall time and peak memory:
#
#   python -m scripts.perf.measure_engine 10000 25000 50000 100000
#
# Each size is a separate process (so peak memory is that run's). Inputs:
# a street grid (80 m blocks) sized to the premises, and buildings along both
# sides of every street, 12 m apart, each carrying `customers` premises, and a pole every 40 m (aerial),
# (PERF_PER_BUILDING, default 4) -- so N homepasses are N / 4 building
# features. PERF_PER_BUILDING=1 gives one feature per homepass (worst case).
# A run is stopped after PERF_ENGINE_CAP seconds (default 3600) and reported
# as not finished. Prints one JSON line per size.
# ============================================================

from __future__ import annotations

import json
import math
import multiprocessing as mp
import os
import resource
import sys
import time

LON0, LAT0 = 3.3500, 6.5000
M_LAT = 1 / 110_574.0
M_LON = 1 / (111_320.0 * math.cos(math.radians(LAT0)))
BLOCK_M, SPACING_M, SETBACK_M = 80.0, 12.0, 8.0


def inputs(homepasses: int, per_building: int) -> dict:
    buildings = math.ceil(homepasses / per_building)
    per_street_m = 2 / SPACING_M                     # buildings per metre of street (both sides)
    # a square grid of n streets each way, side L: 2 * n * L of street, with L = (n - 1) * BLOCK
    n = 2                                             # buildings line the east-west streets: size the grid for them
    while n * (n - 1) * BLOCK_M * per_street_m < buildings:
        n += 1
    side = (n - 1) * BLOCK_M
    roads, homes = [], []
    for i in range(n):
        o = i * BLOCK_M
        roads.append([[LON0, LAT0 + o * M_LAT], [LON0 + side * M_LON, LAT0 + o * M_LAT]])     # east-west
        roads.append([[LON0 + o * M_LON, LAT0], [LON0 + o * M_LON, LAT0 + side * M_LAT]])     # north-south
    left = homepasses
    for i in range(n):
        o = i * BLOCK_M
        d = SPACING_M / 2
        while d < side and left > 0:
            for s in (-1, 1):
                if left <= 0:
                    break
                c = min(per_building, left)
                homes.append(([LON0 + d * M_LON, LAT0 + (o + s * SETBACK_M) * M_LAT], c))
                left -= c
            d += SPACING_M
        if left <= 0:
            break
    poles = []                                         # aerial: a pole every 40 m along every street
    for i in range(n):
        o, d = i * BLOCK_M, 0.0
        while d <= side:
            poles.append([LON0 + d * M_LON, LAT0 + o * M_LAT])
            if i:                                      # the north-south street (avoid doubling the corner)
                poles.append([LON0 + o * M_LON, LAT0 + d * M_LAT])
            d += 40.0
    fc = lambda feats: {"type": "FeatureCollection", "features": feats}  # noqa: E731
    return {
        "road": fc([{"type": "Feature", "properties": {"name": f"S{i}"}, "geometry": {"type": "LineString", "coordinates": c}}
                    for i, c in enumerate(roads)]),
        "homepass": fc([{"type": "Feature", "properties": {"customers": c}, "geometry": {"type": "Point", "coordinates": p}}
                        for p, c in homes]),
        "pole": fc([{"type": "Feature", "properties": {"Name": f"P{i}"}, "geometry": {"type": "Point", "coordinates": c}}
                    for i, c in enumerate(poles)]),
        "_stats": {"poles": len(poles), "streets": len(roads), "street_km": round(2 * n * side / 1000, 1), "buildings": len(homes),
                   "homepasses": sum(c for _, c in homes)},
    }


def _one(size: int, per_building: int, q) -> None:
    from app.modules.design.auto_design import run_config
    from app.modules.fttx_designer.config_io import config_from_dict
    from app.modules.fttx_designer.engine.pipeline import run_fttx_design
    from app.modules.fttx_designer.geojson_io import build_input_layers
    data = inputs(size, per_building)
    stats = data.pop("_stats")
    t0 = time.perf_counter()
    layers, _crs = build_input_layers(data)
    t1 = time.perf_counter()
    result = run_fttx_design(config=config_from_dict(run_config({"coverage_pct": 100})), layers=layers)
    t2 = time.perf_counter()
    out = {k: (v.featureCount() if hasattr(v, "featureCount") else None) for k, v in result.output_layers.items()}
    q.put({**stats, "load_s": round(t1 - t0, 1), "engine_s": round(t2 - t1, 1),
           "peak_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024),
           "outputs": {k: v for k, v in out.items() if v is not None}})


def main() -> None:
    per_building = int(os.environ.get("PERF_PER_BUILDING", "4"))
    cap = int(os.environ.get("PERF_ENGINE_CAP", "3600"))
    for size in [int(a) for a in sys.argv[1:]] or [10000]:
        q = mp.Queue()
        p = mp.Process(target=_one, args=(size, per_building, q))
        t0 = time.perf_counter()
        p.start()
        p.join(cap)
        if p.is_alive():
            p.terminate()
            p.join()
            print(json.dumps({"homepasses": size, "per_building": per_building, "finished": False,
                              "stopped_after_s": cap}), flush=True)
            continue
        res = q.get() if not q.empty() else {"error": f"exit code {p.exitcode}"}
        print(json.dumps({"homepasses_asked": size, "per_building": per_building, "finished": "error" not in res,
                          "wall_s": round(time.perf_counter() - t0, 1), **res}), flush=True)


if __name__ == "__main__":
    main()
