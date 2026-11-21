# ============================================================
# OPSYN — tests/integration/test_boq_backfill_migration_db.py
# Chunk 2.1: migration 0115's backfill, rehearsed for real. A scratch
# database ("opsyn_boqfill_gis_test", same server as NETWORK_GIS_DB_URL) is
# built to head by scripts/prepare_network_gis_test_db and given BOQ approval
# requests exactly as the 0114 code wrote them (only a JSON payload, no
# baseline), then taken back to 0114. `alembic upgrade 0115` must then:
#   - give every BOQ request a baseline (origin backfill, status mapped, bound
#     to the request's design version) with one line per payload quantity,
#     equal in item, group, unit, purchase and exact quantity
#   - survive downgrade -> upgrade (re-backfills the same)
# The migration's own verification block refuses a mismatch; this test checks
# the result independently. Slow (it builds a database): ~1 minute.
# ============================================================

import asyncio
import os
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.approval import service as approval
from app.modules.design import boq_service, operations, service, versions
from scripts import seed_fttx_reference as ref

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set")
BACKEND = Path(__file__).resolve().parents[2]
ALEMBIC = str(Path(sys.executable).with_name("alembic"))
T = ref.TENANT_A


def scratch_url() -> str:
    return make_url(DB_URL).set(database="opsyn_boqfill_gis_test").render_as_string(hide_password=False)


def env() -> dict[str, str]:
    url = scratch_url()
    return {**os.environ, "NETWORK_GIS_DB_URL": url, "DATABASE_URL": url, "SYSTEM_DATABASE_URL": url}


