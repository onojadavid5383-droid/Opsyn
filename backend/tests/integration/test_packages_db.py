# ============================================================
# OPSYN — tests/integration/test_packages_db.py
# Chunk 4.4 against real PostGIS (migration 0130, DC-40, DC-41, DC-42): one approved design built as several packages.
#
# The design: the live closure feeds two FDTs (a closure-to-FDT cable each); each FDT feeds a FAT (box-to-box); the live
# pole is reused. Expected by hand:
#   proposals     "Feeder side" = the 2 closure-to-FDT cables + the pole reuse; one "<FDT> area" per FDT = FDT + FAT +
#                 its box-to-box cable; every unreleased item in exactly one proposal
#   release       named items only; the rest stays unreleased (still APPROVED, no package); an item can't be released
#                 twice; nothing is left behind by a refused release
#   dependencies  an FDT area depends on the feeder side (its FDT is where a feeder-side cable ends): upstream first.
#                 By hand: needs a reason; a cycle is refused
#   scope         a field step follows the item's own package; with two packages in construction, package-level
#                 actions (inspection, acceptance, handover, materials) must name the package
#   DC-42         the area package is built, inspected and ACCEPTED while the feeder side is not in service; its
#                 handover is refused until then; afterwards it goes through
#   partial       handing over one package moves only its items to the live network; the design stays APPROVED until
#                 its last item is live, then DEPLOYED; each package has its own as-built BOQ of its own items, and
#                 two of them can be in review at once; quantities are per package
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import os
import uuid
from decimal import Decimal

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.approval import service as approval
from app.modules.deployment import inspections, materials, packages, quantities
from app.modules.deployment import service as deployment
from app.modules.design import operations, service
from app.modules.network import topology_service
from scripts import seed_fttx_reference as ref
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


async def refused(db, coro, code: int, needle: str = "") -> str:
    sp = await db.begin_nested()
    try:
        with pytest.raises(HTTPException) as exc:
            await coro
        assert exc.value.status_code == code and needle in str(exc.value.detail), exc.value.detail
        return str(exc.value.detail)
    finally:
        await sp.rollback()


def items(*pairs):
    return [{"kind": k, "id": str(i)} for k, i in pairs]


async def state(db, table: str, rid) -> tuple:
    r = (await db.execute(text(f"SELECT lifecycle_status, deployment_id, design_id FROM {table} WHERE id = :i"),
                          {"i": rid})).one()
    return r.lifecycle_status, r.deployment_id, r.design_id


