# ============================================================
# OPSYN — tests/integration/test_ug_journey_db.py
# Underground plan, layer L2 (docs/plans/underground_e2e_test_plan.md §2): the real HTTP chain on PostGIS.
#   create run → upload road/homepass → upload survey (multipart) → execute → the worker body → results,
#   asserting persisted rows and API JSON, never toasts or logs.
#
#   INT-01/05     capabilities follow FTTX_UNDERGROUND_ENABLED; execute refuses underground while it is off and
#                 nothing is queued or written
#   P1-E01/E10    surveyed chambers come back where surveyed; links keep ways and connectivity; links follow the
#                 corridor (Phase 2)
#   P1-E02        .kmz gives the same answer as .kml
#   P1-E09        a re-upload replaces the survey; two runs on the same inputs give identical outputs
#   P1-S          M01/M02/M03/M04/M05/M12 through the real endpoint: refused, nothing stored, status unchanged,
#                 no outbound connection; size cap → 413
#   SEC-AUTHN-01  no token / tampered token → 401
#   SEC-AUTHZ-01  view-only user can read, not upload or execute
#   SEC-AUTHZ-02  tenant B's admin gets 404 on every /fttx-designer/runs/{run_id} route
#   SEC-AUTHZ-03  survey upload to a completed run → 409; aerial run → 409
#   SEC-TENANT-01 opsyn_app with tenant B's GUC sees none of tenant A's run rows; FTTx tables are FORCE RLS
#   SEC-OUT-03    error bodies carry no traces or paths
# ============================================================
import hashlib
import io
import json
import os
import socket
import uuid
import zipfile

import pytest
from fastapi.routing import APIRoute
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.core.security import hash_password
from app.modules.fttx_designer import router as fttx_router
from app.tasks import fttx_design_run
from main import app
from tests.unit.test_engine_dense_grid_regression import HOMES, ROADS
from tests.unit.test_ug_phase1_run import SURVEY
from tests.unit.test_ug_phase1_survey import kml, kmz

PREFIX = "/api/v1/fttx-designer"
UG = {"coverage_pct": 100, "homepass_field_name": "customers", "deployment_type": "underground"}
HOMEPASS = {"type": "FeatureCollection", "features": HOMES}
APP_URL = os.environ.get("OPSYN_TEST_APP_DATABASE_URL")
PASSWORD = "ug-journey-Passw0rd!"


# ── helpers ────────────────────────────────────────────────────────────────

@pytest.fixture
def underground_on(monkeypatch):
    monkeypatch.setattr(settings, "FTTX_UNDERGROUND_ENABLED", True)


@pytest.fixture
def queued(monkeypatch):
    """Record apply_async instead of reaching a broker; the test runs the worker body itself."""
    calls = []
    monkeypatch.setattr(fttx_router.run_fttx_design_task, "apply_async",
                        lambda args, task_id: calls.append((args, task_id)))
    return calls


