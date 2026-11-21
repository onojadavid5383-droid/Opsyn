# ============================================================
# OPSYN — tests/integration/test_reference_scenario_db.py
# Chunk 3.7: the review plan's reference acceptance scenario (§15) end to end on the deterministic reference fixture
# (scripts/seed_fttx_reference.py), against real PostGIS, in one rolled-back transaction.
#
#   1  project + survey context; the existing pole is referenced           (negative: cross-tenant reference)
#   2  auto design, then a manual route adjustment, one validation service  (negative: invalid connection,
#                                                                            occupied capacity)
#   3  revision A and its BOQ approved; quantities checked independently     (negative: stale design approval)
#   4  a package released against exactly those approvals                    (negative: incompatible BOQ revision)
#   5  a different installed cable route and an equipment substitution
#   6  acceptance blocked until variations, tests and evidence are complete  (negatives: unauthorised acceptance,
#                                                                            incomplete attachment upload)
#   7  revision B accepted as built; revision A preserved
#   8  published once; the repeat returns the same batch, nothing duplicated (negative: interrupted publication)
#   9  the existing pole keeps its identity; the new FAT traces to the existing OLT
#  10  baseline vs installed quantities reconcile (material issue/return: chunk 4.2, not supported yet)
#  11  a maintenance change publishes like a handover and stays traceable    (negative: conflicting asset update)
#
# Quantities are checked against WGS84 geodesic lengths computed in the test (tests/integration/geodesy.py), not by
# the code under test.
# Celery is not started: the engine runs exactly as the task body runs it. Harness as the other *_db.py suites.
# ============================================================

import os
import types
import uuid
from decimal import Decimal

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import selectinload

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.core.context import tenant_id_ctx
from app.modules.all_modules import Role
from app.modules.approval import service as approval
from app.modules.deployment import quality
from app.modules.deployment import service as deployment
from app.modules.deployment import submissions as sub
from app.modules.design import auto_design, operations, service, validation_service
from app.modules.fttx_designer.config_io import config_from_dict
from app.modules.fttx_designer.engine.pipeline import run_fttx_design
from app.modules.fttx_designer.geojson_io import build_input_layers, layer_to_geojson, layer_to_rows
from app.modules.fttx_designer.models import FttxDesignRunLayer, FttxDesignRunOutput
from app.modules.network import topology_service
from app.modules.staff.models import User
from scripts import seed_fttx_reference as ref
from tests.integration.field_helpers import OVERRIDE, inspector, install_and_verify, pass_final_inspection, pass_required_tests
from tests.integration.geodesy import CM, geodesic_m

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]
T = ref.TENANT_A
S: dict = {}


def need(key: str, blocked_by: str) -> None:
    if key not in S:
        pytest.skip(f"blocked: {blocked_by}")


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
    await db.execute(text("UPDATE projects SET ticket_number = 'PRJ-2026-0037' WHERE id = :p"), {"p": ref.PROJECT_A})
    role = Role(tenant_id=T, name=f"C37 viewer {uuid.uuid4().hex[:6]}", level=1, is_system_role=False)
    db.add(role)
    await db.flush()
    u = User(tenant_id=T, username=f"c37-{uuid.uuid4().hex[:6]}", email=f"c37-{uuid.uuid4().hex[:6]}@ref.test",
             password_hash="x", role_id=role.id, is_active=True)
    db.add(u)
    await db.flush()
    out.people["viewer"] = (await db.execute(select(User).options(selectinload(User.role)).where(User.id == u.id))).scalar_one()
    return out


async def load(db, design_id=None):
    return await service.load_design(db, T, str(design_id or S["design"]))


async def op(db, fx, design_id=None, **body):
    return (await operations.apply_operation(db, T, fx.people["engineer"], await load(db, design_id), body))["operation"]


