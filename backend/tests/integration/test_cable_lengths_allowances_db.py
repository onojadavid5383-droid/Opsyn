# ============================================================
# OPSYN — tests/integration/test_cable_lengths_allowances_db.py
# Chunk 2.2 against real PostGIS (migration 0116):
#   - route, engineering and installed lengths are distinct
#   - each allowance (slack per end, drop service loop, aerial sag) is one
#     recorded BOQ line, applied once, and none by default
#   - quantities match an independent computation: every cable here runs due
#     north-south, so its length is a WGS84 meridian arc, computed in this file
#   - a baseline counts with the allowances of ITS version
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import math
import os
from decimal import ROUND_HALF_UP, Decimal

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.approval import service as approval
from app.modules.deployment import service as deployment
from app.modules.design import boq_baseline, boq_service, operations, service
from scripts import seed_fttx_reference as ref

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]
T = ref.TENANT_A
S: dict = {}
CENT = Decimal("0.01")

# One meridian, clear of the fixture's live plant: FDT -> FAT1 -> FAT2 -> customer, all due north
X = ref.X0 - 0.003
P_FDT, P_FAT1, P_FAT2, P_HOME = (X, ref.Y0 - 0.002), (X, ref.Y0 - 0.0012), (X, ref.Y0 - 0.0005), (X, ref.Y0 - 0.0002)
ALLOW = {"slack_per_end_m": {"FDT": 15, "FAT": 10}, "drop_service_loop_m": 5, "aerial_sag_pct": 2}


def meridian_m(lat_a: float, lat_b: float) -> Decimal:
    """Meridian arc on the WGS84 ellipsoid (series to 4th order in e^2), exact for due-north lines to well under 1 mm."""
    a, f = 6_378_137.0, 1 / 298.257223563
    e2 = f * (2 - f)
    def m(phi):
        return a * ((1 - e2 / 4 - 3 * e2**2 / 64 - 5 * e2**3 / 256) * phi
                    - (3 * e2 / 8 + 3 * e2**2 / 32 + 45 * e2**3 / 1024) * math.sin(2 * phi)
                    + (15 * e2**2 / 256 + 45 * e2**3 / 1024) * math.sin(4 * phi)
                    - (35 * e2**3 / 3072) * math.sin(6 * phi))
    return Decimal(str(abs(m(math.radians(lat_b)) - m(math.radians(lat_a))))).quantize(CENT, ROUND_HALF_UP)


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


async def op(db, fx, **body):
    return (await operations.apply_operation(db, T, fx.people["engineer"], await load(db), body))["operation"]


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    S["design"] = await ref.new_design(db, out.people["engineer"], "REF lengths and allowances")
    ids = {}
    for name, t, (x, y) in (("FDT", "FDT", P_FDT), ("FAT1", "FAT", P_FAT1), ("FAT2", "FAT", P_FAT2)):
        ids[name] = (await op(db, out, op="ADD_ASSET", asset_type=t, lng=x, lat=y))["asset_id"]
    S["b2b1"] = (await op(db, out, op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight", fiber_count=12,
                          **{"from": {"asset_id": ids["FDT"]}, "to": {"asset_id": ids["FAT1"]}}))["cable_id"]
    S["b2b2"] = (await op(db, out, op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight", fiber_count=12,
                          **{"from": {"asset_id": ids["FAT1"]}, "to": {"asset_id": ids["FAT2"]}}))["cable_id"]
    S["drop"] = (await op(db, out, op="DRAW_CABLE", cable_category="DROP",
                          **{"from": {"asset_id": ids["FAT2"]}, "to": {"lng": P_HOME[0], "lat": P_HOME[1]}}))["cable_id"]
    S["ids"] = ids
    return out


async def cable(db, cid):
    return (await db.execute(text("SELECT length_m, route_length_m, installed_length_m, installation_type FROM net_cables "
                                  "WHERE id = :c"), {"c": cid})).one()


def expected_routes():
    return {"b2b1": meridian_m(P_FDT[1], P_FAT1[1]), "b2b2": meridian_m(P_FAT1[1], P_FAT2[1]),
            "drop": meridian_m(P_FAT2[1], P_HOME[1])}


async def lines(db):
    return {(q["item"]): q for q in await boq_service.quantities(db, T, S["design"])}


async def test_route_lengths_match_an_independent_meridian_computation(db, fx):
    for k, want in expected_routes().items():
        c = await cable(db, S[k])
        assert abs(c.route_length_m - want) <= CENT, (k, c.route_length_m, want)          # database rounding to 1 cm
        assert c.length_m == c.route_length_m and c.installed_length_m is None             # nothing built yet
        assert c.installation_type == "AERIAL"


