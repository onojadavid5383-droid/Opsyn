# ============================================================
# OPSYN — tests/integration/test_containment_lifecycle_db.py
# Chunk 5.2 (DC-43) against real PostGIS: ducts are built like cables, and containment goes live with what it relates.
#   - a design's ducts are approved with it, released in a package, installed, tested (when the tenant requires a test
#     for ducts), verified, accepted and handed over; a duct with a required test missing can't be verified
#   - a cable in a duct waits for the duct's package; a box mounted on a pole waits for the pole's package (three
#     packages -- ducts, the pole, fibre -- so each rule shows on its own): handing the fibre over first is refused,
#     naming both packages it waits for
#   - after handover the duct is live (no design, ACTIVE, origin recorded, in the handover id_map) and the cable's
#     placement and the box's mounting point at the live rows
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
from app.modules.deployment import service as deployment
from app.modules.design import operations, service
from app.modules.gis import tiles
from app.modules.network import containment, timeline
from scripts import seed_fttx_reference as ref
from tests.integration.test_network_gis_db import decode_mvt, lnglat_to_tile
from tests.integration.field_helpers import OVERRIDE, inspector, pass_final_inspection, pass_required_tests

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


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    admin, eng = out.people["admin"], out.people["engineer"]
    S["admin"], S["insp"] = admin, await inspector(db, T, admin)
    # this tenant requires a proving (mandrel) test before a duct is verified
    await db.execute(text("""UPDATE tenants SET settings = jsonb_set(coalesce(settings, '{}'::jsonb), '{required_tests}',
                             coalesce(settings->'required_tests', '{}'::jsonb) || CAST(:r AS jsonb)) WHERE id = :t"""),
                     {"t": T, "r": json.dumps({"duct": {"DUCT": ["MANDREL"]}})})
    S["design"] = await ref.new_design(db, eng, "REF ducts lifecycle")
    x, y = ref.X0 + 0.004, ref.Y0 - 0.004

    async def op(**body):
        return (await operations.apply_operation(db, T, eng, await load(db), body))["operation"]
    S["mh1"] = (await op(op="ADD_ASSET", asset_type="MANHOLE", lng=x, lat=y))["asset_id"]
    S["mh2"] = (await op(op="ADD_ASSET", asset_type="MANHOLE", lng=x + 0.001, lat=y))["asset_id"]
    S["pole"] = (await op(op="ADD_ASSET", asset_type="POLE", lng=x + 0.0015, lat=y))["asset_id"]
    S["fat"] = (await op(op="ADD_ASSET", asset_type="FAT", lng=x + 0.0015, lat=y))["asset_id"]
    S["fdt"] = (await op(op="ADD_ASSET", asset_type="FDT", lng=x, lat=y + 0.0002))["asset_id"]
    S["duct"] = (await op(op="ADD_DUCT", subduct_count=2, **{"from": {"asset_id": S["mh1"]}, "to": {"asset_id": S["mh2"]}}))
    S["cable"] = (await op(op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight",
                           **{"from": {"asset_id": S["fdt"]}, "to": {"asset_id": S["fat"]}}))["cable_id"]
    await op(op="ROUTE_IN_DUCTS", cable_id=S["cable"], ducts=[{"duct_id": S["duct"]["duct_id"], "subduct": 1}])
    await op(op="MOUNT", asset_id=S["fat"], host_id=S["pole"])
    for submit in (approval.submit_design, approval.submit_boq):
        r = await submit(db, T, eng, await load(db), None)
        for _ in range(2):
            await approval.decide(db, T, admin, str(r["id"]), "APPROVE", None)
    S["civil"] = [{"kind": "asset", "id": S["mh1"]}, {"kind": "asset", "id": S["mh2"]},
                  {"kind": "duct", "id": S["duct"]["duct_id"]}]
    S["poles"] = [{"kind": "asset", "id": S["pole"]}]
    S["fibre"] = [{"kind": "asset", "id": S["fdt"]}, {"kind": "asset", "id": S["fat"]}, {"kind": "cable", "id": S["cable"]}]
    return out


