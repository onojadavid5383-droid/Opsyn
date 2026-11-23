# ============================================================
# OPSYN — tests/integration/test_migration_rehearsal_db.py
# Chunk 6.3: every migration added since the programme began (0110 → head,
# including the field-collection and virtual-cabinet ones) rehearsed for real
# on a disposable database ("opsyn_rehearse_gis_test", same server as
# NETWORK_GIS_DB_URL; dropped at the end). Never the dev or production DB.
#
#   built as production was:  0086 → seed → uploaded GIS data → 0109 (the
#                             schema before the programme), plus legacy
#                             infrastructure records
#   upgraded with a stop at   0138, where the network-connection plan's mixed
#                             inventory is written: a cableless connection and
#                             an imported cable without endpoints
#   then                      head → 0109 → head
#
# It proves:
#   - every upgrade and downgrade step runs, with the data in place
#   - the downgrade gives back exactly the 0109 schema, and the second upgrade
#     exactly the first head schema, which is also the schema of a database
#     upgraded in one go (the suites' own opsyn_gis_test)
#   - existing records keep their ids and content through the round trip;
#     legacy provenance is recorded the same both times; nothing is inferred
#     for the mixed inventory
#   - recovery: a downgrade that would lose data is refused as a whole (the
#     steps it already ran are rolled back too), and an upgrade interrupted
#     mid-chain leaves the database exactly at its starting revision; the real
#     upgrade then completes
# Slow (it builds and migrates a database several times): a few minutes.
# ============================================================

import asyncio
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set")

if DB_URL:
    from scripts import prepare_network_gis_test_db as prep

BACKEND = Path(__file__).resolve().parents[2]
SCRATCH = "opsyn_rehearse_gis_test"
BASE = "0109"                # the head before the programme (chunk 0.x ended here)
STOP = "0138"                # the network-connection plan's "pre-change database"
T = "00000000-0000-0000-0000-000000000001"   # scripts/seed.py dev tenant
OLD_TABLES = ("tenants", "users", "roles", "net_assets", "net_cables", "net_connections",
              "olts", "cabinets", "splitter_boxes")
LEGACY = ("infrastructure_sites", "infrastructure_nodes", "infrastructure_routes")


def url(db: str = SCRATCH) -> str:
    return make_url(DB_URL).set(database=db).render_as_string(hide_password=False)


def env() -> dict[str, str]:
    u = url()
    return {**os.environ, "NETWORK_GIS_DB_URL": u, "DATABASE_URL": u, "SYSTEM_DATABASE_URL": u}


def alembic(*args: str, config: str | None = None) -> subprocess.CompletedProcess:
    cmd = [prep.ALEMBIC, *(("-c", config) if config else ()), *args]
    return subprocess.run(cmd, cwd=BACKEND, env=env(), capture_output=True, text=True)


def run(coro):
    return asyncio.run(coro)


def safe(coro):
    """A snapshot taken after a step that may have failed: a database left in the wrong state is recorded as such,
    so each test then fails on its own assertion instead of the whole fixture erroring."""
    try:
        return asyncio.run(coro)
    except Exception as ex:                              # noqa: BLE001 -- the failure is the evidence
        return f"unreadable: {type(ex).__name__}: {str(ex).splitlines()[0][:200]}"


async def rows(sql: str, db: str = SCRATCH, **params) -> list:
    engine = create_async_engine(url(db))
    async with engine.begin() as conn:
        res = await conn.execute(text(sql), params)
        out = res.all() if res.returns_rows else []
    await engine.dispose()
    return out


async def revision(db: str = SCRATCH) -> list[str]:
    return sorted(r[0] for r in await rows("SELECT version_num FROM alembic_version", db))