async def refused(db, coro, code: int, *needles: str) -> str:
    """The action is refused with `code`; whatever it wrote before refusing is rolled back (its own savepoint)."""
    sp = await db.begin_nested()
    try:
        with pytest.raises(HTTPException) as exc:
            await coro
    finally:
        await sp.rollback()
    assert exc.value.status_code == code, exc.value.detail
    for n in needles:
        assert n in str(exc.value.detail), exc.value.detail
    return str(exc.value.detail)


async def approve(db, fx, request_id) -> None:
    for _ in range(2):
        await approval.decide(db, T, fx.people["admin"], str(request_id), "APPROVE", None)


async def all_items(db, design_id) -> list[dict]:
    return [{"kind": r.kind, "id": r.id} for r in (await db.execute(text("""
        SELECT 'asset' AS kind, id::text AS id FROM net_assets WHERE design_id = :d AND deleted_at IS NULL
        UNION ALL SELECT 'cable', id::text FROM net_cables WHERE design_id = :d AND deleted_at IS NULL
    """), {"d": design_id})).all()]


# ── 1. Project and survey context ─────────────────────────────

async def test_01_survey_context_and_the_existing_pole_is_referenced(db, fx):
    S["design"] = await ref.new_design(db, fx.people["engineer"], "REF scenario 3.7")
    inputs = dict((await db.execute(text("""
        SELECT layer_key, count(*) FROM design_inputs WHERE design_id = :d GROUP BY 1
    """), {"d": S["design"]})).all())
    assert inputs.get("road") == len(ref.ROAD_LINES) and inputs.get("homepass") == len(ref.PREMISES)
    assert (await load(db)).boundary is not None
    # Cross-tenant reference: tenant B's pole (same code, same place) can't be referenced from tenant A
    await refused(db, op(db, fx, op="REUSE_ASSET", asset_id=str(fx.pole_b)), 404)
    assert (await db.execute(text("SELECT count(*) FROM design_asset_refs WHERE design_id = :d"),
                             {"d": S["design"]})).scalar_one() == 0


# ── 2. Generate, then adjust by hand under the same validation ──

