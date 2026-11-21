# ============================================================
# OPSYN — tests/integration/test_asset_change_db.py
# Chunk 1.5c against real PostGIS: a design proposes changing (MODIFY_ASSET)
# or retiring (RETIRE_ASSET) a live asset, recorded in design_asset_refs
# (migration 0113). The live rows are untouched until handover, which
# applies both on the same rows (same ids, no copies) -- unless the live
# asset changed since the proposal (reconciliation: 409, nothing applied).
# Validation, release and handover share the rules: an asset still carrying
# cables or connections can't be retired; a stale proposal is an ERROR.
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import os

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.approval import service as approval
from app.modules.deployment import service as deployment
from app.modules.design import boq_service, operations, service, validation_service
from tests.integration.field_helpers import install_and_verify
from scripts import seed_fttx_reference as ref

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]
T = ref.TENANT_A
S: dict = {}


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
    out = await ref.build(db)
    eng = out.people["engineer"]
    S["design"] = await ref.new_design(db, eng, "REF modify and retire")
    # A small valid design of its own (FDT -> FAT), so it can be approved and handed over
    fdt = (await op(db, out, op="ADD_ASSET", asset_type="FDT", lng=ref.X0 + 0.0003,
                    lat=ref.Y0 + ref.D + 0.00004))["operation"]["asset_id"]
    fat = (await op(db, out, op="ADD_ASSET", asset_type="FAT", lng=ref.X0 + 0.0009,
                    lat=ref.Y0 + ref.D + 0.00004))["operation"]["asset_id"]
    await op(db, out, op="DRAW_CABLE", cable_category="BOX_TO_BOX", **{"from": {"asset_id": fdt}, "to": {"asset_id": fat}})
    return out


async def load(db):
    return await service.load_design(db, T, str(S["design"]))


async def op(db, fx, **body):
    return await operations.apply_operation(db, T, fx.people["engineer"], await load(db), body)


async def refused(db, fx, expected: int, **body) -> str:
    sp = await db.begin_nested()
    try:
        with pytest.raises(HTTPException) as exc:
            await op(db, fx, **body)
        assert exc.value.status_code == expected, exc.value.detail
        return exc.value.detail
    finally:
        await sp.rollback()


async def changes(db) -> dict[str, dict]:
    return {r["asset_code"]: r for r in await service.asset_changes(db, T, await load(db))}


async def live(db, asset_id):
    return (await db.execute(text("SELECT name, capacity, attributes, lifecycle_status, design_id, updated_at "
                                  "FROM net_assets WHERE id = :a"), {"a": asset_id})).one()


async def codes(db) -> list[str]:
    return [i["code"] for i in await validation_service.run_checks(db, T, await load(db))]


# ── MODIFY ───────────────────────────────────────────────────

async def test_proposing_a_change_records_it_and_leaves_the_live_asset_alone(db, fx):
    before = await live(db, fx.olt)
    out = await op(db, fx, op="MODIFY_ASSET", asset_id=str(fx.olt), reason="rename after the site survey",
                   changes={"name": "Ref OLT (upgraded)", "attributes": {"vendor": "Acme"}})
    assert out["operation"]["label"] == "Propose change to REF-OLT-01"
    c = (await changes(db))["REF-OLT-01"]
    assert c["change_kind"] == "MODIFY" and c["reason"] == "rename after the site survey"
    assert c["proposed"] == {"name": "Ref OLT (upgraded)", "attributes": {"vendor": "Acme"}}
    assert c["base_updated_at"] == before.updated_at
    assert await live(db, fx.olt) == before                                      # nothing applied yet
    [line] = [q for q in await boq_service.quantities(db, T, S["design"]) if "to be changed" in q["item"]]
    assert line["item"] == "OLT (existing, to be changed)" and line["purchase"] is False and line["quantity"] == 1