async def build_and_accept(db, fx, package_id, its):
    """Install, test, verify the package's items; a second person's FINAL inspection; accept as built."""
    admin = fx.people["admin"]
    todo = []
    for i in its:                                    # some were installed by an earlier step
        table = "net_assets" if i["kind"] == "asset" else "net_cables"
        if (await state(db, table, uuid.UUID(i["id"])))[0] == "CONSTRUCTION":
            todo.append(i)
    if todo:
        out = await deployment.advance(db, T, admin, await load(db), todo, "install", None)
        assert not out["refused"], out["refused"]
    await pass_required_tests(db, T, admin, await load(db), its)
    out = await deployment.advance(db, T, admin, await load(db), its, "verify", None, OVERRIDE)
    assert not out["refused"], out["refused"]
    await pass_final_inspection(db, T, fx.people["inspector"], await load(db), package_id)
    return await deployment.accept_asbuilt(db, T, admin, await load(db), None, package_id)


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    admin, eng = out.people["admin"], out.people["engineer"]
    out.people["inspector"] = await inspector(db, T, admin)
    await db.execute(text("UPDATE projects SET ticket_number = 'PRJ-2026-0044' WHERE id = :p"), {"p": ref.PROJECT_A})
    S["design"] = await ref.new_design(db, eng, "REF packages")
    x, y = ref.X0 + 0.0004, ref.Y0 + ref.D + 0.00004

    async def op(**body):
        return (await operations.apply_operation(db, T, eng, await load(db), body))["operation"]

    async def cable(category, a, b):
        before = set((await db.execute(text("SELECT id FROM net_cables WHERE design_id = :d"), {"d": S["design"]})).scalars())
        await op(op="DRAW_CABLE", cable_category=category, route="straight", **{"from": {"asset_id": str(a)}, "to": {"asset_id": str(b)}})
        after = set((await db.execute(text("SELECT id FROM net_cables WHERE design_id = :d"), {"d": S["design"]})).scalars())
        return (after - before).pop()

    for n, dx in ((1, 0.0), (2, 0.0012)):
        S[f"fdt{n}"] = uuid.UUID((await op(op="ADD_ASSET", asset_type="FDT", lng=x + dx, lat=y))["asset_id"])
        S[f"fat{n}"] = uuid.UUID((await op(op="ADD_ASSET", asset_type="FAT", lng=x + dx + 0.0005, lat=y))["asset_id"])
        S[f"feed{n}"] = await cable("CLOSURE_FDT", out.closure, S[f"fdt{n}"])
        S[f"b2b{n}"] = await cable("BOX_TO_BOX", S[f"fdt{n}"], S[f"fat{n}"])
    await op(op="REUSE_ASSET", asset_id=str(out.pole))
    S["reuse"] = (await db.execute(text("SELECT id FROM design_asset_refs WHERE design_id = :d"), {"d": S["design"]})).scalar_one()
    S["code"] = {r.id: r.asset_code for r in (await db.execute(text(
        "SELECT id, asset_code FROM net_assets WHERE design_id = :d"), {"d": S["design"]})).all()}
    for submit in (approval.submit_design, approval.submit_boq):
        r = await submit(db, T, eng, await load(db), None)
        for _ in range(2):
            await approval.decide(db, T, admin, str(r["id"]), "APPROVE", None)
    S["feeder_items"] = items(("cable", S["feed1"]), ("cable", S["feed2"]), ("change", S["reuse"]))
    S["area1_items"] = items(("asset", S["fdt1"]), ("asset", S["fat1"]), ("cable", S["b2b1"]))
    S["area2_items"] = items(("asset", S["fdt2"]), ("asset", S["fat2"]), ("cable", S["b2b2"]))
    return out


async def test_packages_are_proposed_by_fdt_area_with_the_feeder_side_first(db, fx):
    got = await packages.propose(db, S["design"])
    assert [p["label"] for p in got] == ["Feeder side", f"{S['code'][S['fdt1']]} area", f"{S['code'][S['fdt2']]} area"]
    ids = lambda p: {(i["kind"], i["id"]) for i in p["items"]}        # noqa: E731
    want = lambda its: {(i["kind"], i["id"]) for i in its}            # noqa: E731
    assert ids(got[0]) == want(S["feeder_items"]) and got[0]["counts"] == {"asset": 0, "cable": 2, "change": 1}
    assert ids(got[1]) == want(S["area1_items"]) and ids(got[2]) == want(S["area2_items"])
    everything = [i for p in got for i in p["items"]]
    assert len(everything) == 9 and len({(i["kind"], i["id"]) for i in everything}) == 9      # each item once


