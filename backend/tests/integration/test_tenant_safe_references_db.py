# ============================================================
# OPSYN — tests/integration/test_tenant_safe_references_db.py
# Migration 0110 against real PostGIS: a lifecycle row can only reference a
# row of its own tenant. RLS (0107) checks only the written row's tenant_id
# and foreign-key checks bypass RLS, so before 0110 a tenant A row could
# point at tenant B data (capability matrix T1, chunk 0.4).
#
# Every refusal is asserted to be a foreign-key violation of the expected
# constraint -- an RLS denial or any other error would not pass. Checked as
# the restricted opsyn_app role AND as the owner (keys don't depend on RLS).
# Same-tenant references and ON DELETE behaviour are unchanged.
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import json
import os
import uuid

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from scripts import seed_fttx_reference as ref

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]
A, B = ref.TENANT_A, ref.TENANT_B
B_PROJECT = uuid.UUID("0b000000-0000-4000-8000-0000000000b1")
B_DESIGN = uuid.UUID("0b000000-0000-4000-8000-0000000000b2")
B_PRODUCT = uuid.UUID("0b000000-0000-4000-8000-0000000000b3")


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def db():
    engine = create_async_engine(DB_URL)
    async with engine.connect() as conn:
        trans = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False)
        try:
            yield session
        finally:
            await session.close()
            await trans.rollback()
    await engine.dispose()


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    """The reference fixture plus a tenant B project, design and product (written as the owner)."""
    out = await ref.build(db)
    await db.execute(text("""
        INSERT INTO projects (id, tenant_id, name, project_type, pipeline_status, auto_generated, updated_at)
        VALUES (:p, :b, 'REF tenant B project', 'internal', 'not_started', false, now()) ON CONFLICT (id) DO NOTHING
    """), {"p": B_PROJECT, "b": B})
    await db.execute(text("""
        INSERT INTO designs (id, tenant_id, project_id, name, status, engine_config, deployment_status)
        VALUES (:d, :b, :p, 'REF tenant B design', 'DRAFT', '{}', 'not_ready') ON CONFLICT (id) DO NOTHING
    """), {"d": B_DESIGN, "b": B, "p": B_PROJECT})
    await db.execute(text("""
        INSERT INTO products (id, tenant_id, product_code, product_name, category, unit)
        VALUES (:i, :b, 'REF-B-PRD', 'Tenant B product', 'material', 'each') ON CONFLICT (id) DO NOTHING
    """), {"i": B_PRODUCT, "b": B})
    return out


async def refused(db, sql: str, params: dict, constraint: str, *, as_app: bool) -> None:
    """Run `sql` in a savepoint (as opsyn_app in tenant A, or as the owner) and require an FK violation of `constraint`."""
    sp = await db.begin_nested()
    try:
        if as_app:
            if not (await db.execute(text("SELECT 1 FROM pg_roles WHERE rolname = 'opsyn_app'"))).first():
                pytest.skip("opsyn_app role not present")
            await db.execute(text("SET LOCAL ROLE opsyn_app"))
            await db.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(A)})
        with pytest.raises(DBAPIError) as exc:
            await db.execute(text(sql), params)
        message = str(exc.value.orig)
        assert "violates foreign key constraint" in message and constraint in message, message
    finally:
        await sp.rollback()
        await db.execute(text("RESET ROLE"))


CROSS_TENANT = [
    # network: connection, cable endpoint, containment
    ("INSERT INTO net_connections (tenant_id, source_asset_id, dest_asset_id, connection_type, lifecycle_status, attributes) "
     "VALUES (:a, :closure, :pole_b, 'FEED', 'PLANNED', '{}')", "net_connections_dest_asset_id_fkey"),
    ("UPDATE net_cables SET dest_asset_id = :pole_b WHERE id = :feeder", "net_cables_dest_asset_id_fkey"),
    ("UPDATE net_assets SET parent_id = :pole_b WHERE id = :closure", "net_assets_parent_id_fkey"),
    # design / approval / network-in-design
    ("UPDATE net_assets SET design_id = :design_b WHERE id = :closure", "fk_net_assets_design"),
    ("INSERT INTO approval_requests (tenant_id, design_id, subject_type, subject_id, revision, status, payload) "
     "VALUES (:a, :design_b, 'DESIGN_VERSION', gen_random_uuid(), 1, 'PENDING', '{}')", "approval_requests_design_id_fkey"),
    ("UPDATE designs SET project_id = :project_b WHERE id = :design_a", "designs_project_id_fkey"),
    # commercial
    ("INSERT INTO project_boq (tenant_id, project_id, boq_status) VALUES (:a, :project_b, 'draft')",
     "project_boq_project_id_fkey"),
]


