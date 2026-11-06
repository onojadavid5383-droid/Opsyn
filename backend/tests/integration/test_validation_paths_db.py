# ============================================================
# OPSYN — tests/integration/test_validation_paths_db.py
# Chunk 1.6 against real PostGIS: one validation for every way a design is
# made. The same small network with the same two defects is written through
#   AUTO    auto_design.apply_output (what the engine task does with a run)
#   IMPORT  auto_design.import_run (a finished FTTx designer run brought in)
#   MANUAL  operations (ADD_ASSET / DRAW_CABLE, as the editor does)
# and each path's own stored findings must name the same defects the same
# way: code, severity, rule, the feature (by its code) and the message.
#   defect 1: a drop of ~398 m from FAT-1 (default limit 150 m) DROP_TOO_LONG
#   defect 2: FAT-2 that nothing feeds                        FAT_NOT_FED
# Expected findings are written here from the rules, not read from the code
# under test. Harness as the other *_db.py suites (NETWORK_GIS_DB_URL).
# ============================================================

import math
import os

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.design import auto_design, operations, service, validation_service
from app.modules.fttx_designer.models import FttxDesignRun, FttxDesignRunOutput
from scripts import seed_fttx_reference as ref

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]
T = ref.TENANT_A
S: dict = {}

# The network, in plain coordinates (south of the reference streets, clear of the fixture's live plant)
Y = ref.Y0 - 0.004
FDT = (ref.X0, Y)
FAT1 = (ref.X0 + 0.0008, Y)                  # ~89 m east of the FDT
FAT2 = (ref.X0 + 0.0030, Y + 0.0006)         # on its own: nothing feeds it
HOME = (ref.X0 + 0.0008, Y + 0.0036)         # due north of FAT-1, ~398 m


def meridian_m(a, b) -> float:
    """Length of a due-north line on the WGS84 ellipsoid: meridional radius of curvature at the mid latitude times
    the latitude difference. Independent of the code under test (PostGIS geography); a sphere would be ~0.55% long
    this close to the equator."""
    assert a[0] == b[0], "due north only"
    sma, f = 6_378_137.0, 1 / 298.257223563
    e2 = f * (2 - f)
    phi = math.radians((a[1] + b[1]) / 2)
    m = sma * (1 - e2) / (1 - e2 * math.sin(phi) ** 2) ** 1.5
    return m * abs(math.radians(b[1] - a[1]))


def pt(name, xy, **p):
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": list(xy)}, "properties": {"Name": name, **p}}


def line(xy_a, xy_b, **p):
    return {"type": "Feature", "geometry": {"type": "LineString", "coordinates": [list(xy_a), list(xy_b)]}, "properties": p}


def fc(*features):
    return {"type": "FeatureCollection", "features": list(features)}


# What the engine would have written for this network (the layer shapes adapters.adapt_engine_output reads)
ENGINE_LAYERS = {
    "fdt": fc(pt("FDT-1", FDT, total_customers=1)),
    "fat": fc(pt("FAT-1", FAT1, parent_fdt="FDT-1", total_customers=1), pt("FAT-2", FAT2, total_customers=0)),
    "b2b": fc(line(FDT, FAT1, name="B2B-1", start_device="FDT-1", end_device="FAT-1", fdt_id="FDT-1", cable_type="12F")),
    "b2c": fc(line(FAT1, HOME, name="DROP-1", fat_name="FAT-1", customer_id=1)),
}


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
    eng = out.people["engineer"]
    for path in ("AUTO", "IMPORT", "MANUAL"):
        S[path] = await ref.new_design(db, eng, f"REF validation via {path.lower()}")
    # One finished run holding the engine output, as the FTTx designer stores it
    run = FttxDesignRun(tenant_id=T, name="REF defect run", status="completed", design_id=S["AUTO"], config={})
    db.add(run)
    await db.flush()
    output = FttxDesignRunOutput(run_id=run.id, tenant_id=T, output_layers=ENGINE_LAYERS, boq_rows=[], boq_fdt_rows=[])
    db.add(output)
    await db.flush()
    S["run"], S["output"] = run, output
    return out


async def load(db, path):
    return await service.load_design(db, T, str(S[path]))


async def findings(db, path) -> list[dict]:
    """The findings the path itself stored (each path validates as its last step), as comparable records."""
    rows = await validation_service.stored_issues(db, T, S[path])
    codes = dict((await db.execute(text("""
        SELECT id::text, asset_code FROM net_assets WHERE design_id = :d
        UNION ALL SELECT id::text, asset_code FROM net_cables WHERE design_id = :d
    """), {"d": S[path]})).all())
    out = []
    for i in rows:
        meta = {k: (round(v, 1) if isinstance(v, float) else v) for k, v in (i.get("metadata") or {}).items()}
        out.append({"severity": i["severity"], "code": i["code"], "rule": i["rule"], "message": i["message"],
                    "feature": codes.get(i.get("asset_id") or "") or codes.get(i.get("cable_id") or ""), "metadata": meta})
    return sorted(out, key=lambda r: (r["code"], r["feature"] or ""))