async def test_undo_redo_and_proposing_again(db, fx):
    d = await load(db)
    await operations.undo(db, T, fx.people["engineer"], d)
    assert "REF-OLT-01" not in await changes(db)
    await operations.redo(db, T, fx.people["engineer"], await load(db))
    assert (await changes(db))["REF-OLT-01"]["proposed"]["name"] == "Ref OLT (upgraded)"
    await op(db, fx, op="MODIFY_ASSET", asset_id=str(fx.olt), changes={"name": "Ref OLT (upgraded)", "capacity": 16})
    c = (await changes(db))["REF-OLT-01"]
    assert c["proposed"] == {"name": "Ref OLT (upgraded)", "capacity": 16} and c["reason"] is None   # replaced


async def test_a_reuse_becomes_a_change_and_one_reference_per_asset(db, fx):
    sp = await db.begin_nested()
    try:
        await op(db, fx, op="REUSE_ASSET", asset_id=str(fx.pole))
        await op(db, fx, op="MODIFY_ASSET", asset_id=str(fx.pole), changes={"attributes": {"height_m": 9}})
        assert (await changes(db))["REF-POLE-EX1"]["change_kind"] == "MODIFY"
        assert "already proposes changing" in await refused(db, fx, 409, op="REUSE_ASSET", asset_id=str(fx.pole))
        assert "already proposes changing" in await refused(db, fx, 409, op="RETIRE_ASSET", asset_id=str(fx.pole),
                                                            reason="x")
    finally:
        await sp.rollback()


@pytest.mark.parametrize("case", ["unknown field", "no change", "bad capacity", "below used", "retired",
                                  "other tenant", "nothing given"])
async def test_modify_refusals(db, fx, case):
    asset, changes_, expected = {
        "unknown field": (fx.pole, {"geom": "x", "asset_code": "Y"}, 422),
        "no change": (fx.pole, {"attributes": {}}, 422),
        "bad capacity": (fx.pole, {"capacity": -1}, 422),
        "below used": (fx.pole, {"capacity": 2}, 422),
        "retired": (fx.pole, {"name": "x"}, 409),
        "other tenant": (fx.pole_b, {"name": "x"}, 404),
        "nothing given": (fx.pole, None, 422),
    }[case]
    sp = await db.begin_nested()
    try:
        if case == "below used":
            await db.execute(text("UPDATE net_assets SET capacity = 8, used_capacity = 5 WHERE id = :p"), {"p": fx.pole})
        if case == "retired":
            await db.execute(text("UPDATE net_assets SET lifecycle_status = 'RETIRED' WHERE id = :p"), {"p": fx.pole})
        detail = await refused(db, fx, expected, op="MODIFY_ASSET", asset_id=str(asset), changes=changes_)
        if case == "unknown field":
            assert "asset_code, geom" in detail
    finally:
        await sp.rollback()


# ── RETIRE ───────────────────────────────────────────────────

async def test_retiring_needs_a_reason_and_a_retirable_asset(db, fx):
    assert "why" in await refused(db, fx, 422, op="RETIRE_ASSET", asset_id=str(fx.pole), reason="  ")
    sp = await db.begin_nested()
    try:
        await db.execute(text("UPDATE net_assets SET lifecycle_status = 'VERIFIED' WHERE id = :p"), {"p": fx.pole})
        assert "only an active or faulty" in await refused(db, fx, 409, op="RETIRE_ASSET", asset_id=str(fx.pole),
                                                           reason="old")
    finally:
        await sp.rollback()


async def test_an_asset_still_carrying_cables_cannot_be_retired(db, fx):
    sp = await db.begin_nested()
    try:
        await op(db, fx, op="RETIRE_ASSET", asset_id=str(fx.closure), reason="replaced")       # feeder + FEED attached
        found = [i for i in await validation_service.run_checks(db, T, await load(db)) if i["asset_id"] == str(fx.closure)]
        assert [i["code"] for i in found] == ["RETIRED_ASSET_IN_USE"], found
        assert "still carries 2 cables, connections or devices" in found[0]["message"]
        with pytest.raises(HTTPException) as exc:
            await deployment._require_reused_assets(db, await load(db), "release")
        assert exc.value.status_code == 409 and "to be retired REF-CLO-01 still carries 2" in exc.value.detail
    finally:
        await sp.rollback()


