# ============================================================
# OPSYN — tests/integration/test_tenant_sweep_api.py
# Chunk 6.1: the tenant boundary over HTTP, swept over the application's own route table (new routes are covered
# without anyone remembering to add them).
#   - tenant A's records (a live FAT and cable, a duct, a port, a project and design, a ticket, a change set) are made
#     as tenant A's admin
#   - tenant B's ADMIN (role level 5: passes every permission check) calls every route whose path parameters can be
#     filled with tenant A's ids, with every method: a read must not return A's data; a write must not succeed
#   - with no token, every route is refused except the public ones
# The client runs on the superuser session (RLS does not apply), so this proves the application's own tenant filters;
# test_tenant_sweep_db.py proves the database backstop. Everything is rolled back.
# ============================================================

import json
import re
import uuid

import pytest
from fastapi.routing import APIRoute
from sqlalchemy import text

from app.core.security import hash_password
from main import app

PREFIX = "/api/v1"
# Routes that answer without a token on purpose
PUBLIC = re.compile(r"^/(health|api/(docs|redoc|openapi\.json)|api/v1/(health|auth/(login|refresh|logout|register|activate"
                    r"|forgot-password|reset-password|accept-invite|activation|invitations?|verify-email|csrf).*"
                    r"|public/.*|webhooks/.*|field-collection/(odk|intake|webhook).*|tenants/(signup|register).*))$")
B_PASSWORD = "sweep-b-Passw0rd!"


def _routes():
    for r in app.routes:
        if isinstance(r, APIRoute):
            for m in sorted(r.methods - {"HEAD", "OPTIONS"}):
                yield m, r.path