# Everything the migrations own, as a set of comparable lines: columns, constraints, indexes, policies, row
# security, triggers, functions, views and table grants, in every schema except the system ones. Objects owned by
# an extension (PostGIS) are left out.
SCHEMA_SQL = """
WITH ns AS (SELECT oid, nspname FROM pg_namespace
            WHERE nspname NOT LIKE 'pg\\_%' AND nspname NOT IN ('information_schema', 'tiger', 'topology'))
SELECT 'col ' || c.table_schema || '.' || c.table_name || '.' || c.column_name || ' ' || c.data_type || ' '
       || coalesce(c.udt_name, '') || ' ' || c.is_nullable || ' ' || coalesce(c.column_default, '')
FROM information_schema.columns c JOIN ns ON ns.nspname = c.table_schema
WHERE c.table_name NOT IN ('alembic_version', 'spatial_ref_sys')
UNION ALL
SELECT 'con ' || coalesce(k.conrelid::regclass::text, '-') || ' ' || k.conname || ' ' || pg_get_constraintdef(k.oid)
FROM pg_constraint k JOIN ns ON ns.oid = k.connamespace
WHERE k.conrelid = 0 OR k.conrelid::regclass::text NOT IN ('alembic_version', 'spatial_ref_sys')
UNION ALL
SELECT 'idx ' || i.schemaname || '.' || i.indexname || ' ' || i.indexdef
FROM pg_indexes i JOIN ns ON ns.nspname = i.schemaname
WHERE i.tablename NOT IN ('alembic_version', 'spatial_ref_sys')
UNION ALL
SELECT 'pol ' || p.schemaname || '.' || p.tablename || '.' || p.policyname || ' ' || p.cmd || ' '
       || array_to_string(p.roles, ',') || ' ' || coalesce(p.qual, '') || ' ' || coalesce(p.with_check, '')
FROM pg_policies p JOIN ns ON ns.nspname = p.schemaname
UNION ALL
SELECT 'rls ' || ns.nspname || '.' || r.relname || ' ' || r.relrowsecurity || ' ' || r.relforcerowsecurity
FROM pg_class r JOIN ns ON ns.oid = r.relnamespace
WHERE r.relkind IN ('r', 'p') AND r.relname NOT IN ('alembic_version', 'spatial_ref_sys')
UNION ALL
SELECT 'trg ' || g.tgrelid::regclass || ' ' || pg_get_triggerdef(g.oid)
FROM pg_trigger g WHERE NOT g.tgisinternal
UNION ALL
SELECT 'fn ' || ns.nspname || '.' || f.proname || '(' || pg_get_function_identity_arguments(f.oid) || ') '
       || md5(pg_get_functiondef(f.oid))
FROM pg_proc f JOIN ns ON ns.oid = f.pronamespace
WHERE f.prokind IN ('f', 'p')
  AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_proc'::regclass AND d.objid = f.oid AND d.deptype = 'e')
UNION ALL
SELECT 'view ' || v.schemaname || '.' || v.viewname || ' ' || md5(v.definition)
FROM pg_views v JOIN ns ON ns.nspname = v.schemaname
WHERE NOT EXISTS (SELECT 1 FROM pg_depend d JOIN pg_class vc ON vc.oid = d.objid
                  WHERE vc.relname = v.viewname AND d.deptype = 'e')
UNION ALL
SELECT 'grant ' || g.table_schema || '.' || g.table_name || ' ' || g.grantee || ' ' || g.privilege_type
FROM information_schema.role_table_grants g JOIN ns ON ns.nspname = g.table_schema
WHERE g.table_name NOT IN ('alembic_version', 'spatial_ref_sys')
"""


async def schema(db: str = SCRATCH) -> set[str]:
    return {r[0] for r in await rows(SCHEMA_SQL, db)}


async def data() -> dict:
    """The records that existed before the programme (ids), the legacy registers (whole rows) and the mixed
    inventory (whole rows, when it exists)."""
    out = {}
    for t in OLD_TABLES:
        out[t] = tuple((await rows(f"SELECT count(*), md5(coalesce(string_agg(id::text, ',' ORDER BY id), '')) FROM {t}"))[0])
    for t in LEGACY:
        out[t] = tuple((await rows(
            f"SELECT count(*), md5(coalesce(string_agg(to_jsonb(x)::text, ',' ORDER BY id), '')) FROM {t} x"))[0])
    return out


async def seed_legacy() -> dict:
    """Legacy records as the old app wrote them: a site named after a live asset's code (an exact match), a site with
    no match, a node at it, and a route between two nodes."""
    code = (await rows("SELECT asset_code FROM net_assets WHERE tenant_id = :t ORDER BY asset_code LIMIT 1", t=T))[0][0]
    ids = {k: str(uuid.uuid4()) for k in ("site_hit", "site_miss", "node_a", "node_b", "route")}
    await rows("INSERT INTO infrastructure_sites (id, tenant_id, name) VALUES (:a, :t, :code), (:b, :t, 'REHEARSAL-NO-MATCH')",
               a=ids["site_hit"], b=ids["site_miss"], t=T, code=code)
    await rows("INSERT INTO infrastructure_nodes (id, tenant_id, site_id, name) VALUES (:a, :t, :s, 'REHEARSAL-NODE-A'), "
               "(:b, :t, :s, 'REHEARSAL-NODE-B')", a=ids["node_a"], b=ids["node_b"], s=ids["site_miss"], t=T)
    await rows("INSERT INTO infrastructure_routes (id, tenant_id, from_node_id, to_node_id) VALUES (:r, :t, :a, :b)",
               r=ids["route"], a=ids["node_a"], b=ids["node_b"], t=T)
    return {**ids, "code": code}


