# ============================================================
# OPSYN — tests/unit/test_task_guards.py   (gap remediation, Phase 1)
# Escalation permission, hand-off target validation (reassign /
# push-back), and the audit client-IP helper. DB calls are mocked.
# ============================================================

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from app.core.utils import get_client_ip
from app.modules.tasks.service import TaskWorkflowService


# ── Helpers ───────────────────────────────────────────────────

def _user(role_level=1, dept_id=None, tenant_id=None, active=True, deleted=False):
    u = MagicMock()
    u.id = uuid.uuid4()
    u.username = "u"
    u.tenant_id = tenant_id or uuid.uuid4()
    u.is_active = active
    u.is_deleted = deleted
    u.role = MagicMock()
    u.role.level = role_level
    u.staff_profile = MagicMock()
    u.staff_profile.department_id = dept_id
    u.staff_profile.approval_authority_level = 0
    return u


def _task(dept_id=None, assignee_id=None, created_by=None):
    t = MagicMock()
    t.id = uuid.uuid4()
    t.title = "T"
    t.ticket_number = "TSK-2026-0001"
    t.is_deleted = False
    t.department_id = dept_id or uuid.uuid4()
    t.assignee_user_id = assignee_id or uuid.uuid4()
    t.created_by = created_by or uuid.uuid4()
    t.project_id = None
    t.status = "in_progress"
    t.pipeline_stage = "in_progress"
    return t


def _db_returning(*objs):
    """Each db.execute() returns the next object via scalar_one_or_none()."""
    db = AsyncMock()
    results = []
    for o in objs:
        r = MagicMock()
        r.scalar_one_or_none.return_value = o
        r.scalar_one.return_value = o
        results.append(r)
    db.execute.side_effect = results
    db.add = MagicMock()
    return db


NOTE = "Customer outage has been open for three days"   # >= 20 chars


# ── 1.1 Escalation ────────────────────────────────────────────

@pytest.mark.asyncio
async def test_escalate_rejects_short_note():
    svc = TaskWorkflowService()
    with pytest.raises(HTTPException) as exc:
        await svc.escalate_task(AsyncMock(), uuid.uuid4(), "too short", _user())
    assert exc.value.status_code == 422


@pytest.mark.asyncio
async def test_escalate_forbidden_for_unrelated_staff():
    task = _task()
    caller = _user(role_level=1, dept_id=uuid.uuid4())   # other dept, not assignee/creator
    svc = TaskWorkflowService()
    with pytest.raises(HTTPException) as exc:
        await svc.escalate_task(_db_returning(task), task.id, NOTE, caller)
    assert exc.value.status_code == 403


@pytest.mark.parametrize("who", ["assignee", "creator", "dept_member", "team_lead"])
@pytest.mark.asyncio
async def test_escalate_allowed_for_involved_users(who):
    dept = uuid.uuid4()
    caller = _user(role_level=3 if who == "team_lead" else 1,
                   dept_id=dept if who == "dept_member" else uuid.uuid4())
    task = _task(
        dept_id=dept,
        assignee_id=caller.id if who == "assignee" else None,
        created_by=caller.id if who == "creator" else None,
    )
    svc = TaskWorkflowService()
    svc._reload = AsyncMock(return_value=task)
    with (
        patch("app.modules.tasks.service._get_dept_manager", new_callable=AsyncMock, return_value=None),
        patch("app.modules.tasks.service._log_audit_event", new_callable=AsyncMock) as audit,
    ):
        result = await svc.escalate_task(_db_returning(task), task.id, NOTE, caller, ip_address="203.0.113.7")
    assert result is task
    assert audit.await_args.kwargs["ip_address"] == "203.0.113.7"


# ── 1.2 Hand-off target validation ────────────────────────────

@pytest.mark.asyncio
async def test_target_missing_is_422_not_500():
    svc = TaskWorkflowService()
    caller = _user(role_level=3)
    with pytest.raises(HTTPException) as exc:
        await svc._load_target_user(_db_returning(None), uuid.uuid4(), _task(), caller)
    assert exc.value.status_code == 422


@pytest.mark.parametrize("active,deleted", [(False, False), (True, True)])
@pytest.mark.asyncio
async def test_target_inactive_or_deleted_rejected(active, deleted):
    task = _task()
    target = _user(dept_id=task.department_id, active=active, deleted=deleted)
    with pytest.raises(HTTPException) as exc:
        await TaskWorkflowService()._load_target_user(
            _db_returning(target), target.id, task, _user(role_level=3))
    assert exc.value.status_code == 422


@pytest.mark.asyncio
async def test_target_other_department_rejected_below_manager():
    task = _task()
    target = _user(dept_id=uuid.uuid4())
    with pytest.raises(HTTPException) as exc:
        await TaskWorkflowService()._load_target_user(
            _db_returning(target), target.id, task, _user(role_level=3))
    assert exc.value.status_code == 422


@pytest.mark.asyncio
async def test_target_other_department_allowed_for_manager():
    task = _task()
    target = _user(dept_id=uuid.uuid4())
    got = await TaskWorkflowService()._load_target_user(
        _db_returning(target), target.id, task, _user(role_level=4))
    assert got is target


@pytest.mark.asyncio
async def test_target_same_department_allowed():
    task = _task()
    target = _user(dept_id=task.department_id)
    got = await TaskWorkflowService()._load_target_user(
        _db_returning(target), target.id, task, _user(role_level=3))
    assert got is target


@pytest.mark.asyncio
async def test_push_back_validates_explicit_target():
    caller = _user(role_level=1)
    task = _task(assignee_id=caller.id)
    svc = TaskWorkflowService()
    # 1st execute: the task; 2nd: target lookup -> not found
    with pytest.raises(HTTPException) as exc:
        await svc.push_back_task(_db_returning(task, None), task.id,
                                 "A valid push-back reason", caller,
                                 to_user_id=uuid.uuid4())
    assert exc.value.status_code == 422
    assert task.assignee_user_id == caller.id     # not reassigned


@pytest.mark.asyncio
async def test_reassign_validates_target():
    dept = uuid.uuid4()
    caller = _user(role_level=3, dept_id=dept)
    task = _task(dept_id=dept)
    original = task.assignee_user_id
    with pytest.raises(HTTPException) as exc:
        await TaskWorkflowService().reassign_task(
            _db_returning(task, None), task.id, uuid.uuid4(), caller)
    assert exc.value.status_code == 422
    assert task.assignee_user_id == original


# ── 1.4 Client IP ─────────────────────────────────────────────

def _request(host, xff=None):
    r = MagicMock()
    r.client = MagicMock(host=host) if host else None
    r.headers = {"X-Forwarded-For": xff} if xff else {}
    return r


def test_client_ip_ignores_spoofed_forwarded_for():
    assert get_client_ip(_request("198.51.100.4", xff="1.2.3.4")) == "198.51.100.4"


def test_client_ip_uses_peer_address():
    assert get_client_ip(_request("198.51.100.4")) == "198.51.100.4"


def test_client_ip_none_without_client():
    assert get_client_ip(_request(None)) is None
