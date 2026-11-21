"""
Shared steps for suites that take a released design through construction (chunk 3.4).

Verification now needs every required test passed with complete evidence, and someone other than the installer. Suites
that are not about those rules use one administrator for every role, so they verify with an explicit administrator
override reason -- the recorded override path of DC-10, which only takes effect where that administrator installed the
item.
"""

import hashlib

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.modules.deployment import inspections, quality
from app.modules.deployment import service as deployment

OVERRIDE = "Test fixture: one administrator plays every role"
INSPECTOR = "ref.inspector"


async def inspector(db, tid, like):
    """A second person (chunk 4.3, DC-38): the FINAL inspection must be recorded by someone other than the acceptor.
    Same role as `like` (the fixture administrator); a fixed username, so it is created once per database."""
    from app.modules.staff.models import User
    q = select(User).options(selectinload(User.role)).where(User.username == INSPECTOR, User.tenant_id == tid)
    u = (await db.execute(q)).scalar_one_or_none()
    if u is None:
        db.add(User(tenant_id=tid, username=INSPECTOR, email=f"{INSPECTOR}.{str(tid)[:8]}@ref.test", password_hash="x",
                    role_id=like.role_id, is_active=True))
        await db.flush()
        u = (await db.execute(q)).scalar_one()
    return u


async def ticket(db, tid, who, title="Maintenance", number=None) -> tuple[str, str]:
    """A ticket in Tasks (chunk 5.5, DC-44): (task id, ticket number)."""
    import uuid as _uuid

    from sqlalchemy import text
    number = number or f"MT-{_uuid.uuid4().hex[:6].upper()}"
    tid_ = (await db.execute(text("""
        INSERT INTO tasks (id, tenant_id, title, created_by, ticket_number, status, priority, task_scope, pipeline_stage)
        VALUES (gen_random_uuid(), :t, :title, :by, :n, 'new', 'medium', 'internal', 'backlog') RETURNING id
    """), {"t": tid, "title": title, "by": who.id, "n": number})).scalar_one()
    return str(tid_), number


async def maintain(db, tid, author, approver, changes, title="Maintenance") -> dict:
    """A maintenance change set (chunk 5.5) from a new ticket, with the given changes
    [(target, id, kind, proposed, reason)], submitted, approved by someone else and published."""
    from app.modules.network import change_sets
    _, number = await ticket(db, tid, author, title)
    cs = await change_sets.open_set(db, tid, author, number, title)
    for target, rid, kind, proposed, reason in changes:
        await change_sets.add_item(db, tid, author, cs["id"], target, rid, kind, proposed, reason)
    await change_sets.submit(db, tid, author, cs["id"])
    await change_sets.decide(db, tid, approver, cs["id"], "APPROVE", None)
    return await change_sets.publish(db, tid, author, cs["id"])


async def pass_final_inspection(db, tid, who, design, package_id=None) -> dict:
    """A PASSED FINAL inspection with complete (hash-verified) evidence, recorded by `who` (on the named package when
    the design has several in construction -- chunk 4.4)."""
    i = await inspections.record_inspection(db, tid, who, design, "FINAL", "PASS", None, package_id)
    data = f"FINAL inspection of {design.id}".encode()
    e = await inspections.declare_evidence(db, tid, who, design, "final.txt", "text/plain", len(data),
                                           hashlib.sha256(data).hexdigest(), inspection_id=i["id"])
    await quality.upload_evidence(db, tid, design, e["id"], data)
    return i


async def pass_required_tests(db, tid, tester, design, items) -> None:
    """For each item, a PASS of every required test kind, each with complete (hash-verified) evidence."""
    req = await quality.required_tests(db, tid)
    for it in items:
        row = await quality._item(db, design, it["kind"], it["id"])
        for tk in req[it["kind"]].get(row.typ, []):
            t = await quality.record_test(db, tid, tester, design, it["kind"], it["id"], tk, "PASS", {"ok": True})
            data = f"{row.asset_code} {tk} evidence".encode()
            e = await quality.declare_evidence(db, tid, tester, design, it["kind"], it["id"], f"{tk}.txt", "text/plain",
                                               len(data), hashlib.sha256(data).hexdigest(), t["id"])
            await quality.upload_evidence(db, tid, design, e["id"], data)


async def install_and_verify(db, tid, admin, design, items, accept: bool = True) -> dict:
    """Install, pass the required tests with evidence, verify -- and (chunk 3.5) accept as built, which handover needs;
    since 4.3 a second person first records the passed FINAL inspection (DC-38)."""
    from app.modules.design import service as design_service
    await deployment.advance(db, tid, admin, design, items, "install", None)
    await pass_required_tests(db, tid, admin, design, items)
    out = await deployment.advance(db, tid, admin, design, items, "verify", None, OVERRIDE)
    if accept and not out["refused"]:
        d = await design_service.load_design(db, tid, str(design.id))
        await pass_final_inspection(db, tid, await inspector(db, tid, admin), d)
        await deployment.accept_asbuilt(db, tid, admin, await design_service.load_design(db, tid, str(design.id)))
    return out
