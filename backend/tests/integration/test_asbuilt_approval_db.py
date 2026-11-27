# ============================================================
# OPSYN — tests/integration/test_asbuilt_approval_db.py
# Field collection & as-built capture, phase 7 (deployment/asbuilt_approval.py), against real PostGIS. One package:
# wing A FDT → 1:9 → 1:9 → 1:8 (the 1:8 moved out, a new 1:9 added in the gap), wing B one FAT not installed.
#   - the as-built design goes to approval only once every box has a reviewed capture
#   - approving it: the added box is placed (verified by its capture), captured points become the geometry, the
#     moved 1:8's cables are rerouted, the not-installed FAT and its cable are left out, the package is accepted as
#     built (revision B) and the as-built BOQ waits for its own approval step (asbuilt.approve_boq)
#   - points are locked after approval
#   - the reviewer may also approve (decision D1)
#   - revoking the BOQ alone leaves the design approved; the BOQ is submitted again
#   - revoking the design revokes its BOQ too and reopens the package for review; both stay in the history with why;
#     the package can be adjusted and approved again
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
from app.modules.deployment import asbuilt_approval as aba
from app.modules.deployment import assignments as asg
from app.modules.deployment import capture_review as rev
from app.modules.deployment import captures as cap
from app.modules.deployment import service as deployment
from app.modules.design import operations, service
from scripts import seed_fttx_reference as ref
from tests.integration.field_helpers import inspector, install_and_verify, pass_final_inspection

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


def pt(dy, dx=0.0):
    x, y = S["origin"]
    return {"type": "Point", "coordinates": [x + dx, y + dy]}


async def package_state(db):
    return (await db.execute(text("SELECT status, asbuilt_version_id FROM deployments WHERE id = :p"),
                             {"p": S["package"]})).one()


async def boq_request(db, status="PENDING"):
    return (await db.execute(text("""
        SELECT r.id, r.status, s.feature_key FROM approval_requests r JOIN approval_steps s ON s.request_id = r.id
        WHERE r.design_id = :d AND r.subject_type = 'BOQ' AND r.payload->>'as_built' = 'true' AND r.status = :st
        ORDER BY r.submitted_at DESC LIMIT 1
    """), {"d": S["design"], "st": status})).first()


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    admin, eng = out.people["admin"], out.people["engineer"]
    S["design"] = await ref.new_design(db, eng, "REF as-built approval")
    S["origin"] = (ref.X0 - 0.007, ref.Y0 - 0.012)

    async def op(**body):
        return (await operations.apply_operation(db, T, eng, await load(db), body))["operation"]
    S["fdt"] = (await op(op="ADD_ASSET", asset_type="FDT", attributes={"splitter_ratio": "1:2"},
                         lng=pt(0)["coordinates"][0], lat=pt(0)["coordinates"][1]))["asset_id"]
    for k, dy, dx, ratio in (("f1", 0.0005, 0, "1:9"), ("f2", 0.0010, 0, "1:9"), ("f3", 0.0015, 0, "1:8"),
                             ("f4", 0.0005, 0.0006, "1:8")):
        S[k] = (await op(op="ADD_ASSET", asset_type="FAT", attributes={"splitter_ratio": ratio},
                         lng=pt(dy, dx)["coordinates"][0], lat=pt(dy, dx)["coordinates"][1]))["asset_id"]
    for a, b in (("fdt", "f1"), ("f1", "f2"), ("f2", "f3"), ("fdt", "f4")):
        await op(op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight", fiber_count=12,
                 **{"from": {"asset_id": S[a]}, "to": {"asset_id": S[b]}})
    for submit in (approval.submit_design, approval.submit_boq):
        r = await submit(db, T, eng, await load(db), None)
        for _ in range(2):
            await approval.decide(db, T, admin, str(r["id"]), "APPROVE", None)
    S["package"] = (await deployment.deploy(db, T, admin, await load(db), None))["deployment"]["id"]
    dept = (await db.execute(text("SELECT department_id FROM staff_profiles WHERE user_id = :u"), {"u": eng.id})).scalar()
    team = (await db.execute(text("""INSERT INTO teams (id, tenant_id, name, department_id)
        VALUES (gen_random_uuid(), :t, 'REF approval team', :d) RETURNING id"""), {"t": T, "d": dept})).scalar_one()
    await db.execute(text("UPDATE staff_profiles SET team_id = :tm WHERE user_id = :u"), {"tm": team, "u": eng.id})
    await asg.assign(db, T, admin, S["package"], team_id=team)
    S["f3_cables"] = list((await db.execute(text("""
        SELECT id FROM net_cables WHERE design_id = :d AND (source_asset_id = :a OR dest_asset_id = :a)
    """), {"d": S["design"], "a": S["f3"]})).scalars())
    return out