async def test_02_auto_design_then_a_manual_route_adjustment(db, fx, monkeypatch):
    from app.tasks import fttx_design_run
    monkeypatch.setattr(fttx_design_run.run_fttx_design_task, "delay", lambda run_id: types.SimpleNamespace(id=f"t-{run_id}"))
    d = await load(db)
    queued = await auto_design.queue_generate(db, T, fx.people["engineer"], d, {"coverage_pct": 100}, False)
    assert "1 pole already in the network was offered to the engine as existing structures" in queued["notes"]
    run = await auto_design.latest_run(db, T, d.id)
    layers = {r.layer_key: r.geojson for r in (await db.execute(
        select(FttxDesignRunLayer).where(FttxDesignRunLayer.run_id == run.id))).scalars().all()}
    engine_layers, _crs = build_input_layers(layers)
    result = run_fttx_design(config=config_from_dict(run.config), layers=engine_layers)     # the Celery task body
    output = FttxDesignRunOutput(
        run_id=run.id, tenant_id=run.tenant_id,
        output_layers={k: layer_to_geojson(v) for k, v in result.output_layers.items()},
        boq_rows=layer_to_rows(result.output_layers["boq"]), boq_fdt_rows=layer_to_rows(result.output_layers["boq_fdt"]),
        optical_loss_summary=result.optical_loss_summary)
    db.add(output)
    run.status = "completed"
    await db.flush()
    res = await auto_design.apply_output(db, T, d.id, output=output, run=run, pole_fc=layers["pole"],
                                         method="AUTO", label="Auto design")
    assert res["counts"]["FDT"] >= 1 and res["counts"]["FAT"] >= 1
    # the live pole is referenced (REUSE), never copied
    refs = (await db.execute(text("SELECT asset_id, change_kind FROM design_asset_refs WHERE design_id = :d"),
                             {"d": S["design"]})).all()
    assert [(r.asset_id, r.change_kind) for r in refs] == [(fx.pole, "REUSE")]
    assert (await db.execute(text("""
        SELECT count(*) FROM net_assets WHERE design_id = :d AND attributes->>'live_asset_code' = 'REF-POLE-EX1'
    """), {"d": S["design"]})).scalar_one() == 0
    assert (await validation_service.validate(db, T, await load(db)))["summary"]["errors"] == 0

    # Manual adjustment: the engine's closure is fed from a dangling pickup stub; feed it from the LIVE closure instead
    closure = (await db.execute(text("""
        SELECT id FROM net_assets WHERE design_id = :d AND asset_type = 'CLOSURE' AND deleted_at IS NULL
    """), {"d": S["design"]})).scalar_one()
    stub = (await db.execute(text("""
        SELECT id FROM net_cables WHERE design_id = :d AND cable_category = 'FEEDER' AND source_asset_id IS NULL
    """), {"d": S["design"]})).scalar_one()
    await op(db, fx, op="DELETE_CABLE", id=str(stub))
    await op(db, fx, op="DRAW_CABLE", cable_category="FEEDER", route="straight", fiber_count=24,
             **{"from": {"asset_id": str(fx.closure)}, "to": {"asset_id": str(closure)}})
    feeder = (await db.execute(text("""
        SELECT id, ST_AsGeoJSON(geom)::json AS g FROM net_cables WHERE design_id = :d AND source_asset_id = :c
    """), {"d": S["design"], "c": fx.closure})).one()
    a, b = feeder.g["coordinates"][0], feeder.g["coordinates"][-1]
    bend = [(a[0] + b[0]) / 2, a[1] + 0.0003]                           # route it round the block, ~33 m north
    await op(db, fx, op="EDIT_CABLE_GEOM", id=str(feeder.id), coordinates=[a, bend, b])
    v = await validation_service.validate(db, T, await load(db))
    assert v["summary"]["errors"] == 0, [i for i in v.get("issues", []) if i.get("severity") == "ERROR"][:5]
    S.update(closure=closure, feeder=feeder.id, feeder_coords=[a, bend, b])
    S["fats"] = (await db.execute(text("""
        SELECT id FROM net_assets WHERE design_id = :d AND asset_type = 'FAT' AND deleted_at IS NULL ORDER BY asset_code
    """), {"d": S["design"]})).scalars().all()


async def test_02_invalid_connection_and_occupied_capacity_are_refused(db, fx):
    need("feeder", "the design was not generated")
    # A drop cable can't run from a distribution box into the live OLT
    fdt = (await db.execute(text("SELECT id FROM net_assets WHERE design_id = :d AND asset_type = 'FDT' LIMIT 1"),
                            {"d": S["design"]})).scalar_one()
    sp = await db.begin_nested()
    try:
        bad = None
        try:
            await op(db, fx, op="DRAW_CABLE", cable_category="DROP", route="straight",
                     **{"from": {"asset_id": str(fx.olt)}, "to": {"asset_id": str(fdt)}})
        except HTTPException as exc:
            bad = exc
        if bad is None:                       # accepted as an edit: the shared validation must then refuse it
            v = await validation_service.validate(db, T, await load(db))
            assert v["summary"]["errors"] >= 1, v["summary"]
        else:
            assert 400 <= bad.status_code < 500, bad.detail
    finally:
        await sp.rollback()
    # Occupied capacity: the OLT already uses a port; a proposed capacity below what is used is refused
    await db.execute(text("UPDATE net_assets SET capacity = 4, used_capacity = 1 WHERE id = :o"), {"o": fx.olt})
    await refused(db, op(db, fx, op="MODIFY_ASSET", asset_id=str(fx.olt), changes={"capacity": 0}, reason="downsize"),
                  422, "already uses 1")


# ── 3. Revision A and its BOQ ─────────────────────────────────