async def test_a_release_takes_only_its_items_and_refuses_cleanly(db, fx):
    admin = fx.people["admin"]
    await refused(db, deployment.deploy(db, T, admin, await load(db), None, items=[]), 422, "Choose what this package contains")
    await refused(db, deployment.deploy(db, T, admin, await load(db), None, items=items(("asset", uuid.uuid4()))), 404, "not part of this design")
    await refused(db, deployment.deploy(db, T, admin, await load(db), None, items=items(("change", S["reuse"]))), 422,
                  "at least one device or cable")
    p = await deployment.deploy(db, T, admin, await load(db), "feeder crew", items=S["feeder_items"], label="Feeder side")
    S["pkg1"] = uuid.UUID(p["deployment"]["id"])
    assert p["deployment"]["label"] == "Feeder side" and p["items"] == 2 and p["deployment"]["waiting_for"] == []
    assert [(x["package_number"], x["items"], x["status"]) for x in p["packages"]] == [(p["deployment"]["package_number"], 2, "IN_PROGRESS")]
    assert p["release"] == {**p["release"], "can_release": True, "unreleased": 6, "unreleased_changes": 0}
    assert await state(db, "net_cables", S["feed1"]) == ("CONSTRUCTION", S["pkg1"], S["design"])
    assert await state(db, "net_assets", S["fdt1"]) == ("APPROVED", None, S["design"])           # not released
    assert (await db.execute(text("SELECT deployment_id FROM design_asset_refs WHERE id = :i"), {"i": S["reuse"]})).scalar_one() == S["pkg1"]
    await refused(db, deployment.deploy(db, T, admin, await load(db), None, items=items(("cable", S["feed1"]))), 409,
                  "already released in a package")
    # a design with packages can't go back to editing
    await refused(db, approval.reopen(db, T, fx.people["engineer"], await load(db)), 409, "can't be reopened")
    # a refused release left nothing behind
    assert (await db.execute(text("SELECT count(*) FROM deployments WHERE design_id = :d"), {"d": S["design"]})).scalar_one() == 1


async def test_an_fdt_area_depends_on_the_feeder_side_and_cycles_are_refused(db, fx):
    admin = fx.people["admin"]
    p = await deployment.deploy(db, T, admin, await load(db), None, items=S["area1_items"], label="Area 1")
    S["pkg2"] = uuid.UUID(p["deployment"]["id"])
    n1 = (await db.execute(text("SELECT package_number FROM deployments WHERE id = :p"), {"p": S["pkg1"]})).scalar_one()
    S["n1"], S["n2"] = n1, p["deployment"]["package_number"]
    assert p["deployment"]["waiting_for"] == [n1]                                  # upstream first
    mine = next(x for x in p["packages"] if x["id"] == str(S["pkg2"]))
    assert [(d["package_number"], d["origin"], d["in_service"]) for d in mine["depends_on"]] == [(n1, "connectivity", False)]
    assert next(x for x in p["packages"] if x["id"] == str(S["pkg1"]))["depends_on"] == []
    # by hand: a reason is required; the reverse would be a cycle
    await refused(db, packages.add_dependency(db, T, admin, await load(db), S["pkg1"], S["pkg2"], " "), 422, "Say why")
    await refused(db, packages.add_dependency(db, T, admin, await load(db), S["pkg1"], S["pkg1"], "x"), 422, "itself")
    msg = await refused(db, packages.add_dependency(db, T, admin, await load(db), S["pkg1"], S["pkg2"], "Wrong way round"),
                        409, "before the other")
    assert n1 in msg and S["n2"] in msg
    assert (await db.execute(text("SELECT count(*) FROM deployment_dependencies WHERE origin = 'manual' AND deployment_id = :p"),
                             {"p": S["pkg1"]})).scalar_one() == 0


async def test_field_steps_follow_the_item_and_package_actions_must_name_the_package(db, fx):
    admin = fx.people["admin"]
    out = await deployment.advance(db, T, admin, await load(db), items(("cable", S["feed1"]), ("asset", S["fdt1"]), ("asset", S["fdt2"])),
                                   "install", None)
    assert {c["code"] for c in out["changed"]} == {S["code"][S["fdt1"]]} | {
        (await db.execute(text("SELECT asset_code FROM net_cables WHERE id = :c"), {"c": S["feed1"]})).scalar_one()}
    assert [(r["code"], r["reason"]) for r in out["refused"]] == [(S["code"][S["fdt2"]], "It is not released in a package yet")]
    for call in (inspections.record_inspection(db, T, fx.people["inspector"], await load(db), "FINAL", "PASS"),
                 deployment.accept_asbuilt(db, T, admin, await load(db)),
                 materials.record(db, T, admin, await load(db), str(uuid.uuid4()), "ISSUE", "1")):
        assert S["n1"] in await refused(db, call, 409, "say which")
    S["insp_ok"] = await inspections.record_inspection(db, T, fx.people["inspector"], await load(db), "SAFETY", "PASS", None, S["pkg2"])
    assert (await db.execute(text("SELECT deployment_id FROM field_inspections WHERE id = :i"),
                             {"i": uuid.UUID(S["insp_ok"]["id"])})).scalar_one() == S["pkg2"]