def defects(rows: list[dict]) -> list[dict]:
    return [r for r in rows if r["code"] in ("DROP_TOO_LONG", "FAT_NOT_FED")]


async def test_auto_path(db, fx):
    out = await auto_design.apply_output(db, T, S["AUTO"], output=S["output"], run=S["run"], pole_fc=None,
                                         method="AUTO", label="Auto design")
    assert out["counts"] == {"FDT": 1, "FAT": 2, "BOX_TO_BOX": 1, "DROP": 1}, out


async def test_import_path(db, fx):
    out = await auto_design.import_run(db, T, fx.people["engineer"], await load(db, "IMPORT"), str(S["run"].id), False)
    assert out["counts"] == {"FDT": 1, "FAT": 2, "BOX_TO_BOX": 1, "DROP": 1}, out


async def test_manual_path(db, fx):
    eng = fx.people["engineer"]

    async def op(**body):
        return (await operations.apply_operation(db, T, eng, await load(db, "MANUAL"), body))["operation"]

    fdt = (await op(op="ADD_ASSET", asset_type="FDT", asset_code="FDT-1", lng=FDT[0], lat=FDT[1]))["asset_id"]
    fat1 = (await op(op="ADD_ASSET", asset_type="FAT", asset_code="FAT-1", lng=FAT1[0], lat=FAT1[1]))["asset_id"]
    await op(op="ADD_ASSET", asset_type="FAT", asset_code="FAT-2", lng=FAT2[0], lat=FAT2[1])
    await op(op="DRAW_CABLE", cable_category="BOX_TO_BOX", asset_code="B2B-1", route="straight", fiber_count=12,
             **{"from": {"asset_id": fdt}, "to": {"asset_id": fat1}})
    await op(op="DRAW_CABLE", cable_category="DROP", asset_code="DROP-1",
             **{"from": {"asset_id": fat1}, "to": {"lng": HOME[0], "lat": HOME[1]}})


async def test_each_path_reports_the_two_defects_exactly_as_the_rules_say(db, fx):
    drop_m = meridian_m(FAT1, HOME)
    assert 395 < drop_m < 400                                                   # the fixture is what it claims
    for path in ("AUTO", "IMPORT", "MANUAL"):
        got = defects(await findings(db, path))
        assert [(r["severity"], r["code"], r["feature"]) for r in got] == [
            ("ERROR", "DROP_TOO_LONG", "DROP-1"), ("ERROR", "FAT_NOT_FED", "FAT-2")], (path, got)
        drop = got[0]
        assert drop["rule"] == "max_box_to_customer_distance"
        assert abs(drop["metadata"]["length_m"] - drop_m) < 0.5, (path, drop)
        assert drop["message"] == f"Drop DROP-1 is {round(drop_m)} m; the limit is 150 m.", (path, drop)


async def test_the_three_paths_give_identical_findings_for_the_same_defects(db, fx):
    auto, imported, manual = [defects(await findings(db, p)) for p in ("AUTO", "IMPORT", "MANUAL")]
    assert auto == imported == manual, {"auto": auto, "import": imported, "manual": manual}


async def test_and_identical_errors_overall(db, fx):
    """No path adds or misses an ERROR the others have (warnings may differ by route method: a hand-drawn
    straight box-to-box cable is a HAND_DRAWN_ROUTE warning by design)."""
    errors = {p: [r for r in await findings(db, p) if r["severity"] == "ERROR"] for p in ("AUTO", "IMPORT", "MANUAL")}
    assert errors["AUTO"] == errors["IMPORT"] == errors["MANUAL"], errors



async def test_warnings_too_differ_only_where_the_way_of_drawing_differs(db, fx):
    """Auto and import are identical in everything. The manual path differs by exactly one finding: its box-to-box
    cable was drawn straight by hand (route_method MANUAL_GEOMETRY), which is a HAND_DRAWN_ROUTE warning by design;
    the engine's cable counts as routed."""
    auto, imported, manual = [await findings(db, p) for p in ("AUTO", "IMPORT", "MANUAL")]
    assert auto == imported
    extra = [r for r in manual if r not in auto]
    assert [(r["severity"], r["code"], r["feature"]) for r in extra] == [("WARNING", "HAND_DRAWN_ROUTE", "B2B-1")], extra
    assert [r for r in auto if r not in manual] == []
