# ============================================================
# OPSYN — tests/integration/test_package_assignments_db.py
# Field collection & as-built capture, phase 3 (migration 0143, deployment/assignments.py), against real PostGIS:
#   - only holders of fieldwork.assign assign packages; a package goes to a team or one collector, not both
#   - assigning the same holder again returns the active assignment
#   - a collector holds packages assigned to them or to their team; my_packages lists them with progress
#   - an item outside the collector's packages is refused; an item in one is allowed (ASSIGNED)
#   - ending an assignment needs a reason and opens a 48-hour grace window (GRACE), after which the standing is NONE
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import datetime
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


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    admin, eng = out.people["admin"], out.people["engineer"]
    S["design"] = await ref.new_design(db, eng, "REF package assignments")
    x, y = ref.X0 - 0.003, ref.Y0 - 0.004

    async def op(**body):
        return (await operations.apply_operation(db, T, eng, await load(db), body))["operation"]
    S["fdt"] = (await op(op="ADD_ASSET", asset_type="FDT", lng=x, lat=y))["asset_id"]
    S["fat"] = (await op(op="ADD_ASSET", asset_type="FAT", lng=x, lat=y + 0.0008))["asset_id"]
    await op(op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight", fiber_count=12,
             **{"from": {"asset_id": S["fdt"]}, "to": {"asset_id": S["fat"]}})
    for submit in (approval.submit_design, approval.submit_boq):
        r = await submit(db, T, eng, await load(db), None)
        for _ in range(2):
            await approval.decide(db, T, admin, str(r["id"]), "APPROVE", None)
    S["package"] = (await deployment.deploy(db, T, admin, await load(db), None))["deployment"]["id"]
    # a field team holding the engineer
    dept = (await db.execute(text("SELECT department_id FROM staff_profiles WHERE user_id = :u"), {"u": eng.id})).scalar()
    assert dept is not None, "the reference engineer needs a staff profile"
    S["team"] = (await db.execute(text("""
        INSERT INTO teams (id, tenant_id, name, department_id) VALUES (gen_random_uuid(), :t, 'REF field team A', :d)
        RETURNING id"""), {"t": T, "d": dept})).scalar_one()
    await db.execute(text("UPDATE staff_profiles SET team_id = :tm WHERE user_id = :u"), {"tm": S["team"], "u": eng.id})
    return out


async def test_only_the_data_department_assigns_and_to_one_holder(db, fx):
    admin, eng = fx.people["admin"], fx.people["engineer"]
    if not await approval.can(db, eng, "fieldwork.assign"):
        await refused(asg.assign(db, T, eng, S["package"], user_id=admin.id), 403, "fieldwork.assign")
    await refused(asg.assign(db, T, admin, S["package"]), 422)
    await refused(asg.assign(db, T, admin, S["package"], team_id=S["team"], user_id=admin.id), 422)
    direct = await asg.assign(db, T, admin, S["package"], user_id=admin.id)
    again = await asg.assign(db, T, admin, S["package"], user_id=admin.id)
    assert not direct["reused"] and again["reused"] and again["id"] == direct["id"]
    S["direct"] = direct["id"]
    team = await asg.assign(db, T, admin, S["package"], team_id=S["team"])
    assert team["team_name"] == "REF field team A"
    S["team_assignment"] = team["id"]
    assert len(await asg.listing(db, T, S["package"])) == 2


async def test_a_collector_holds_packages_by_team_or_directly(db, fx):
    admin, eng = fx.people["admin"], fx.people["engineer"]
    assert set(await asg.collectors(db, S["package"])) >= {admin.id, eng.id}
    mine = await asg.my_packages(db, T, eng.id)
    pkg = next(p for p in mine if p["package_id"] == str(S["package"]))
    assert pkg["standing"] == "ASSIGNED" and pkg["items"] == 2 and pkg["captured"] == 0
    assert (await asg.item_standing(db, eng.id, S["design"], S["fat"]))["standing"] == "ASSIGNED"
    # someone holding nothing is refused
    other = (await db.execute(text("""
        SELECT u.id FROM users u WHERE u.tenant_id = :t AND u.id NOT IN (:a, :e)
          AND NOT EXISTS (SELECT 1 FROM staff_profiles sp WHERE sp.user_id = u.id AND sp.team_id = :tm) LIMIT 1
    """), {"t": T, "a": admin.id, "e": eng.id, "tm": S["team"]})).scalar()
    if other is not None:
        await refused(asg.item_standing(db, other, S["design"], S["fat"]), 403, "not assigned to you")


