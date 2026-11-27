"""
TaskWorkflowService end to end on the real database (coverage work).

One tenant with two departments (Field Ops, NOC), a head (manager) for each,
a team lead, staff and an admin. Each test drives a workflow through the real
service and asserts what lands in the DB: task state, routing rows,
assignment/rejection/approval logs, notifications and audit entries.

The session is joined to an outer transaction that is rolled back.
"""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.modules.all_modules import Notification, Role
from app.modules.audit.router import AuditLog
from app.modules.organisation.models import Department
from app.modules.projects.models import Project
from app.modules.staff.models import StaffProfile, User
from app.modules.tasks.models import (
    ArchiveReference, Task, TaskAssignmentLog, TaskComment, TaskCompletionApproval,
    TaskDeptRouting, TaskRejectionLog,
)
from app.modules.tasks.service import TaskWorkflowService, can_approve_task_completion
from app.modules.tenants.models import Tenant
from tests.integration.test_webhook_endpoints import db  # noqa: F401  (rolled-back session)

svc = TaskWorkflowService()
REASON = "Splice records are incomplete for this run"


# ── World ─────────────────────────────────────────────────────

@pytest.fixture
async def w(db):
    tag = uuid.uuid4().hex[:8]
    t = Tenant(id=uuid.uuid4(), name=f"wf {tag}", slug=f"wf-{tag}",
               plan="starter", is_active=True, settings={})
    db.add(t)
    await db.flush()
    roles = {lvl: Role(tenant_id=t.id, name=n, level=lvl, is_system_role=True)
             for lvl, n in ((1, "Staff"), (3, "Team Lead"), (4, "Manager"), (5, "Admin"))}
    ops = Department(tenant_id=t.id, name=f"Field Ops {tag}")
    noc = Department(tenant_id=t.id, name=f"NOC {tag}")
    db.add_all([*roles.values(), ops, noc])
    await db.flush()

    async def person(name, dept, level):
        u = User(tenant_id=t.id, username=f"{name}-{tag}", email=f"{name}-{tag}@wf.test",
                 password_hash="x", role_id=roles[level].id, is_active=True)
        db.add(u)
        await db.flush()
        if dept is not None:
            db.add(StaffProfile(tenant_id=t.id, user_id=u.id, staff_code=f"{name[:4].upper()}-{tag}",
                                first_name=name.title(), last_name="Test", department_id=dept.id))
            await db.flush()
        return u

    people = {
        "mgr":    await person("mgr", ops, 4),
        "lead":   await person("lead", ops, 3),
        "alice":  await person("alice", ops, 1),
        "bob":    await person("bob", ops, 1),
        "nocmgr": await person("nocmgr", noc, 4),
        "carl":   await person("carl", noc, 1),
        "admin":  await person("admin", ops, 5),
        "nodept": await person("nodept", None, 1),
    }
    ops.head_user_id = people["mgr"].id
    noc.head_user_id = people["nocmgr"].id
    await db.flush()

    loaded = {}
    for k, u in people.items():
        loaded[k] = (await db.execute(
            select(User).options(selectinload(User.role), selectinload(User.staff_profile))
            .where(User.id == u.id)
        )).scalar_one()
    return SimpleNamespace(db=db, tenant=t, ops=ops, noc=noc, **loaded)


def _payload(**kw):
    base = dict(title="Fix fibre cut", description="Zone 4", priority="high",
                deadline="2026-12-31T12:00:00", department_id=None, assignee_user_id=None,
                tags=["#fibre", "urgent"], estimated_hours=3.5, source_app=None,
                archive_refs=[], project_id=None)
    base.update(kw)
    return SimpleNamespace(**base)


async def _count(db, model, *where):
    return (await db.execute(select(func.count()).select_from(model).where(*where))).scalar_one()


async def _notes(db, user, ntype=None):
    q = select(Notification).where(Notification.recipient_id == user.id)
    if ntype:
        q = q.where(Notification.type == ntype)
    return (await db.execute(q)).scalars().all()


async def _audit(db, task, action):
    return await _count(db, AuditLog, AuditLog.target_id == str(task.id), AuditLog.action == action)