async def test_a_design_with_nothing_but_a_retirement_is_still_checked(db, fx):
    """Found by the browser journey: validation returned at EMPTY_DESIGN before the live-asset checks."""
    sp = await db.begin_nested()
    try:
        eng = fx.people["engineer"]
        other = await service.load_design(db, T, str(await ref.new_design(db, eng, "REF retire only")))
        await operations.apply_operation(db, T, eng, other, {"op": "RETIRE_ASSET", "asset_id": str(fx.closure),
                                                             "reason": "replaced"})
        found = [i["code"] for i in await validation_service.run_checks(db, T, await service.load_design(db, T, str(other.id)))]
        assert "RETIRED_ASSET_IN_USE" in found and "EMPTY_DESIGN" not in found, found
    finally:
        await sp.rollback()


async def test_proposing_retirement_lists_it_and_never_buys_it(db, fx):
    out = await op(db, fx, op="RETIRE_ASSET", asset_id=str(fx.pole), reason="leaning, replaced by the new route")
    assert out["operation"]["label"] == "Propose retiring REF-POLE-EX1"
    c = (await changes(db))["REF-POLE-EX1"]
    assert (c["change_kind"], c["reason"]) == ("RETIRE", "leaning, replaced by the new route")
    assert (await live(db, fx.pole)).lifecycle_status == "ACTIVE"
    [line] = [q for q in await boq_service.quantities(db, T, S["design"]) if q["group"] == "To be retired"]
    assert line["item"] == "Pole (existing, to be retired)" and line["purchase"] is False
    assert not {"RETIRED_ASSET_IN_USE", "LIVE_ASSET_CHANGED", "REUSED_ASSET_GONE"} & set(await codes(db))


async def test_withdrawing_names_the_kind(db, fx):
    sp = await db.begin_nested()
    try:
        out = await op(db, fx, op="RELEASE_ASSET", asset_id=str(fx.pole))
        assert out["operation"]["label"] == "Withdraw retirement of REF-POLE-EX1"
        assert "REF-POLE-EX1" not in await changes(db)
    finally:
        await sp.rollback()


# ── Stale proposals and the database's own rules ─────────────

async def test_a_live_change_after_the_proposal_is_an_error_and_blocks_release(db, fx):
    sp = await db.begin_nested()
    try:
        await db.execute(text("UPDATE net_assets SET name = 'changed by ops', updated_at = now() + interval '1 second' "
                              "WHERE id = :o"), {"o": fx.olt})
        assert "LIVE_ASSET_CHANGED" in await codes(db)
        with pytest.raises(HTTPException) as exc:
            await deployment._require_reused_assets(db, await load(db), "release")
        assert "to be changed REF-OLT-01 changed in the live network" in exc.value.detail
    finally:
        await sp.rollback()


@pytest.mark.parametrize("row", ["MODIFY without proposed", "RETIRE without base", "unknown kind"])
async def test_the_database_refuses_incomplete_proposals(db, fx, row):
    kind, proposed, base = {"MODIFY without proposed": ("MODIFY", None, "now()"),
                            "RETIRE without base": ("RETIRE", None, "NULL"),
                            "unknown kind": ("MOVE", None, "now()")}[row]
    sp = await db.begin_nested()
    try:
        with pytest.raises(DBAPIError) as exc:
            await db.execute(text(f"""
                INSERT INTO design_asset_refs (tenant_id, design_id, asset_id, change_kind, match_method, proposed, base_updated_at)
                VALUES (:t, :d, :a, :k, 'MANUAL', NULL, {base})
            """), {"t": T, "d": S["design"], "a": fx.closure, "k": kind})
        assert "check" in str(exc.value.orig).lower()
    finally:
        await sp.rollback()


# ── Handover applies them on the live rows ───────────────────

