# ============================================================
# OPSYN — tests/integration/test_boq_baseline_db.py
# Chunk 2.1 against real PostGIS: submitting a BOQ writes a relational
# baseline (migration 0115, DC-5) bound to the approval request AND the exact
# frozen design version, with Decimal quantities, a rule per line, and the
# features each line counts (many-to-many, by row id and lineage id).
#   - the lines are what the reviewers were shown (the request payload)
#   - quantities are exact: device counts, and cable metres = the exact sum
#     of the counted cables' length_m
#   - regenerating is idempotent (same ids, same hash, nothing duplicated)
#     and bound to the version: later working-set edits don't change it
#   - status follows the request; a decided baseline can't be rewritten
#   - tenant-safe (composite FK + RLS)
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import os
from decimal import Decimal

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.approval import service as approval
from app.modules.design import boq_baseline, boq_lines, operations, service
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


async def load(db):
    return await service.load_design(db, T, str(S["design"]))


async def op(db, fx, **body):
    return (await operations.apply_operation(db, T, fx.people["engineer"], await load(db), body))["operation"]


async def approve(db, fx, request_id):
    for _ in range(2):
        await approval.decide(db, T, fx.people["admin"], str(request_id), "APPROVE", None)


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    S["design"] = await ref.new_design(db, out.people["engineer"], "REF BOQ baseline")
    y = ref.Y0 + ref.D + 0.00004
    fdt = (await op(db, out, op="ADD_ASSET", asset_type="FDT", lng=ref.X0 + 0.0003, lat=y))["asset_id"]
    fat1 = (await op(db, out, op="ADD_ASSET", asset_type="FAT", lng=ref.X0 + 0.0009, lat=y))["asset_id"]
    fat2 = (await op(db, out, op="ADD_ASSET", asset_type="FAT", lng=ref.X0 + 0.0013, lat=y))["asset_id"]
    S["fat2"] = fat2
    await op(db, out, op="DRAW_CABLE", cable_category="BOX_TO_BOX", fiber_count=12,
             **{"from": {"asset_id": fdt}, "to": {"asset_id": fat1}})
    await op(db, out, op="DRAW_CABLE", cable_category="BOX_TO_BOX", fiber_count=12,
             **{"from": {"asset_id": fat1}, "to": {"asset_id": fat2}})
    await op(db, out, op="DRAW_CABLE", cable_category="DROP",
             **{"from": {"asset_id": fat1}, "to": {"lng": ref.X0 + 0.0009, "lat": y + 0.0004}})
    await op(db, out, op="REUSE_ASSET", asset_id=str(out.pole))
    await op(db, out, op="MODIFY_ASSET", asset_id=str(out.closure), changes={"name": "Ref closure (BOQ)"})
    r = await approval.submit_design(db, T, out.people["engineer"], await load(db), None)
    await approve(db, out, r["id"])
    b = await approval.submit_boq(db, T, out.people["engineer"], await load(db), None)
    S["boq"] = b
    S["request"] = (await db.execute(text("SELECT * FROM approval_requests WHERE id = :r"), {"r": b["id"]})).one()
    return out


async def rows(db, sql, **p):
    return (await db.execute(text(sql), {"d": S["design"], **p})).all()


async def test_submitting_writes_a_baseline_bound_to_the_request_and_the_frozen_version(db, fx):
    req = S["request"]
    b = await boq_baseline.baseline(db, T, req.id)
    assert b is not None and b["approval_request_id"] == str(req.id)
    assert b["design_version_id"] == str(req.subject_id) and b["status"] == "submitted" and b["origin"] == "submitted"
    assert b["rule_version"] == boq_lines.RULE_VERSION and len(b["content_hash"]) == 64
    frozen = (await db.execute(text("SELECT snapshot IS NOT NULL AND frozen_at IS NOT NULL FROM design_versions WHERE id = :v"),
                               {"v": req.subject_id})).scalar_one()
    assert frozen