async def seed_mixed_inventory() -> dict:
    """At 0138, before 0139 (connection allocation): a live connection recorded without a cable, and an imported
    cable whose endpoints were never recorded (network-connection plan, "Upgrade a mixed inventory")."""
    a, b = [str(r[0]) for r in await rows(
        "SELECT id FROM net_assets WHERE tenant_id = :t AND design_id IS NULL ORDER BY asset_code LIMIT 2", t=T)]
    conn, cable = str(uuid.uuid4()), str(uuid.uuid4())
    await rows("INSERT INTO net_connections (id, tenant_id, source_asset_id, dest_asset_id, connection_type, "
               "lifecycle_status) VALUES (:c, :t, :a, :b, 'FEED', 'ACTIVE')", c=conn, t=T, a=a, b=b)
    await rows("INSERT INTO net_cables (id, tenant_id, asset_code, cable_category, geom, lifecycle_status) VALUES "
               "(:c, :t, 'REHEARSAL-IMPORTED-CABLE', 'BOX_TO_BOX', "
               "ST_SetSRID(ST_GeomFromText('LINESTRING(3.40 6.45, 3.401 6.451)'), 4326), 'ACTIVE')", c=cable, t=T)
    return {"connection": conn, "cable": cable}


async def mixed_rows(m: dict) -> tuple:
    c = await rows("SELECT source_asset_id, dest_asset_id, via_cable_id, connection_type, lifecycle_status "
                   "FROM net_connections WHERE id = :i", i=m["connection"])
    k = await rows("SELECT asset_code, source_asset_id, dest_asset_id, ST_AsText(geom) FROM net_cables WHERE id = :i",
                   i=m["cable"])
    return (tuple(c[0]) if c else None, tuple(k[0]) if k else None)


async def provenance() -> set:
    return {tuple(map(str, r)) for r in await rows(
        "SELECT legacy_table, legacy_id, match, live_asset_id FROM infra_legacy_provenance")}


def interrupted_tree(tmp: Path) -> str:
    """A copy of the real migration tree in which 0131 fails after its own DDL, as an interrupted upgrade would."""
    shutil.copytree(BACKEND / "alembic", tmp / "alembic", ignore=shutil.ignore_patterns("__pycache__"))
    fc = BACKEND / "app" / "modules" / "field_collection" / "migrations" / "versions"
    shutil.copytree(fc, tmp / "fc_versions", ignore=shutil.ignore_patterns("__pycache__"))
    target = next((tmp / "alembic" / "versions").glob("0131_*.py"))
    src = target.read_text(encoding="utf-8").replace("\ndef upgrade(", "\ndef _real_upgrade(", 1)
    target.write_text(src + "\n\ndef upgrade():\n    _real_upgrade()\n"
                      "    raise RuntimeError('rehearsal: interrupted after 0131')\n", encoding="utf-8")
    # The real alembic.ini (its logging sections are used by env.py), pointed at the copy
    lines, out, skip = (BACKEND / "alembic.ini").read_text(encoding="utf-8").splitlines(), [], False
    for line in lines:
        if skip and line[:1].isspace():
            continue                                   # continuation lines of the old version_locations
        skip = False
        if line.startswith("script_location"):
            line = f"script_location = {(tmp / 'alembic').as_posix()}"
        elif line.startswith("prepend_sys_path"):
            line = f"prepend_sys_path = {BACKEND.as_posix()}"
        elif line.startswith("version_locations"):
            out.append(f"version_locations = {(tmp / 'alembic' / 'versions').as_posix()}")
            line, skip = f"    {(tmp / 'fc_versions').as_posix()}", True
        out.append(line)
    ini = tmp / "alembic.ini"
    ini.write_text("\n".join(out) + "\n", encoding="utf-8")
    return str(ini)