async def test_03_stale_design_approval_is_refused(db, fx):
    need("feeder", "the design was not generated")
    eng = fx.people["engineer"]
    r = await approval.submit_design(db, T, eng, await load(db), "Design A (first submission)")
    await approve(db, fx, r["id"])
    boq = await approval.submit_boq(db, T, eng, await load(db), None)
    S["stale_boq"] = (await db.execute(text("SELECT id FROM project_boq WHERE approval_request_id = :r"),
                                       {"r": boq["id"]})).scalar_one_or_none()
    await approval.reopen(db, T, eng, await load(db))                     # the design moves on to a new version
    await refused(db, approval.decide(db, T, fx.people["admin"], boq["id"], "APPROVE", None), 409)
    assert (await db.execute(text("SELECT status FROM approval_requests WHERE id = :r"),
                             {"r": uuid.UUID(boq["id"])})).scalar_one() == "WITHDRAWN"   # superseded, never approved


async def test_03_revision_a_and_its_boq_are_approved_with_independent_quantities(db, fx):
    need("feeder", "the design was not generated")
    eng = fx.people["engineer"]
    r = await approval.submit_design(db, T, eng, await load(db), "Design A")
    await approve(db, fx, r["id"])
    boq = await approval.submit_boq(db, T, eng, await load(db), None)
    await approve(db, fx, boq["id"])
    d = await load(db)
    g = await approval.gate(db, T, d)
    assert d.status == "APPROVED" and g["can_deploy"], g
    S.update(version_a=d.current_version_id, baseline=g["baseline"])
    # Independent check: every cable's length, recomputed here from its coordinates, against the approved lines
    cables = (await db.execute(text("""
        SELECT cable_category, ST_AsGeoJSON(geom)::json AS g, route_length_m FROM net_cables
        WHERE design_id = :d AND deleted_at IS NULL
    """), {"d": S["design"]})).all()
    by_cat: dict[str, float] = {}
    n_cat: dict[str, int] = {}
    for c in cables:
        by_cat[c.cable_category] = by_cat.get(c.cable_category, 0.0) + geodesic_m(c.g["coordinates"])
        n_cat[c.cable_category] = n_cat.get(c.cable_category, 0) + 1
    lines = (await db.execute(text("""
        SELECT line_key, quantity, unit, rule FROM boq_items WHERE boq_id = :b AND item_source <> 'product'
    """), {"b": g["baseline"]["id"]})).all()
    S["baseline_lines"] = {ln.line_key: ln for ln in lines}
    for cat, metres in by_cat.items():
        q = sum(Decimal(ln.quantity) for ln in lines if ln.line_key.startswith(f"cable|{cat}|") and ln.unit == "m")
        assert abs(float(q) - metres) <= CM * n_cat[cat], (cat, q, metres)      # each cable stored to the cm
    feeder_m = geodesic_m(S["feeder_coords"])
    assert 0 < feeder_m and abs(float(next(c.route_length_m for c in cables if c.cable_category == "FEEDER")) - feeder_m) \
        <= CM
    # the reused pole is counted as existing, never bought; everything bought is new material
    quantities = (await db.execute(text("SELECT payload->'quantities' FROM approval_requests WHERE id = :r"),
                                   {"r": uuid.UUID(boq["id"])})).scalar_one()
    reused = [q for q in quantities if q["item"] == "Pole (reused from the network)"]
    assert len(reused) == 1 and reused[0]["quantity"] == 1 and reused[0]["purchase"] is False, quantities
    assert all(q["purchase"] is False for q in quantities if q["group"] == "Existing, not purchased"), quantities


# ── 4. Release ───────────────────────────────────────────────

