# ============================================================
# OPSYN — tests/integration/test_reference_journey_db.py
# Probe: how far the EXISTING lifecycle services carry the reference
# fixture (scripts/seed_fttx_reference.py) along the review plan's journey
# (docs/plans/Module_Restructuring_Review_Plan.md §15).
#
#   Auto path    auto design on the survey → the existing pole offered and
#                reused → approval → promotion → the pole keeps its identity
#   Manual path  a hand-built FDT and FAT fed from the LIVE closure →
#                design A and its BOQ approved → release → field steps →
#                promotion → the new FAT traces back to the existing OLT →
#                repeated publication → design A preserved
#
# Each test asserts what the plan REQUIRES. Where today's code falls short
# the test is a strict xfail naming the capability-matrix row (or baseline
# failure PF-n), so a fix turns it into an XPASS and the marker has to go.
# A step whose predecessor did not complete is SKIPPED as blocked, never
# counted as an expected failure.
# Celery is not started: the engine runs exactly as the task body runs it.
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import os
import types

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.approval import service as approval
from app.modules.deployment import service as deployment
from app.modules.design import auto_design, operations, service, validation_service
from app.modules.design.models import DesignVersion
from app.modules.fttx_designer.config_io import config_from_dict
from app.modules.fttx_designer.engine.pipeline import run_fttx_design
from app.modules.fttx_designer.geojson_io import build_input_layers, layer_to_geojson, layer_to_rows
from app.modules.fttx_designer.models import FttxDesignRunLayer, FttxDesignRunOutput
from app.modules.network import topology_service
from scripts import seed_fttx_reference as ref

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
    return await ref.build(db)


async def load(db, design_id):
    return await service.load_design(db, T, str(design_id))


async def approve_design_and_boq(db, fx, d):
    eng, admin = fx.people["engineer"], fx.people["admin"]
    r = await approval.submit_design(db, T, eng, d, "Design A")
    for _ in range(2):
        await approval.decide(db, T, admin, r["id"], "APPROVE", None)
    d = await load(db, d.id)
    b = await approval.submit_boq(db, T, eng, d, None)
    for _ in range(2):
        await approval.decide(db, T, admin, b["id"], "APPROVE", None)
    return await load(db, d.id), b


async def build_out_and_promote(db, fx, d):
    """Release, install and verify every row (contained splitters included), then promote."""
    admin = fx.people["admin"]
    await deployment.deploy(db, T, admin, d, "REF crew")
    items = [{"kind": r.kind, "id": r.id} for r in (await db.execute(text("""
        SELECT 'asset' AS kind, id::text AS id FROM net_assets WHERE design_id = :d AND deleted_at IS NULL
        UNION ALL SELECT 'cable', id::text FROM net_cables WHERE design_id = :d AND deleted_at IS NULL
    """), {"d": d.id})).all()]
    for action in ("install", "verify"):
        r = await deployment.advance(db, T, admin, d, items, action, None)
        assert not r["refused"], r["refused"][:3]
    return await deployment.promote(db, T, admin, await load(db, d.id))


# ── Auto path ────────────────────────────────────────────────

async def test_auto_design_runs_on_the_reference_survey(db, fx, monkeypatch):
    from app.tasks import fttx_design_run
    monkeypatch.setattr(fttx_design_run.run_fttx_design_task, "delay", lambda run_id: types.SimpleNamespace(id=f"t-{run_id}"))
    d = await load(db, fx.design)
    out = await auto_design.queue_generate(db, T, fx.people["engineer"], d, {"coverage_pct": 100}, False)
    assert "1 pole already in the network was offered to the engine as existing structures" in out["notes"]
    run = await auto_design.latest_run(db, T, d.id)
    layers = {r.layer_key: r.geojson for r in (await db.execute(
        select(FttxDesignRunLayer).where(FttxDesignRunLayer.run_id == run.id))).scalars().all()}
    engine_layers, _crs = build_input_layers(layers)
    result = run_fttx_design(config=config_from_dict(run.config), layers=engine_layers)   # the Celery task body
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
    assert res["counts"]["FAT"] >= 1
    S["auto"] = res


async def test_auto_existing_pole_comes_back_as_reuse(db, fx):
    need("auto", "auto design did not run (PF-2)")
    # The live pole is referenced, not copied (chunk 1.4): no design pole stands in for it, one REUSE reference does
    copies = (await db.execute(text("""
        SELECT count(*) FROM net_assets
        WHERE design_id = :d AND asset_type = 'POLE' AND attributes->>'live_asset_code' = 'REF-POLE-EX1'
    """), {"d": fx.design})).scalar_one()
    refs = (await db.execute(text("""
        SELECT asset_id, change_kind, match_method, match_distance_m FROM design_asset_refs WHERE design_id = :d
    """), {"d": fx.design})).all()
    assert copies == 0
    assert [(r.asset_id, r.change_kind, r.match_method) for r in refs] == [(fx.pole, "REUSE", "ENGINE_EXISTING_STRUCTURE")]
    assert float(refs[0].match_distance_m) <= 1.0
    d, boq = await approve_design_and_boq(db, fx, await load(db, fx.design))
    S["auto_boq_lines"] = boq["payload"]["quantities"]
    S["auto_promoted"] = await build_out_and_promote(db, fx, d)