async def _approve_and_build(db, fx):
    eng, admin = fx.people["engineer"], fx.people["admin"]
    assert (await validation_service.validate(db, T, await load(db)))["summary"]["errors"] == 0
    r = await approval.submit_design(db, T, eng, await load(db), None)
    for _ in range(2):
        await approval.decide(db, T, admin, r["id"], "APPROVE", None)
    b = await approval.submit_boq(db, T, eng, await load(db), None)
    for _ in range(2):
        await approval.decide(db, T, admin, b["id"], "APPROVE", None)
    await deployment.deploy(db, T, admin, await load(db), None)
    items = [{"kind": r.kind, "id": r.id} for r in (await db.execute(text("""
        SELECT 'asset' AS kind, id::text AS id FROM net_assets WHERE design_id = :d AND deleted_at IS NULL
        UNION ALL SELECT 'cable', id::text FROM net_cables WHERE design_id = :d AND deleted_at IS NULL
    """), {"d": S["design"]})).all()]
    await install_and_verify(db, T, admin, await load(db), items)                # 3.4: tests + evidence, then verify
    return b


async def test_handover_refuses_a_stale_proposal_and_applies_nothing(db, fx):
    b = await _approve_and_build(db, fx)
    assert {q["item"] for q in b["payload"]["quantities"] if not q["purchase"]} >= {
        "OLT (existing, to be changed)", "Pole (existing, to be retired)"}
    sp = await db.begin_nested()
    try:
        await db.execute(text("UPDATE net_assets SET updated_at = now() + interval '1 second' WHERE id = :p"),
                         {"p": fx.pole})
        with pytest.raises(HTTPException) as exc:
            await deployment.promote(db, T, fx.people["admin"], await load(db))
        assert exc.value.status_code == 409 and "to be retired REF-POLE-EX1 changed in the live network" in exc.value.detail
        assert (await live(db, fx.pole)).lifecycle_status == "ACTIVE"
        assert (await live(db, fx.olt)).name != "Ref OLT (upgraded)"
    finally:
        await sp.rollback()


async def test_handover_changes_and_retires_the_live_rows_in_place(db, fx):
    olt_before = await live(db, fx.olt)
    out = await deployment.promote(db, T, fx.people["admin"], await load(db))
    assert (out["promoted"]["modified"], out["promoted"]["retired"], out["promoted"]["reused"]) == (1, 1, 0)
    olt = await live(db, fx.olt)
    assert (olt.name, olt.capacity, olt.design_id) == ("Ref OLT (upgraded)", 16, None)
    assert olt.attributes == olt_before.attributes                              # last proposal had no attributes
    assert olt.updated_at >= olt_before.updated_at                             # now(): one test transaction
    pole = await live(db, fx.pole)
    assert (pole.lifecycle_status, pole.design_id) == ("RETIRED", None)
    # same rows, no copies: one OLT and one pole with these codes in the live network
    n = (await db.execute(text("""
        SELECT count(*) FROM net_assets WHERE tenant_id = :t AND design_id IS NULL AND deleted_at IS NULL
          AND asset_code IN ('REF-OLT-01', 'REF-POLE-EX1')
    """), {"t": T})).scalar_one()
    assert n == 2
    # the row audit trail records both changes; the design keeps its record of the proposals
    acts = (await db.execute(text("""
        SELECT entity_id, new_data->>'lifecycle_status' AS life, new_data->>'name' AS name FROM network_audit_log
        WHERE tenant_id = :t AND entity_id IN (:o, :p) AND action IN ('update', 'lifecycle') ORDER BY occurred_at DESC
    """), {"t": T, "o": fx.olt, "p": fx.pole})).all()
    assert any(a.entity_id == fx.pole and a.life == "RETIRED" for a in acts), acts
    assert any(a.entity_id == fx.olt and a.name == "Ref OLT (upgraded)" for a in acts), acts
    note = (await db.execute(text("SELECT new_data FROM network_audit_log WHERE design_id = :d "
                                  "AND action = 'live_assets_changed'"), {"d": S["design"]})).scalar_one()
    assert note == {"modified": [str(fx.olt)], "retired": [str(fx.pole)]}
    kinds = sorted((await db.execute(text("SELECT change_kind FROM design_asset_refs WHERE design_id = :d"),
                                     {"d": S["design"]})).scalars())
    assert kinds == ["MODIFY", "RETIRE"]