async def test_04_release_references_exactly_the_approvals(db, fx):
    need("baseline", "revision A was not approved")
    admin = fx.people["admin"]
    if S.get("stale_boq") and str(S["stale_boq"]) != S["baseline"]["id"]:
        await refused(db, deployment.deploy(db, T, admin, await load(db), "REF crew", str(S["version_a"]), str(S["stale_boq"])),
                      409, "The BOQ changed")
    await refused(db, deployment.deploy(db, T, admin, await load(db), "REF crew", str(uuid.uuid4()), S["baseline"]["id"]),
                  409, "The design changed")
    await deployment.deploy(db, T, admin, await load(db), "REF crew", str(S["version_a"]), S["baseline"]["id"])
    dep = (await db.execute(text("SELECT * FROM deployments WHERE design_id = :d"), {"d": S["design"]})).one()
    assert dep.status == "IN_PROGRESS" and dep.package_number
    assert str(dep.version_id) == str(S["version_a"]) and str(dep.boq_id) == S["baseline"]["id"]
    S["dep"] = dep
    S["items"] = await all_items(db, S["design"])
    await deployment.advance(db, T, admin, await load(db), S["items"], "install", None)


# ── 5. Field: a different installed route and a substitution ───

async def test_05_field_route_change_and_substitution(db, fx):
    need("dep", "the package was not released")
    eng = fx.people["engineer"]
    a, bend, b = S["feeder_coords"]
    wider = [a, [bend[0], bend[1] + 0.0004], b]                          # installed ~45 m further round: beyond 5 m / 5 %
    route = await sub.submit(db, T, eng, await load(db), "CABLE_ROUTE", S["feeder"],
                             {"geometry": {"type": "LineString", "coordinates": wider}})
    swap = await sub.submit(db, T, eng, await load(db), "SUBSTITUTION", S["fats"][0],
                            {"capacity": 16, "reason": "1:8 splitter out of stock; 1:16 fitted"})
    assert route["needs_variation"] and swap["needs_variation"]
    assert route["measure"]["measure"] == "length_change_m" and route["measure"]["value"] > route["measure"]["limit"]
    S.update(route=route["id"], swap=swap["id"], installed_coords=wider)


# ── 6. Acceptance is blocked until everything is complete ──────

async def test_06_acceptance_is_blocked_until_variations_tests_and_evidence(db, fx):
    need("swap", "the field changes were not submitted")
    admin, eng = fx.people["admin"], fx.people["engineer"]
    async def accept_now():
        return await deployment.accept_asbuilt(db, T, admin, await load(db))

    await refused(db, accept_now(), 409, "not verified yet")
    await refused(db, accept_now(), 409, "field submissions await review")
    # Unauthorised acceptance
    token = tenant_id_ctx.set(str(T))
    try:
        await refused(db, deployment.accept_asbuilt(db, T, fx.people["viewer"], await load(db)), 403)
    finally:
        tenant_id_ctx.reset(token)
    v_route = await sub.raise_variation(db, T, eng, await load(db), S["route"], "Detour round a culvert", "4200", 1)
    v_swap = await sub.raise_variation(db, T, eng, await load(db), S["swap"], "1:16 splitter fitted", "0", 0)
    await refused(db, accept_now(), 409, "variations are still in review")
    for v in (v_route, v_swap):
        await approve(db, fx, v["variation"]["id"])
    for sid in (S["route"], S["swap"]):
        assert (await sub.accept(db, T, admin, await load(db), sid))["status"] == "ACCEPTED"

    # Incomplete attachment: a test whose evidence was declared but never uploaded doesn't count
    fat = {"kind": "asset", "id": str(S["fats"][0])}
    row = await quality._item(db, await load(db), "asset", S["fats"][0])
    kinds = (await quality.required_tests(db, T))["asset"].get(row.typ, [])
    assert kinds, "the FAT has no required tests configured"
    sp = await db.begin_nested()
    try:
        t = await quality.record_test(db, T, admin, await load(db), "asset", S["fats"][0], kinds[0], "PASS", {"ok": True})
        await quality.declare_evidence(db, T, admin, await load(db), "asset", S["fats"][0], "pending.txt", "text/plain",
                                       10, "0" * 64, t["id"])
        out = await deployment.advance(db, T, admin, await load(db), [fat], "verify", None, OVERRIDE)
        code = (await db.execute(text("SELECT asset_code FROM net_assets WHERE id = :f"), {"f": S["fats"][0]})).scalar_one()
        assert [r.get("code") for r in out["refused"]] == [code], out["refused"]
        assert "has no complete evidence" in out["refused"][0]["reason"], out["refused"]
    finally:
        await sp.rollback()

    await pass_required_tests(db, T, admin, await load(db), S["items"])
    out = await deployment.advance(db, T, admin, await load(db), S["items"], "verify", None, OVERRIDE)
    assert not out["refused"], out["refused"][:3]
    # inspections (§15 step 6, DC-38): none yet; then one recorded by the acceptor doesn't count; then a second person's
    await refused(db, accept_now(), 409, "no FINAL inspection")
    sp = await db.begin_nested()
    try:
        await pass_final_inspection(db, T, admin, await load(db))
        await refused(db, accept_now(), 409, "recorded by the person accepting")
    finally:
        await sp.rollback()
    await pass_final_inspection(db, T, await inspector(db, T, admin), await load(db))
    await refused(db, deployment.promote(db, T, admin, await load(db)), 409, "Accept the as-built first")
    S["verified"] = True


