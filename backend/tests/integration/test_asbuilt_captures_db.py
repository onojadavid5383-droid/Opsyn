# ============================================================
# OPSYN — tests/integration/test_asbuilt_captures_db.py
# Field collection & as-built capture, phase 4 (migration 0143, deployment/captures.py), against real PostGIS:
#   - a capture is one submission; nothing changes on the working rows until it is accepted
#   - status from distance: within 7 m INSTALLED, beyond ADJUSTED (never a variation); "no" is NOT_INSTALLED, and
#     cables at a not-installed box are flagged; an added box is ADDED with its type and linked box
#   - a recapture needs a reason; a capture by a collector of another team is a conflict, flagged on both sides
#   - accepting stages: asbuilt_geom and capture_status, the field id becomes the code (C.9), geom is untouched;
#     a later accepted capture supersedes the earlier one; an added box changes no row yet
#   - an item outside the collector's packages is refused; a field id used by another device is refused;
#     the same op id twice is one submission
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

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
from app.modules.deployment import captures as cap
from app.modules.deployment import service as deployment
from app.modules.deployment import submissions as sub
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


async def asset(db, key):
    return (await db.execute(text("""
        SELECT asset_code, proposed_code, capture_status, ST_AsText(geom) AS geom, ST_AsText(asbuilt_geom) AS asbuilt
        FROM net_assets WHERE id = :i"""), {"i": S[key]})).one()


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    admin, eng = out.people["admin"], out.people["engineer"]
    S["design"] = await ref.new_design(db, eng, "REF as-built captures")
    x, y = ref.X0 - 0.003, ref.Y0 - 0.006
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
    S["codes"] = {k: (await asset(db, k)).asset_code for k in ("fdt", "fat", "fat2")}
    # admin collects directly; the engineer through a team of their own
    await asg.assign(db, T, admin, S["package"], user_id=admin.id)
    dept = (await db.execute(text("SELECT department_id FROM staff_profiles WHERE user_id = :u"), {"u": eng.id})).scalar()
    team = (await db.execute(text("""INSERT INTO teams (id, tenant_id, name, department_id)
        VALUES (gen_random_uuid(), :t, 'REF capture team', :d) RETURNING id"""), {"t": T, "d": dept})).scalar_one()
    await db.execute(text("UPDATE staff_profiles SET team_id = :tm WHERE user_id = :u"), {"tm": team, "u": eng.id})
    await asg.assign(db, T, admin, S["package"], team_id=team)
    return out


async def test_statuses_come_from_distance_and_change_nothing_yet(db, fx):
    admin = fx.people["admin"]
    before = {k: await asset(db, k) for k in ("fdt", "fat", "fat2")}
    near = await cap.submit_capture(db, T, admin, await load(db), {
        "action": "capture", "item_id": S["fat"], "installed": True, "field_id": "SITE-FAT-001",
        "position": at("fat", M), "captured_at": "2026-11-25T09:00:00+01:00"}, "op-cap-1")
    assert near["payload"]["status"] == "INSTALLED" and near["needs_variation"] is False
    assert near["measure"]["value"] < 7 and near["measure"]["limit"] == 7.0
    assert near["captured_at"] is not None
    S["near"] = near["id"]
    far = await cap.submit_capture(db, T, admin, await load(db), {
        "action": "capture", "item_id": S["fat2"], "installed": True, "field_id": "SITE-FAT-002",
        "position": at("fat2", 18 * M)})
    assert far["payload"]["status"] == "ADJUSTED" and far["needs_variation"] is False and far["measure"]["value"] > 7
    S["far"] = far["id"]
    gone = await cap.submit_capture(db, T, admin, await load(db), {"action": "capture", "item_id": S["fdt"], "installed": False})
    assert gone["payload"] == {"status": "NOT_INSTALLED", "captured_at": None, "street": None}
    assert [f["code"] for f in gone["flags"]] == ["cables_at_not_installed_box"]
    S["gone"] = gone["id"]
    assert {k: await asset(db, k) for k in before} == before                # staged only on acceptance
    again = await cap.submit_capture(db, T, admin, await load(db), {
        "action": "capture", "item_id": S["fat"], "installed": True, "field_id": "SITE-FAT-001", "position": at("fat", M)},
        "op-cap-1")
    assert again["duplicate"] and again["id"] == S["near"]


async def test_recapture_needs_a_reason_and_another_team_is_a_conflict(db, fx):
    eng = fx.people["engineer"]
    item = {"action": "capture", "item_id": S["fat"], "installed": True, "field_id": "SITE-FAT-001B",
            "position": at("fat", 2 * M)}
    await refused(cap.submit_capture(db, T, eng, await load(db), item), 422, "needs a reason")
    other = await cap.submit_capture(db, T, eng, await load(db), {**item, "recapture_reason": "Label was misread"})
    assert [f["code"] for f in other["flags"]] == ["conflicting_capture"]
    first = next(x for x in await sub.listing(db, await load(db)) if x["id"] == S["near"])
    assert any(f["code"] == "conflicting_capture" and f["submission_id"] == other["id"] for f in first["flags"])
    S["conflict"] = other["id"]