async def test_a_downstream_package_is_accepted_but_not_handed_over_before_its_upstream(db, fx):
    admin = fx.people["admin"]
    p = await build_and_accept(db, fx, S["pkg2"], S["area1_items"])
    assert p["deployment"]["status"] == "ACCEPTED" and p["deployment"]["waiting_for"] == [S["n1"]]
    assert p["ready_to_promote"] is False                                          # DC-42
    # its as-built BOQ counts its own items only
    keys = set((await db.execute(text("""
        SELECT i.line_key FROM boq_items i JOIN project_boq b ON b.id = i.boq_id
        WHERE b.as_built_deployment_id = :p AND i.item_source <> 'product'
    """), {"p": S["pkg2"]})).scalars())
    assert any(k.startswith("cable|BOX_TO_BOX|") for k in keys) and "asset|FDT" in keys
    assert not any(k.startswith("cable|CLOSURE_FDT|") for k in keys), keys
    one_fdt = (await db.execute(text("""
        SELECT i.quantity FROM boq_items i JOIN project_boq b ON b.id = i.boq_id
        WHERE b.as_built_deployment_id = :p AND i.line_key = 'asset|FDT'
    """), {"p": S["pkg2"]})).scalar_one()
    assert Decimal(one_fdt) == 1                                                   # the design has two FDTs
    msg = await refused(db, deployment.promote(db, T, admin, await load(db), S["pkg2"]), 409, "can't be handed over yet")
    assert S["n1"] in msg and "not in service" in msg
    assert await state(db, "net_assets", S["fdt1"]) == ("VERIFIED", S["pkg2"], S["design"])      # nothing went live
    assert S["n2"] in await refused(db, deployment.promote(db, T, admin, await load(db)), 409, "say which one to hand over")


async def test_partial_handover_moves_only_that_package(db, fx):
    admin = fx.people["admin"]
    await build_and_accept(db, fx, S["pkg1"], [i for i in S["feeder_items"] if i["kind"] != "change"])
    # two as-built BOQs are in review at the same time; the older one can still be decided
    pending = (await db.execute(text("""
        SELECT r.id, b.as_built_deployment_id FROM approval_requests r JOIN project_boq b ON b.approval_request_id = r.id
        WHERE r.design_id = :d AND r.status = 'PENDING' AND r.subject_type = 'BOQ' ORDER BY r.revision
    """), {"d": S["design"]})).all()
    assert [x.as_built_deployment_id for x in pending] == [S["pkg2"], S["pkg1"]]
    for _ in range(2):
        await approval.decide(db, T, admin, str(pending[0].id), "APPROVE", None)
    out = await deployment.promote(db, T, admin, await load(db), S["pkg1"])
    assert out["design_status"] == "APPROVED" and out["promoted"]["remaining"] > 0
    assert (out["promoted"]["assets"], out["promoted"]["cables"], out["promoted"]["reused"]) == (0, 2, 1)
    assert {m["proposed_id"] for m in out["handover"]["id_map"] if m["kind"] == "cable"} == {str(S["feed1"]), str(S["feed2"])}
    assert [m["operational_id"] for m in out["handover"]["id_map"] if m["change_kind"] == "REUSE"] == [str(fx.pole)]
    assert await state(db, "net_cables", S["feed1"]) == ("ACTIVE", S["pkg1"], None)              # live, package kept
    assert await state(db, "net_assets", S["fdt1"]) == ("VERIFIED", S["pkg2"], S["design"])      # the other package: untouched
    assert await state(db, "net_assets", S["fdt2"]) == ("APPROVED", None, S["design"])           # never released
    assert (await load(db)).status == "APPROVED"
    assert await deployment.promote(db, T, admin, await load(db), S["pkg1"]) == out              # the repeat changes nothing