async def test_ending_an_assignment_opens_a_grace_window(db, fx):
    admin, eng = fx.people["admin"], fx.people["engineer"]
    await refused(asg.end(db, T, admin, S["team_assignment"], "  "), 422)
    ended = await asg.end(db, T, admin, S["team_assignment"], "Team B takes the package over")
    assert ended["ended_at"] is not None and ended["end_reason"] == "Team B takes the package over"
    grace = datetime.datetime.fromisoformat(ended["grace_until"]) - datetime.datetime.fromisoformat(ended["ended_at"])
    assert grace == datetime.timedelta(hours=48)
    await refused(asg.end(db, T, admin, S["team_assignment"], "again"), 409)
    now = await asg.standing(db, eng.id, S["package"])
    assert now["standing"] == "GRACE" and now["ended_at"] is not None
    later = await asg.standing(db, eng.id, S["package"], at=datetime.datetime.now(datetime.UTC) + datetime.timedelta(hours=49))
    assert later["standing"] == "NONE"
    # the direct assignment is untouched
    assert (await asg.standing(db, admin.id, S["package"]))["standing"] == "ASSIGNED"
    mine = {p["package_id"]: p for p in await asg.my_packages(db, T, eng.id)}
    assert mine[str(S["package"])]["standing"] == "GRACE"


async def test_a_package_not_in_construction_is_not_assigned(db, fx):
    admin = fx.people["admin"]
    await db.execute(text("SAVEPOINT closed"))
    await db.execute(text("UPDATE deployments SET status = 'ACCEPTED', accepted_at = now() WHERE id = :d"), {"d": S["package"]})
    await refused(asg.assign(db, T, admin, S["package"], team_id=S["team"]), 409, "only packages in construction")
    await db.execute(text("ROLLBACK TO SAVEPOINT closed"))


async def test_after_reassignment_arrivals_are_flagged_and_the_window_closes(db, fx):
    """Phase 9: the collector is told; every arrival in the window is flagged, a capture timed after the
    reassignment more so; the sweep closes the window, after which captures are refused and access is removed."""
    from app.modules.deployment import captures as cap
    from app.modules.field_collection import capture_publication
    eng = fx.people["engineer"]
    told = (await db.execute(text("""
        SELECT title, body FROM notifications WHERE recipient_id = :u AND type = 'field_assignment' ORDER BY created_at DESC
    """), {"u": eng.id})).first()
    assert told is not None and "reassigned" in told.title and "48" not in told.title and "stays open until" in told.body
    ended = datetime.datetime.fromisoformat(next(a for a in await asg.listing(db, T, S["package"])
                                                 if a["id"] == S["team_assignment"])["ended_at"])
    x, y = (await db.execute(text("SELECT ST_X(geom), ST_Y(geom) FROM net_assets WHERE id = :i"), {"i": S["fat"]})).one()
    late = await cap.submit_capture(db, T, eng, await load(db), {
        "action": "capture", "item_id": S["fat"], "installed": True, "field_id": "GR-FAT-1",
        "position": {"type": "Point", "coordinates": [x, y]},
        "captured_at": (ended + datetime.timedelta(minutes=5)).isoformat()})
    codes = [f["code"] for f in late["flags"]]
    assert "submitted_after_reassignment" in codes and "captured_after_reassignment" in codes
    early = await cap.submit_capture(db, T, eng, await load(db), {
        "action": "capture", "item_id": S["fdt"], "installed": False,
        "captured_at": (ended - datetime.timedelta(minutes=5)).isoformat()})
    assert [f["code"] for f in early["flags"]].count("captured_after_reassignment") == 0
    assert "submitted_after_reassignment" in [f["code"] for f in early["flags"]]
    # the sweep, run as if 49 hours later
    later = datetime.datetime.now(datetime.UTC) + datetime.timedelta(hours=49)
    assert await asg.expire(db, now=later) == 1
    assert await asg.expire(db, now=later) == 0
    row = next(a for a in await asg.listing(db, T, S["package"]) if a["id"] == S["team_assignment"])
    assert row["expired_at"] is not None and row["access_revoked_at"] is None
    closed = (await db.execute(text("""
        SELECT count(*) FROM notifications WHERE recipient_id = :u AND type = 'field_assignment' AND title LIKE 'Access to %'
    """), {"u": eng.id})).scalar_one()
    assert closed == 1
    # no form was published for this package, so there is no Central access left: the sync records it removed
    assert await capture_publication.sync_access(db, T, S["package"], runtime=None) == []
    row = next(a for a in await asg.listing(db, T, S["package"]) if a["id"] == S["team_assignment"])
    assert row["access_revoked_at"] is not None