async def _login(client, email, password):
    resp = await client.post(f"{PREFIX}/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text[:300]
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


@pytest.fixture
async def world(client, db_session, admin_token):
    a = {"Authorization": f"Bearer {admin_token}"}
    ok = lambda r: (r.status_code < 300, r.text[:300])  # noqa: E731

    async def post(path, body):
        r = await client.post(PREFIX + path, json=body, headers=a)
        assert r.status_code < 300, (path, r.status_code, r.text[:300])
        return r.json()["data"]

    tag = uuid.uuid4().hex[:6].upper()
    fat = await post("/network/assets", {"asset_type": "FAT", "asset_code": f"SWA-FAT-{tag}", "lifecycle_status": "ACTIVE",
                                         "capacity": 8, "geometry": {"type": "Point", "coordinates": [3.401, 6.451]}})
    fdt = await post("/network/assets", {"asset_type": "FDT", "asset_code": f"SWA-FDT-{tag}", "lifecycle_status": "ACTIVE",
                                         "geometry": {"type": "Point", "coordinates": [3.400, 6.451]}})
    cable = await post("/network/cables", {"cable_category": "BOX_TO_BOX", "asset_code": f"SWA-CBL-{tag}",
                                           "lifecycle_status": "ACTIVE", "route_method": "IMPORTED", "fiber_count": 12,
                                           "source_asset_id": fdt["id"], "dest_asset_id": fat["id"],
                                           "geometry": {"type": "LineString", "coordinates": [[3.400, 6.451], [3.401, 6.451]]}})
    project = await post("/projects", {"name": f"Sweep A {tag}", "project_type": "infrastructure"})
    design = await post(f"/projects/{project['id']}/designs", {"name": f"Sweep A design {tag}"})
    task = await post("/tasks", {"title": f"Sweep A ticket {tag}"})
    cs = await post("/network/change-sets", {"ticket": task["ticket_number"], "title": f"Sweep A change {tag}"})
    ports = (await client.get(f"{PREFIX}/network/assets/{fat['id']}/ports", headers=a)).json()["data"]["ports"]
    tid = (await db_session.execute(text("SELECT tenant_id FROM net_assets WHERE id = :i"), {"i": fat["id"]})).scalar_one()
    gone = await post("/tasks", {"title": f"Sweep A deleted ticket {tag}"})        # for the deleted-tasks list
    await db_session.execute(text("UPDATE tasks SET is_deleted = true, deleted_at = now() WHERE id = :i"), {"i": gone["id"]})
    duct = (await db_session.execute(text("""
        INSERT INTO net_ducts (tenant_id, asset_code, geom, lifecycle_status, from_asset_id, to_asset_id)
        VALUES (:t, :c, ST_GeomFromText('LINESTRING(3.400 6.451, 3.401 6.451)', 4326), 'ACTIVE', :a, :b) RETURNING id
    """), {"t": tid, "c": f"SWA-DCT-{tag}", "a": fdt["id"], "b": fat["id"]})).scalar_one()
    # tenant B, its administrator
    b_tenant = uuid.uuid4()
    await db_session.execute(text("INSERT INTO tenants (id, name, slug, plan, is_active, settings) "
                                  "VALUES (:i, :n, :s, 'starter', true, '{}')"), {"i": b_tenant, "n": f"Sweep B {tag}", "s": f"sweep-b-{tag.lower()}"})
    role = (await db_session.execute(text("INSERT INTO roles (id, tenant_id, name, level, is_system_role) "
                                          "VALUES (gen_random_uuid(), :t, 'Admin', 5, true) RETURNING id"), {"t": b_tenant})).scalar_one()
    email = f"admin-{tag.lower()}@sweep-b.opsyn.ng"
    await db_session.execute(text("""
        INSERT INTO users (id, tenant_id, username, email, password_hash, role_id, is_active)
        VALUES (gen_random_uuid(), :t, :u, :e, :p, :r, true)
    """), {"t": b_tenant, "u": f"sweep-b-{tag.lower()}", "e": email, "p": hash_password(B_PASSWORD), "r": role})
    await db_session.flush()
    b = await _login(client, email, B_PASSWORD)
    ids = {"asset_id": fat["id"], "cable_id": cable["id"], "duct_id": str(duct), "port_id": ports[0]["id"],
           "project_id": project["id"], "design_id": design["id"], "task_id": task["id"], "set_id": cs["id"],
           "item_id": fat["id"], "kind": "asset", "id": project["id"]}          # {id}: only projects use it
    markers = {fat["id"], cable["id"], str(duct), project["id"], design["id"], task["id"], cs["id"], f"SWA-FAT-{tag}",
               f"SWA-CBL-{tag}", f"Sweep A {tag}", f"Sweep A ticket {tag}", f"SWA-DCT-{tag}", gone["id"],
               f"Sweep A deleted ticket {tag}"}
    assert ok  # (kept for readability)
    return {"a": a, "b": b, "ids": ids, "markers": markers}


_OPENAPI: dict = {}
_PATTERN_TRIES = ("x", "X", "a", "1", "ABC", "abc", "A1", "fat", "FAT", "sweep", "ABC-1", "2026-01-01", "#000000", "+2348000000000")


def _sample(schema, comps, depth=0):
    """A minimal value that satisfies this JSON schema: required properties only, the smallest allowed sizes."""
    if depth > 12:
        return None
    if "$ref" in schema:
        return _sample(comps[schema["$ref"].rsplit("/", 1)[-1]], comps, depth + 1)
    if "const" in schema:
        return schema["const"]
    if schema.get("enum"):
        return schema["enum"][0]
    for key in ("anyOf", "oneOf"):
        if key in schema:
            options = [s for s in schema[key] if s.get("type") != "null"] or schema[key]
            return _sample(options[0], comps, depth + 1)
    if "allOf" in schema:
        return _sample(schema["allOf"][0], comps, depth + 1)
    kind = schema.get("type")
    if kind == "object" or "properties" in schema:
        props = schema.get("properties", {})
        return {k: _sample(props.get(k, {}), comps, depth + 1) for k in schema.get("required", [])}
    if kind == "array":
        n = schema.get("minItems", 0)
        return [_sample(schema.get("items", {}), comps, depth + 1) for _ in range(n)]
    if kind == "integer":
        return max(int(schema.get("minimum", 1)), int(schema.get("exclusiveMinimum", 0)) + 1)
    if kind == "number":
        return float(max(schema.get("minimum", 1), schema.get("exclusiveMinimum", 0) + 1))
    if kind == "boolean":
        return False
    if kind == "string":
        fmt = schema.get("format")
        if fmt == "uuid":
            return str(uuid.uuid4())
        if fmt == "date-time":
            return "2026-01-01T00:00:00Z"
        if fmt == "date":
            return "2026-01-01"
        if fmt == "email":
            return "sweep@example.com"
        if fmt in ("uri", "url"):
            return "https://example.com/"
        lo, hi = schema.get("minLength", 1), schema.get("maxLength", 10_000)
        tries = ["x" * lo] + [t.ljust(lo, "x")[:hi] for t in _PATTERN_TRIES]
        if "pattern" in schema:
            tries = [t for t in tries if re.search(schema["pattern"], t)] or tries
        return tries[0]
    return {}


def _body(method, path):
    """The JSON body to send for this route: a minimal valid instance of its request model (so the probe gets past
    input validation to the record lookup), or None when the route takes no JSON body. Exposed by name for the
    field-collection sweep slice (U33)."""
    if not _OPENAPI:
        _OPENAPI.update(app.openapi())
    op = _OPENAPI.get("paths", {}).get(path, {}).get(method.lower(), {})
    content = op.get("requestBody", {}).get("content", {})
    if "application/json" not in content:
        return None
    return _sample(content["application/json"].get("schema", {}), _OPENAPI.get("components", {}).get("schemas", {}))


def _params(method, path):
    """The route's required query parameters, each a minimal valid value (or None when it needs none)."""
    if not _OPENAPI:
        _OPENAPI.update(app.openapi())
    op = _OPENAPI.get("paths", {}).get(path, {}).get(method.lower(), {})
    comps = _OPENAPI.get("components", {}).get("schemas", {})
    q = {p["name"]: _sample(p.get("schema", {}), comps) for p in op.get("parameters", [])
         if p.get("in") == "query" and p.get("required")}
    return q or None


def _fill(path, ids):
    names = re.findall(r"{(\w+)}", path)
    if not names or any(n not in ids for n in names):
        return None
    return re.sub(r"{(\w+)}", lambda m: ids[m.group(1)], path)


async def test_tenant_b_admin_cannot_read_or_change_tenant_a_records(client, world, db_session):
    leaks, refused, probed, crashes = [], 0, [], []
    for method, path in _routes():
        url = _fill(path, world["ids"])
        if url is None:
            continue
        try:
            async with db_session.begin_nested():               # one probe can't poison the next
                resp = await client.request(method, url, headers=world["b"], json=_body(method, path),
                                            params=_params(method, path))
        except Exception as exc:                                # the app raised instead of answering
            crashes.append(f"{method} {path}: {type(exc).__name__}: {str(exc)[:120]}")
            continue
        if resp.status_code >= 500:
            crashes.append(f"{method} {path}: {resp.status_code} {resp.text[:120]}")
        probed.append(f"{resp.status_code} {method} {path}")
        if resp.status_code < 300:
            body = resp.text
            seen = sorted(m for m in world["markers"] if m in body)
            if method != "GET":
                leaks.append(f"{method} {path}: {resp.status_code} -- tenant B changed tenant A's record")
            elif seen:
                leaks.append(f"{method} {path}: {resp.status_code} -- shows tenant A's {', '.join(seen)}")
            else:                                   # even an empty answer confirms the record exists
                leaks.append(f"{method} {path}: {resp.status_code} -- answers for tenant A's record (should be 404)")
        elif resp.status_code not in (403, 404):
            # since U33 every route gets a valid body, so the record lookup is reached: another tenant's record must be
            # "not found" (or forbidden). A 422 here means the lookup let it through and only the input stopped it.
            leaks.append(f"{method} {path}: {resp.status_code} -- not refused as another tenant's record (expected 404)")
        else:
            refused += 1
    with open("/tmp/tenant_sweep_api.txt", "w") as f:            # the evidence: every route probed and its answer
        f.write("\n".join(sorted(probed) + ["", "CRASHES:"] + crashes))
    assert len(probed) > 80, f"only {len(probed)} routes could be probed"
    assert leaks == [], "Cross-tenant access over HTTP:\n" + "\n".join(leaks)
    assert crashes == [], "Routes that fail (500) instead of refusing:\n" + "\n".join(crashes)


async def test_tenant_b_lists_show_nothing_of_tenant_a(client, world, db_session):
    # the routes with no record in the path (lists, searches, summaries, exports): tenant B's answers must not carry any
    # of tenant A's ids, codes or names
    leaks, probed = [], []
    for method, path in _routes():
        if method != "GET" or "{" in path or PUBLIC.match(path):
            continue
        try:
            async with db_session.begin_nested():
                resp = await client.get(path, headers=world["b"])
        except Exception as exc:
            leaks.append(f"GET {path}: raised {type(exc).__name__}")
            continue
        probed.append(f"{resp.status_code} GET {path}")
        if resp.status_code < 300:
            seen = sorted(m for m in world["markers"] if m in resp.text)
            if seen:
                leaks.append(f"GET {path}: shows tenant A's {', '.join(seen)}")
    with open("/tmp/tenant_sweep_lists.txt", "w") as f:
        f.write("\n".join(sorted(probed)))
    assert len(probed) > 50, f"only {len(probed)} list routes probed"
    assert leaks == [], "Tenant A's data in tenant B's lists:\n" + "\n".join(leaks)


async def test_every_route_needs_a_token_except_the_public_ones(client, world):
    open_routes = []
    for method, path in _routes():
        if PUBLIC.match(path):
            continue
        url = re.sub(r"{(\w+)}", lambda m: world["ids"].get(m.group(1), str(uuid.uuid4())), path)
        resp = await client.request(method, url, json={} if method != "GET" else None)
        if resp.status_code < 300:
            open_routes.append(f"{resp.status_code} {method} {path}")
    assert open_routes == [], "Routes answering without a token:\n" + "\n".join(open_routes)


async def test_the_sweep_would_see_a_leak(client, world):
    # the detector itself: tenant A's own admin does see A's FAT (so a 200 with markers is recognised)
    resp = await client.get(f"{PREFIX}/network/assets/{world['ids']['asset_id']}", headers=world["a"])
    assert resp.status_code == 200 and any(m in resp.text for m in world["markers"])
    assert json.loads(resp.text)["data"]["id"] == world["ids"]["asset_id"]
