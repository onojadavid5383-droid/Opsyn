#!/usr/bin/env python3
# ============================================================
# OPSYN — scripts/perf/measure_latency.py   (chunk 6.5, DC-12 targets 3)
# Measures, against a running API (PERF_BASE, e.g. http://127.0.0.1:8099/api/v1) on the scale database:
#   - map tiles: p50 / p95 / p99 over a sample of tiles at street zooms (15-18) and wide zooms (12-14), with
#     PERF_CONCURRENCY clients at once; cold (no revision: always rendered) and warm (with the network revision:
#     served from the cache once rendered)
#   - a record's details panel: every request the inspector makes for one device, in parallel, timed until the
#     last one answers; for PERF_PANELS random devices
# Prints one JSON object. Target: tiles p95 < 300 ms; panel < 1 s (DC-12).
# ============================================================

from __future__ import annotations

import asyncio
import json
import math
import os
import random
import statistics
import time

import httpx

BASE = os.environ.get("PERF_BASE", "http://127.0.0.1:8099/api/v1")
CONC = int(os.environ.get("PERF_CONCURRENCY", "16"))
TILES = int(os.environ.get("PERF_TILES", "400"))
PANELS = int(os.environ.get("PERF_PANELS", "200"))
LON0, LON1, LAT0, LAT1 = 3.20, 3.60, 6.40, 6.70
random.seed(65)


def tile_of(lon: float, lat: float, z: int) -> tuple[int, int, int]:
    n = 2 ** z
    x = int((lon + 180) / 360 * n)
    y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    return z, x, y


def sample_tiles(count: int, zooms: list[int]) -> list[tuple[int, int, int]]:
    return [tile_of(random.uniform(LON0, LON1), random.uniform(LAT0, LAT1), random.choice(zooms)) for _ in range(count)]


def pct(values: list[float], p: float) -> float:
    s = sorted(values)
    return round(s[min(len(s) - 1, int(math.ceil(p / 100 * len(s))) - 1)], 1)


def summary(ms: list[float], statuses: list[int]) -> dict:
    """Latency over SERVED answers only (2xx); refusals and failures are counted, not timed."""
    served = [m for m, s in zip(ms, statuses) if 200 <= s < 300]
    if not served:
        return {"n": 0, "statuses": {str(s): statuses.count(s) for s in sorted(set(statuses))}}
    ms = served
    return {"n": len(ms), "p50": pct(ms, 50), "p95": pct(ms, 95), "p99": pct(ms, 99), "max": round(max(ms), 1),
            "mean": round(statistics.fmean(ms), 1), "errors": sum(1 for s in statuses if s >= 500),
            "statuses": {str(s): statuses.count(s) for s in sorted(set(statuses))}}


async def login() -> str:
    async with httpx.AsyncClient(timeout=60) as anon:
        r = await anon.post(f"{BASE}/auth/login", json={"email": "perf@scale.opsyn.ng", "password": os.environ["PERF_PASSWORD"]})
        r.raise_for_status()
        return r.json()["data"]["access_token"]


async def timed_all(client: httpx.AsyncClient, urls: list[str]) -> tuple[list[float], list[int]]:
    sem = asyncio.Semaphore(CONC)
    ms: list[float] = []
    st: list[int] = []

    async def one(u):
        async with sem:
            t0 = time.perf_counter()
            r = await client.get(u)
            if r.status_code == 401:                   # the 15-minute access token ran out: log in again, retry once
                client.headers["Authorization"] = f"Bearer {await login()}"
                t0 = time.perf_counter()
                r = await client.get(u)
            ms.append((time.perf_counter() - t0) * 1000)
            st.append(r.status_code)
    await asyncio.gather(*(one(u) for u in urls))
    return ms, st


async def main() -> dict:
    out: dict = {"concurrency": CONC}
    headers = {"Authorization": f"Bearer {await login()}"}
    async with httpx.AsyncClient(timeout=120, headers=headers, limits=httpx.Limits(max_connections=CONC * 2)) as c:
        rev = (await c.get(f"{BASE}/gis/layers")).json()["data"].get("revision")
        street = sample_tiles(TILES, [15, 16, 17, 18])
        wide = sample_tiles(max(TILES // 4, 20), [12, 13, 14])
        for name, tiles in (("street", street), ("wide", wide)):
            ms, st = await timed_all(c, [f"{BASE}/gis/tiles/network/{z}/{x}/{y}.mvt" for z, x, y in tiles])
            out[f"tiles_{name}_cold"] = summary(ms, st)
            print(json.dumps({f"tiles_{name}_cold": out[f"tiles_{name}_cold"]}), flush=True)
        if rev:
            urls = [f"{BASE}/gis/tiles/network/{z}/{x}/{y}.mvt?rev={rev}" for z, x, y in street]
            await timed_all(c, urls)                                   # render once into the cache
            ms, st = await timed_all(c, urls)
            out["tiles_street_warm"] = summary(ms, st)
            print(json.dumps({"tiles_street_warm": out["tiles_street_warm"]}), flush=True)

        c.headers["Authorization"] = f"Bearer {await login()}"     # a fresh token for the rest
        # the asset register's first page, as the list page asks for it (its own measure)
        t0 = time.perf_counter()
        r = await c.get(f"{BASE}/network/assets", params={"size": 50, "type": "FAT"})
        out["asset_list_page"] = {"ms": round((time.perf_counter() - t0) * 1000, 1), "status": r.status_code}
        print(json.dumps({"asset_list_page": out["asset_list_page"]}), flush=True)
        # the devices to open: a random sample straight from the database
        from sqlalchemy import text
        from sqlalchemy.ext.asyncio import create_async_engine
        eng = create_async_engine(os.environ["SYSTEM_DATABASE_URL"])
        async with eng.connect() as conn:
            ids = [str(i) for i in (await conn.execute(text(
                "SELECT id FROM net_assets TABLESAMPLE SYSTEM (1) WHERE asset_type IN ('FAT', 'FDT') LIMIT :n"),
                {"n": PANELS})).scalars()]
        await eng.dispose()
        panel_ms: list[float] = []
        panel_st: list[int] = []
        sem = asyncio.Semaphore(max(CONC // 4, 1))

        async def panel(aid):
            parts = [f"/network/assets/{aid}", f"/network/assets/{aid}/ports", f"/network/assets/{aid}/capacity",
                     f"/network/assets/{aid}/claims", f"/network/assets/{aid}/splices", f"/network/assets/{aid}/timeline",
                     f"/network/history/{aid}", f"/network/assets/{aid}/utilisation"]
            async with sem:
                t0 = time.perf_counter()
                rs = await asyncio.gather(*(c.get(BASE + p) for p in parts))
                panel_ms.append((time.perf_counter() - t0) * 1000)
                panel_st.extend(r.status_code for r in rs)
        await asyncio.gather(*(panel(a) for a in ids[:PANELS]))
        out["panel"] = summary(panel_ms, panel_st)
        print(json.dumps({"panel": out["panel"]}), flush=True)
    return out


if __name__ == "__main__":
    print(json.dumps(asyncio.run(main()), indent=2))