@pytest.fixture
def a(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


async def _login(client, email):
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text[:300]
    return {"Authorization": f"Bearer {r.json()['data']['access_token']}"}


async def _user(db, tenant, level, tag, grants=()):
    role = (await db.execute(text("INSERT INTO roles (id, tenant_id, name, level, is_system_role) "
                                  "VALUES (gen_random_uuid(), :t, :n, :l, false) RETURNING id"),
                             {"t": tenant, "n": f"UG {tag}", "l": level})).scalar_one()
    for key in grants:
        await db.execute(text("INSERT INTO role_feature_overrides (tenant_id, role_id, feature_key, is_granted) "
                              "VALUES (:t, :r, :k, true)"), {"t": tenant, "r": role, "k": key})
    email = f"ug-{tag}@ug-journey.opsyn.ng"
    await db.execute(text("INSERT INTO users (id, tenant_id, username, email, password_hash, role_id, is_active) "
                          "VALUES (gen_random_uuid(), :t, :u, :e, :p, :r, true)"),
                     {"t": tenant, "u": f"ug-{tag}", "e": email, "p": hash_password(PASSWORD), "r": role})
    await db.commit()
    return email


async def _tenant_a(db):
    return (await db.execute(text("SELECT tenant_id FROM users WHERE email = 'admin@opsyn.ng'"))).scalar_one()


async def _tenant_b(db, tag):
    tid = uuid.uuid4()
    await db.execute(text("INSERT INTO tenants (id, name, slug, plan, is_active, settings) "
                          "VALUES (:i, :n, :s, 'starter', true, '{}')"),
                     {"i": tid, "n": f"UG B {tag}", "s": f"ug-b-{tag}"})
    await db.commit()
    return tid


async def _run(client, h, config=None, name="ug journey"):
    r = await client.post(f"{PREFIX}/runs", json={"name": name, "config": config or UG}, headers=h)
    assert r.status_code == 201, r.text[:300]
    return r.json()["id"] if "id" in r.json() else r.json()["data"]["id"]


def _body(r):
    j = r.json()
    return j.get("data", j) if isinstance(j, dict) else j


async def _layer(client, h, rid, key, fc):
    r = await client.post(f"{PREFIX}/runs/{rid}/layers/{key}", headers=h,
                          json={"layer_key": key, "geojson": fc, "original_filename": f"{key}.geojson"})
    assert r.status_code == 201, r.text[:300]


async def _survey(client, h, rid, data, name="survey.kml"):
    return await client.post(f"{PREFIX}/runs/{rid}/survey", headers=h,
                             files={"file": (name, data, "application/octet-stream")})


async def _ready_ug_run(client, h):
    rid = await _run(client, h)
    await _layer(client, h, rid, "road", ROADS)
    await _layer(client, h, rid, "homepass", HOMEPASS)
    return rid


async def _status(client, h, rid):
    return _body(await client.get(f"{PREFIX}/runs/{rid}", headers=h))["status"]


async def _execute(client, h, rid, queued):
    r = await client.post(f"{PREFIX}/runs/{rid}/execute", headers=h)
    assert r.status_code == 200, r.text[:300]
    assert queued and queued[-1][0] == [rid]
    task = type("T", (), {"request": type("R", (), {"id": queued[-1][1]})()})()
    await fttx_design_run._run(task, rid)          # the Celery task's body, against the same database
    assert await _status(client, h, rid) == "completed", _body(await client.get(f"{PREFIX}/runs/{rid}", headers=h))
    return _body(await client.get(f"{PREFIX}/runs/{rid}/results", headers=h))


def _rows(results, key):
    return [f["properties"] for f in results["output_layers"][key]["features"]]


def _feature_by(results, key, id_field):
    return {f["properties"][id_field]: f for f in results["output_layers"][key]["features"]}


def _digest(results):
    keep = {k: results[k] for k in ("output_layers", "boq_rows", "boq_fdt_rows", "optical_loss_summary")}
    return hashlib.sha256(json.dumps(keep, sort_keys=True, default=str).encode()).hexdigest()


async def _survey_rows(db, rid):
    return (await db.execute(text("SELECT count(*) FROM fttx_design_run_layers WHERE run_id = :r AND layer_key = 'survey'"),
                             {"r": rid})).scalar_one()


async def _outputs(db, rid):
    return (await db.execute(text("SELECT count(*) FROM fttx_design_run_outputs WHERE run_id = :r"), {"r": rid})).scalar_one()


def _clean_error(r, echoed=""):
    """No trace, no server path. ``echoed`` is the caller's own input, which an error may name back."""
    body = r.text.replace(echoed, "") if echoed else r.text
    assert "Traceback" not in body and "/app/" not in body and "site-packages" not in body, r.text[:300]


# ── INT-01 / INT-05: the switch ────────────────────────────────────────────

async def test_capabilities_and_execute_follow_the_server_flag(client, a, db_session, queued, monkeypatch):
    monkeypatch.setattr(settings, "FTTX_UNDERGROUND_ENABLED", False)
    caps = _body(await client.get(f"{PREFIX}/capabilities", headers=a))
    assert caps["available_deployments"] == ["aerial"]
    assert sorted(caps["required_layers"]["underground"]) == ["homepass", "road"]
    rid = await _ready_ug_run(client, a)
    assert await _status(client, a, rid) == "ready"            # poles not required for underground
    r = await client.post(f"{PREFIX}/runs/{rid}/execute", headers=a)
    assert r.status_code == 409, r.text[:300]
    _clean_error(r)
    assert queued == [] and await _status(client, a, rid) == "ready" and await _outputs(db_session, rid) == 0

    monkeypatch.setattr(settings, "FTTX_UNDERGROUND_ENABLED", True)
    assert "underground" in _body(await client.get(f"{PREFIX}/capabilities", headers=a))["available_deployments"]


# ── P1-E01/E02/E09/E10: survey → run → results ────────────────────────────

async def test_survey_journey_persists_existing_chambers_and_links(client, a, db_session, underground_on, queued):
    rid = await _ready_ug_run(client, a)
    r = await _survey(client, a, rid, kml(SURVEY))
    assert r.status_code == 201, r.text[:300]
    up = _body(r)
    assert (up["chambers"], up["segments"]) == (5, 4)
    assert [i for i in up["issues"] if i["severity"] == "critical"] == []
    assert await _survey_rows(db_session, rid) == 1

    # P1-E09: the same survey again replaces, never duplicates
    assert (await _survey(client, a, rid, kml(SURVEY))).status_code == 201
    assert await _survey_rows(db_session, rid) == 1

    results = await _execute(client, a, rid, queued)
    stored = (await db_session.execute(text("SELECT tenant_id FROM fttx_design_run_outputs WHERE run_id = :r"),
                                       {"r": rid})).scalar_one()
    assert stored == await _tenant_a(db_session)

    chambers = _feature_by(results, "ug_handholes", "HH_ID")
    for name, _d, (lon, lat) in SURVEY:                                      # coordinates untouched (SEC-INTEG-02)
        assert chambers[name]["properties"]["Status"] == "existing"
        x, y = chambers[name]["geometry"]["coordinates"][:2]
        assert abs(x - lon) < 1e-7 and abs(y - lat) < 1e-7
    links = [p for p in _rows(results, "ug_duct_routes") if p["Status"] == "existing"]
    assert [(p["Start_Node"], p["End_Node"]) for p in links] == [(SURVEY[k][0], SURVEY[k + 1][0]) for k in range(4)]
    assert [p["Number_of_Ways"] for p in links] == [4, 4, 2, 2]
    assert [p["Connectivity"] for p in links] == ["confirmed", "inferred", "inferred", "inferred"]
    assert {p["Geometry_Confidence"] for p in links} == {"corridor"}                     # P2-E10
    assert all(abs(p["Length"] - 20.0) < 0.5 for p in links)
    assert "ug_corridors" in results["output_layers"] and "ug_road_widths" in results["output_layers"]
    # SEC-INTEG-01: every confirmed link traces back to a CONFIRMED placemark
    confirmed_starts = {p["Start_Node"] for p in links if p["Connectivity"] == "confirmed"}
    assert confirmed_starts == {n for n, d, _ in SURVEY if "CONFIRMED" in d}

    # P1-E02 + determinism: a second run from a .kmz with the same placemarks gives the identical output
    rid2 = await _ready_ug_run(client, a)
    assert (await _survey(client, a, rid2, kmz({"doc.kml": kml(SURVEY)}), "survey.kmz")).status_code == 201
    assert _digest(await _execute(client, a, rid2, queued)) == _digest(results)


async def test_missing_number_fabricates_no_chamber(client, a, db_session, underground_on, queued):
    """P1-E03 end to end: no output layer anywhere names the missing chamber."""
    rid = await _ready_ug_run(client, a)
    gap = [SURVEY[0], SURVEY[1], SURVEY[3], SURVEY[4]]
    up = _body(await _survey(client, a, rid, kml(gap)))
    assert "MISSING_SEQUENCE" in {i["code"] for i in up["issues"]}
    results = await _execute(client, a, rid, queued)
    reported = {"ug_survey_issues", "validation_results"}                    # only the issue layers may name it
    leaked = [k for k, fc in results["output_layers"].items() if k not in reported and SURVEY[2][0] in json.dumps(fc)]
    assert leaked == [] and SURVEY[2][0] not in json.dumps(results["boq_rows"])
    names = [p.get("HH_ID") for p in _rows(results, "ug_handholes")]
    assert SURVEY[2][0] not in names
    issue_codes = {p["Code"] for p in _rows(results, "ug_survey_issues")}
    assert "MISSING_SEQUENCE" in issue_codes


# ── P1-S: the hostile pack through the real endpoint ──────────────────────

def _xxe():
    return (b'<?xml version="1.0"?><!DOCTYPE kml [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>'
            b'<kml xmlns="http://www.opengis.net/kml/2.2"><Document><Placemark><name>&xxe;</name>'
            b'<Point><coordinates>3.37,6.611,0</coordinates></Point></Placemark></Document></kml>')


def _laughs():
    ents = '<!ENTITY a0 "lol">' + "".join(f'<!ENTITY a{i} "{("&a" + str(i - 1) + ";") * 10}">' for i in range(1, 10))
    return (f'<?xml version="1.0"?><!DOCTYPE kml [{ents}]><kml><Document><Placemark><name>&a9;</name>'
            f'</Placemark></Document></kml>').encode()


def _bomb():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("doc.kml", b"<kml>" + b" " * (60 * 1024 * 1024) + b"</kml>")
    return buf.getvalue()


def _traversal():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("../../app/x.py", b"print('pwned')")
        z.writestr("doc.kml", kml(SURVEY))
    return buf.getvalue()


HOSTILE = {
    "M01-xxe": (_xxe, "survey.kml"),
    "M02-billion-laughs": (_laughs, "survey.kml"),
    "M03-zip-bomb": (_bomb, "survey.kmz"),
    "M04-traversal": (_traversal, "survey.kmz"),
    "M12-pe-as-kmz": (lambda: b"MZ\x90\x00" + b"\x00" * 512, "survey.kmz"),
    "M12-pdf-as-kml": (lambda: b"%PDF-1.7\n" + b"x" * 64, "survey.kml"),
}


@pytest.mark.parametrize("case", sorted(HOSTILE))
async def test_hostile_survey_is_refused_and_stores_nothing(case, client, a, db_session, underground_on):
    make, name = HOSTILE[case]
    rid = await _ready_ug_run(client, a)
    r = await _survey(client, a, rid, make(), name)
    assert r.status_code == 400, (case, r.status_code, r.text[:300])
    _clean_error(r, echoed="../../app/x.py")
    assert "root:" not in r.text                                              # M01: no file content leaked
    assert await _survey_rows(db_session, rid) == 0
    assert await _status(client, a, rid) == "ready"
    assert not os.path.exists("/app/x.py") and not os.path.exists("/x.py")    # M04: nothing written


async def test_external_references_are_never_fetched(client, a, db_session, underground_on, monkeypatch):
    """M05: NetworkLink / Icon hrefs are listed, not followed. Any socket connect during the upload fails the test."""
    attempts = []
    real = socket.socket.connect

    def guard(self, address):
        if isinstance(address, tuple) and str(address[0]).startswith("169.254."):
            attempts.append(address)
            raise AssertionError(f"outbound connection to {address}")
        return real(self, address)
    rid = await _ready_ug_run(client, a)
    monkeypatch.setattr(socket.socket, "connect", guard)
    extra = ("<NetworkLink><Link><href>http://169.254.169.254/latest/meta-data/</href></Link></NetworkLink>"
             "<GroundOverlay><Icon><href>file:///etc/passwd</href></Icon></GroundOverlay>")
    r = await _survey(client, a, rid, kml(SURVEY, extra=extra))
    monkeypatch.setattr(socket.socket, "connect", real)
    assert r.status_code == 201, r.text[:300]
    assert attempts == []
    stored = (await client.get(f"{PREFIX}/runs/{rid}/layers/survey/geojson", headers=a)).json()
    assert "IGNORED_EXTERNAL_REFERENCE" in json.dumps(stored)
    assert "root:x:" not in json.dumps(stored)


async def test_oversized_survey_is_refused_before_parsing(client, a, db_session, underground_on, monkeypatch):
    """SEC-INPUT-01: cap + 1 byte → 413, nothing stored (cap lowered so the test stays small)."""
    monkeypatch.setattr(fttx_router, "_SURVEY_MAX_BYTES", 4096)
    rid = await _ready_ug_run(client, a)
    r = await _survey(client, a, rid, b"<kml>" + b" " * 4096 + b"</kml>")
    assert r.status_code == 413, r.text[:300]
    assert await _survey_rows(db_session, rid) == 0


# ── status machine ─────────────────────────────────────────────────────────

async def test_survey_upload_respects_deployment_and_status(client, a, db_session, underground_on, queued):
    aerial = await _run(client, a, {"deployment_type": "aerial", "homepass_field_name": "customers"})
    r = await _survey(client, a, aerial, kml(SURVEY))
    assert r.status_code == 409 and await _survey_rows(db_session, aerial) == 0
    rid = await _ready_ug_run(client, a)
    await _execute(client, a, rid, queued)
    r = await _survey(client, a, rid, kml(SURVEY))
    assert r.status_code == 409, r.text[:300]                                 # SEC-AUTHZ-03
    assert await _survey_rows(db_session, rid) == 0
    r = await client.post(f"{PREFIX}/runs/{rid}/layers/survey", headers=a,
                          json={"layer_key": "survey", "geojson": {"type": "FeatureCollection", "features": []}})
    assert r.status_code in (400, 409)                                         # the JSON route never takes a survey


# ── SEC-AUTHN-01 / SEC-AUTHZ-01 / SEC-AUTHZ-02 ─────────────────────────────

async def test_survey_needs_a_valid_token(client, a, underground_on):
    rid = await _ready_ug_run(client, a)
    for headers in ({}, {"Authorization": a["Authorization"][:-4] + "abcd"}, {"Authorization": "Bearer x.y.z"}):
        r = await client.post(f"{PREFIX}/runs/{rid}/survey", headers=headers,
                              files={"file": ("s.kml", kml(SURVEY), "application/octet-stream")})
        assert r.status_code == 401, (headers.keys(), r.status_code, r.text[:200])
        _clean_error(r)


async def test_view_only_user_reads_but_cannot_write(client, a, db_session, underground_on, queued):
    tag = uuid.uuid4().hex[:6]
    viewer = await _login(client, await _user(db_session, await _tenant_a(db_session), 2, f"view-{tag}",
                                              grants=("fttx_designer.view",)))
    rid = await _ready_ug_run(client, a)
    assert (await client.get(f"{PREFIX}/runs/{rid}", headers=viewer)).status_code == 200
    assert (await _survey(client, viewer, rid, kml(SURVEY))).status_code == 403
    assert (await client.post(f"{PREFIX}/runs/{rid}/execute", headers=viewer)).status_code == 403
    assert await _survey_rows(db_session, rid) == 0 and queued == []


def _run_routes():
    for route in app.routes:
        if isinstance(route, APIRoute) and route.path.startswith(PREFIX + "/runs/{run_id}"):
            for method in sorted(route.methods - {"HEAD", "OPTIONS"}):
                yield method, route.path


async def test_other_tenant_gets_404_on_every_run_route(client, a, db_session, underground_on, queued, monkeypatch):
    # The export quota is per user and per IP, and every test client shares one IP: earlier export tests in a full
    # run would answer the report route 429 before its tenant check. A missing run gets the same 429, so it
    # leaks nothing, but this probe is about the lookup.
    monkeypatch.setattr(settings, "EXPORT_RATE_LIMIT", 1000)
    tag = uuid.uuid4().hex[:6]
    b = await _login(client, await _user(db_session, await _tenant_b(db_session, tag), 5, f"b-{tag}"))
    rid = await _ready_ug_run(client, a)
    assert (await _survey(client, a, rid, kml(SURVEY))).status_code == 201
    probed, leaks = [], []
    for method, path in _run_routes():
        url = (path.replace("{run_id}", rid).replace("{layer_key}", "survey" if method == "GET" else "road")
               .replace("{kind}", "validation"))
        if path.endswith("/survey"):
            kwargs = {"files": {"file": ("s.kml", kml(SURVEY), "application/octet-stream")}}
        elif path.endswith(("/approve", "/reject")):
            kwargs = {"json": {"approval_version": 1, "note": "tenant B"}}       # a valid decision body
        else:
            kwargs = {"json": {"layer_key": "road", "geojson": ROADS, "config": UG}}
        if method == "GET":
            kwargs = {}
        r = await client.request(method, url, headers=b, **kwargs)
        probed.append(f"{r.status_code} {method} {path}")
        if r.status_code != 404 or rid in r.text:
            leaks.append(f"{method} {path}: {r.status_code} {r.text[:120]}")
        _clean_error(r)
    assert len(probed) >= 12, probed
    assert leaks == [], "\n".join(leaks)
    # nothing tenant B did changed tenant A's run
    assert await _status(client, a, rid) == "ready" and await _survey_rows(db_session, rid) == 1 and queued == []


# ── SEC-TENANT-01 ──────────────────────────────────────────────────────────

@pytest.mark.skipif(not APP_URL, reason="OPSYN_TEST_APP_DATABASE_URL not set")
async def test_app_role_cannot_see_another_tenants_run_rows(client, a, db_session, underground_on):
    rid = await _ready_ug_run(client, a)
    assert (await _survey(client, a, rid, kml(SURVEY))).status_code == 201
    forced = (await db_session.execute(text(
        "SELECT relname FROM pg_class WHERE relname LIKE 'fttx_design_run%' AND relrowsecurity AND relforcerowsecurity"
    ))).scalars().all()
    assert sorted(forced) == ["fttx_design_run_layers", "fttx_design_run_outputs", "fttx_design_runs"]
    engine = create_async_engine(APP_URL, poolclass=NullPool)
    try:
        async with engine.connect() as conn:
            for guc in (str(uuid.uuid4()), ""):                     # another tenant, and no tenant at all
                await conn.execute(text("SELECT set_config('app.tenant_id', :t, false)"), {"t": guc})
                for table, col in (("fttx_design_runs", "id"), ("fttx_design_run_layers", "run_id")):
                    n = (await conn.execute(text(f"SELECT count(*) FROM {table} WHERE {col} = :r"), {"r": rid})).scalar_one()
                    assert n == 0, (table, repr(guc), n)
            await conn.execute(text("SELECT set_config('app.tenant_id', :t, false)"),
                               {"t": str(await _tenant_a(db_session))})
            assert (await conn.execute(text("SELECT count(*) FROM fttx_design_run_layers WHERE run_id = :r"),
                                       {"r": rid})).scalar_one() == 3
    finally:
        await engine.dispose()