async def test_ducts_are_approved_with_the_design_and_released_in_a_package(db, fx):
    assert (await db.execute(text("SELECT lifecycle_status FROM net_ducts WHERE id = :i"),
                             {"i": S["duct"]["duct_id"]})).scalar() == "APPROVED"
    civil = await deployment.deploy(db, T, S["admin"], await load(db), None, items=S["civil"], label="Civil works")
    S["civil_pkg"] = civil["deployment"]
    poles = await deployment.deploy(db, T, S["admin"], await load(db), None, items=S["poles"], label="Poles")
    S["poles_pkg"] = poles["deployment"]
    fibre = await deployment.deploy(db, T, S["admin"], await load(db), None, items=S["fibre"], label="Fibre")
    S["fibre_pkg"] = fibre["deployment"]
    row = (await db.execute(text("SELECT lifecycle_status, deployment_id::text FROM net_ducts WHERE id = :i"),
                            {"i": S["duct"]["duct_id"]})).one()
    assert tuple(row) == ("CONSTRUCTION", S["civil_pkg"]["id"])
    waits = (await deployment.progress(db, T, await load(db), S["fibre_pkg"]["id"]))["deployment"]["waiting_for"]
    assert sorted(waits) == sorted([S["civil_pkg"]["package_number"],      # the cable runs in the civil package's duct
                                    S["poles_pkg"]["package_number"]])     # the FAT is mounted on the poles package's pole


async def test_a_duct_is_built_tested_and_verified_like_a_cable(db, fx):
    design = await load(db)
    await deployment.advance(db, T, S["admin"], design, S["civil"], "install", None)
    refused = (await deployment.advance(db, T, S["admin"], await load(db), S["civil"], "verify", None, OVERRIDE))["refused"]
    assert [r["code"] for r in refused] == [S["duct"]["asset_code"]] and "MANDREL" in refused[0]["reason"]
    await pass_required_tests(db, T, S["admin"], await load(db), S["civil"])
    duct = [{"kind": "duct", "id": S["duct"]["duct_id"]}]                     # the rest of the civil works were verified
    assert not (await deployment.advance(db, T, S["admin"], await load(db), duct, "verify", None, OVERRIDE))["refused"]
    for items in (S["poles"], S["fibre"]):
        await deployment.advance(db, T, S["admin"], await load(db), items, "install", None)
        await pass_required_tests(db, T, S["admin"], await load(db), items)
        assert not (await deployment.advance(db, T, S["admin"], await load(db), items, "verify", None, OVERRIDE))["refused"]
    for pkg in (S["civil_pkg"], S["poles_pkg"], S["fibre_pkg"]):
        await pass_final_inspection(db, T, S["insp"], await load(db), pkg["id"])
        await deployment.accept_asbuilt(db, T, S["admin"], await load(db), package_id=pkg["id"])


async def test_the_cable_waits_for_its_duct_then_both_go_live_with_their_relations(db, fx):
    with pytest.raises(HTTPException) as exc:
        async with db.begin_nested():
            await deployment.promote(db, T, S["admin"], await load(db), package_id=S["fibre_pkg"]["id"])
    assert exc.value.status_code == 409
    assert S["civil_pkg"]["package_number"] in exc.value.detail and S["poles_pkg"]["package_number"] in exc.value.detail
    await deployment.promote(db, T, S["admin"], await load(db), package_id=S["poles_pkg"]["id"])
    civil = await deployment.promote(db, T, S["admin"], await load(db), package_id=S["civil_pkg"]["id"])
    assert civil["promoted"]["ducts"] == 1
    assert {"kind": "duct", "operational_id": S["duct"]["duct_id"], "change_kind": "ADD"}.items() <= \
        next(m for m in civil["handover"]["id_map"] if m["kind"] == "duct").items()
    await deployment.promote(db, T, S["admin"], await load(db), package_id=S["fibre_pkg"]["id"])
    duct = (await db.execute(text("SELECT design_id, origin_design_id::text, lifecycle_status FROM net_ducts WHERE id = :i"),
                             {"i": S["duct"]["duct_id"]})).one()
    assert tuple(duct) == (None, str(S["design"]), "ACTIVE")
    live = (await db.execute(text("""
        SELECT (SELECT count(*) FROM net_cable_ducts x JOIN net_cables c ON c.id = x.cable_id
                 WHERE x.cable_id = :c AND x.duct_id = :u AND c.design_id IS NULL),
               (SELECT count(*) FROM net_supports s JOIN net_assets h ON h.id = s.host_asset_id
                 WHERE s.asset_id = :f AND s.host_asset_id = :p AND h.design_id IS NULL)
    """), {"c": S["cable"], "u": S["duct"]["duct_id"], "f": S["fat"], "p": S["pole"]})).one()
    assert tuple(live) == (1, 1)
    trail = (await db.execute(text("SELECT action FROM network_audit_log WHERE entity_type = 'duct' AND entity_id = :i "
                                   "ORDER BY occurred_at"), {"i": S["duct"]["duct_id"]})).scalars().all()
    assert trail[0] == "create" and "promote" in trail