@pytest.mark.parametrize("as_app", [True, False], ids=["opsyn_app", "owner"])
@pytest.mark.parametrize("sql,constraint", CROSS_TENANT, ids=[c for _, c in CROSS_TENANT])
async def test_a_cross_tenant_reference_is_refused(db, fx, sql, constraint, as_app):
    params = {"a": A, "closure": fx.closure, "pole_b": fx.pole_b, "feeder": fx.feeder, "design_a": fx.design,
              "design_b": B_DESIGN, "project_b": B_PROJECT}
    await refused(db, sql, {k: v for k, v in params.items() if f":{k}" in sql}, constraint, as_app=as_app)


async def test_a_boq_line_cannot_use_another_tenants_product(db, fx):
    boq = (await db.execute(text("""
        INSERT INTO project_boq (tenant_id, project_id, boq_status) VALUES (:a, :p, 'draft') RETURNING id
    """), {"a": A, "p": ref.PROJECT_A})).scalar_one()
    await refused(db, """
        INSERT INTO boq_items (tenant_id, boq_id, item_source, product_id, item_name, quantity, unit)
        VALUES (:a, :boq, 'product', :prd, 'x', 1, 'each')
    """, {"a": A, "boq": boq, "prd": B_PRODUCT}, "boq_items_product_id_fkey", as_app=False)


async def test_same_tenant_references_still_work(db, fx):
    conn = (await db.execute(text("""
        INSERT INTO net_connections (tenant_id, source_asset_id, dest_asset_id, connection_type, lifecycle_status, attributes)
        VALUES (:a, :closure, :pole, 'FEED', 'PLANNED', '{}') RETURNING id
    """), {"a": A, "closure": fx.closure, "pole": fx.pole})).scalar_one()
    assert conn is not None
    await db.execute(text("DELETE FROM net_connections WHERE id = :c"), {"c": conn})


async def test_on_delete_behaviour_is_unchanged(db, fx):
    # SET NULL (column): deleting a cable endpoint nulls only that column; tenant_id stays
    asset = (await db.execute(text("""
        INSERT INTO net_assets (tenant_id, asset_code, asset_type, geom, lifecycle_status, creation_method, attributes)
        VALUES (:a, 'REF-DEL-01', 'POLE', ST_SetSRID(ST_MakePoint(:x, :y), 4326), 'ACTIVE', 'MANUAL', '{}') RETURNING id
    """), {"a": A, "x": ref.POLE_AT[0] + 0.0002, "y": ref.POLE_AT[1]})).scalar_one()
    cable = (await db.execute(text("""
        INSERT INTO net_cables (tenant_id, asset_code, cable_category, geom, route_method, lifecycle_status, creation_method,
                                source_asset_id, attributes)
        VALUES (:a, 'REF-DEL-C', 'DROP', ST_SetSRID(ST_GeomFromGeoJSON(:g), 4326), 'DIRECT', 'ACTIVE', 'MANUAL', :s, '{}')
        RETURNING id
    """), {"a": A, "s": asset, "g": json.dumps({"type": "LineString",
                                                "coordinates": [[ref.POLE_AT[0] + 0.0002, ref.POLE_AT[1]],
                                                                [ref.POLE_AT[0] + 0.0004, ref.POLE_AT[1]]]})})).scalar_one()
    port = (await db.execute(text("""
        INSERT INTO net_ports (tenant_id, asset_id, port_label, port_type, direction, status)
        VALUES (:a, :s, 'P1', 'PON', 'OUT', 'FREE') RETURNING id
    """), {"a": A, "s": asset})).scalar_one()
    await db.execute(text("DELETE FROM net_assets WHERE id = :s"), {"s": asset})
    row = (await db.execute(text("SELECT source_asset_id, tenant_id FROM net_cables WHERE id = :c"), {"c": cable})).one()
    assert row.source_asset_id is None and row.tenant_id == A
    # CASCADE: the asset's port went with it
    assert (await db.execute(text("SELECT count(*) FROM net_ports WHERE id = :p"), {"p": port})).scalar_one() == 0


async def test_every_listed_reference_is_tenant_scoped_in_the_catalogue(db):
    """All 38 keys from 0110 exist as (tenant_id, column) -> (tenant_id, id), validated."""
    import ast
    from pathlib import Path
    # Read the migration's REFERENCES table without importing it (``alembic/`` here would shadow the library)
    source = (Path(__file__).resolve().parents[2] / "alembic" / "versions" / "0110_tenant_safe_references.py").read_text("utf-8")
    node = next(n for n in ast.parse(source).body
                if isinstance(n, ast.AnnAssign) and getattr(n.target, "id", None) == "REFERENCES")
    names = [r[1] for r in ast.literal_eval(node.value)]
    rows = (await db.execute(text("""
        SELECT conname, array_length(conkey, 1) AS n, convalidated,
               (SELECT attname FROM pg_attribute WHERE attrelid = conrelid AND attnum = conkey[1]) AS first_col
        FROM pg_constraint WHERE contype = 'f' AND conname = ANY(:n)
    """), {"n": names})).all()
    assert len(rows) == len(names) == 38
    assert all(r.n == 2 and r.first_col == "tenant_id" and r.convalidated for r in rows), \
        [r.conname for r in rows if not (r.n == 2 and r.first_col == "tenant_id" and r.convalidated)]
