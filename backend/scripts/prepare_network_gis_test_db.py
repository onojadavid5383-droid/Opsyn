#!/usr/bin/env python3
# ============================================================
# OPSYN — scripts/prepare_network_gis_test_db.py
# Builds the database the network-GIS *_db.py suites run against
# (NETWORK_GIS_DB_URL), from nothing, the way those suites expect it:
#
#   1. (re)create the database, with PostGIS (the image pre-installs it
#      only in its default database; migration 0032 needs it before 0067
#      creates it)
#   2. alembic upgrade 0086
#   3. scripts/seed.py           dev tenant, roles, permissions, users
#   4. tests/integration/network_gis_seed.sql
#                                uploaded olts/cabinets/splitter_boxes,
#                                loaded BEFORE 0087 so the migration's
#                                backfill is what mirrors them
#   5. alembic upgrade head
#
# The suites then run inside rolled-back transactions and provision what
# else they need (tests/integration/gis_harness.py).
#
# Guarded: only ENVIRONMENT testing/development, and only a database whose
# name ends in "_gis_test" -- it is dropped and recreated on every run.
#
# Usage (inside the tests container, see docker-compose.test.yml):
#   NETWORK_GIS_DB_URL=postgresql+asyncpg://…/opsyn_gis_test python -m scripts.prepare_network_gis_test_db
# ============================================================

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

BACKEND = Path(__file__).resolve().parent.parent
GIS_SEED = BACKEND / "tests" / "integration" / "network_gis_seed.sql"
SEED_TENANT = "00000000-0000-0000-0000-000000000001"      # scripts/seed.py DEV_TENANT_ID
BEFORE_BACKFILL = "0086"                                   # 0087 mirrors the uploaded assets
ALEMBIC = str(Path(sys.executable).with_name("alembic"))   # the CLI beside this interpreter (no python -m alembic)


def _refuse(msg: str) -> None:
    sys.exit(f"prepare_network_gis_test_db: {msg}")


def _run(env: dict[str, str], *cmd: str) -> None:
    print("  $", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=BACKEND, env=env, check=True)


async def _recreate(url) -> None:
    admin = create_async_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    async with admin.connect() as conn:
        await conn.exec_driver_sql(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)')
        await conn.exec_driver_sql(f'CREATE DATABASE "{url.database}"')
    await admin.dispose()
    db = create_async_engine(url, isolation_level="AUTOCOMMIT")
    async with db.connect() as conn:
        await conn.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS postgis")
    await db.dispose()


async def _load_gis_seed(url) -> None:
    sql = GIS_SEED.read_text(encoding="utf-8").replace(":'t'", f"'{SEED_TENANT}'")
    db = create_async_engine(url)
    async with db.begin() as conn:
        raw = await conn.get_raw_connection()
        await raw.driver_connection.execute(sql)            # several statements, no parameters
    await db.dispose()


def main() -> None:
    raw_url = os.environ.get("NETWORK_GIS_DB_URL")
    if not raw_url:
        _refuse("NETWORK_GIS_DB_URL is not set")
    if os.environ.get("ENVIRONMENT") not in ("testing", "development"):
        _refuse(f"ENVIRONMENT={os.environ.get('ENVIRONMENT')!r}; only testing or development")
    url = make_url(raw_url)
    if not (url.database or "").endswith("_gis_test"):
        _refuse(f"refusing database {url.database!r}: the name must end in '_gis_test' (it is dropped and recreated)")

    print(f"Preparing network-GIS test database {url.database!r} on {url.host}", flush=True)
    asyncio.run(_recreate(url))
    env = {**os.environ, "DATABASE_URL": raw_url, "SYSTEM_DATABASE_URL": raw_url}
    _run(env, ALEMBIC, "upgrade", BEFORE_BACKFILL)
    # seed.py prints the published dev credentials; keep them out of CI logs unless it fails
    seeded = subprocess.run([sys.executable, "-m", "scripts.seed"], cwd=BACKEND, env=env, capture_output=True, text=True)
    if seeded.returncode:
        print(seeded.stdout, seeded.stderr, sep="\n")
        _refuse("scripts.seed failed")
    print("  scripts.seed done", flush=True)
    asyncio.run(_load_gis_seed(url))
    print("  network_gis_seed.sql loaded", flush=True)
    _run(env, ALEMBIC, "upgrade", "head")
    print("Network-GIS test database ready", flush=True)


if __name__ == "__main__":
    main()
