# ============================================================
# OPSYN — tests/integration/test_capture_review_db.py
# Field collection & as-built capture, phase 5 (deployment/capture_review.py), against real PostGIS:
#   - nobody reviews their own capture; review needs asbuilt.review
#   - a reviewer moves a point with a reason: the collector's point is kept, every move is recorded, the status is
#     worked out again (beyond 7 m ADJUSTED, back within INSTALLED); a not-installed item has no point to move
#   - a reroute is approved only for an item installed within the threshold
#   - accepting stages the moved point, not the captured one
#   - conflicting captures are listed together; picking one accepts it and rejects the others
#   - points are locked once the package is no longer in construction
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import json
import os

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.approval import service as approval
from app.modules.deployment import assignments as asg
from app.modules.deployment import capture_review as rev
from app.modules.deployment import captures as cap
from app.modules.deployment import service as deployment
from app.modules.design import operations, service
from scripts import seed_fttx_reference as ref

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]
T = ref.TENANT_A
S: dict = {}
M = 0.00001                     # ~1.1 m in degrees here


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


async def refused(coro, code, words=None):
    with pytest.raises(HTTPException) as e:
        await coro
    assert e.value.status_code == code, e.value.detail
    if words:
        assert words in str(e.value.detail), e.value.detail


def at(key, dx=0.0, dy=0.0):
    x, y = S["xy"][key]
    return {"type": "Point", "coordinates": [x + dx, y + dy]}


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    admin, eng = out.people["admin"], out.people["engineer"]
    S["design"] = await ref.new_design(db, eng, "REF capture review")
    x, y = ref.X0 - 0.003, ref.Y0 - 0.008
    S["xy"] = {"fdt": (x, y), "fat": (x, y + 0.0008), "fat2": (x + 0.0006, y + 0.0008)}

    async def op(**body):
        return (await operations.apply_operation(db, T, eng, await load(db), body))["operation"]
    for k in ("fdt", "fat", "fat2"):
        S[k] = (await op(op="ADD_ASSET", asset_type=k.rstrip("2").upper(), lng=S["xy"][k][0], lat=S["xy"][k][1]))["asset_id"]
    for a, b in (("fdt", "fat"), ("fdt", "fat2")):
        await op(op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight", fiber_count=12,
                 **{"from": {"asset_id": S[a]}, "to": {"asset_id": S[b]}})
    for submit in (approval.submit_design, approval.submit_boq):
        r = await submit(db, T, eng, await load(db), None)
        for _ in range(2):
            await approval.decide(db, T, admin, str(r["id"]), "APPROVE", None)
    S["package"] = (await deployment.deploy(db, T, admin, await load(db), None))["deployment"]["id"]
    await asg.assign(db, T, admin, S["package"], user_id=admin.id)
    dept = (await db.execute(text("SELECT department_id FROM staff_profiles WHERE user_id = :u"), {"u": eng.id})).scalar()
    team = (await db.execute(text("""INSERT INTO teams (id, tenant_id, name, department_id)
        VALUES (gen_random_uuid(), :t, 'REF review team', :d) RETURNING id"""), {"t": T, "d": dept})).scalar_one()
    await db.execute(text("UPDATE staff_profiles SET team_id = :tm WHERE user_id = :u"), {"tm": team, "u": eng.id})
    await asg.assign(db, T, admin, S["package"], team_id=team)
    return out


