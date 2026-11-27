"""
GET /tasks/staff/department team and skill filters (gap remediation 5.3, plan G-03).

Drives the real route against the database: a manager's department has staff
in two teams with different skills. Filtering by team or skill narrows the
list; staff outside the caller's department never appear; each row carries
team and skill so the assign picker can show them.
"""

from __future__ import annotations

import uuid

import pytest

from app.modules.organisation.models import Department, Team
from app.modules.roles.models import Role
from app.modules.staff.models import StaffProfile, User
from app.modules.tenants.models import Tenant

URL = "/api/v1/tasks/staff/department"


def _auth(user, tenant_id, level):
    from app.core.security import create_access_token
    token = create_access_token(str(user.id), {
        "role": "Manager", "role_level": level, "tenant_id": str(tenant_id),
    })
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def org(db_session):
    tag = uuid.uuid4().hex[:8]
    t = Tenant(name=f"Staff filter {tag}", slug=f"sf-{tag}")
    db_session.add(t)
    await db_session.flush()

    mgr_role = Role(tenant_id=t.id, name="Manager", level=4, is_system_role=True)
    staff_role = Role(tenant_id=t.id, name="Staff", level=1, is_system_role=True)
    ops = Department(tenant_id=t.id, name="Field Ops")
    other = Department(tenant_id=t.id, name="Finance")
    db_session.add_all([mgr_role, staff_role, ops, other])
    await db_session.flush()

    north = Team(tenant_id=t.id, name="North", department_id=ops.id)
    south = Team(tenant_id=t.id, name="South", department_id=ops.id)
    db_session.add_all([north, south])
    await db_session.flush()

    async def person(first, dept, role, team=None, skill=None, spec=None):
        u = User(tenant_id=t.id, username=f"{first.lower()}-{tag}",
                 email=f"{first.lower()}-{tag}@opsyn.test", password_hash="x",
                 role_id=role.id, is_active=True)
        db_session.add(u)
        await db_session.flush()
        db_session.add(StaffProfile(
            user_id=u.id, tenant_id=t.id, staff_code=f"{first[:3].upper()}-{tag}",
            first_name=first, last_name="Test", department_id=dept.id,
            team_id=team.id if team else None, skill_category=skill, specialization=spec,
        ))
        await db_session.flush()
        return u

    manager = await person("Mona", ops, mgr_role)
    await person("Alice", ops, staff_role, north, "Splicing", "Fusion splicing 100%")
    await person("Bob",   ops, staff_role, south, "Radio",    "Microwave links")
    await person("Cara",  ops, staff_role, north, "Radio",    None)
    await person("Dan",   other, staff_role, north, "Splicing", None)   # other department
    await db_session.flush()
    return {"tenant": t, "manager": manager, "north": north, "south": south}


async def _names(client, org, **params):
    r = await client.get(URL, params=params,
                         headers=_auth(org["manager"], org["tenant"].id, 4))
    assert r.status_code == 200, r.text
    return sorted(row["first_name"] for row in r.json()["data"]), r.json()["data"]


async def test_unfiltered_lists_own_department_with_team_and_skill(client, org):
    names, rows = await _names(client, org)
    assert names == ["Alice", "Bob", "Cara"]          # not Dan (Finance), not the caller
    alice = next(r for r in rows if r["first_name"] == "Alice")
    assert alice["team_name"] == "North"
    assert alice["team_id"] == str(org["north"].id)
    assert alice["skill_category"] == "Splicing"


async def test_filter_by_team(client, org):
    names, _ = await _names(client, org, team_id=str(org["north"].id))
    assert names == ["Alice", "Cara"]


async def test_filter_by_skill_category_case_insensitive(client, org):
    names, _ = await _names(client, org, skill="radio")
    assert names == ["Bob", "Cara"]


async def test_filter_by_specialization_substring(client, org):
    names, _ = await _names(client, org, skill="microwave")
    assert names == ["Bob"]


async def test_skill_wildcards_are_literal(client, org):
    names, _ = await _names(client, org, skill="100%")
    assert names == ["Alice"]
    names, _ = await _names(client, org, skill="%")
    assert names == ["Alice"]                         # only the literal '%' match


async def test_team_and_skill_combine(client, org):
    names, _ = await _names(client, org, team_id=str(org["north"].id), skill="Radio")
    assert names == ["Cara"]
