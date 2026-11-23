#!/usr/bin/env python3
# ============================================================
# OPSYN — scripts/perf/build_scale_db.py   (chunk 6.5, DC-12)
# Builds a disposable database at the agreed scale: one tenant ("SCALE")
# whose live network holds SCALE_FEATURES map features (default 5,000,000:
# assets, cables and ducts) spread over a Lagos-sized area, so tiles and
# record panels can be measured against DC-12's targets.
#
#   NETWORK_GIS_DB_URL=postgresql+asyncpg://.../opsyn_scale_gis_test \
#   SCALE_FEATURES=5000000 python -m scripts.perf.build_scale_db
#
# Guarded like prepare_network_gis_test_db: the database name must end in
# "_gis_test"; it is dropped and rebuilt. Rows are generated in the database
# (generate_series) in batches; the audit triggers are skipped for the bulk
# load (session_replication_role = replica, as an import would be), then the
# tables are ANALYZEd. Mix (per 1,000 features): 360 poles, 120 FATs, 60
# handholes, 20 manholes, 30 FDTs, 10 closures; 320 cables (drops,
# box-to-box, distribution, feeders); 80 ducts.
# ============================================================

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import time
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

BACKEND = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND))

TENANT = "5ca1e000-0000-4000-8000-000000000001"
USER = "5ca1e000-0000-4000-8000-0000000000a1"
# Lagos: ~44 km x 33 km
LON0, LON1, LAT0, LAT1 = 3.20, 3.60, 6.40, 6.70
ASSETS = [("POLE", 360), ("FAT", 120), ("HANDHOLE", 60), ("MANHOLE", 20), ("FDT", 30), ("CLOSURE", 10)]
CABLES = [("DROP", 160), ("BOX_TO_BOX", 100), ("DISTRIBUTION", 50), ("FEEDER", 10)]
DUCTS = 80
BATCH = 250_000


def _point(n: str) -> str:
    # a deterministic scatter over the extent (golden-ratio sequence): spread evenly, no grid artefacts
    return (f"ST_SetSRID(ST_MakePoint({LON0} + ({LON1 - LON0}) * (({n} * 0.6180339887) % 1), "
            f"{LAT0} + ({LAT1 - LAT0}) * (({n} * 0.7548776662) % 1)), 4326)")


async def _bulk(conn, sql: str, total: int, label: str) -> None:
    done, t0 = 0, time.perf_counter()
    while done < total:
        n = min(BATCH, total - done)
        await conn.execute(text(sql), {"a": done + 1, "b": done + n})
        done += n
        print(f"  {label}: {done:,}/{total:,} ({time.perf_counter() - t0:.0f}s)", flush=True)


async def build(url, features: int) -> dict:
    engine = create_async_engine(url, isolation_level="AUTOCOMMIT")
    stats: dict = {}
    async with engine.connect() as conn:
        await conn.execute(text("SET session_replication_role = replica"))
        await conn.execute(text("""
            INSERT INTO tenants (id, name, slug, plan, is_active, settings)
            VALUES (:t, 'SCALE tenant', 'scale', 'starter', true, '{}') ON CONFLICT (id) DO NOTHING
        """), {"t": TENANT})
        # The measuring user: an administrator of the SCALE tenant. Its password comes from PERF_PASSWORD (never printed)
        from app.core.security import hash_password
        role = (await conn.execute(text("""
            INSERT INTO roles (id, tenant_id, name, level, is_system_role) VALUES (gen_random_uuid(), :t, 'Admin', 5, true)
            RETURNING id
        """), {"t": TENANT})).scalar_one()
        await conn.execute(text("""
            INSERT INTO users (id, tenant_id, username, email, password_hash, role_id, is_active)
            VALUES (:u, :t, 'perf.admin', 'perf@scale.opsyn.ng', :p, :r, true)
        """), {"u": USER, "t": TENANT, "p": hash_password(os.environ["PERF_PASSWORD"]), "r": role})
        per = features / 1000
        t0 = time.perf_counter()
        offset = 0
        for kind, share in ASSETS:
            count = int(per * share)
            await _bulk(conn, f"""
                INSERT INTO net_assets (tenant_id, asset_code, asset_type, name, geom, lifecycle_status, creation_method,
                                        capacity, used_capacity, attributes)
                SELECT '{TENANT}', '{kind}-S' || lpad(g::text, 8, '0'), '{kind}', NULL, {_point(f"(g + {offset})")},
                       'ACTIVE', 'IMPORTED',
                       CASE '{kind}' WHEN 'FAT' THEN 8 WHEN 'FDT' THEN 16 ELSE NULL END,
                       CASE '{kind}' WHEN 'FAT' THEN (g % 9) WHEN 'FDT' THEN (g % 17) ELSE NULL END, '{{}}'::jsonb
                FROM generate_series(CAST(:a AS bigint), CAST(:b AS bigint)) g
            """, count, kind)
            stats[kind] = count
            offset += count
        for cat, share in CABLES:
            count = int(per * share)
            length = {"DROP": 0.0004, "BOX_TO_BOX": 0.0012, "DISTRIBUTION": 0.004, "FEEDER": 0.012}[cat]
            await _bulk(conn, f"""
                INSERT INTO net_cables (tenant_id, asset_code, cable_category, geom, lifecycle_status, creation_method)
                SELECT '{TENANT}', '{cat}-S' || lpad(g::text, 8, '0'), '{cat}',
                       ST_MakeLine(p, ST_Translate(p, {length} * cos(g), {length} * sin(g))), 'ACTIVE', 'IMPORTED'
                FROM generate_series(CAST(:a AS bigint), CAST(:b AS bigint)) g,
                     LATERAL (SELECT {_point(f"(g + {offset})")} AS p) pt
            """, count, cat)
            stats[cat] = count
            offset += count
        count = int(per * DUCTS)
        await _bulk(conn, f"""
            INSERT INTO net_ducts (tenant_id, asset_code, geom, lifecycle_status, creation_method)
            SELECT '{TENANT}', 'DUCT-S' || lpad(g::text, 8, '0'),
                   ST_MakeLine(p, ST_Translate(p, 0.002 * cos(g), 0.002 * sin(g))), 'ACTIVE', 'IMPORTED'
            FROM generate_series(CAST(:a AS bigint), CAST(:b AS bigint)) g,
                 LATERAL (SELECT {_point(f"(g + {offset})")} AS p) pt
        """, count, "DUCT")
        stats["DUCT"] = count
        await conn.execute(text("SET session_replication_role = origin"))
        for t in ("net_assets", "net_cables", "net_ducts"):
            await conn.execute(text(f"ANALYZE {t}"))
        stats["seconds"] = round(time.perf_counter() - t0)
        stats["total"] = sum(v for k, v in stats.items() if k != "seconds")
    await engine.dispose()
    return stats


def main() -> None:
    raw = os.environ["NETWORK_GIS_DB_URL"]
    url = make_url(raw)
    if not (url.database or "").endswith("_gis_test"):
        sys.exit(f"refusing database {url.database!r}: the name must end in '_gis_test'")
    features = int(os.environ.get("SCALE_FEATURES", "5000000"))
    env = {**os.environ, "NETWORK_GIS_DB_URL": raw}
    subprocess.run([sys.executable, "-m", "scripts.prepare_network_gis_test_db"], cwd=BACKEND, env=env, check=True)
    print(asyncio.run(build(url, features)), flush=True)


if __name__ == "__main__":
    main()