async def _in_progress(w, task, assignee):
    t = await w.db.get(Task, task.id)
    t.assignee_user_id = assignee.id
    t.status = "in_progress"
    t.pipeline_stage = "in_progress"
    await w.db.flush()
    return t


# ── Internal tasks ────────────────────────────────────────────

async def test_internal_task_with_assignee(w):
    task = await svc.create_internal_task(w.db, _payload(assignee_user_id=w.alice.id), w.mgr)
    assert task.task_scope == "internal" and task.status == "assigned"
    assert task.department_id == w.ops.id and task.ticket_number.startswith("TSK-")
    assert sorted(tg.tag for tg in task.tags) == ["fibre", "urgent"]
    assert task.deadline is not None
    assert await _count(w.db, TaskAssignmentLog, TaskAssignmentLog.task_id == task.id) == 1
    assert len(await _notes(w.db, w.alice, "task_assigned")) == 1
    assert await _audit(w.db, task, "task.created") == 1


async def test_internal_task_without_assignee_is_new(w):
    task = await svc.create_internal_task(w.db, _payload(deadline="not-a-date"), w.alice)
    assert task.status == "new" and task.deadline is None


async def test_internal_task_rejects_assignee_from_other_department(w):
    with pytest.raises(HTTPException) as exc:
        await svc.create_internal_task(w.db, _payload(assignee_user_id=w.carl.id), w.mgr)
    assert exc.value.status_code == 422


async def test_internal_task_rejects_unknown_assignee_and_missing_department(w):
    with pytest.raises(HTTPException):
        await svc.create_internal_task(w.db, _payload(assignee_user_id=uuid.uuid4()), w.mgr)
    with pytest.raises(HTTPException) as exc:
        await svc.create_internal_task(w.db, _payload(), w.nodept)
    assert exc.value.status_code == 422


# ── External tasks, routing ───────────────────────────────────

async def _external(w, dept=None, caller=None):
    return await svc.create_external_task(
        w.db, _payload(department_id=(dept or w.noc).id), caller or w.mgr, source_app="sales")


async def test_external_task_creates_project_routing_and_notifies_department(w):
    task, project = await _external(w)
    assert task.task_scope == "external" and task.pipeline_stage == "backlog"
    assert project.auto_generated and project.ticket_number.startswith("PRJ-")
    routing = (await w.db.execute(
        select(TaskDeptRouting).where(TaskDeptRouting.task_id == task.id))).scalars().all()
    assert [(r.department_id, r.is_current, r.routing_order) for r in routing] == [(w.noc.id, True, 1)]
    assert len(await _notes(w.db, w.carl, "task_assigned")) == 1
    assert len(await _notes(w.db, w.nocmgr, "task_assigned")) == 1
    assert await _audit(w.db, task, "task.created") == 1


async def test_external_task_requires_valid_department(w):
    with pytest.raises(HTTPException):
        await svc.create_external_task(w.db, _payload(), w.mgr)
    with pytest.raises(HTTPException):
        await svc.create_external_task(w.db, _payload(department_id=uuid.uuid4()), w.mgr)


async def test_assign_forward_reassign_in_department(w):
    task, _ = await _external(w)
    task = await svc.assign_task(w.db, task.id, w.carl.id, w.nocmgr, note="please", ip_address="198.51.100.1")
    assert task.assignee_user_id == w.carl.id and task.status == "assigned"
    routing = (await w.db.execute(select(TaskDeptRouting).where(
        TaskDeptRouting.task_id == task.id, TaskDeptRouting.is_current.is_(True)))).scalar_one()
    assert routing.assigned_to_user_id == w.carl.id

    # assignment needs a manager/lead in the task's department
    with pytest.raises(HTTPException) as exc:
        await svc.assign_task(w.db, task.id, w.carl.id, w.mgr)
    assert exc.value.status_code == 403
    with pytest.raises(HTTPException):
        await svc.assign_task(w.db, task.id, uuid.uuid4(), w.nocmgr)

    task = await svc.reassign_task(w.db, task.id, w.nocmgr.id, w.nocmgr, reason="cover")
    assert task.assignee_user_id == w.nocmgr.id
    assert len(await _notes(w.db, w.carl, "task_assigned")) >= 2          # assigned + reassigned away

    task = await svc.forward_task(w.db, task.id, w.carl.id, w.nocmgr, note="back to you")
    assert task.assignee_user_id == w.carl.id
    assert await _count(w.db, TaskAssignmentLog, TaskAssignmentLog.task_id == task.id) == 3