async def test_the_lines_are_exactly_what_the_reviewers_were_shown(db, fx):
    b = await boq_baseline.baseline(db, T, S["request"].id)
    shown = sorted((q["group"], q["item"], q["unit"], q["purchase"], Decimal(str(q["quantity"])))
                   for q in S["boq"]["payload"]["quantities"])
    recorded = sorted((ln["group"], ln["item"], ln["unit"], ln["purchase"],
                       Decimal(ln["quantity"]).quantize(Decimal("0.1") if ln["unit"] == "m" else Decimal(1)))
                      for ln in b["lines"])
    assert recorded == shown


async def test_quantities_are_exact_and_each_line_names_its_features(db, fx):
    b = await boq_baseline.baseline(db, T, S["request"].id)
    by_key = {ln["key"]: ln for ln in b["lines"]}
    # devices: one source per design row, with its lineage id
    for t, n in (("FDT", 1), ("FAT", 2)):
        ln = by_key[f"asset|{t}"]
        want = {(r.id, r.lineage_id) for r in await rows(db, "SELECT id::text AS id, lineage_id::text AS lineage_id "
                                                             "FROM net_assets WHERE design_id = :d AND asset_type = :t", t=t)}
        assert Decimal(ln["quantity"]) == n and ln["rule"] == "count" and ln["purchase"] is True
        assert {(s["feature_id"], s["lineage_id"]) for s in ln["sources"]} == want and len(want) == n
    # cable: exactly the sum of the counted cables' length_m, each cable's contribution its own length
    ln = by_key["cable|BOX_TO_BOX|12"]
    cables = {r.id: r.length_m for r in await rows(db, "SELECT id::text AS id, length_m FROM net_cables "
                                                       "WHERE design_id = :d AND cable_category = 'BOX_TO_BOX'")}
    assert ln["rule"] == "route_length" and ln["unit"] == "m" and ln["pieces"] == 2
    assert {s["feature_id"]: Decimal(s["quantity"]) for s in ln["sources"]} == cables
    assert Decimal(ln["quantity"]) == sum(cables.values())                      # Decimal, not a float sum
    # live assets: referenced, never bought
    reuse, modify = by_key["ref|REUSE|POLE"], by_key["ref|MODIFY|CLOSURE"]
    assert [s["feature_id"] for s in reuse["sources"]] == [str(fx.pole)] and reuse["purchase"] is False
    assert [s["kind"] for s in modify["sources"]] == ["live_asset"] and modify["purchase"] is False
    assert (await db.execute(text("SELECT pg_typeof(quantity)::text FROM boq_items LIMIT 1"))).scalar_one() == "numeric"


async def test_regenerating_is_idempotent(db, fx):
    req = S["request"]
    before = await boq_baseline.baseline(db, T, req.id)
    counts = (await db.execute(text("SELECT (SELECT count(*) FROM boq_items), (SELECT count(*) FROM boq_item_sources)"))).one()
    again = await boq_baseline.write(db, T, req, (await load(db)).project_id)
    after = await boq_baseline.baseline(db, T, req.id)
    assert again["content_hash"] == before["content_hash"] and after == before                # same ids, lines, sources
    assert (await db.execute(text("SELECT (SELECT count(*) FROM boq_items), (SELECT count(*) FROM boq_item_sources)"))
            ).one() == counts


