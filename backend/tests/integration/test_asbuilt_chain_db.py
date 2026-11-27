# ============================================================
# OPSYN — tests/integration/test_asbuilt_chain_db.py
# Field collection & as-built capture, phase 6 (design/asbuilt_chain.py), against real PostGIS. The spec's worked
# case "extending a wing": FDT → 1:9 → 1:9 → 1:8. In the field the 1:8 is moved out to the new farthest point
# (ADJUSTED) and a new 1:9 is installed in the gap (ADDED, connected to the second 1:9). On placement:
#   - the new box goes between the second 1:9 and the 1:8, as a 1:9, its field id as code and a design code kept
#   - the cable between them is retired (soft-deleted, naming the capture); two new named cables join the boxes
#   - the wing is renumbered: 1:9 (1), 1:9 (2), new 1:9 (3), 1:8 (4); no splitter swap
#   - a second added FAT on the now full wing is flagged wing_over_limit and changes nothing
#   - an FDT fed from a FAT is flagged outside_topology; a pole is placed with no cable
#   - placing again changes nothing
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import os

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.approval import service as approval
from app.modules.deployment import assignments as asg
from app.modules.deployment import capture_review as rev
from app.modules.deployment import captures as cap
from app.modules.deployment import service as deployment
from app.modules.design import asbuilt_chain as chain
from app.modules.design import operations, service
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


def pt(dy, dx=0.0):
    x, y = S["origin"]
    return {"type": "Point", "coordinates": [x + dx, y + dy]}


async def wing(db):
    rows = (await db.execute(text("""
        SELECT id, asset_code, attributes->>'splitter_ratio' AS ratio, (attributes->>'sequence')::int AS seq,
               attributes->>'wing' AS wing
        FROM net_assets WHERE design_id = :d AND asset_type = 'FAT' AND deleted_at IS NULL ORDER BY seq
    """), {"d": S["design"]})).all()
    return rows


async def capture_row(db, sid):
    return (await db.execute(text("SELECT * FROM field_submissions WHERE id = :s"), {"s": sid})).one()


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    admin, eng = out.people["admin"], out.people["engineer"]
    S["design"] = await ref.new_design(db, eng, "REF as-built chain")
    S["origin"] = (ref.X0 - 0.005, ref.Y0 - 0.010)

    async def op(**body):
        return (await operations.apply_operation(db, T, eng, await load(db), body))["operation"]
    S["fdt"] = (await op(op="ADD_ASSET", asset_type="FDT", attributes={"splitter_ratio": "1:2"},
                         lng=pt(0)["coordinates"][0], lat=pt(0)["coordinates"][1]))["asset_id"]
    for k, dy, ratio in (("f1", 0.0005, "1:9"), ("f2", 0.0010, "1:9"), ("f3", 0.0015, "1:8")):
        S[k] = (await op(op="ADD_ASSET", asset_type="FAT", attributes={"splitter_ratio": ratio},
                         lng=pt(dy)["coordinates"][0], lat=pt(dy)["coordinates"][1]))["asset_id"]
    for a, b in (("fdt", "f1"), ("f1", "f2"), ("f2", "f3")):
        await op(op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight", fiber_count=12,
                 **{"from": {"asset_id": S[a]}, "to": {"asset_id": S[b]}})
    for submit in (approval.submit_design, approval.submit_boq):
        r = await submit(db, T, eng, await load(db), None)
        for _ in range(2):
            await approval.decide(db, T, admin, str(r["id"]), "APPROVE", None)
    S["package"] = (await deployment.deploy(db, T, admin, await load(db), None))["deployment"]["id"]
    dept = (await db.execute(text("SELECT department_id FROM staff_profiles WHERE user_id = :u"), {"u": eng.id})).scalar()
    team = (await db.execute(text("""INSERT INTO teams (id, tenant_id, name, department_id)
        VALUES (gen_random_uuid(), :t, 'REF chain team', :d) RETURNING id"""), {"t": T, "d": dept})).scalar_one()
    await db.execute(text("UPDATE staff_profiles SET team_id = :tm WHERE user_id = :u"), {"tm": team, "u": eng.id})
    await asg.assign(db, T, admin, S["package"], team_id=team)
    S["cable_f2_f3"] = (await db.execute(text("""
        SELECT id FROM net_cables WHERE design_id = :d AND source_asset_id = :a AND dest_asset_id = :b
    """), {"d": S["design"], "a": S["f2"], "b": S["f3"]})).scalar_one()
    return out


async def test_the_wing_is_as_designed(db, fx):
    assert [(r.ratio, r.seq, r.wing) for r in await wing(db)] == [("1:9", 1, "A"), ("1:9", 2, "A"), ("1:8", 3, "A")]