async def test_accepting_stages_the_capture_and_a_later_one_supersedes(db, fx):
    admin = fx.people["admin"]
    await sub.reject(db, T, admin, await load(db), S["conflict"], "Picked the first capture on the map")
    accepted = await sub.accept(db, T, admin, await load(db), S["near"])
    assert accepted["status"] == "ACCEPTED"
    row = await asset(db, "fat")
    assert row.capture_status == "INSTALLED" and row.asset_code == "SITE-FAT-001"
    assert row.proposed_code == S["codes"]["fat"]                            # the design code is kept
    assert row.asbuilt is not None and row.geom.startswith("POINT") and row.asbuilt != row.geom   # geom untouched
    await sub.accept(db, T, admin, await load(db), S["gone"])
    assert (await asset(db, "fdt")).capture_status == "NOT_INSTALLED"
    # the same collector captures FAT again; once accepted, the first capture is history
    redo = await cap.submit_capture(db, T, admin, await load(db), {
        "action": "capture", "item_id": S["fat"], "installed": True, "field_id": "SITE-FAT-001",
        "position": at("fat", 3 * M), "recapture_reason": "Better GPS fix"})
    assert not any(f["code"] == "conflicting_capture" for f in redo["flags"])
    await sub.accept(db, T, admin, await load(db), redo["id"])
    listed = {x["id"]: x for x in await sub.listing(db, await load(db))}
    assert listed[S["near"]]["status"] == "SUPERSEDED" and listed[S["near"]]["superseded_by"] == redo["id"]


async def test_an_added_box_is_staged_without_touching_rows(db, fx):
    admin = fx.people["admin"]
    count = (await db.execute(text("SELECT count(*) FROM net_assets WHERE design_id = :d"), {"d": S["design"]})).scalar_one()
    added = await cap.submit_capture(db, T, admin, await load(db), {
        "action": "add", "new_type": "FAT", "linked_box_id": S["fat2"], "field_id": "SITE-FAT-NEW",
        "position": at("fat2", 0, 0.0004), "package_id": S["package"]})
    assert added["payload"]["status"] == "ADDED" and added["target_id"] is None
    await refused(cap.submit_capture(db, T, admin, await load(db), {
        "action": "add", "new_type": "FAT", "field_id": "SITE-FAT-NEW2", "position": at("fat2"),
        "package_id": S["package"]}), 422)                                     # a FAT names the box it connects to
    pole = await cap.submit_capture(db, T, admin, await load(db), {
        "action": "add", "new_type": "POLE", "field_id": "SITE-POLE-1", "position": at("fat2", 0, 0.0002),
        "package_id": S["package"]})
    assert pole["payload"]["linked_box_id"] is None
    await sub.accept(db, T, admin, await load(db), added["id"])
    assert (await db.execute(text("SELECT count(*) FROM net_assets WHERE design_id = :d"),
                             {"d": S["design"]})).scalar_one() == count


async def test_refusals(db, fx):
    admin = fx.people["admin"]
    # a field id another device already carries
    await refused(cap.submit_capture(db, T, admin, await load(db), {
        "action": "capture", "item_id": S["fat2"], "installed": True, "field_id": "SITE-FAT-001",
        "position": at("fat2", M), "recapture_reason": "x"}), 409, "already the code")
    await refused(cap.submit_capture(db, T, admin, await load(db), {
        "action": "capture", "item_id": S["fat2"], "installed": True, "field_id": "bad id!", "position": at("fat2"),
        "recapture_reason": "x"}), 422)
    outsider = (await db.execute(text("""
        SELECT u.id FROM users u WHERE u.tenant_id = :t AND u.id NOT IN (:a, :e)
          AND NOT EXISTS (SELECT 1 FROM staff_profiles sp JOIN package_assignments pa ON pa.team_id = sp.team_id
                          WHERE sp.user_id = u.id) LIMIT 1
    """), {"t": T, "a": admin.id, "e": fx.people["engineer"].id})).scalar()
    if outsider is not None:
        class Who:
            id = outsider
        await refused(cap.submit_capture(db, T, Who, await load(db), {
            "action": "capture", "item_id": S["fat2"], "installed": False}), 403, "not assigned to you")


async def test_progress_per_street_package_and_project(db, fx):
    """Phase 10 (deployment/field_progress.py): captured vs proposed; a team lead sees their team's packages."""
    from app.modules.deployment import field_progress as fp
    admin, eng = fx.people["admin"], fx.people["engineer"]
    await db.execute(text("UPDATE teams SET lead_user_id = :u WHERE name = 'REF capture team'"), {"u": eng.id})
    for who in (admin, eng):
        out = await fp.progress(db, T, who)
        pkg = next(p for proj in out["projects"] for p in proj["packages"] if p["package_id"] == str(S["package"]))
        # fdt not installed and fat installed are captured; fat2's capture and an added pole wait for review
        assert pkg["totals"] == {"proposed": 3, "captured": 2, "not_installed": 1, "added": 0, "waiting": 2}, pkg["totals"]
        assert sum(st["proposed"] for st in pkg["streets"]) == 3
    assert (await fp.progress(db, T, admin))["scope"] == "all"
