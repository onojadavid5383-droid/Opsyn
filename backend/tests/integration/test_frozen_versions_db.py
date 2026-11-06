# ============================================================
# OPSYN — tests/integration/test_frozen_versions_db.py
# Chunk 1.7 against real PostGIS: a frozen design version is immutable in
# the DATABASE (migration 0114, trigger design_versions_frozen_guard), not
# only in the service code.
#   - every UPDATE of its content or identity is refused (SQLSTATE 55000),
#     also as the restricted application role
#   - allowed: recording validation runs about it; naming it once
#   - an unfrozen (current, working) version is still freely updated
#   - restore creates a NEW version; the restored one stays byte-identical
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import hashlib
import os

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.design import operations, service, versions
from scripts import seed_fttx_reference as ref

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]
T = ref.TENANT_A
S: dict = {}
FROZEN = "is frozen and cannot be changed"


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


async def load(db):
    return await service.load_design(db, T, str(S["design"]))


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    eng = out.people["engineer"]
    S["design"] = await ref.new_design(db, eng, "REF frozen versions")
    await operations.apply_operation(db, T, eng, await load(db), {"op": "ADD_ASSET", "asset_type": "FDT",
                                                                  "lng": ref.X0 + 0.0003, "lat": ref.Y0 + ref.D})
    saved = await versions.save(db, T, eng, await load(db), "frozen one")
    S["no"] = saved["saved"]["version_no"]
    S["vid"] = saved["saved"]["id"]
    return out


async def snapshot_hash(db, vid) -> str:
    row = (await db.execute(text("SELECT snapshot, snapshot_counts::text, frozen_at, label FROM design_versions WHERE id = :v"),
                            {"v": vid})).one()
    return hashlib.sha256(bytes(row.snapshot)).hexdigest() + "|" + row.snapshot_counts + "|" + str(row.frozen_at) + "|" + row.label


async def refused(db, set_sql: str, vid=None, params=None) -> None:
    sp = await db.begin_nested()
    try:
        with pytest.raises(DBAPIError) as exc:
            await db.execute(text(f"UPDATE design_versions SET {set_sql} WHERE id = :v"), {"v": vid or S["vid"], **(params or {})})
        assert FROZEN in str(exc.value.orig), str(exc.value.orig)
        assert getattr(exc.value.orig, "sqlstate", None) in (None, "55000")
    finally:
        await sp.rollback()


@pytest.mark.parametrize("set_sql", [
    "snapshot = decode('00', 'hex')",                       # rewrite the frozen state
    "snapshot = NULL, frozen_at = NULL",                    # unfreeze it
    "snapshot_counts = '{\"assets\": 99}'",
    "frozen_at = now() + interval '1 day'",
    "boq_snapshot = '{\"streets\": []}'",
    "optical_summary = '{}'",
    "version_no = version_no + 100",
    "creation_method = 'AUTO'",
    "parent_version_id = NULL",
    "created_at = created_at - interval '1 day'",
    "label = 'renamed'",                                    # it already has a name
])
async def test_a_frozen_version_refuses_every_change_to_its_content_and_identity(db, fx, set_sql):
    if set_sql.startswith("parent_version_id"):
        # make sure there is a parent to clear: a version saved on top of this one
        await refused(db, set_sql, vid=await _child_with_parent(db, fx))
    else:
        await refused(db, set_sql)


async def _child_with_parent(db, fx):
    saved = await versions.save(db, T, fx.people["engineer"], await load(db), "child")
    row = (await db.execute(text("SELECT id, parent_version_id FROM design_versions WHERE id = :v"),
                            {"v": saved["saved"]["id"]})).one()
    assert row.parent_version_id is not None
    return row.id


async def test_the_restricted_app_role_is_refused_too(db, fx):
    if not (await db.execute(text("SELECT 1 FROM pg_roles WHERE rolname = 'opsyn_app'"))).first():
        pytest.skip("opsyn_app role not present")
    sp = await db.begin_nested()
    try:
        await db.execute(text("SET LOCAL ROLE opsyn_app"))
        await db.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(T)})
        with pytest.raises(DBAPIError) as exc:
            await db.execute(text("UPDATE design_versions SET snapshot_counts = '{}' WHERE id = :v"), {"v": S["vid"]})
        assert FROZEN in str(exc.value.orig)
    finally:
        await sp.rollback()
        await db.execute(text("RESET ROLE"))


async def test_validation_runs_are_still_recorded_and_a_name_can_be_given_once(db, fx):
    before = await snapshot_hash(db, S["vid"])
    await db.execute(text("UPDATE design_versions SET validation_summary = coalesce(validation_summary, '{}') || "
                          "'{\"errors\": 0}' WHERE id = :v"), {"v": S["vid"]})
    assert await snapshot_hash(db, S["vid"]) == before
    # A frozen version without a name may be named once (checkpoint and submit do this right after freezing)
    sp = await db.begin_nested()
    try:
        eng = fx.people["engineer"]
        await operations.apply_operation(db, T, eng, await load(db), {"op": "ADD_ASSET", "asset_type": "FAT",
                                                                      "lng": ref.X0 + 0.0009, "lat": ref.Y0 + ref.D})
        v = await versions.freeze(db, await load(db))                           # frozen, no label
        assert v.label is None and v.frozen_at is not None
        await db.execute(text("UPDATE design_versions SET label = 'Named after freezing' WHERE id = :v"), {"v": v.id})
        await refused(db, "label = 'Renamed again'", vid=v.id)
    finally:
        await sp.rollback()


async def test_the_working_version_is_not_frozen_and_stays_writable(db, fx):
    d = await load(db)
    cur = (await db.execute(text("SELECT id, snapshot, frozen_at FROM design_versions WHERE id = :v"),
                            {"v": d.current_version_id})).one()
    assert cur.snapshot is None and cur.frozen_at is None
    await db.execute(text("UPDATE design_versions SET label = 'working', creation_method = 'MANUAL' WHERE id = :v"),
                     {"v": cur.id})


async def test_restore_creates_a_new_version_and_leaves_the_frozen_one_byte_identical(db, fx):
    before = await snapshot_hash(db, S["vid"])
    n_before = (await db.execute(text("SELECT count(*) FROM design_versions WHERE design_id = :d"),
                                 {"d": S["design"]})).scalar_one()
    out = await versions.restore(db, T, fx.people["engineer"], await load(db), S["no"])
    assert out["restored_from"] == S["no"] and out["version_no"] > S["no"]
    assert (await db.execute(text("SELECT count(*) FROM design_versions WHERE design_id = :d"),
                             {"d": S["design"]})).scalar_one() > n_before
    assert await snapshot_hash(db, S["vid"]) == before