async def test_forward_rules(w):
    task, _ = await _external(w)
    await svc.assign_task(w.db, task.id, w.carl.id, w.nocmgr)
    with pytest.raises(HTTPException) as exc:                 # not assignee, low role
        await svc.forward_task(w.db, task.id, w.carl.id, w.alice)
    assert exc.value.status_code == 403
    with pytest.raises(HTTPException):                        # target in another dept
        await svc.forward_task(w.db, task.id, w.alice.id, w.carl)
    with pytest.raises(HTTPException):                        # unknown target
        await svc.forward_task(w.db, task.id, uuid.uuid4(), w.carl)


async def test_forward_dept_then_return_dept(w):
    task, _ = await _external(w, dept=w.noc)
    task = await svc.forward_dept(w.db, task.id, w.ops.id, w.nocmgr, note="needs field crew")
    assert task.department_id == w.ops.id and task.assignee_user_id is None
    assert len(await _notes(w.db, w.alice, "dept_transfer")) == 1

    task = await svc.return_dept(w.db, task.id, REASON, w.mgr)
    assert task.department_id == w.noc.id and task.status == "in_progress"
    rows = (await w.db.execute(select(TaskDeptRouting).where(TaskDeptRouting.task_id == task.id)
                               .order_by(TaskDeptRouting.routing_order))).scalars().all()
    assert [(r.department_id, r.is_current) for r in rows] == [(w.noc.id, True), (w.ops.id, False)]
    assert rows[1].exit_reason == "dept_return"
    assert await _count(w.db, TaskRejectionLog, TaskRejectionLog.task_id == task.id,
                        TaskRejectionLog.rejection_type == "dept_return") == 1


async def test_dept_routing_rules(w):
    internal = await svc.create_internal_task(w.db, _payload(), w.mgr)
    with pytest.raises(HTTPException):
        await svc.forward_dept(w.db, internal.id, w.noc.id, w.mgr)
    with pytest.raises(HTTPException):
        await svc.return_dept(w.db, internal.id, REASON, w.mgr)

    task, _ = await _external(w)
    with pytest.raises(HTTPException) as exc:
        await svc.forward_dept(w.db, task.id, w.ops.id, w.carl)
    assert exc.value.status_code == 403
    with pytest.raises(HTTPException):
        await svc.forward_dept(w.db, task.id, w.noc.id, w.nocmgr)          # same dept
    with pytest.raises(HTTPException):
        await svc.return_dept(w.db, task.id, "short", w.nocmgr)
    with pytest.raises(HTTPException) as exc:
        await svc.return_dept(w.db, task.id, REASON, w.carl)
    assert exc.value.status_code == 403
    with pytest.raises(HTTPException):                                     # no previous dept
        await svc.return_dept(w.db, task.id, REASON, w.nocmgr)


# ── Push-back notification chain ──────────────────────────────

async def test_push_back_notifies_full_chain(w):
    task, project = await _external(w, dept=w.noc)
    project.owner_id = w.admin.id
    await svc.assign_task(w.db, task.id, w.carl.id, w.nocmgr)
    await svc.forward_dept(w.db, task.id, w.ops.id, w.nocmgr)
    await svc.assign_task(w.db, task.id, w.alice.id, w.mgr)
    task = await svc.push_back_task(w.db, task.id, REASON, w.alice, to_user_id=w.bob.id, ip_address="x")

    assert task.assignee_user_id == w.bob.id and task.pipeline_stage == "in_progress"
    assert await _count(w.db, TaskRejectionLog, TaskRejectionLog.task_id == task.id,
                        TaskRejectionLog.rejection_type == "push_back") == 1
    for who in ("bob", "mgr", "carl", "nocmgr", "admin"):
        assert await _notes(w.db, getattr(w, who), "push_back"), f"{who} not notified"
    assert not await _notes(w.db, w.alice, "push_back")                    # the actor
    assert await _audit(w.db, task, "task.push_back") == 1


