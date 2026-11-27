"""
Slack / Teams integration config over HTTP (gap remediation 5.2).

Saving a webhook_url validates it against the provider's hosts (422 for an
internal or wrong-provider URL), and reading the config back masks it, since
the URL alone is enough to post into the channel. DNS is faked; the session
is joined to an outer transaction that is rolled back.
"""

import uuid

import pytest

from app.core import url_safety
from app.core.security import create_access_token
from app.modules.all_modules import Role
from app.modules.staff.models import User
from app.modules.tenants.models import Tenant
from tests.integration.test_webhook_endpoints import (  # noqa: F401  (fixtures)
    _dispose_app_engines, db, http,
)

SLACK = "https://hooks.slack.com/services/T000/B000/XXXX"


@pytest.fixture(autouse=True)
def fake_dns(monkeypatch):
    table = {"hooks.slack.com": ["3.33.1.1"], "evil.example.com": ["10.0.0.1"]}

    def resolve(host):
        if host not in table:
            raise OSError("NXDOMAIN")
        return table[host]
    monkeypatch.setattr(url_safety, "_resolve", resolve)


@pytest.fixture
async def admin_headers(db):
    tag = uuid.uuid4().hex[:8]
    t = Tenant(id=uuid.uuid4(), name=f"ch {tag}", slug=f"ch-{tag}",
               plan="starter", is_active=True, settings={})
    db.add(t)
    await db.flush()
    role = Role(tenant_id=t.id, name="Admin", level=5, is_system_role=True)
    db.add(role)
    await db.flush()
    u = User(tenant_id=t.id, username=f"adm-{tag}", email=f"adm-{tag}@opsyn.test",
             password_hash="x", role_id=role.id, is_active=True)
    db.add(u)
    await db.flush()
    token = create_access_token(str(u.id), {"role": "Admin", "role_level": 5,
                                            "tenant_id": str(t.id)})
    return {"Authorization": f"Bearer {token}"}


URL = "/api/v1/settings/integrations/slack/config"


@pytest.mark.parametrize("bad", [
    "http://hooks.slack.com/services/x",
    "https://evil.example.com/hook",
    "https://169.254.169.254/latest",
])
async def test_unsafe_webhook_url_rejected(http, admin_headers, bad):
    r = await http.post(URL, json={"config": {"webhook_url": bad}}, headers=admin_headers)
    assert r.status_code == 422, r.text


async def test_valid_webhook_saved_and_masked_on_read(http, admin_headers):
    r = await http.post(URL, json={"config": {"webhook_url": SLACK, "channel": "#ops"}},
                        headers=admin_headers)
    assert r.status_code == 200, r.text

    got = await http.get(URL, headers=admin_headers)
    assert got.status_code == 200, got.text
    data = got.json()["data"]
    assert data["webhook_url"] == "••••••"
    assert data["channel"] == "#ops"

    # Re-saving the masked placeholder keeps the stored URL (no 422, no overwrite).
    again = await http.post(URL, json={"config": {"webhook_url": "••••••", "channel": "#noc"}},
                            headers=admin_headers)
    assert again.status_code == 200, again.text


async def test_config_delete_works(http, admin_headers):
    """The delete path used the same broken `:s::jsonb` bind as the save path."""
    await http.post(URL, json={"config": {"webhook_url": SLACK}}, headers=admin_headers)
    r = await http.delete(URL, headers=admin_headers)
    assert r.status_code == 204, r.text
    got = await http.get(URL, headers=admin_headers)
    assert got.json()["data"] == {}


async def test_brand_settings_save(http, db, admin_headers):
    """Branding save used `:brand::jsonb`, which asyncpg can't parse -> 500."""
    r = await http.patch("/api/v1/settings/organisation/brand",
                         json={"primary_color": "#0055ff", "company_tagline": "Always on"},
                         headers=admin_headers)
    assert r.status_code == 200, r.text