@pytest.fixture(scope="module")
def rehearsal():
    heads = alembic("heads")
    assert heads.returncode == 0 and len(heads.stdout.split()) == 2, heads.stdout   # one head: "<rev> (head)"
    r: dict = {"steps": [], "head": heads.stdout.split()[0]}

    def step(name, *args, **kw):
        res = alembic(*args, **kw)
        r["steps"].append((name, res.returncode, (res.stderr or "")[-2500:]))
        return res

    u = make_url(url())
    run(prep._recreate(u))
    step("to 0086", "upgrade", prep.BEFORE_BACKFILL)
    seeded = subprocess.run([sys.executable, "-m", "scripts.seed"], cwd=BACKEND, env=env(), capture_output=True, text=True)
    assert seeded.returncode == 0, "scripts.seed failed"          # its output holds the published dev credentials
    run(prep._load_gis_seed(u))
    step("to base", "upgrade", BASE)
    r["legacy"] = run(seed_legacy())
    r["schema_base"], r["data_base"] = run(schema()), run(data())

    step("to stop", "upgrade", STOP)
    r["mixed"] = safe(seed_mixed_inventory())
    r["mixed_before"] = safe(mixed_rows(r["mixed"]))
    r["data_stop"] = safe(data())

    step("to head 1", "upgrade", "head")
    r["rev_head1"] = safe(revision())
    r["schema_head1"], r["data_head1"] = safe(schema()), safe(data())
    r["prov1"], r["mixed_head1"] = safe(provenance()), safe(mixed_rows(r["mixed"]))
    r["mixed_link_type"] = safe(rows("SELECT endpoint_link_type FROM net_cables WHERE id = :i", i=r["mixed"]["cable"]))
    r["schema_reference"] = safe(schema(make_url(DB_URL).database))

    # Recovery 1: a downgrade that would lose data is refused as a whole
    kw = str(uuid.uuid4())
    safe(rows("INSERT INTO design_import_keywords (id, tenant_id, layer_key, attribute, new_keywords, code_attribute) "
             "VALUES (:i, :t, 'pole', 'status', ARRAY['new'], 'code')", i=kw, t=T))
    r["refused"] = step("refused downgrade", "downgrade", BASE)
    r["rev_refused"] = safe(revision())
    r["schema_refused"], r["data_refused"] = safe(schema()), safe(data())
    safe(rows("DELETE FROM design_import_keywords WHERE id = :i", i=kw))

    step("to base again", "downgrade", BASE)
    r["rev_base2"] = safe(revision())
    r["schema_base2"], r["data_base2"] = safe(schema()), safe(data())
    r["mixed_base2"] = safe(mixed_rows(r["mixed"]))

    # Recovery 2: an upgrade interrupted mid-chain (0131 fails after its DDL) leaves the database at 0109
    with tempfile.TemporaryDirectory() as tmp:
        r["interrupted"] = step("interrupted upgrade", "upgrade", "head", config=interrupted_tree(Path(tmp)))
    r["rev_interrupted"] = safe(revision())
    r["schema_interrupted"] = safe(schema())

    step("to head 2", "upgrade", "head")
    r["rev_head2"] = safe(revision())
    r["schema_head2"], r["data_head2"] = safe(schema()), safe(data())
    r["prov2"], r["mixed_head2"] = safe(provenance()), safe(mixed_rows(r["mixed"]))
    # A fresh install seeds at head (U41): the seed must run there too, and leave the retired registers as they were
    legacy_before = r["data_head2"]
    reseed = subprocess.run([sys.executable, "-m", "scripts.seed"], cwd=BACKEND, env=env(), capture_output=True, text=True)
    r["seed_at_head"] = (reseed.returncode, (reseed.stderr or "")[-1500:])   # stdout holds the published dev credentials
    r["data_after_seed"] = safe(data())
    r["legacy_untouched_by_seed"] = (isinstance(legacy_before, dict) and isinstance(r["data_after_seed"], dict)
                                     and all(legacy_before[t] == r["data_after_seed"][t] for t in LEGACY))
    yield r

    async def drop():
        admin = create_async_engine(make_url(DB_URL).set(database="postgres"), isolation_level="AUTOCOMMIT")
        async with admin.connect() as conn:
            await conn.exec_driver_sql(f'DROP DATABASE IF EXISTS "{SCRATCH}" WITH (FORCE)')
        await admin.dispose()
    run(drop())


def diff(a: set, b: set) -> str:
    return f"only before: {sorted(a - b)[:15]}\nonly after: {sorted(b - a)[:15]}"