async def test_no_allowances_by_default_so_the_boq_is_route_only(db, fx):
    assert (await service.boq_allowances(await load(db)))["allowances"] == {}
    got = await boq_service.compute_boq(db, T, await load(db))
    assert not [q for q in got["quantities"] if q.get("origin") == "allowance"]
    b2b = next(r for r in got["cable_lengths"] if r["code"] == "BOX_TO_BOX")
    route = (await cable(db, S["b2b1"])).route_length_m + (await cable(db, S["b2b2"])).route_length_m
    assert (Decimal(b2b["route_m"]), Decimal(b2b["allowance_m"]), Decimal(b2b["engineering_m"])) == (route, 0, route)


@pytest.mark.parametrize("bad, says", [
    ({"slack_per_end_m": {"FAT": -1}}, "between 0"), ({"slack_per_end_m": {"PYLON": 3}}, "unknown device type"),
    ({"aerial_sag_pct": 150}, "between 0 and 100"), ({"drop_service_loop_m": True}, "must be a number"),
    ({"sag": 2}, "Unknown allowances"), ({"slack_per_end_m": 10}, "map a device type"),
])
async def test_bad_allowances_are_refused(db, fx, bad, says):
    with pytest.raises(HTTPException) as exc:
        await service.set_boq_allowances(db, T, fx.people["engineer"], await load(db), bad)
    assert exc.value.status_code == 422 and says in exc.value.detail


async def test_each_allowance_is_one_line_applied_once(db, fx):
    out = await service.set_boq_allowances(db, T, fx.people["engineer"], await load(db), ALLOW)
    assert out["allowances"] == {"slack_per_end_m": {"FAT": "10.00", "FDT": "15.00"}, "drop_service_loop_m": "5.00",
                                 "aerial_sag_pct": "2.00"}
    r = {k: (await cable(db, S[k])).route_length_m for k in ("b2b1", "b2b2", "drop")}
    sag = {k: (v * 2 / 100).quantize(CENT, ROUND_HALF_UP) for k, v in r.items()}
    got = await boq_service.compute_boq(db, T, await load(db))
    allow = {q["rule"]: q for q in got["quantities"] if q.get("origin") == "allowance"}
    # hand count: FDT end of B2B-1 = 15; FAT ends: B2B-1 one, B2B-2 two = 3 x 10; one drop loop; sag on route only
    expect = {"slack_per_end:FDT": Decimal(15), "slack_per_end:FAT": Decimal(30),
              "drop_service_loop": Decimal(5), "aerial_sag": None}
    assert set(allow) == set(expect)                                    # one line per allowance (and cable type)
    for rule, want in expect.items():
        if want is not None:
            assert Decimal(str(allow[rule]["quantity"])) == want, rule
    sag_lines = {q["code"]: Decimal(str(q["quantity"])) for q in got["quantities"] if q.get("rule") == "aerial_sag"}
    tenth = Decimal("0.1")
    assert sag_lines == {"BOX_TO_BOX": (sag["b2b1"] + sag["b2b2"]).quantize(tenth, ROUND_HALF_UP),   # 2 % of ROUTE only
                         "DROP": sag["drop"].quantize(tenth, ROUND_HALF_UP)}
    # engineering requirement = route + allowances, exactly, per cable type
    b2b = next(x for x in got["cable_lengths"] if x["code"] == "BOX_TO_BOX")
    b2b_allow = Decimal(15) + Decimal(30) + sag["b2b1"] + sag["b2b2"]
    assert Decimal(b2b["allowance_m"]) == b2b_allow
    assert Decimal(b2b["engineering_m"]) == r["b2b1"] + r["b2b2"] + b2b_allow
    drop = next(x for x in got["cable_lengths"] if x["code"] == "DROP")
    assert Decimal(drop["engineering_m"]) == r["drop"] + 5 + sag["drop"]           # no end slack on a drop
    # applied once: computing again gives the same
    assert (await boq_service.compute_boq(db, T, await load(db)))["cable_lengths"] == got["cable_lengths"]


