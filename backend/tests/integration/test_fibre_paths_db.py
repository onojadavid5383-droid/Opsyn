# ============================================================
# OPSYN — tests/integration/test_fibre_paths_db.py
# Chunk 5.3 against real PostGIS: a known fibre path, OLT port → splice → FAT ports, is traceable.
#   live plant: OLT (4 PON) ──FDR 24F──▶ closure ──DST 12F──▶ FAT (1:8) ──drop 1F──▶ ONU
#   recorded:   FDR fibre 5 on OLT PON 3; FDR 5 spliced to DST 2 in the closure (0.08 dB); DST 2 on FAT IN 1;
#               the drop's fibre 1 on FAT OUT 3 and on the ONU's PON 1
#   - ports are made from type and capacity; a closure has none (it splices)
#   - from OLT PON 3: 8 paths through the splice and the FAT's splitter; OUT 3 continues down the drop to the ONU, the
#     other outputs end as free ports; colours and the splice loss are given
#   - from the ONU: one path up to OLT PON 3
#   - nothing is guessed: a port with no fibre and a fibre with nothing at its far end are reported open
#   - refusals: a cable that doesn't end here, a fibre number out of range, a fibre end used twice (port or splice),
#     a fibre spliced to itself; every change audited on the device
#   - tenant isolation: forced RLS; tenant B can't read or trace A's ports
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import os
import uuid

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.network import fibre_paths as fp
from scripts import seed_fttx_reference as ref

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


async def live_asset(db, typ, code, x, y, capacity=None):
    return (await db.execute(text("""
        INSERT INTO net_assets (tenant_id, asset_code, asset_type, geom, capacity, lifecycle_status, creation_method)
        VALUES (:t, :c, :ty, ST_SetSRID(ST_MakePoint(:x, :y), 4326), :cap, 'ACTIVE', 'MANUAL') RETURNING id
    """), {"t": T, "c": code, "ty": typ, "x": x, "y": y, "cap": capacity})).scalar_one()


async def live_cable(db, cat, code, a, b, fibres, xa, xb, y):
    return (await db.execute(text("""
        INSERT INTO net_cables (tenant_id, asset_code, cable_category, geom, fiber_count, source_asset_id, dest_asset_id,
                                lifecycle_status, creation_method)
        VALUES (:t, :c, :cat, ST_SetSRID(ST_MakeLine(ST_MakePoint(:xa, :y), ST_MakePoint(:xb, :y)), 4326), :f, :a, :b,
                'ACTIVE', 'MANUAL') RETURNING id
    """), {"t": T, "c": code, "cat": cat, "a": a, "b": b, "f": fibres, "xa": xa, "xb": xb, "y": y})).scalar_one()


def port(ports, label):
    return next(p for p in ports if p["label"] == label)


async def refused(coro, code=422):
    with pytest.raises(HTTPException) as exc:
        async with S["db"].begin_nested():
            await coro
    assert exc.value.status_code == code, exc.value.detail
    return str(exc.value.detail)


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    S["db"], S["admin"] = db, out.people["admin"]
    x, y = ref.X0 + 0.01, ref.Y0 + 0.01
    S["olt"] = await live_asset(db, "OLT", "FP-OLT", x, y, capacity=4)
    S["cls"] = await live_asset(db, "CLOSURE", "FP-CLS", x + 0.002, y)
    S["fat"] = await live_asset(db, "FAT", "FP-FAT", x + 0.004, y, capacity=8)
    S["onu"] = await live_asset(db, "ONU", "FP-ONU", x + 0.0045, y)
    S["fdr"] = await live_cable(db, "FEEDER", "FP-FDR", S["olt"], S["cls"], 24, x, x + 0.002, y)
    S["dst"] = await live_cable(db, "DISTRIBUTION", "FP-DST", S["cls"], S["fat"], 12, x + 0.002, x + 0.004, y)
    S["drop"] = await live_cable(db, "DROP", "FP-DROP", S["fat"], S["onu"], 1, x + 0.004, x + 0.0045, y)
    return out