async def test_a_reviewer_moves_a_point_and_the_status_follows(db, fx):
    admin, eng = fx.people["admin"], fx.people["engineer"]
    c = await cap.submit_capture(db, T, eng, await load(db), {
        "action": "capture", "item_id": S["fat"], "installed": True, "field_id": "REV-FAT-1", "position": at("fat", M)})
    assert c["payload"]["status"] == "INSTALLED"
    S["fat_capture"] = c["id"]
    await refused(rev.accept(db, T, eng, await load(db), c["id"]), 403)                       # own capture (or no right)
    await refused(rev.move(db, T, admin, await load(db), c["id"], at("fat", 20 * M), " "), 422)
    moved = await rev.move(db, T, admin, await load(db), c["id"], at("fat", 20 * M), "Pole is across the road")
    assert moved["payload"]["status"] == "ADJUSTED" and moved["measure"]["value"] > 7
    assert moved["payload"]["geometry"] == at("fat", M)                                         # the collector's point
    assert moved["payload"]["moved_geometry"] == at("fat", 20 * M)
    await refused(rev.reroute(db, T, admin, await load(db), c["id"], True), 409)               # ADJUSTED reroutes anyway
    back = await rev.move(db, T, admin, await load(db), c["id"], at("fat", 3 * M), "Measured again")
    assert back["payload"]["status"] == "INSTALLED"
    assert (await rev.reroute(db, T, admin, await load(db), c["id"], True))["id"] == c["id"]
    q = await rev.queue(db, T, await load(db))
    mine = next(i for i in q["captures"] if i["id"] == c["id"])
    assert mine["reroute_approved"] is True and len(mine["moves"]) == 2
    assert mine["moves"][0]["original"]["coordinates"] == at("fat", M)["coordinates"]
    assert mine["moves"][1]["original"]["coordinates"] == at("fat", 20 * M)["coordinates"]
    assert mine["designed"] is not None and mine["collector"] is not None


async def test_accepting_stages_the_moved_point(db, fx):
    admin = fx.people["admin"]
    await rev.accept(db, T, admin, await load(db), S["fat_capture"])
    staged = (await db.execute(text("SELECT ST_AsGeoJSON(asbuilt_geom), capture_status FROM net_assets WHERE id = :i"),
                               {"i": S["fat"]})).one()
    coords = json.loads(staged[0])["coordinates"]
    assert [round(v, 7) for v in coords] == [round(v, 7) for v in at("fat", 3 * M)["coordinates"]]
    assert staged[1] == "INSTALLED"


async def test_conflicts_are_listed_and_picking_one_rejects_the_rest(db, fx):
    admin, eng = fx.people["admin"], fx.people["engineer"]
    theirs = await cap.submit_capture(db, T, eng, await load(db), {
        "action": "capture", "item_id": S["fat2"], "installed": True, "field_id": "REV-FAT-2", "position": at("fat2", M)})
    mine = await cap.submit_capture(db, T, admin, await load(db), {
        "action": "capture", "item_id": S["fat2"], "installed": True, "field_id": "REV-FAT-2B", "position": at("fat2", 2 * M),
        "recapture_reason": "Second team checked it"})
    q = await rev.queue(db, T, await load(db), S["package"])
    assert {"item_id": str(S["fat2"]), "captures": [theirs["id"], mine["id"]]} in q["conflicts"]
    picked = await rev.pick(db, T, admin, await load(db), theirs["id"], "Matches the photo")
    assert picked["status"] == "ACCEPTED"
    after = {i["id"]: i for i in (await rev.queue(db, T, await load(db)))["captures"]}
    assert after[mine["id"]]["review_status"] == "REJECTED"
    S["gone"] = (await cap.submit_capture(db, T, eng, await load(db), {
        "action": "capture", "item_id": S["fdt"], "installed": False}))["id"]
    await refused(rev.move(db, T, admin, await load(db), S["gone"], at("fdt"), "x"), 409, "no point")


async def test_points_lock_when_the_package_leaves_construction(db, fx):
    admin = fx.people["admin"]
    await db.execute(text("SAVEPOINT locked"))
    await db.execute(text("UPDATE deployments SET status = 'ACCEPTED', accepted_at = now() WHERE id = :d"), {"d": S["package"]})
    # another package keeps the design open, so the lock is the package's own
    await refused(rev.move(db, T, admin, await load(db), S["fat_capture"], at("fat"), "late"), 409)
    await db.execute(text("ROLLBACK TO SAVEPOINT locked"))