async def test_approval_waits_for_every_capture(db, fx):
    admin = fx.people["admin"]
    await refused(aba.submit(db, T, admin, await load(db), S["package"]), 409, "no accepted capture")


async def test_capture_review_and_tests(db, fx):
    admin, eng = fx.people["admin"], fx.people["engineer"]
    made = []
    for key, dy, dx in (("fdt", 0, 0), ("f1", 0.0005, 0), ("f2", 0.0010, 0), ("f3", 0.0022, 0)):
        made.append(await cap.submit_capture(db, T, eng, await load(db), {
            "action": "capture", "item_id": S[key], "installed": True, "field_id": f"AP-{key.upper()}",
            "position": pt(dy + 0.00001, dx)}))
    made.append(await cap.submit_capture(db, T, eng, await load(db), {"action": "capture", "item_id": S["f4"], "installed": False}))
    made.append(await cap.submit_capture(db, T, eng, await load(db), {
        "action": "add", "new_type": "FAT", "linked_box_id": S["f2"], "field_id": "AP-NEW", "position": pt(0.0016),
        "package_id": S["package"]}))
    assert [m["payload"]["status"] for m in made] == ["INSTALLED"] * 3 + ["ADJUSTED", "NOT_INSTALLED", "ADDED"]
    for m in made:
        await rev.accept(db, T, admin, await load(db), m["id"])
    # built items through install, tests and verification; f4 and its cable are never built
    cables = (await db.execute(text("""
        SELECT id FROM net_cables WHERE design_id = :d AND deleted_at IS NULL
          AND NOT (source_asset_id = :f4 OR dest_asset_id = :f4)
    """), {"d": S["design"], "f4": S["f4"]})).scalars().all()
    items = [{"kind": "asset", "id": str(S[k])} for k in ("fdt", "f1", "f2", "f3")] + [{"kind": "cable", "id": str(c)} for c in cables]
    out = await install_and_verify(db, T, admin, await load(db), items, accept=False)
    assert not out["refused"]
    await pass_final_inspection(db, T, await inspector(db, T, admin), await load(db), S["package"])


async def test_approving_the_design_applies_the_as_built(db, fx):
    admin = fx.people["admin"]
    req = await aba.submit(db, T, admin, await load(db), S["package"], "All captured")
    await refused(aba.submit(db, T, admin, await load(db), S["package"]), 409, "already waiting")
    decided = await approval.decide(db, T, admin, req["id"], "APPROVE", None)        # the reviewer approves (D1)
    assert decided["status"] == "APPROVED"
    S["design_request"] = req["id"]
    state = await package_state(db)
    assert state.status == "ACCEPTED" and state.asbuilt_version_id is not None
    # the moved 1:8 is where it was built, and its cables follow it
    f3 = (await db.execute(text("SELECT ST_AsGeoJSON(geom) FROM net_assets WHERE id = :i"), {"i": S["f3"]})).scalar_one()
    assert [round(v, 7) for v in json.loads(f3)["coordinates"]] == [round(v, 7) for v in pt(0.00221)["coordinates"]]
    ends = (await db.execute(text("""
        SELECT ST_AsGeoJSON(ST_EndPoint(geom)) FROM net_cables WHERE design_id = :d AND deleted_at IS NULL AND dest_asset_id = :a
    """), {"d": S["design"], "a": S["f3"]})).scalars().all()
    assert ends and all([round(v, 7) for v in json.loads(e)["coordinates"]] == [round(v, 7) for v in pt(0.00221)["coordinates"]]
                        for e in ends)
    # the added box: placed and verified by its capture
    new = (await db.execute(text("""
        SELECT lifecycle_status, attributes->>'verified_by_capture' FROM net_assets WHERE design_id = :d AND asset_code = 'AP-NEW'
    """), {"d": S["design"]})).one()
    assert new[0] == "VERIFIED" and new[1] == "true"
    history = await aba.history(db, await load(db), S["package"])
    assert history[-1]["kind"] == "design" and history[-1]["applied"]["rerouted"]
    boq = await boq_request(db)
    assert boq is not None and boq.feature_key == "asbuilt.approve_boq"
    S["boq"] = boq.id