async def test_auto_approved_boq_does_not_buy_the_reused_pole(db, fx):
    need("auto_boq_lines", "auto design did not run (PF-2)")
    lines = S["auto_boq_lines"]
    reused = [q for q in lines if q["item"] == "Pole (reused from the network)"]
    assert len(reused) == 1 and reused[0]["quantity"] == 1 and reused[0]["purchase"] is False
    # every purchasable line is new material; nothing already standing is bought
    assert all(q["purchase"] is True for q in lines if q["group"] in ("Devices", "Cable")), lines
    assert all(q["purchase"] is False for q in lines if q["group"] == "Existing, not purchased"), lines


async def test_auto_reused_pole_keeps_its_identity(db, fx):
    need("auto_promoted", "auto design did not run (PF-2)")
    live = (await db.execute(text("""
        SELECT id FROM net_assets WHERE tenant_id = :t AND asset_type = 'POLE' AND design_id IS NULL AND deleted_at IS NULL
          AND ST_DWithin(geom::geography, ST_SetSRID(ST_MakePoint(:x, :y), 4326)::geography, 1.0)
    """), {"t": T, "x": ref.POLE_AT[0], "y": ref.POLE_AT[1]})).scalars().all()
    assert live == [fx.pole]


# ── Manual path ──────────────────────────────────────────────

async def test_manual_design_fed_from_the_live_closure_validates(db, fx):
    eng = fx.people["engineer"]
    d = await load(db, await ref.new_design(db, eng, "REF design M"))
    op = lambda **b: operations.apply_operation(db, T, eng, d, b)  # noqa: E731
    fdt = (await op(op="ADD_ASSET", asset_type="FDT", lng=ref.X0 + 0.0003, lat=ref.Y0 + ref.D + 0.00004))["operation"]["asset_id"]
    fat = (await op(op="ADD_ASSET", asset_type="FAT", lng=ref.X0 + 0.0009, lat=ref.Y0 + ref.D + 0.00004))["operation"]["asset_id"]
    await op(op="DRAW_CABLE", cable_category="CLOSURE_FDT", **{"from": {"asset_id": str(fx.closure)}, "to": {"asset_id": fdt}})
    await op(op="DRAW_CABLE", cable_category="BOX_TO_BOX", **{"from": {"asset_id": fdt}, "to": {"asset_id": fat}})
    v = await validation_service.validate(db, T, await load(db, d.id))
    assert v["summary"]["errors"] == 0, [i for i in v.get("issues", []) if i.get("severity") == "ERROR"][:5] or v["summary"]
    # The live closure is referenced, not copied into the design
    assert (await db.execute(text("SELECT count(*) FROM net_assets WHERE design_id = :d AND asset_type = 'CLOSURE'"),
                             {"d": d.id})).scalar_one() == 0
    S.update(m_design=d.id, m_fdt=fdt, m_fat=fat)


async def test_manual_design_a_and_boq_approved_and_promoted(db, fx):
    need("m_design", "the manual design did not validate")
    d, _boq = await approve_design_and_boq(db, fx, await load(db, S["m_design"]))
    assert d.status == "APPROVED" and (await approval.gate(db, T, d))["can_deploy"]
    S["m_version_a"] = d.current_version_id
    S["m_promoted"] = await build_out_and_promote(db, fx, d)
    assert (await load(db, d.id)).status == "DEPLOYED"


async def test_new_fat_traces_through_the_existing_feeder_to_the_existing_olt(db, fx):
    need("m_promoted", "the manual design was not promoted")
    up = await topology_service.trace(db, T, S["m_fat"], "upstream")
    assert up.reached_root and up.root.id == str(fx.olt)
    assert str(fx.closure) in up.path_ids and str(fx.olt) == up.path_ids[-1]


@pytest.mark.xfail(strict=True, raises=HTTPException,
                   reason="Capability matrix H1: a repeated publication is refused (409) instead of returning the prior result")
async def test_repeating_the_publication_returns_the_first_result(db, fx):
    need("m_promoted", "the manual design was not promoted")
    again = await deployment.promote(db, T, fx.people["admin"], await load(db, S["m_design"]))
    assert again["promoted"] == S["m_promoted"]["promoted"]


async def test_design_a_is_preserved_beside_the_as_built_version(db, fx):
    need("m_promoted", "the manual design was not promoted")
    d = await load(db, S["m_design"])
    a = await db.get(DesignVersion, S["m_version_a"])
    built = await db.get(DesignVersion, d.current_version_id)
    assert a.frozen_at is not None and a.snapshot is not None
    assert built.id != a.id and built.frozen_at is not None and built.version_no > a.version_no


async def test_promoted_rows_keep_their_own_lineage(db, fx):
    need("m_promoted", "the manual design was not promoted")
    rows = (await db.execute(text("""
        SELECT lineage_id, origin_design_id, design_id FROM net_assets WHERE id IN (:f, :a) ORDER BY id
    """), {"f": S["m_fdt"], "a": S["m_fat"]})).all()
    assert len({r.lineage_id for r in rows}) == 2, rows                        # each feature keeps its own lineage
    assert all(r.origin_design_id == S["m_design"] and r.design_id is None for r in rows), rows   # origin recorded (0111)