async def test_status_follows_the_request_and_a_decided_baseline_is_kept(db, fx):
    req = S["request"]
    await approve(db, fx, req.id)
    row = (await db.execute(text("SELECT boq_status, approved_by, approved_at FROM project_boq WHERE approval_request_id = :r"),
                            {"r": req.id})).one()
    assert row.boq_status == "approved" and row.approved_by == fx.people["admin"].id and row.approved_at is not None
    # Regenerating an approved baseline that would come out the same is harmless; one that would differ is refused
    await boq_baseline.write(db, T, req, (await load(db)).project_id)
    sp = await db.begin_nested()
    try:
        await db.execute(text("UPDATE boq_items SET quantity = quantity + 1 WHERE boq_id = (SELECT id FROM project_boq "
                              "WHERE approval_request_id = :r) AND line_key = 'asset|FDT'"), {"r": req.id})
        await db.execute(text("UPDATE project_boq SET content_hash = repeat('0', 64) WHERE approval_request_id = :r"),
                         {"r": req.id})
        with pytest.raises(HTTPException) as exc:
            await boq_baseline.write(db, T, req, (await load(db)).project_id)
        assert exc.value.status_code == 409 and "approved" in exc.value.detail
    finally:
        await sp.rollback()


async def test_the_baseline_is_the_versions_not_the_working_sets(db, fx):
    """Reopen the design, change it: the approved baseline still regenerates to the very same content."""
    req, eng = S["request"], fx.people["engineer"]
    h = (await boq_baseline.baseline(db, T, req.id))["content_hash"]
    await approval.reopen(db, T, eng, await load(db))
    fat3 = (await op(db, fx, op="ADD_ASSET", asset_type="FAT", lng=ref.X0 + 0.0017, lat=ref.Y0 + ref.D + 0.00004))["asset_id"]
    await op(db, fx, op="DRAW_CABLE", cable_category="BOX_TO_BOX", fiber_count=12,      # fed, so the design stays valid
             **{"from": {"asset_id": S["fat2"]}, "to": {"asset_id": fat3}})
    assert (await boq_baseline.write(db, T, req, (await load(db)).project_id))["content_hash"] == h
    fats = next(ln for ln in (await boq_baseline.baseline(db, T, req.id))["lines"] if ln["key"] == "asset|FAT")
    assert Decimal(fats["quantity"]) == 2                                                    # not the 3 now in the working set


async def test_withdrawn_and_rejected_requests_are_mirrored(db, fx):
    eng = fx.people["engineer"]
    r = await approval.submit_design(db, T, eng, await load(db), None)
    await approve(db, fx, r["id"])
    b = await approval.submit_boq(db, T, eng, await load(db), None)
    await approval.withdraw(db, T, eng, b["id"])
    assert (await boq_baseline.baseline(db, T, b["id"]))["status"] == "withdrawn"
    b2 = await approval.submit_boq(db, T, eng, await load(db), None)
    await approval.decide(db, T, fx.people["admin"], b2["id"], "REJECT", "rates missing")
    got = await boq_baseline.baseline(db, T, b2["id"])
    assert got["status"] == "rejected" and got["revision"] == b2["revision"]


async def test_lines_and_sources_stay_in_tenant(db, fx):
    item = (await db.execute(text("SELECT id FROM boq_items WHERE tenant_id = :t LIMIT 1"), {"t": T})).scalar_one()
    sp = await db.begin_nested()
    try:
        with pytest.raises(DBAPIError) as exc:
            await db.execute(text("""
                INSERT INTO boq_item_sources (tenant_id, boq_item_id, feature_kind, feature_id, quantity)
                VALUES (:t, :i, 'asset', gen_random_uuid(), 1)
            """), {"t": ref.TENANT_B, "i": item})
        assert "fk_boq_item_sources_item" in str(exc.value.orig)
    finally:
        await sp.rollback()
    if (await db.execute(text("SELECT 1 FROM pg_roles WHERE rolname = 'opsyn_app'"))).first():
        sp = await db.begin_nested()
        try:
            await db.execute(text("SET LOCAL ROLE opsyn_app"))
            for tenant, visible in ((ref.TENANT_B, False), (T, True)):
                await db.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tenant)})
                n = (await db.execute(text("SELECT count(*) FROM boq_item_sources WHERE boq_item_id = :i"),
                                      {"i": item})).scalar_one()
                assert (n > 0) == visible, (tenant, n)
        finally:
            await sp.rollback()
            await db.execute(text("RESET ROLE"))