# ── 7. Accept revision B ──────────────────────────────────────

async def test_07_revision_b_is_accepted_and_revision_a_preserved(db, fx):
    need("verified", "acceptance prerequisites were not met")
    snap_a = (await db.execute(text("SELECT snapshot FROM design_versions WHERE id = :v"), {"v": S["version_a"]})).scalar_one()
    p = await deployment.accept_asbuilt(db, T, fx.people["admin"], await load(db), "Accepted on site")
    dep = (await db.execute(text("SELECT * FROM deployments WHERE id = :i"), {"i": S["dep"].id})).one()
    b = (await db.execute(text("SELECT id, version_no, parent_version_id, frozen_at FROM design_versions WHERE id = :v"),
                          {"v": dep.asbuilt_version_id})).one()
    a = (await db.execute(text("SELECT version_no, frozen_at, snapshot FROM design_versions WHERE id = :v"),
                          {"v": S["version_a"]})).one()
    assert dep.status == "ACCEPTED" and p["ready_to_promote"]
    assert b.parent_version_id == S["version_a"] and b.version_no > a.version_no and b.frozen_at is not None
    assert a.frozen_at is not None and a.snapshot == snap_a
    S.update(b=b, dep=dep)


# ── 8. Publish once; the repeat changes nothing ───────────────

async def test_08_interrupted_publication_leaves_nothing_behind(db, fx, monkeypatch):
    need("b", "revision B was not accepted")
    from app.modules.network import topology

    async def fail(*args, **kwargs):
        raise RuntimeError("injected mid-publication failure")

    with monkeypatch.context() as patch:
        patch.setattr(topology, "sync_derived_connections", fail)
        with pytest.raises(RuntimeError, match="injected mid-publication"):
            await deployment.promote(db, T, fx.people["admin"], await load(db))
    assert (await db.execute(text("SELECT count(*) FROM net_assets WHERE design_id = :d"), {"d": S["design"]})).scalar_one() > 0
    assert (await db.execute(text("SELECT count(*) FROM net_assets WHERE origin_design_id = :d AND design_id IS NULL"),
                             {"d": S["design"]})).scalar_one() == 0
    assert (await db.execute(text("SELECT count(*) FROM handover_batches WHERE design_id = :d"), {"d": S["design"]})).scalar_one() == 0
    assert (await db.execute(text("SELECT status FROM deployments WHERE id = :i"), {"i": S["dep"].id})).scalar_one() == "ACCEPTED"