async def test_extending_a_wing(db, fx):
    admin, eng = fx.people["admin"], fx.people["engineer"]
    moved = await cap.submit_capture(db, T, eng, await load(db), {
        "action": "capture", "item_id": S["f3"], "installed": True, "field_id": "CH-FAT-18", "position": pt(0.0022)})
    assert moved["payload"]["status"] == "ADJUSTED"
    added = await cap.submit_capture(db, T, eng, await load(db), {
        "action": "add", "new_type": "FAT", "linked_box_id": S["f2"], "field_id": "CH-FAT-NEW",
        "position": pt(0.0016), "package_id": S["package"]})
    for c in (moved, added):
        await rev.accept(db, T, admin, await load(db), c["id"])
    S["added"] = added["id"]
    planned = await chain.plan(db, await load(db), await capture_row(db, added["id"]))
    assert planned["applicable"] and planned["ratio"] == "1:9"
    assert planned["between"] == [str(S["f2"]), str(S["f3"])] and planned["cable_id"] == str(S["cable_f2_f3"])
    placed = await chain.apply_package(db, await load(db), S["package"], admin)
    assert len(placed) == 1 and placed[0]["placed"]["retired_cable"]["id"] == str(S["cable_f2_f3"])
    new_box = placed[0]["placed"]["asset_id"]
    # the wing, renumbered; ratios as built; the 1:8 still closes it
    assert [(str(r.id), r.ratio, r.seq) for r in await wing(db)] == [
        (str(S["f1"]), "1:9", 1), (str(S["f2"]), "1:9", 2), (new_box, "1:9", 3), (str(S["f3"]), "1:8", 4)]
    box = (await db.execute(text("""SELECT asset_code, proposed_code, capture_status, lifecycle_status, deployment_id
        FROM net_assets WHERE id = :i"""), {"i": new_box})).one()
    assert box.asset_code == "CH-FAT-NEW" and box.proposed_code and box.proposed_code != box.asset_code
    assert (box.capture_status, box.lifecycle_status, str(box.deployment_id)) == ("ADDED", "CONSTRUCTION", str(S["package"]))
    # the retired cable is kept; two new named cables join the boxes
    old = (await db.execute(text("SELECT deleted_at, attributes->>'retired_by_capture' FROM net_cables WHERE id = :i"),
                            {"i": S["cable_f2_f3"]})).one()
    assert old[0] is not None and old[1] == added["id"]
    ends = {(str(r.source_asset_id), str(r.dest_asset_id)): r for r in (await db.execute(text("""
        SELECT source_asset_id, dest_asset_id, asset_code, lifecycle_status FROM net_cables
        WHERE design_id = :d AND deleted_at IS NULL AND attributes->>'as_built_added' = :s
    """), {"d": S["design"], "s": added["id"]})).all()}
    assert set(ends) == {(str(S["f2"]), new_box), (new_box, str(S["f3"]))}
    assert all(r.asset_code and r.lifecycle_status == "CONSTRUCTION" for r in ends.values())
    # the capture now names its box; placing again changes nothing
    assert str((await capture_row(db, added["id"])).target_id) == new_box
    assert await chain.apply_package(db, await load(db), S["package"], admin) == []


async def test_what_is_outside_the_topology_is_flagged_not_applied(db, fx):
    admin, eng = fx.people["admin"], fx.people["engineer"]
    before = (await db.execute(text("SELECT count(*) FROM net_assets WHERE design_id = :d"), {"d": S["design"]})).scalar_one()
    full = await cap.submit_capture(db, T, eng, await load(db), {
        "action": "add", "new_type": "FAT", "linked_box_id": S["f1"], "field_id": "CH-FAT-FULL",
        "position": pt(0.0007), "package_id": S["package"]})
    reverse = await cap.submit_capture(db, T, eng, await load(db), {
        "action": "add", "new_type": "FDT", "linked_box_id": S["f1"], "field_id": "CH-FDT-REV",
        "position": pt(0.0006, 0.0003), "package_id": S["package"]})
    pole = await cap.submit_capture(db, T, eng, await load(db), {
        "action": "add", "new_type": "POLE", "field_id": "CH-POLE-1", "position": pt(0.0004, 0.0002),
        "package_id": S["package"]})
    for c in (full, reverse, pole):
        await rev.accept(db, T, admin, await load(db), c["id"])
    out = {r["submission_id"]: r for r in await chain.apply_package(db, await load(db), S["package"], admin)}
    assert not out[full["id"]]["applicable"] and out[full["id"]]["flags"][0]["code"] == "wing_over_limit"
    assert not out[reverse["id"]]["applicable"] and out[reverse["id"]]["flags"][0]["code"] == "outside_topology"
    assert out[pole["id"]]["placed"]["cables"] == []
    after = (await db.execute(text("SELECT count(*) FROM net_assets WHERE design_id = :d"), {"d": S["design"]})).scalar_one()
    assert after == before + 1                                          # the pole only
    flagged = await capture_row(db, full["id"])
    assert any(f["code"] == "wing_over_limit" for f in flagged.flags)
    assert len(await wing(db)) == 4