async def test_the_live_network_reads_and_records_containment(db, fx):
    admin = S["admin"]
    pole = await containment.asset_support(db, T, S["pole"])
    assert [c["id"] for c in pole["carries"]] == [S["fat"]] and pole["mounted_on"] is None
    assert (await containment.asset_support(db, T, S["fat"]))["mounted_on"]["id"] == S["pole"]
    assert {d["code"]: d["side"] for d in (await containment.asset_support(db, T, S["mh1"]))["ducts"]} ==         {S["duct"]["asset_code"]: "from"}
    placed = await containment.cable_ducts(db, T, S["cable"])
    assert [(x["duct_id"], x["subduct"], x["live"]) for x in placed] == [(S["duct"]["duct_id"], 1, True)]
    found = await containment.search_ducts(db, T, S["duct"]["asset_code"][:4].lower())
    assert S["duct"]["asset_code"] in [x["code"] for x in found]
    assert await containment.search_ducts(db, ref.TENANT_B, S["duct"]["asset_code"]) == []        # tenant-scoped
    d = await containment.duct(db, T, S["duct"]["duct_id"])
    assert (d["from"]["id"], d["to"]["id"], d["subduct_count"]) == (S["mh1"], S["mh2"], 2)
    assert [(c["id"], c["subduct"]) for c in d["cables"]] == [(S["cable"], 1)]
    # existing plant: recorded on the live rows, with an audit entry; the rules are the design's
    await containment.set_cable_ducts(db, T, admin, S["cable"], [{"duct_id": S["duct"]["duct_id"], "subduct": 2}])
    with pytest.raises(HTTPException) as exc:
        await containment.set_cable_ducts(db, T, admin, S["cable"], [{"duct_id": S["duct"]["duct_id"], "subduct": 3}])
    assert "sub-ducts 1 to 2" in exc.value.detail
    with pytest.raises(HTTPException) as exc:
        await containment.set_mount(db, T, admin, S["fat"], S["mh1"])
    assert "Only a pole" in exc.value.detail
    await containment.set_mount(db, T, admin, S["fat"], None)
    assert (await containment.asset_support(db, T, S["fat"]))["mounted_on"] is None
    trail = (await db.execute(text("""
        SELECT entity_type, changed_fields, old_data, new_data FROM network_audit_log
        WHERE entity_id IN (:c, :f) AND changed_fields && ARRAY['ducts', 'mounted_on'] ORDER BY occurred_at
    """), {"c": S["cable"], "f": S["fat"]})).all()
    assert [(t.entity_type, t.changed_fields, t.new_data) for t in trail] == [
        ("cable", ["ducts"], {"ducts": [f"{S['duct']['asset_code']} sub-duct 2"]}), ("asset", ["mounted_on"], {"mounted_on": None})]
    # a design row is not live: the live endpoints don't touch it
    with pytest.raises(HTTPException) as exc:
        await containment.duct(db, T, "00000000-0000-0000-0000-000000000000")
    assert exc.value.status_code == 404
    # the duct's own life reads like a cable's, and it is on the live map from street zoom only
    life = await timeline.timeline(db, T, "duct", S["duct"]["duct_id"])
    assert [e["kind"] for e in life["events"]][:3] == ["designed", "released", "installed"]
    assert "MANDREL test passed" not in [e["title"] for e in life["events"]]          # words, not codes
    assert "Mandrel test passed" in [e["title"] for e in life["events"]]
    lng, lat = (await db.execute(text("SELECT ST_X(ST_Centroid(geom)), ST_Y(ST_Centroid(geom)) FROM net_ducts WHERE id = :i"),
                                 {"i": S["duct"]["duct_id"]})).one()
    for z, seen in ((14, False), (17, True)):
        x, y = lnglat_to_tile(lng, lat, z)
        tile = decode_mvt(bytes((await db.execute(text(tiles.TILE_SQL), tiles.tile_params(T, z, x, y))).scalar_one() or b""))
        assert (S["duct"]["asset_code"] in {f.get("asset_code") for f in tile.get("ducts", [])}) is seen, z
    # another tenant's tile of the same place has no duct (chunk 6.1)
    other = decode_mvt(bytes((await db.execute(text(tiles.TILE_SQL), tiles.tile_params(ref.TENANT_B, 17, x, y))).scalar_one() or b""))
    assert S["duct"]["asset_code"] not in {f.get("asset_code") for f in other.get("ducts", [])}