def alembic(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([ALEMBIC, *args], cwd=BACKEND, env=env(), capture_output=True, text=True)


async def make_0114_boq_requests() -> list[dict]:
    """Two BOQ requests on an approved version, written as the 0114 code wrote them: payload only, no baseline.
    (Made with today's code on a head schema, before the downgrade: today's code can't run on an old schema.)"""
    engine = create_async_engine(scratch_url())
    made = []
    async with engine.begin() as conn:
        db = AsyncSession(bind=conn, expire_on_commit=False)
        fx = await ref.build(db)
        eng, admin = fx.people["engineer"], fx.people["admin"]
        did = await ref.new_design(db, eng, "REF backfill rehearsal")
        load = lambda: service.load_design(db, T, str(did))  # noqa: E731

        async def op(**b):
            return (await operations.apply_operation(db, T, eng, await load(), b))["operation"]
        y = ref.Y0 + ref.D + 0.00004
        fdt = (await op(op="ADD_ASSET", asset_type="FDT", lng=ref.X0 + 0.0003, lat=y))["asset_id"]
        fat = (await op(op="ADD_ASSET", asset_type="FAT", lng=ref.X0 + 0.0009, lat=y))["asset_id"]
        await op(op="DRAW_CABLE", cable_category="BOX_TO_BOX", fiber_count=12, **{"from": {"asset_id": fdt}, "to": {"asset_id": fat}})
        await op(op="REUSE_ASSET", asset_id=str(fx.pole))
        r = await approval.submit_design(db, T, eng, await load(), None)
        for _ in range(2):
            await approval.decide(db, T, admin, r["id"], "APPROVE", None)
        d = await load()
        q = await boq_service.quantities(db, T, d.id)
        v = await versions.current(db, d)
        for rev, final in ((1, "REJECTED"), (2, "APPROVED")):
            req = await approval._create(db, T, eng, d, "BOQ", d.current_version_id, rev, None,
                                         {"version_no": v.version_no, "quantities": q, "streets": [], "notes": [],
                                          "frozen_at": "2026-11-01T00:00:00+00:00"}, approval.BOQ_STEPS)
            await db.execute(text("UPDATE approval_requests SET status = :s, decided_at = now() WHERE id = :r"),
                             {"s": final, "r": req.id})
            made.append({"id": req.id, "version": d.current_version_id, "status": final, "quantities": q})
        await db.close()
    await engine.dispose()
    return made


async def baselines() -> dict:
    engine = create_async_engine(scratch_url())
    out = {}
    async with engine.connect() as conn:
        for b in (await conn.execute(text("""
            SELECT id, approval_request_id, design_version_id, boq_status, origin, rule_version FROM project_boq
            WHERE approval_request_id IS NOT NULL
        """))).all():
            items = (await conn.execute(text("""
                SELECT item_name, item_code, group_name, unit, purchase, quantity, origin, rule, line_key,
                       (SELECT count(*) FROM boq_item_sources s WHERE s.boq_item_id = i.id) AS sources
                FROM boq_items i WHERE boq_id = :b
            """), {"b": b.id})).all()
            out[b.approval_request_id] = (b, items)
    await engine.dispose()
    return out


async def count_baselines() -> int:
    engine = create_async_engine(scratch_url())
    async with engine.connect() as conn:
        n = (await conn.execute(text("SELECT count(*) FROM project_boq"))).scalar_one()
    await engine.dispose()
    return n


@pytest.fixture(scope="module")
def rehearsal():
    prep = subprocess.run([sys.executable, "-m", "scripts.prepare_network_gis_test_db"], cwd=BACKEND, env=env(),
                          capture_output=True, text=True)
    assert prep.returncode == 0, prep.stdout[-3000:] + prep.stderr[-3000:]
    # The data is made at head with today's code (payload-only BOQ requests, no baseline: what 0114 code wrote),
    # then the database goes back to 0114, which keeps the requests and drops the baseline structures
    made = asyncio.run(make_0114_boq_requests())
    down = alembic("downgrade", "0114")
    assert down.returncode == 0, down.stderr[-3000:]
    up = alembic("upgrade", "0115")
    yield made, up
    async def drop():
        admin = create_async_engine(make_url(DB_URL).set(database="postgres"), isolation_level="AUTOCOMMIT")
        async with admin.connect() as conn:
            await conn.execute(text("DROP DATABASE IF EXISTS opsyn_boqfill_gis_test WITH (FORCE)"))
        await admin.dispose()
    asyncio.run(drop())


def test_upgrade_backfills_every_boq_request_and_verifies(rehearsal):
    made, up = rehearsal
    assert up.returncode == 0, up.stderr[-3000:]
    got = asyncio.run(baselines())
    assert set(got) == {m["id"] for m in made}
    for m in made:
        b, items = got[m["id"]]
        assert (b.origin, b.boq_status, b.design_version_id) == ("backfill", m["status"].lower(), m["version"])
        assert b.rule_version == "payload/backfill"
        want = sorted((q["item"], q["code"], q["group"], q["unit"], q.get("purchase", True), Decimal(str(q["quantity"])))
                      for q in m["quantities"])
        have = sorted((i.item_name, i.item_code, i.group_name, i.unit, i.purchase, i.quantity) for i in items)
        assert have == want
        assert all(i.origin == "derived" and i.rule == "backfill:payload" and i.sources == 0 for i in items)
        assert any(i.purchase is False for i in items)                            # the reused pole kept "not bought"


def test_downgrade_and_upgrade_again_backfills_the_same(rehearsal):
    made, _ = rehearsal
    first = {k: sorted((i.line_key, i.quantity) for i in v[1]) for k, v in asyncio.run(baselines()).items()}
    assert alembic("downgrade", "0114").returncode == 0
    assert asyncio.run(count_baselines()) == 0                                     # 0114 has no baselines
    up = alembic("upgrade", "0115")
    assert up.returncode == 0, up.stderr[-3000:]
    again = {k: sorted((i.line_key, i.quantity) for i in v[1]) for k, v in asyncio.run(baselines()).items()}
    assert again == first and len(again) == len(made)


def test_0119_numbers_the_backfilled_boqs_by_the_chain_rule(rehearsal):
    """Chunk 2.6: upgrading on to head numbers existing BOQs exactly as submission would have: the rejected first
    one and the approved second one were both submitted before anything was approved, so both are masters."""
    made, _ = rehearsal
    up = alembic("upgrade", "head")
    assert up.returncode == 0, up.stderr[-3000:]

    async def numbers():
        engine = create_async_engine(scratch_url())
        async with engine.connect() as conn:
            rows = (await conn.execute(text("""
                SELECT b.approval_request_id, b.boq_number, b.role, b.sequence, b.parent_boq_id, b.released_at IS NOT NULL AS released
                FROM project_boq b WHERE b.approval_request_id IS NOT NULL ORDER BY b.sequence
            """))).all()
        await engine.dispose()
        return rows
    rows = asyncio.run(numbers())
    by_request = {r.approval_request_id: r for r in rows}
    first, second = by_request[made[0]["id"]], by_request[made[1]["id"]]
    assert (first.boq_number, first.role, first.sequence, first.released) == ("PRJ-0A000000-MBOQ-0001", "master", 1, False)
    assert (second.boq_number, second.role, second.sequence, second.released) == ("PRJ-0A000000-MBOQ-0002", "master", 2, True)
    assert first.parent_boq_id is None and second.parent_boq_id is None


def test_0121_turns_an_existing_deployment_into_a_numbered_package(rehearsal):
    """Chunk 3.1: a deployment started before 0121 (no package fields) becomes package {project}-PKG-0001 on upgrade,
    linked to the approved baseline of the version it released, with that baseline's fingerprint; and back down again."""
    made, _ = rehearsal
    approved = made[1]
    assert alembic("upgrade", "head").returncode == 0
    assert alembic("downgrade", "0120").returncode == 0

    async def start_old_deployment():
        engine = create_async_engine(scratch_url())
        async with engine.begin() as conn:
            r = (await conn.execute(text("SELECT design_id, tenant_id FROM approval_requests WHERE id = :r"),
                                    {"r": approved["id"]})).one()
            await conn.execute(text("""
                INSERT INTO deployments (tenant_id, design_id, version_id, note) VALUES (:t, :d, :v, 'started before 0121')
            """), {"t": r.tenant_id, "d": r.design_id, "v": approved["version"]})
        await engine.dispose()
    asyncio.run(start_old_deployment())
    up = alembic("upgrade", "head")
    assert up.returncode == 0, up.stderr[-3000:]

    async def package():
        engine = create_async_engine(scratch_url())
        async with engine.connect() as conn:
            row = (await conn.execute(text("""
                SELECT d.package_number, d.package_seq, d.boq_content_hash, b.approval_request_id, b.content_hash
                FROM deployments d LEFT JOIN project_boq b ON b.id = d.boq_id WHERE d.note = 'started before 0121'
            """))).one()
        await engine.dispose()
        return row
    row = asyncio.run(package())
    assert (row.package_number, row.package_seq) == ("PRJ-0A000000-PKG-0001", 1)
    assert row.approval_request_id == approved["id"] and row.boq_content_hash == row.content_hash
    assert alembic("downgrade", "0120").returncode == 0 and alembic("upgrade", "head").returncode == 0
