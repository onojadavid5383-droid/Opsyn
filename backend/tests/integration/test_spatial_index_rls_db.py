# ============================================================
# OPSYN — tests/integration/test_spatial_index_rls_db.py
# Chunk 6.5: measured at 5 million features (DC-12), a map tile scanned the whole tenant because, as the application
# role, row-level security kept the GiST index from being used (the `&&` operator wasn't LEAKPROOF; and the tile's
# bbox came from a joined CTE the planner couldn't estimate). Fixed by migration 0142 and gis/tiles.py.
#   - `&&` (geometry_overlaps) is LEAKPROOF
#   - as the restricted application role, with RLS on, a tile's asset and cable scans use their GiST indexes
#   - and the tile still shows only the caller's tenant (RLS is still applied)
# The plan is checked on the GIS test database, which holds enough rows for the planner to prefer an index.
# ============================================================

import os
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
APP_URL = os.environ.get("OPSYN_TEST_APP_DATABASE_URL")
pytestmark = pytest.mark.skipif(not (DB_URL and APP_URL), reason="NETWORK_GIS_DB_URL / OPSYN_TEST_APP_DATABASE_URL not set")

T = "5ca1e000-0000-4000-8000-0000000000b1"      # a throwaway tenant, rolled back
OTHER = "5ca1e000-0000-4000-8000-0000000000b2"
Z, X, Y = 16, 33389, 31565                       # a Lagos street tile


def app_url() -> str:
    """The restricted application role, on the GIS test database."""
    return make_url(APP_URL).set(database=make_url(DB_URL).database).render_as_string(hide_password=False)


async def test_the_bbox_operator_is_leakproof():
    engine = create_async_engine(DB_URL)
    async with engine.connect() as conn:
        assert (await conn.execute(text(
            "SELECT proleakproof FROM pg_proc WHERE oid = 'geometry_overlaps(geometry, geometry)'::regprocedure"))).scalar_one()
    await engine.dispose()


async def test_a_tile_uses_the_spatial_indexes_under_rls_and_stays_in_its_tenant():
    from app.modules.gis import tiles
    owner = create_async_engine(DB_URL)
    app = create_async_engine(app_url())
    async with owner.connect() as o:
        trans = await o.begin()
        try:
            # Enough rows that only an index makes sense: 20,000 assets and 6,000 cables per tenant, over Lagos
            for t, slug in ((T, "rls-a"), (OTHER, "rls-b")):
                await o.execute(text("INSERT INTO tenants (id, name, slug, plan, is_active, settings) "
                                     "VALUES (:t, :s, :s, 'starter', true, '{}')"), {"t": t, "s": f"{slug}-{uuid.uuid4().hex[:6]}"})
                await o.execute(text("""
                    INSERT INTO net_assets (tenant_id, asset_code, asset_type, geom, lifecycle_status, creation_method)
                    SELECT :t, 'RLS-FAT-' || g, 'FAT',
                           ST_SetSRID(ST_MakePoint(3.20 + 0.40 * ((g * 0.618034) % 1), 6.40 + 0.30 * ((g * 0.754878) % 1)), 4326),
                           'ACTIVE', 'IMPORTED'
                    FROM generate_series(1, 20000) g
                """), {"t": t})
                await o.execute(text("""
                    INSERT INTO net_cables (tenant_id, asset_code, cable_category, geom, lifecycle_status, creation_method)
                    SELECT :t, 'RLS-B2B-' || g, 'BOX_TO_BOX',
                           ST_MakeLine(p, ST_Translate(p, 0.001, 0.001)), 'ACTIVE', 'IMPORTED'
                    FROM generate_series(1, 6000) g,
                         LATERAL (SELECT ST_SetSRID(ST_MakePoint(3.20 + 0.40 * ((g * 0.618034) % 1),
                                                                 6.40 + 0.30 * ((g * 0.754878) % 1)), 4326) AS p) pt
                """), {"t": t})
            await o.execute(text("ANALYZE net_assets"))
            await o.execute(text("ANALYZE net_cables"))
            await trans.commit()                        # the application role is another connection: it must see them
            async with app.connect() as a:
                await a.execute(text("SELECT set_config('app.tenant_id', :t, false)"), {"t": T})
                plan = "\n".join((await a.execute(text("EXPLAIN " + tiles.TILE_SQL), tiles.tile_params(T, Z, X, Y))).scalars())
                assert "ix_net_assets_geom_gist" in plan, plan
                assert "ix_net_cables_geom_gist" in plan, plan
                assert "Seq Scan on net_assets" not in plan and "Seq Scan on net_cables" not in plan, plan
                # still only the caller's tenant: the other tenant's identical rows are invisible
                tile = (await a.execute(text(tiles.TILE_SQL), tiles.tile_params(T, Z, X, Y))).scalar_one()
                assert tile is not None
                seen = (await a.execute(text("SELECT count(DISTINCT tenant_id) FROM net_assets WHERE asset_code LIKE 'RLS-FAT-%'"))).scalar_one()
                assert seen == 1
        finally:
            async with owner.begin() as clean:
                for t in (T, OTHER):
                    await clean.execute(text("DELETE FROM net_cables WHERE tenant_id = :t"), {"t": t})
                    await clean.execute(text("DELETE FROM net_assets WHERE tenant_id = :t"), {"t": t})
                    await clean.execute(text("DELETE FROM tenants WHERE id = :t"), {"t": t})
    await owner.dispose()
    await app.dispose()