def test_every_upgrade_and_downgrade_step_runs_with_the_data_in_place(rehearsal):
    expected_fail = {"refused downgrade", "interrupted upgrade"}
    for name, rc, err in rehearsal["steps"]:
        if name in expected_fail:
            continue
        assert rc == 0, f"{name}: {err}"
    assert rehearsal["rev_head1"] == rehearsal["rev_head2"] == [rehearsal["head"]]
    assert rehearsal["rev_base2"] == [BASE]


def test_a_fresh_install_seeds_at_head_without_touching_the_retired_registers(rehearsal):
    rc, err = rehearsal["seed_at_head"]
    assert rc == 0, err
    assert rehearsal["legacy_untouched_by_seed"]


def test_downgrade_restores_the_old_schema_and_upgrade_gives_the_same_head(rehearsal):
    r = rehearsal
    assert r["schema_base2"] == r["schema_base"], diff(r["schema_base"], r["schema_base2"])
    assert r["schema_head2"] == r["schema_head1"], diff(r["schema_head1"], r["schema_head2"])
    # Stopping at 0138 and writing data on the way changes nothing: same schema as a database upgraded in one go
    assert r["schema_head1"] == r["schema_reference"], diff(r["schema_reference"], r["schema_head1"])
    assert len(r["schema_head1"]) > len(r["schema_base"])


def test_existing_records_keep_their_ids_and_content_through_the_round_trip(rehearsal):
    r = rehearsal
    for t in OLD_TABLES:
        if t in ("net_connections", "net_cables"):
            continue                                   # the mixed inventory joins these at 0138
        assert r["data_base"][t] == r["data_head1"][t] == r["data_base2"][t] == r["data_head2"][t], t
    for t in ("net_connections", "net_cables"):
        assert r["data_stop"][t] == r["data_head1"][t] == r["data_base2"][t] == r["data_head2"][t], t
    for t in LEGACY:                                   # whole rows: the retirement never touches them
        assert r["data_base"][t] == r["data_head1"][t] == r["data_base2"][t] == r["data_head2"][t], t
    assert r["data_base"]["infrastructure_sites"][0] >= 2


def test_legacy_provenance_is_recorded_the_same_each_time_and_nothing_is_guessed(rehearsal):
    r, legacy = rehearsal, rehearsal["legacy"]
    assert r["prov1"] == r["prov2"]
    by_id = {p[1]: p for p in r["prov1"]}
    hit, miss = by_id[legacy["site_hit"]], by_id[legacy["site_miss"]]
    assert hit[2] == "code" and hit[3] != "None"
    assert miss[2] == "none" and miss[3] == "None"
    assert by_id[legacy["route"]][2] == "none"
    live = run(rows("SELECT asset_code FROM net_assets WHERE id = CAST(:i AS uuid)", i=hit[3]))
    assert live[0][0] == legacy["code"]


def test_the_mixed_inventory_survives_and_nothing_is_inferred_for_it(rehearsal):
    r = rehearsal
    assert r["mixed_before"][0] is not None and r["mixed_before"][1] is not None
    assert r["mixed_before"] == r["mixed_head1"] == r["mixed_base2"] == r["mixed_head2"]
    conn, cable = r["mixed_head1"]
    assert conn[2] is None                             # still cableless: no cable is guessed for it
    assert cable[1] is None and cable[2] is None       # endpoints still unrecorded
    assert r["mixed_link_type"] == [(None,)]           # 0139 doesn't invent a link type


def test_a_downgrade_that_would_lose_data_is_refused_as_a_whole(rehearsal):
    r = rehearsal
    assert r["refused"].returncode != 0
    assert "handhole/manhole inputs or uploads exist" in r["refused"].stderr
    assert r["rev_refused"] == [r["head"]]             # if_collection_0004 … 0136 had already been undone: rolled back
    assert r["schema_refused"] == r["schema_head1"], diff(r["schema_head1"], r["schema_refused"])
    assert r["data_refused"] == r["data_head1"]


def test_an_interrupted_upgrade_leaves_the_database_at_its_starting_revision(rehearsal):
    r = rehearsal
    assert r["interrupted"].returncode != 0
    assert "rehearsal: interrupted after 0131" in r["interrupted"].stderr
    assert r["rev_interrupted"] == [BASE]
    assert r["schema_interrupted"] == r["schema_base"], diff(r["schema_base"], r["schema_interrupted"])
    assert r["rev_head2"] == [r["head"]]               # and the real upgrade then completes