async def test_the_baseline_records_allowance_lines_and_the_rules_used(db, fx):
    eng = fx.people["engineer"]
    r = await approval.submit_design(db, T, eng, await load(db), None)
    for _ in range(2):
        await approval.decide(db, T, fx.people["admin"], r["id"], "APPROVE", None)
    b = await approval.submit_boq(db, T, eng, await load(db), None)
    S["boq"] = b["id"]
    base = await boq_baseline.baseline(db, T, b["id"])
    assert base["allowances"] == {"slack_per_end_m": {"FAT": "10.00", "FDT": "15.00"}, "drop_service_loop_m": "5.00",
                                  "aerial_sag_pct": "2.00"}
    fat_slack = next(ln for ln in base["lines"] if ln["rule"] == "slack_per_end:FAT")
    assert fat_slack["origin"] == "allowance" and Decimal(fat_slack["quantity"]) == 30
    assert {s["feature_id"]: Decimal(s["quantity"]) for s in fat_slack["sources"]} == {S["b2b1"]: 10, S["b2b2"]: 20}
    route = next(ln for ln in base["lines"] if ln["key"] == "cable|BOX_TO_BOX|12")
    assert route["origin"] == "derived" and route["rule"] == "route_length"
    for _ in range(2):
        await approval.decide(db, T, fx.people["admin"], b["id"], "APPROVE", None)


async def test_installed_length_is_kept_apart_from_the_route(db, fx):
    """Build it, capture B2B-2 as built with a 30 m detour north and back: installed = route + 2 x detour, while the
    route, the BOQ's route line and the baseline stay as designed."""
    admin = fx.people["admin"]
    before_route = (await cable(db, S["b2b2"])).route_length_m
    base_hash = (await boq_baseline.baseline(db, T, S["boq"]))["content_hash"]
    await deployment.deploy(db, T, admin, await load(db), None)
    items = [{"kind": r.kind, "id": r.id} for r in (await db.execute(text("""
        SELECT 'asset' AS kind, id::text AS id FROM net_assets WHERE design_id = :d AND deleted_at IS NULL
        UNION ALL SELECT 'cable', id::text FROM net_cables WHERE design_id = :d AND deleted_at IS NULL
    """), {"d": S["design"]})).all()]
    await deployment.advance(db, T, admin, await load(db), items, "install", None)
    north = P_FAT2[1] + 0.00027                                                    # ~30 m past FAT2
    await deployment.capture_asbuilt(db, T, admin, await load(db), "cable", S["b2b2"], {
        "type": "LineString", "coordinates": [list(P_FAT1), [X, north], list(P_FAT2)]})
    from app.modules.deployment import submissions                              # chunk 3.2: reviewed, then applied
    pending = [x for x in await submissions.listing(db, await load(db)) if x["status"] == "SUBMITTED"]
    await approve_variation_if_needed(db, T, admin, await load(db), pending[0]["id"])
    await submissions.accept(db, T, admin, await load(db), pending[0]["id"])
    c = await cable(db, S["b2b2"])
    installed = meridian_m(P_FAT1[1], north) + meridian_m(north, P_FAT2[1])
    assert abs(c.installed_length_m - installed) <= CENT, (c.installed_length_m, installed)
    assert c.route_length_m == before_route and c.length_m == c.installed_length_m      # length_m: the current geometry
    assert c.installed_length_m > c.route_length_m
    got = await boq_service.compute_boq(db, T, await load(db))
    route_line = next(q for q in got["quantities"] if q["code"] == "BOX_TO_BOX" and q.get("origin") is None)
    r1 = (await cable(db, S["b2b1"])).route_length_m
    assert Decimal(str(route_line["quantity"])) == (r1 + before_route).quantize(Decimal("0.1"), ROUND_HALF_UP)
    b2b = next(x for x in got["cable_lengths"] if x["code"] == "BOX_TO_BOX")
    assert (Decimal(b2b["installed_m"]), b2b["installed_pieces"], b2b["pieces"]) == (c.installed_length_m, 1, 2)
    assert (await boq_baseline.write(db, T, await _req(db), (await load(db)).project_id))["content_hash"] == base_hash


async def _req(db):
    return (await db.execute(text("SELECT * FROM approval_requests WHERE id = :r"), {"r": S["boq"]})).one()


async def approve_variation_if_needed(db, tid, admin, design, sid):
    """Chunk 3.3: a submission outside tolerance needs an approved variation before acceptance (what a reviewer does)."""
    from app.modules.approval import service as _approval
    from app.modules.deployment import submissions as _sub
    s = next(x for x in await _sub.listing(db, design) if x["id"] == sid)
    if s["needs_variation"]:
        v = await _sub.raise_variation(db, tid, admin, design, sid, "Agreed on site with the client")
        for _ in range(2):
            await _approval.decide(db, tid, admin, v["variation"]["id"], "APPROVE", None)