async def test_push_back_rejects_short_reason_and_outsiders(w):
    task = await svc.create_internal_task(w.db, _payload(assignee_user_id=w.alice.id), w.mgr)
    with pytest.raises(HTTPException):
        await svc.push_back_task(w.db, task.id, "short", w.alice)
    with pytest.raises(HTTPException) as exc:
        await svc.push_back_task(w.db, task.id, REASON, w.bob)
    assert exc.value.status_code == 403


# ── Escalation ────────────────────────────────────────────────

async def test_escalation_comments_and_notifies_manager(w):
    task = await svc.create_internal_task(w.db, _payload(assignee_user_id=w.alice.id), w.mgr)
    await svc.escalate_task(w.db, task.id, "Customer outage open for three days now", w.alice)
    assert len(await _notes(w.db, w.mgr, "escalation")) == 1
    comments = (await w.db.execute(select(TaskComment).where(TaskComment.task_id == task.id))).scalars().all()
    assert any(c.type == "SYSTEM" and "ESCALATION" in c.body for c in comments)
    with pytest.raises(HTTPException) as exc:
        await svc.escalate_task(w.db, task.id, "Customer outage open for three days now", w.carl)
    assert exc.value.status_code == 403


# ── Dual approval, reopen ─────────────────────────────────────

async def test_dual_approval_archives_and_completes_project(w):
    task, project = await _external(w, dept=w.ops)
    await _in_progress(w, task, w.alice)

    with pytest.raises(HTTPException) as exc:
        await svc.mark_done(w.db, task.id, w.bob)
    assert exc.value.status_code == 403
    task = await svc.mark_done(w.db, task.id, w.alice, ip_address="x")
    assert task.status == "done" and task.pipeline_stage == "unit_done"
    assert await _notes(w.db, w.lead, "approval_needed")
    assert await _notes(w.db, w.admin, "approval_needed")
    with pytest.raises(HTTPException):
        await svc.mark_done(w.db, task.id, w.alice)

    with pytest.raises(HTTPException) as exc:
        await svc.approve_done(w.db, task.id, w.bob)
    assert exc.value.status_code == 403
    task = await svc.approve_done(w.db, task.id, w.lead)
    assert task.status == "archived" and task.pipeline_stage == "archive"
    assert await _notes(w.db, w.alice, "completion_approved")
    assert await _count(w.db, TaskCompletionApproval, TaskCompletionApproval.task_id == task.id) == 2
    await w.db.refresh(project)
    assert project.pipeline_status == "completed"
    with pytest.raises(HTTPException):
        await svc.approve_done(w.db, task.id, w.lead)


async def test_mark_done_requires_in_progress(w):
    task = await svc.create_internal_task(w.db, _payload(assignee_user_id=w.alice.id), w.mgr)
    with pytest.raises(HTTPException) as exc:
        await svc.mark_done(w.db, task.id, w.alice)
    assert exc.value.status_code == 422
    with pytest.raises(HTTPException):
        await svc.approve_done(w.db, task.id, w.admin)                     # not done yet


async def test_reject_done_returns_to_in_progress(w):
    task = await svc.create_internal_task(w.db, _payload(), w.mgr)
    await _in_progress(w, task, w.alice)
    await svc.mark_done(w.db, task.id, w.alice)
    task = await svc.reject_done(w.db, task.id, REASON, w.mgr)
    assert task.status == "in_progress" and not task.assignee_confirmed_done
    assert await _count(w.db, TaskRejectionLog, TaskRejectionLog.task_id == task.id,
                        TaskRejectionLog.rejection_type == "completion_rejected") == 1
    assert await _notes(w.db, w.alice, "push_back")
    with pytest.raises(HTTPException):
        await svc.reject_done(w.db, task.id, REASON, w.mgr)                # not done any more
    with pytest.raises(HTTPException) as exc:
        await svc.reject_done(w.db, task.id, REASON, w.carl)
    assert exc.value.status_code == 403