async def test_guided_connection_saves_the_two_ends_and_rolls_back_a_partial_write(db, fx, monkeypatch):
    from app.modules.network import connection_work as work, topology_service

    actor = S["admin"]
    x, y = ref.X0 + 0.03, ref.Y0 + 0.03
    a = await live_asset(db, "CABINET", "FP-GUIDED-A", x, y)
    b = await live_asset(db, "CABINET", "FP-GUIDED-B", x + .001, y)
    cable = await live_cable(db, "DISTRIBUTION", "FP-GUIDED-CABLE", None, None, 12, x, x + .001, y)
    await db.execute(text("UPDATE net_cables SET route_method = 'MANUAL_GEOMETRY' WHERE id = :id"), {"id": cable})
    selection = {"source_asset_id": a, "dest_asset_id": b, "cable_id": cable}
    ports_by_asset = {}
    for asset in (a, b):
        ports_by_asset[asset] = []
        for n in range(1, 4):
            p = (await db.execute(text("""
                INSERT INTO net_ports (tenant_id, asset_id, port_label, port_no, port_type, direction, attributes)
                VALUES (:t, :a, :label, :n, 'CABINET', 'BIDI', '{"connector_type":"SC/APC"}') RETURNING id
            """), {"t": T, "a": asset, "label": f"P{n}", "n": n})).scalar_one()
            ports_by_asset[asset].append(p)
    for asset, number in [(a, 1), (b, 2)]:
        await fp.add_splice_tray(db, T, actor, asset, number, 12)
    occupied = await fp.add_splice_tray(db, T, actor, b, 1, 1)
    old_tray = next(tray["id"] for tray in occupied["trays"] if tray["no"] == 1)
    earlier = await live_asset(db, "ODF", "FP-GUIDED-OLD-IN", x, y + .001)
    later = await live_asset(db, "ODF", "FP-GUIDED-OLD-OUT", x + .002, y)
    old_in = await live_cable(db, "DISTRIBUTION", "FP-GUIDED-OLD-1", earlier, b, 12, x, x + .001, y)
    old_out = await live_cable(db, "DISTRIBUTION", "FP-GUIDED-OLD-2", b, later, 12, x + .001, x + .002, y)
    await fp.add_splice(db, T, actor, b, {"cable_id": old_in, "fiber_no": 1},
                        {"cable_id": old_out, "fiber_no": 1}, tray_id=old_tray, position_no=1)

    preview = await work.preview(db, T, work.ConnectionPreviewRequest(**selection, fiber_nos=[1]))
    assert preview["usage"]["available"] == 12
    mapping = preview["proposals"][0]
    assert (mapping["source"]["tray_no"], mapping["destination"]["tray_no"]) == (1, 2)
    assignment = {"fiber_no": 1}
    for side, asset in (("source", a), ("destination", b)):
        assignment[side] = {"port_id": ports_by_asset[asset][0], "patch_port_id": ports_by_asset[asset][1],
                            "tray_id": mapping[side]["tray_id"], "position_no": 1}
    body = work.ConnectionConfirmation(**selection, operation_id=uuid.uuid4(), confirmed=True,
                                       connection_type="PATCH", assignments=[assignment])
    original = work._confirm_endpoint

    async def fail_second_end(*args, **kwargs):
        if args[3].id == b:
            raise RuntimeError("Injected endpoint failure")
        return await original(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(work, "_confirm_endpoint", fail_second_end)
        with pytest.raises(RuntimeError, match="Injected endpoint failure"):
            await work.confirm(db, T, actor, body)
    assert (await work.preview(db, T, work.ConnectionPreviewRequest(**selection)))["usage"]["available"] == 12
    assert (await work._cable(db, T, cable)).source_asset_id is None

    saved = await work.confirm(db, T, actor, body)
    assert await work.confirm(db, T, actor, body) == saved
    await fp.set_port_fibre(db, T, actor, ports_by_asset[b][0], cable, 1)
    assert (await work.preview(db, T, work.ConnectionPreviewRequest(**selection)))["usage"]["used"] == 1
    links = await topology_service.list_connections(db, T, str(a))
    assert [(link.id, link.connection_type) for link in links.downstream] == [(saved["connection_id"], "PATCH")]
    path = await fp.trace_core(db, T, cable, 1, "downstream")
    assert str(cable) in path["routes"]
    assert any(hop.get("tray_no") == 2 for hops in path["paths"] for hop in hops)
    assert any(hop["kind"] == "patch" for hops in path["paths"] for hop in hops)
    upstream = await fp.trace_core(db, T, cable, 1, "upstream")
    assert any(hop.get("tray_no") == 1 for hops in upstream["paths"] for hop in hops)
    with pytest.raises(HTTPException) as exc:
        await work.confirm(db, T, actor, body.model_copy(update={"operation_id": uuid.uuid4()}))
    assert exc.value.status_code == 409


async def test_approved_cabinet_layout_supports_bidirectional_tracing(db, fx):
    from app.modules.network import change_sets as cs
    from app.modules.network import service as network
    from tests.integration.field_helpers import inspector, ticket

    x, y = ref.X0 + 0.02, ref.Y0 + 0.02
    cabinet = await live_asset(db, "CABINET", "FP-CAB", x, y, capacity=144)
    draft_ports = await fp.ports(db, T, cabinet)
    assert draft_ports["ports"] == []
    assert len(draft_ports["cabinet"]["modules"]) == 6
    inlet, outlet = draft_ports["cabinet"]["modules"][0]["positions"][:2]
    author = S["admin"]
    reviewer = await inspector(db, T, author)
    _, number = await ticket(db, T, author, "Commission termination module on FP-CAB")
    change = (await cs.open_set(db, T, author, number, "Install T01"))["id"]
    await cs.add_item(db, T, author, change, "asset", cabinet, "CAPACITY",
                      {"capacity": 144, "module_size": 24, "installed_modules": 1}, "Verified on site")
    assert (await fp.ports(db, T, cabinet))["ports"] == []
    await cs.submit(db, T, author, change)
    await cs.decide(db, T, reviewer, change, "APPROVE", None)
    await cs.publish(db, T, author, change)
    installed = (await fp.ports(db, T, cabinet))["ports"]
    assert len(installed) == 24
    assert [p["id"] for p in installed[:2]] == [inlet["id"], outlet["id"]]

    olt = await live_asset(db, "OLT", "FP-CAB-OLT", x - 0.001, y, capacity=1)
    onu = await live_asset(db, "ONU", "FP-CAB-ONU", x + 0.001, y)
    upstream = await live_cable(db, "FEEDER", "FP-CAB-FDR", olt, cabinet, 24, x - 0.001, x, y)
    downstream = await live_cable(db, "DROP", "FP-CAB-DROP", cabinet, onu, 12, x, x + 0.001, y)
    await db.execute(text("UPDATE net_cables SET route_method = 'IMPORTED' WHERE id = :i"), {"i": upstream})
    construction = (await cs.open_set(db, T, author, number, "Record feeder construction"))["id"]
    await cs.add_item(db, T, author, construction, "cable", upstream, "CAPACITY",
                      {"capacity": 24, "fibres_per_tube": 6}, "Verified drum specification")
    await cs.submit(db, T, author, construction)
    await cs.decide(db, T, reviewer, construction, "APPROVE", None)
    await cs.publish(db, T, author, construction)
    olt_port = (await fp.ports(db, T, olt))["ports"][0]
    onu_port = (await fp.ports(db, T, onu))["ports"][0]
    for endpoint, cable, fibre in ((olt_port, upstream, 8), (inlet, upstream, 8),
                                   (outlet, downstream, 1), (onu_port, downstream, 1)):
        await fp.set_port_fibre(db, T, author, endpoint["id"], cable, fibre)
    await fp.set_patch(db, T, author, inlet["id"], outlet["id"])
    patched_inventory = await fp.ports(db, T, cabinet)
    patched = patched_inventory["ports"][0]
    assert patched_inventory["cabinet"]["modules"][0]["occupied"] == 2
    counts = patched_inventory["cabinet"]["inventory"]
    assert (counts["installed"], counts["occupied"], counts["available"], counts["terminated"], counts["patched"]) == (
        24, 2, 22, 2, 2,
    )
    from app.modules.network.capacity import asset_capacity
    measures = await asset_capacity(db, T, cabinet)
    assert measures["cabinet_inventory"] == counts
    assert next(m["value"] for m in measures["measures"] if m["measure"] == "observed") is None
    assert (patched["upstream_fibre"]["cable_id"], patched["upstream_fibre"]["fiber_no"],
            patched["upstream_fibre"]["tube_colour"], patched["upstream_fibre"]["colour"]) == (
        str(upstream), 8, "Orange", "Orange",
    )
    assert (patched["downstream_fibre"]["cable_id"], patched["downstream_fibre"]["fiber_no"]) == (str(downstream), 1)
    await refused(fp.set_patch(db, T, author, inlet["id"], installed[2]["id"]), 409)
    down = await fp.trace(db, T, inlet["id"], "downstream")
    up = await fp.trace(db, T, outlet["id"], "upstream")
    assert down["paths"][0][-1]["port_id"] == onu_port["id"]
    assert up["paths"][0][-1]["port_id"] == olt_port["id"]
    fibre = next(h for h in up["paths"][0] if h["kind"] == "fibre")
    assert (fibre["tube_no"], fibre["position"], fibre["colour"]) == (2, 2, "Orange")
    assert up["routes"][str(upstream)]["type"] == "LineString"
    assert down["routes"] == {}
    core_up = await fp.trace_core(db, T, upstream, 8, "upstream")
    assert core_up["start_core"] == {"cable_id": str(upstream), "fiber_no": 8}
    assert core_up["paths"][0][-1]["port_id"] == olt_port["id"]
    registry, total = await network.list_assets(db, T, types=["CABINET"], statuses=None, bbox=None,
                                                page=1, size=10, q="FP-CAB", sort="installed", descending=True)
    assert total == 1
    assert (registry[0].cabinet.installed, registry[0].cabinet.occupied, registry[0].cabinet.available) == (24, 2, 22)
    reconfigure = (await cs.open_set(db, T, author, number, "Propose a smaller layout"))["id"]
    await cs.add_item(db, T, author, reconfigure, "asset", cabinet, "CAPACITY",
                      {"capacity": 144, "module_size": 12, "installed_modules": 1}, "Module replacement")
    await cs.submit(db, T, author, reconfigure)
    await cs.decide(db, T, reviewer, reconfigure, "APPROVE", None)
    assert "recorded port" in await refused(cs.publish(db, T, author, reconfigure), 409)
    assert len((await fp.ports(db, T, cabinet))["ports"]) == 24
    await fp.set_patch(db, T, author, inlet["id"], None)
    assert (await fp.ports(db, T, cabinet))["ports"][0]["downstream_fibre"] is None
    assert (await fp.trace(db, T, inlet["id"], "downstream"))["completion"] == "disconnected"
    trays = await fp.add_splice_tray(db, T, author, cabinet, 1, 12)
    tray_id = trays["trays"][0]["id"]
    spliced = await fp.add_splice(db, T, author, cabinet, {"cable_id": upstream, "fiber_no": 9},
                                  {"cable_id": downstream, "fiber_no": 2}, tray_id=tray_id, position_no=1)
    assert spliced["trays"][0]["occupied"] == 1
    assert spliced["splices"][0]["position_no"] == 1
    splice_record = spliced["splices"][0]
    edited = (await fp.update_splice(db, T, author, splice_record["id"], 0.25, "Measured on site"))["splices"][0]
    assert {**splice_record, "loss_db": 0.25, "note": "Measured on site"} == edited
    assert "between 0 and 30" in await refused(fp.update_splice(db, T, author, splice_record["id"], 31, None))
    assert "occupied" in await refused(
        fp.add_splice(db, T, author, cabinet, {"cable_id": upstream, "fiber_no": 10},
                      {"cable_id": downstream, "fiber_no": 3}, tray_id=tray_id, position_no=1), 409)
    traced = await fp.trace_core(db, T, upstream, 9, "downstream")
    splice = next(h for h in traced["paths"][0] if h["kind"] == "splice")
    assert (splice["tray_no"], splice["position_no"]) == (1, 1)


@pytest.mark.parametrize("outputs", [8, 16, 32])
async def test_directional_trace_preserves_each_splitter_output(db, fx, outputs):
    x, y = ref.X0 + 0.025, ref.Y0 + 0.025
    olt = await live_asset(db, "OLT", f"FP-OLT-{outputs}", x - 0.001, y, capacity=1)
    splitter = await live_asset(db, "SPLITTER", f"FP-SPLIT-{outputs}", x, y, capacity=outputs)
    feeder = await live_cable(db, "FEEDER", f"FP-LINK-{outputs}", olt, splitter, 12, x - 0.001, x, y)
    olt_port = (await fp.ports(db, T, olt))["ports"][0]
    splitter_input = (await fp.ports(db, T, splitter))["ports"][0]
    await fp.set_port_fibre(db, T, S["admin"], olt_port["id"], feeder, 1)
    await fp.set_port_fibre(db, T, S["admin"], splitter_input["id"], feeder, 1)
    trace = await fp.trace(db, T, olt_port["id"], "downstream")
    assert [path[-2]["port"] for path in trace["paths"]] == [f"OUT {n}" for n in range(1, outputs + 1)]
    assert all(path[-1]["kind"] == "free" for path in trace["paths"])


async def test_ports_are_made_from_type_and_capacity(db, fx):
    olt = await fp.ports(db, T, S["olt"])
    assert [p["label"] for p in olt["ports"]] == ["PON 1", "PON 2", "PON 3", "PON 4"]
    assert [c["code"] for c in olt["cables"]] == ["FP-FDR"]                # what can be connected here
    fat = await fp.ports(db, T, S["fat"])
    assert [p["label"] for p in fat["ports"]] == ["IN 1"] + [f"OUT {i}" for i in range(1, 9)]
    assert [c["code"] for c in fat["cables"]] == ["FP-DROP", "FP-DST"]
    assert await fp.ports(db, T, S["cls"]) == {"ports": [], "cables": []}  # a closure splices; it has no ports
    assert len((await fp.ports(db, T, S["olt"]))["ports"]) == 4            # made once
    # a device with ports already recorded (the reference OLT's "PON-1".."PON-4") keeps them; nothing is added
    ref_olt = (await db.execute(text("SELECT id FROM net_assets WHERE tenant_id = :t AND asset_code = 'REF-OLT-01'"),
                                {"t": T})).scalar_one()
    assert [p["label"] for p in (await fp.ports(db, T, ref_olt))["ports"]] == ["PON-1", "PON-2", "PON-3", "PON-4"]
    S["olt_ports"], S["fat_ports"] = olt["ports"], fat["ports"]
    S["onu_ports"] = (await fp.ports(db, T, S["onu"]))["ports"]


async def test_fdt_ports_are_stable_and_do_not_imply_a_split(db, fx):
    fdt = await live_asset(db, "FDT", "TEST-FDT-PORTS", 3.4, 6.5, capacity=2)
    inventory = await fp.ports(db, T, fdt)
    assert [(p["label"], p["type"], p["direction"]) for p in inventory["ports"]] == [
        ("IN 1", "FDT_IN", "IN"), ("OUT 1", "FDT_OUT", "OUT"), ("OUT 2", "FDT_OUT", "OUT"),
    ]
    assert await fp.ports(db, T, fdt) == inventory
    trace = await fp.trace(db, T, inventory["ports"][0]["id"], direction="downstream")
    assert [[step["kind"] for step in path] for path in trace["paths"]] == [["port", "open"]]


async def test_cabinet_creation_rolls_back_ports_and_trays_if_provisioning_fails(db, fx, monkeypatch):
    from app.modules.network import cabinet_layout, service
    from app.modules.network.schemas import AssetCreate

    original = cabinet_layout.provision
    request_id = uuid.uuid4()

    async def fail_after_provision(session, asset, plan):
        await original(session, asset, plan)
        raise RuntimeError("injected provisioning failure")

    monkeypatch.setattr(cabinet_layout, "provision", fail_after_provision)
    with pytest.raises(RuntimeError, match="injected provisioning failure"):
        await service.create_asset(db, T, S["admin"], AssetCreate(
            asset_type="CABINET", asset_code="CAB-ATOMIC-ROLLBACK", capacity=144,
            cabinet_request_id=str(request_id),
            cabinet_configuration={"mode": "standard", "connector": "LC", "polish": "APC"},
            geometry={"type": "Point", "coordinates": [3.4, 6.5]},
        ))
    for table, column in (("net_assets", "id"), ("net_ports", "asset_id"), ("net_splice_trays", "asset_id")):
        found = (await db.execute(text(f"SELECT 1 FROM {table} WHERE {column} = :id"),
                                  {"id": request_id})).first()
        assert found is None


async def test_a_path_is_recorded_hop_by_hop(db, fx):
    admin = S["admin"]
    got = await fp.set_port_fibre(db, T, admin, port(S["olt_ports"], "PON 3")["id"], S["fdr"], 5)
    assert port(got["ports"], "PON 3")["fibre"]["label"] == "FP-FDR fibre 5 (Blue tube, Slate)"
    sp = await fp.add_splice(db, T, admin, S["cls"], {"cable_id": str(S["fdr"]), "fiber_no": 5},
                             {"cable_id": str(S["dst"]), "fiber_no": 2}, 0.08, "Tray 1")
    assert [(e["cable_code"], e["fiber_no"], e["side"]) for e in sp["splices"][0]["ends"]] == [("FP-FDR", 5, "B"), ("FP-DST", 2, "A")]   # as recorded
    assert {c["code"] for c in sp["cables"]} == {"FP-FDR", "FP-DST"}
    await fp.set_port_fibre(db, T, admin, port(S["fat_ports"], "IN 1")["id"], S["dst"], 2)
    await fp.set_port_fibre(db, T, admin, port(S["fat_ports"], "OUT 3")["id"], S["drop"], 1)
    await fp.set_port_fibre(db, T, admin, port(S["onu_ports"], "PON 1")["id"], S["drop"], 1)


async def test_from_the_olt_port_to_every_fat_port_and_down_the_drop(db, fx):
    got = await fp.trace(db, T, port(S["olt_ports"], "PON 3")["id"])
    assert len(got["paths"]) == 8 and got["complete"]
    to_onu = next(p for p in got["paths"] if p[-1].get("asset_code") == "FP-ONU")
    assert [(h["kind"], h.get("asset_code") or h.get("cable_code"), h.get("port") or h.get("fiber_no")) for h in to_onu] == [
        ("port", "FP-OLT", "PON 3"), ("fibre", "FP-FDR", 5), ("splice", "FP-CLS", None), ("fibre", "FP-DST", 2),
        ("port", "FP-FAT", "IN 1"), ("splitter", "FP-FAT", None), ("port", "FP-FAT", "OUT 3"), ("fibre", "FP-DROP", 1),
        ("port", "FP-ONU", "PON 1")]
    assert to_onu[1]["colour"] == "Slate" and to_onu[3]["colour"] == "Orange"
    free = [p for p in got["paths"] if p is not to_onu]
    assert sorted(p[-2]["port"] for p in free) == [f"OUT {i}" for i in (1, 2, 4, 5, 6, 7, 8)]
    assert all(p[-1]["kind"] == "free" for p in free)
    assert got["loss_db"][got["paths"].index(to_onu)] == 0.08


async def test_from_the_customer_up_to_the_olt(db, fx):
    got = await fp.trace(db, T, port(S["onu_ports"], "PON 1")["id"])
    assert len(got["paths"]) == 1 and got["complete"]
    hops = got["paths"][0]
    assert (hops[0]["port"], hops[-1]["asset_code"], hops[-1]["port"]) == ("PON 1", "FP-OLT", "PON 3")
    assert [h["kind"] for h in hops].count("splice") == 1


async def test_nothing_is_guessed(db, fx):
    got = await fp.trace(db, T, port(S["olt_ports"], "PON 1")["id"])           # no fibre on it
    assert got["paths"][0][-1] == {"kind": "open", "detail": "No fibre recorded on FP-OLT PON 1"} and not got["complete"]
    # a fibre recorded at one end only: open at the far end
    await fp.set_port_fibre(db, T, S["admin"], port(S["olt_ports"], "PON 2")["id"], S["fdr"], 6)
    got = await fp.trace(db, T, port(S["olt_ports"], "PON 2")["id"])
    assert got["paths"][0][-1]["kind"] == "open" and "FP-CLS" in got["paths"][0][-1]["detail"]


async def test_refusals(db, fx):
    admin = S["admin"]
    pon4 = port(S["olt_ports"], "PON 4")["id"]
    assert "doesn't end here" in await refused(fp.set_port_fibre(db, T, admin, pon4, S["dst"], 1))
    assert "fibres 1 to 24" in await refused(fp.set_port_fibre(db, T, admin, pon4, S["fdr"], 25))
    assert "already connected here, to port PON 3" in await refused(fp.set_port_fibre(db, T, admin, pon4, S["fdr"], 5), 409)
    assert "a splice in FP-CLS" in await refused(fp.add_splice(
        db, T, admin, S["cls"], {"cable_id": str(S["fdr"]), "fiber_no": 5}, {"cable_id": str(S["dst"]), "fiber_no": 3}), 409)
    assert "spliced to itself" in await refused(fp.add_splice(
        db, T, admin, S["cls"], {"cable_id": str(S["fdr"]), "fiber_no": 7}, {"cable_id": str(S["fdr"]), "fiber_no": 7}))
    assert "doesn't end at FP-CLS" in await refused(fp.add_splice(
        db, T, admin, S["cls"], {"cable_id": str(S["drop"]), "fiber_no": 1}, {"cable_id": str(S["fdr"]), "fiber_no": 7}))
    # the database refuses a second use whatever the caller
    with pytest.raises(Exception):
        async with db.begin_nested():
            await db.execute(text("INSERT INTO net_fiber_ends (tenant_id, cable_id, fiber_no, side, port_id) "
                                  "VALUES (:t, :c, 5, 'A', :p)"), {"t": T, "c": S["fdr"], "p": pon4})
    trail = (await db.execute(text("""
        SELECT entity_code, changed_fields[1] FROM network_audit_log WHERE entity_id IN (:o, :c, :f) AND entity_type = 'asset'
          AND changed_fields[1] IN ('port PON 3', 'splices', 'port IN 1') ORDER BY occurred_at
    """), {"o": S["olt"], "c": S["cls"], "f": S["fat"]})).all()
    assert [tuple(r) for r in trail] == [("FP-OLT", "port PON 3"), ("FP-CLS", "splices"), ("FP-FAT", "port IN 1")]


async def test_removing_the_splice_opens_the_path(db, fx):
    sp = (await fp.splices(db, T, S["cls"]))["splices"][0]
    left = await fp.remove_splice(db, T, S["admin"], sp["id"])
    assert left["splices"] == []
    got = await fp.trace(db, T, port(S["olt_ports"], "PON 3")["id"])
    assert len(got["paths"]) == 1 and got["paths"][0][-1]["kind"] == "open"


async def test_tenant_isolation(db, fx):
    for t in ("net_fiber_ends", "net_splices"):
        assert (await db.execute(text("SELECT relrowsecurity AND relforcerowsecurity FROM pg_class WHERE relname = :t"),
                                 {"t": t})).scalar_one(), t
    for call in (fp.ports(db, ref.TENANT_B, S["olt"]), fp.trace(db, ref.TENANT_B, port(S["olt_ports"], "PON 3")["id"])):
        assert (await refused(call, 404))
    assert (await refused(fp.trace(db, T, str(uuid.uuid4())), 404))