async def test_08_published_once_and_the_repeat_returns_the_same_batch(db, fx):
    need("b", "revision B was not accepted")
    admin = fx.people["admin"]
    n_items = len(S["items"])
    first = await deployment.promote(db, T, admin, await load(db))
    again = await deployment.promote(db, T, admin, await load(db))
    assert again == first and first["promoted"]["version_no"] == S["b"].version_no
    batch = first["handover"]
    counts = (await db.execute(text("""
        SELECT (SELECT count(*) FROM handover_batches WHERE design_id = :d) AS batches,
               (SELECT count(*) FROM handover_outbox o JOIN handover_batches h ON h.id = o.batch_id WHERE h.design_id = :d) AS events,
               (SELECT count(*) FROM net_assets WHERE origin_design_id = :d AND design_id IS NULL AND deleted_at IS NULL)
             + (SELECT count(*) FROM net_cables WHERE origin_design_id = :d AND design_id IS NULL AND deleted_at IS NULL) AS live,
               (SELECT count(*) FROM (SELECT asset_code FROM net_assets WHERE tenant_id = :t AND origin_design_id = :d
                                      GROUP BY asset_code HAVING count(*) > 1) x) AS dup_codes
    """), {"d": S["design"], "t": T})).one()
    assert (counts.batches, counts.events, counts.live, counts.dup_codes) == (1, 1, n_items, 0), counts
    added = {m["proposed_id"] for m in batch["id_map"] if m["kind"] in ("asset", "cable") and m.get("change_kind") != "REUSE"}
    reused = [m for m in batch["id_map"] if m.get("change_kind") == "REUSE"]
    assert added == {i["id"] for i in S["items"]}                         # every built row mapped, nothing else
    ref_id = (await db.execute(text("SELECT id FROM design_asset_refs WHERE design_id = :d AND asset_id = :a"),
                               {"d": S["design"], "a": fx.pole})).scalar_one()
    assert [(m["proposed_id"], m["operational_id"]) for m in reused] == [(str(ref_id), str(fx.pole))], batch["id_map"][:3]
    S["batch"] = batch


# ── 9. Identity and traceability ──────────────────────────────

async def test_09_existing_pole_keeps_its_identity_and_the_path_is_traceable(db, fx):
    need("batch", "the package was not published")
    reused = [m for m in S["batch"]["id_map"] if m.get("change_kind") == "REUSE"]
    assert [m["operational_id"] for m in reused] == [str(fx.pole)], S["batch"]["id_map"][:3]
    live_poles = (await db.execute(text("""
        SELECT id FROM net_assets WHERE tenant_id = :t AND asset_type = 'POLE' AND design_id IS NULL AND deleted_at IS NULL
          AND ST_DWithin(geom::geography, ST_SetSRID(ST_MakePoint(:x, :y), 4326)::geography, 1.0)
    """), {"t": T, "x": ref.POLE_AT[0], "y": ref.POLE_AT[1]})).scalars().all()
    assert live_poles == [fx.pole]
    up = await topology_service.trace(db, T, S["fats"][0], "upstream")
    assert up.reached_root and up.root.id == str(fx.olt), (up.reached_root, up.root, up.path_ids)
    assert str(fx.closure) in up.path_ids and str(S["closure"]) in up.path_ids
    # the substitution is what went live
    assert (await db.execute(text("SELECT capacity FROM net_assets WHERE id = :f"), {"f": S["fats"][0]})).scalar_one() == 16
    # tenant B sees none of it
    sp = await db.begin_nested()
    try:
        await db.execute(text("SET LOCAL ROLE opsyn_app"))
        await db.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(ref.TENANT_B)})
        assert (await db.execute(text("SELECT count(*) FROM handover_batches WHERE id = :b"),
                                 {"b": S["batch"]["id"]})).scalar_one() == 0
        assert (await db.execute(text("SELECT count(*) FROM net_assets WHERE id = :f"), {"f": S["fats"][0]})).scalar_one() == 0
    finally:
        await sp.rollback()
        await db.execute(text("RESET ROLE"))


# ── 10. Reconcile baseline and installed quantities ───────────