async def test_reopen_archived_task(w):
    task = await svc.create_internal_task(w.db, _payload(), w.alice)
    with pytest.raises(HTTPException):
        await svc.reopen_task(w.db, task.id, w.alice)                      # not archived
    await _in_progress(w, task, w.bob)
    await svc.mark_done(w.db, task.id, w.bob)
    await svc.approve_done(w.db, task.id, w.mgr)
    with pytest.raises(HTTPException) as exc:
        await svc.reopen_task(w.db, task.id, w.carl)
    assert exc.value.status_code == 403
    task = await svc.reopen_task(w.db, task.id, w.alice)
    assert task.is_reopened and task.pipeline_stage == "in_progress"
    assert await _notes(w.db, w.bob, "task_reopened")
    assert await _notes(w.db, w.mgr, "task_reopened")


async def test_completion_approval_scope(w):
    task, project = await _external(w, dept=w.ops, caller=w.carl)
    t = await w.db.get(Task, task.id)
    assert await can_approve_task_completion(w.db, t, w.admin)
    assert await can_approve_task_completion(w.db, t, w.lead)
    assert await can_approve_task_completion(w.db, t, w.carl)              # project creator
    assert not await can_approve_task_completion(w.db, t, w.alice)
    assert not await can_approve_task_completion(w.db, t, w.nocmgr)        # other dept manager


# ── Delete / restore / purge ──────────────────────────────────

async def test_soft_delete_restore_purge(w):
    task = await svc.create_internal_task(w.db, _payload(assignee_user_id=w.alice.id), w.alice)
    with pytest.raises(HTTPException):
        await svc.soft_delete(w.db, task.id, "short", w.mgr)
    with pytest.raises(HTTPException) as exc:
        await svc.soft_delete(w.db, task.id, REASON, w.lead)
    assert exc.value.status_code == 403
    with pytest.raises(HTTPException):
        await svc.purge_task(w.db, task.id, w.admin)                       # not deleted yet
    with pytest.raises(HTTPException):
        await svc.restore_task(w.db, task.id, w.mgr)                       # not deleted yet

    await svc.soft_delete(w.db, task.id, REASON, w.mgr, ip="x")
    deleted = await w.db.get(Task, task.id)
    assert deleted.is_deleted and deleted.deletion_reason == REASON
    assert await _notes(w.db, w.mgr, "task_deleted")                      # creator's dept head
    with pytest.raises(HTTPException):
        await svc.soft_delete(w.db, task.id, REASON, w.mgr)
    with pytest.raises(HTTPException):                                     # deleted tasks hidden
        await svc.assign_task(w.db, task.id, w.bob.id, w.mgr)

    restored = await svc.restore_task(w.db, task.id, w.mgr)
    assert not restored.is_deleted and restored.pipeline_stage == "backlog"
    with pytest.raises(HTTPException) as exc:
        await svc.restore_task(w.db, task.id, w.lead)
    assert exc.value.status_code == 403

    await svc.soft_delete(w.db, task.id, REASON, w.mgr)
    with pytest.raises(HTTPException) as exc:
        await svc.purge_task(w.db, task.id, w.mgr)
    assert exc.value.status_code == 403
    await svc.purge_task(w.db, task.id, w.admin)
    assert await w.db.get(Task, task.id) is None
    with pytest.raises(HTTPException):
        await svc.purge_task(w.db, task.id, w.admin)
    with pytest.raises(HTTPException):
        await svc.restore_task(w.db, uuid.uuid4(), w.mgr)


# ── Archive references ────────────────────────────────────────

async def test_archive_references_only_link_archived_tasks(w):
    old = await svc.create_internal_task(w.db, _payload(title="Old splice"), w.mgr)
    live = await svc.create_internal_task(w.db, _payload(title="Live job"), w.mgr)
    o = await w.db.get(Task, old.id)
    o.pipeline_stage = "archive"
    await w.db.flush()
    task = await svc.create_internal_task(w.db, _payload(archive_refs=[old.id, live.id]), w.mgr)
    refs = (await w.db.execute(select(ArchiveReference).where(
        ArchiveReference.task_id == task.id))).scalars().all()
    assert [r.referenced_archive_task_id for r in refs] == [old.id]


async def test_get_task_or_404(w):
    with pytest.raises(HTTPException) as exc:
        await svc.escalate_task(w.db, uuid.uuid4(), "Customer outage open for three days now", w.mgr)
    assert exc.value.status_code == 404
    assert await _count(w.db, Project, Project.tenant_id == w.tenant.id) == 0