async def test_the_downstream_package_goes_live_once_its_upstream_is_in_service(db, fx):
    admin = fx.people["admin"]
    p = await deployment.progress(db, T, await load(db), S["pkg2"])
    assert p["deployment"]["waiting_for"] == [] and p["ready_to_promote"] is True
    out = await deployment.promote(db, T, admin, await load(db), S["pkg2"])
    assert (out["promoted"]["assets"], out["promoted"]["cables"]) == (2, 1) and out["design_status"] == "APPROVED"
    assert await state(db, "net_assets", S["fat1"]) == ("ACTIVE", S["pkg2"], None)
    up = await topology_service.trace(db, T, S["fat1"], "upstream")
    assert up.reached_root and up.root.id == str(fx.olt) and str(fx.closure) in up.path_ids


async def test_quantities_are_per_package(db, fx):
    one = {ln["line_key"]: ln for ln in (await quantities.reconcile(db, T, await load(db), S["pkg2"]))["lines"]}
    assert one["asset|FDT"]["baseline"] == "1.000" and one["asset|FAT"]["baseline"] == "1.000"
    assert not any(k.startswith("cable|CLOSURE_FDT|") for k in one)
    two = {ln["line_key"]: ln for ln in (await quantities.reconcile(db, T, await load(db), S["pkg1"]))["lines"]}
    assert "asset|FDT" not in two
    feeder = next(v for k, v in two.items() if k.startswith("cable|CLOSURE_FDT|"))
    lengths = (await db.execute(text("SELECT sum(route_length_m) FROM net_cables WHERE id = ANY(:ids)"),
                                {"ids": [S["feed1"], S["feed2"]]})).scalar_one()
    assert Decimal(feeder["baseline"]) == Decimal(lengths) and feeder["verified"] == feeder["accepted"]


async def test_releasing_the_rest_and_the_design_is_deployed_with_its_last_item(db, fx):
    admin = fx.people["admin"]
    p = await deployment.deploy(db, T, admin, await load(db), None)                # no list: everything left
    pkg3 = uuid.UUID(p["deployment"]["id"])
    assert p["items"] == 3 and p["release"]["unreleased"] == 0 and p["release"]["can_release"] is False
    assert p["deployment"]["waiting_for"] == []                                    # its upstream is already in service
    mine = next(x for x in p["packages"] if x["id"] == str(pkg3))
    assert [(d["package_number"], d["in_service"]) for d in mine["depends_on"]] == [(S["n1"], True)]
    assert "nothing is left to release" in await refused(db, deployment.deploy(db, T, admin, await load(db), None), 409)
    await refused(db, packages.add_dependency(db, T, admin, await load(db), S["pkg2"], pkg3, "late"), 409, "already in service")
    await build_and_accept(db, fx, pkg3, S["area2_items"])
    out = await deployment.promote(db, T, admin, await load(db))                  # the only one in construction: no name needed
    assert out["design_status"] == "DEPLOYED" and out["promoted"]["remaining"] == 0
    assert (await load(db)).status == "DEPLOYED"
    assert (await db.execute(text("SELECT count(*) FROM handover_batches WHERE design_id = :d"), {"d": S["design"]})).scalar_one() == 3
    statuses = (await db.execute(text("SELECT status FROM deployments WHERE design_id = :d ORDER BY package_seq"),
                                 {"d": S["design"]})).scalars().all()
    assert statuses == ["PROMOTED", "PROMOTED", "PROMOTED"]


async def test_tenant_b_sees_no_dependencies(db, fx):
    sp = await db.begin_nested()
    try:
        assert (await db.execute(text("SELECT count(*) FROM deployment_dependencies"))).scalar_one() >= 2
        await db.execute(text("SET LOCAL ROLE opsyn_app"))
        await db.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(ref.TENANT_B)})
        assert (await db.execute(text("SELECT count(*) FROM deployment_dependencies"))).scalar_one() == 0
    finally:
        await sp.rollback()
        await db.execute(text("RESET ROLE"))