async def test_10_baseline_and_installed_quantities_reconcile(db, fx):
    need("batch", "the package was not published")
    child = (await db.execute(text("""
        SELECT b.id, b.design_version_id, b.parent_boq_id FROM project_boq b WHERE b.as_built_deployment_id = :dep
    """), {"dep": S["dep"].id})).one()
    assert child.design_version_id == S["b"].id
    built = {ln.line_key: ln for ln in (await db.execute(text("""
        SELECT line_key, quantity, unit, rule FROM boq_items WHERE boq_id = :b AND item_source <> 'product'
    """), {"b": child.id})).all()}
    feeder_key = next(k for k in built if k.startswith("cable|FEEDER|"))
    designed_m, installed_m = geodesic_m(S["feeder_coords"]), geodesic_m(S["installed_coords"])
    base_q = sum(Decimal(ln.quantity) for k, ln in S["baseline_lines"].items() if k.startswith("cable|FEEDER|"))
    assert built[feeder_key].rule == "installed_length"
    assert abs(float(base_q) - designed_m) <= CM
    assert abs(float(built[feeder_key].quantity) - installed_m) <= CM
    # every other cable line is unchanged between baseline and as-built
    for k, ln in S["baseline_lines"].items():
        if k.startswith("cable|") and not k.startswith("cable|FEEDER|") and k in built:
            assert Decimal(built[k].quantity) == Decimal(ln.quantity), k


@pytest.mark.skip(reason="Material issue/return reconciliation is chunk 4.2 (review plan §15 step 10: 'where supported')")
async def test_10_issued_and_returned_materials_reconcile():
    pass


# ── 11. Maintenance change, traceable to construction ─────────

async def test_11_maintenance_change_publishes_and_conflicts_are_reconciled(db, fx):
    need("batch", "the package was not published")
    admin = fx.people["admin"]
    fat = S["fats"][0]
    designs = []
    for i, name in enumerate(("REF maintenance A", "REF maintenance B")):
        did = await ref.new_design(db, fx.people["engineer"], name)
        designs.append(did)
        await op(db, fx, did, op="ADD_ASSET", asset_type="POLE", lng=ref.X0 + 0.0021 + i * 0.0001, lat=ref.Y0 + 0.0021)
        await op(db, fx, did, op="MODIFY_ASSET", asset_id=str(fat), changes={"name": f"FAT upgraded ({name})"},
                 reason="Splitter upgrade after a fault")
        for submit in (approval.submit_design, approval.submit_boq):
            r = await submit(db, T, fx.people["engineer"], await load(db, did), None)
            await approve(db, fx, r["id"])
        await deployment.deploy(db, T, admin, await load(db, did), "Maintenance crew")
        out = await install_and_verify(db, T, admin, await load(db, did), await all_items(db, did))
        assert not out["refused"], out["refused"][:3]
    done = await deployment.promote(db, T, admin, await load(db, designs[0]))
    changed = next(m for m in done["handover"]["id_map"] if m.get("change_kind") == "MODIFY")
    assert changed["operational_id"] == str(fat)
    live = (await db.execute(text("SELECT id, name, origin_design_id FROM net_assets WHERE id = :f"), {"f": fat})).one()
    assert live.name == "FAT upgraded (REF maintenance A)" and live.origin_design_id == S["design"]
    # history: the construction batch created it, the maintenance batch changed it -- both kept
    history = (await db.execute(text("""
        SELECT design_id FROM handover_batches
        WHERE tenant_id = :t AND result->'handover'->'id_map' @> CAST(:m AS jsonb) ORDER BY published_at
    """), {"t": T, "m": f'[{{"operational_id": "{fat}"}}]'})).scalars().all()
    assert history == [S["design"], designs[0]], history
    # the second project changed the same FAT from the state it saw: reconciliation, not overwrite
    await refused(db, deployment.promote(db, T, admin, await load(db, designs[1])), 409, "changed in the live network")
    assert (await db.execute(text("SELECT name FROM net_assets WHERE id = :f"), {"f": fat})).scalar_one() == live.name