async def test_points_are_locked_after_approval(db, fx):
    admin = fx.people["admin"]
    accepted = (await db.execute(text("""
        SELECT id FROM field_submissions WHERE deployment_id = :p AND target_id = :t AND status = 'ACCEPTED'
    """), {"p": S["package"], "t": S["f1"]})).scalar_one()
    await refused(rev.move(db, T, admin, await load(db), accepted, pt(0.0006), "late"), 409)


async def test_revoking_the_boq_alone_keeps_the_design(db, fx):
    admin = fx.people["admin"]
    await approval.decide(db, T, admin, str(S["boq"]), "APPROVE", None)
    await refused(aba.revoke(db, T, admin, await load(db), S["boq"], " "), 422)
    out = await aba.revoke(db, T, admin, await load(db), S["boq"], "Cable lengths were priced at the old rate")
    assert out["revoked"] == [str(S["boq"])] and (await package_state(db)).status == "ACCEPTED"
    baseline = (await db.execute(text("SELECT boq_status FROM project_boq WHERE approval_request_id = :r"),
                                 {"r": S["boq"]})).scalar_one()
    assert baseline == "revoked"
    again = await aba.resubmit_boq(db, T, admin, await load(db), S["package"], "Re-priced")
    assert again["status"] == "PENDING"
    S["boq2"] = again["id"]
    await refused(aba.resubmit_boq(db, T, admin, await load(db), S["package"]), 409, "already has")


async def test_revoking_the_design_revokes_its_boq_and_reopens_review(db, fx):
    admin = fx.people["admin"]
    out = await aba.revoke(db, T, admin, await load(db), S["design_request"], "The new 1:9's position is disputed")
    assert set(out["revoked"]) == {S["design_request"], S["boq2"]}
    state = await package_state(db)
    assert state.status == "IN_PROGRESS" and state.asbuilt_version_id is None
    history = {h["id"]: h for h in await aba.history(db, await load(db), S["package"])}
    assert history[S["design_request"]]["status"] == "REVOKED"
    assert history[S["design_request"]]["revoke_reason"] == "The new 1:9's position is disputed"
    assert history[S["boq2"]]["status"] == "REVOKED" and history[S["boq2"]]["revoke_reason"].startswith("With the as-built")
    # adjusted and approved again
    added = (await db.execute(text("""
        SELECT id FROM field_submissions WHERE deployment_id = :p AND payload->>'status' = 'ADDED' AND status = 'ACCEPTED'
    """), {"p": S["package"]})).scalar_one()
    await rev.move(db, T, admin, await load(db), added, pt(0.0017), "Measured again on site")
    req = await aba.submit(db, T, admin, await load(db), S["package"], "Resubmitted")
    assert (await approval.decide(db, T, admin, req["id"], "APPROVE", None))["status"] == "APPROVED"
    assert (await package_state(db)).status == "ACCEPTED"


async def test_the_as_built_boq_compares_proposed_and_built(db, fx):
    """Phase 8 (design/asbuilt_boq.py): proposed / as-built / difference, the difference named, per street."""
    from app.modules.design import asbuilt_boq
    out = await asbuilt_boq.for_package(db, T, await load(db), S["package"])
    assert [x["design_code"] and x["code"] for x in out["added"]] == ["AP-NEW"]
    assert len(out["not_installed"]) == 1 and out["not_installed"][0]["type"] == "FAT"
    by_type = {}
    for s in out["streets"]:
        t = by_type.setdefault(s["type"], [0, 0])
        t[0] += s["proposed"]
        t[1] += s["as_built"]
    assert by_type["FAT"] == [4, 4] and by_type["FDT"] == [1, 1]       # f4 out, the new 1:9 in
    why = sorted(c["why"] for c in out["cables"])
    assert why.count("added") == 2 and why.count("retired by an added box") == 1
    retired = next(c for c in out["cables"] if c["why"] == "retired by an added box")
    assert retired["proposed_m"] > 0 and retired["as_built_m"] is None
    cable = [ln for ln in out["lines"] if ln["unit"] == "m" and ln["code"] == "BOX_TO_BOX"]
    assert cable and all(ln["difference"] == round(ln["as_built"] - ln["proposed"], 1) for ln in cable)
    # the as-built BOQ request carries the same comparison
    payload = (await db.execute(text("""
        SELECT payload FROM approval_requests WHERE design_id = :d AND subject_type = 'BOQ' AND status = 'PENDING'
          AND payload->>'as_built' = 'true' ORDER BY submitted_at DESC LIMIT 1
    """), {"d": S["design"]})).scalar_one()
    assert payload["comparison"]["added"] == out["added"]
