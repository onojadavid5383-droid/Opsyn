"""
/tasks/analytics/assignments used to answer 500 on every call: it selected
StaffProfile.full_name, a Python property rather than a column. It also had no
tenant filter, leaving tenant isolation to RLS alone.
"""

DEV_ADMIN_NAME = "David Onoja"      # seeded by scripts/seed.py into the dev tenant


async def test_assignment_analytics_lists_staff_by_name(client, admin_token):
    resp = await client.get("/api/v1/tasks/analytics/assignments",
                            headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 200, resp.text
    rows = resp.json()["data"]
    assert isinstance(rows, list) and rows
    assert any(r.get("full_name") == DEV_ADMIN_NAME for r in rows), rows[:3]
    assert all(isinstance(r.get("full_name"), str) and r["full_name"].strip() for r in rows)
