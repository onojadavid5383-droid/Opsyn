# ============================================================
# OPSYN — tests/unit/test_url_safety.py   (gap remediation, Phase 3)
# Outbound URL validation for tenant-configured integrations, and
# its use by the SmartOLT settings endpoint and pollers.
# DNS is replaced by a fake resolver; no network needed.
# ============================================================

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from app.core import url_safety
from app.core.url_safety import UnsafeURLError, validate_outbound_url

PUBLIC = {"app.smartolt.com": ["104.21.32.1"], "hooks.slack.com": ["3.33.1.1"]}


@pytest.fixture(autouse=True)
def fake_dns(monkeypatch):
    table = dict(PUBLIC)

    def resolve(host):
        if host not in table:
            raise OSError("NXDOMAIN")
        return table[host]
    monkeypatch.setattr(url_safety, "_resolve", resolve)
    return table


# ── Allowed ───────────────────────────────────────────────────

@pytest.mark.parametrize("url", [
    "https://app.smartolt.com",
    "https://app.smartolt.com/",
    "https://app.smartolt.com:8443/api",
    "  https://app.smartolt.com  ",
    "https://104.21.32.1",
])
def test_public_https_allowed(url):
    assert validate_outbound_url(url) == url.strip()


# ── Rejected: static checks ──────────────────────────────────

@pytest.mark.parametrize("url", [
    "http://app.smartolt.com",          # not https
    "ftp://app.smartolt.com",
    "https://user:pw@app.smartolt.com",  # credentials
    "https://",                          # no host
    "",
    "not a url",
    "https://app.smartolt.com:99999",    # bad port
    "https://localhost",
    "https://api.localhost",
    "https://db.internal",
    "https://printer.local",
])
def test_static_rejections(url):
    with pytest.raises(UnsafeURLError):
        validate_outbound_url(url)


# ── Rejected: non-public addresses ───────────────────────────

@pytest.mark.parametrize("ip", [
    "127.0.0.1", "10.0.0.5", "172.16.3.4", "192.168.1.1",
    "169.254.169.254",          # cloud metadata
    "100.64.0.1",               # carrier-grade NAT
    "0.0.0.0", "224.0.0.1",
    "::1", "fd00::1", "fe80::1",
    "::ffff:127.0.0.1",         # IPv4-mapped loopback
])
def test_private_ip_literals_rejected(ip):
    host = f"[{ip}]" if ":" in ip else ip
    with pytest.raises(UnsafeURLError):
        validate_outbound_url(f"https://{host}/")


def test_hostname_resolving_to_private_address_rejected(fake_dns):
    fake_dns["olt.example.com"] = ["10.1.2.3"]
    with pytest.raises(UnsafeURLError, match="non-public"):
        validate_outbound_url("https://olt.example.com")


def test_any_private_address_among_several_rejects(fake_dns):
    fake_dns["mixed.example.com"] = ["104.21.32.1", "192.168.0.10"]
    with pytest.raises(UnsafeURLError):
        validate_outbound_url("https://mixed.example.com")


def test_unresolvable_host_rejected():
    with pytest.raises(UnsafeURLError, match="resolved"):
        validate_outbound_url("https://nope.example.com")


# ── allowed_hosts (for Slack / Teams in Phase 5) ─────────────

def test_allowed_hosts_exact_and_wildcard(fake_dns):
    fake_dns["acme.webhook.office.com"] = ["52.96.0.1"]
    validate_outbound_url("https://hooks.slack.com/x", allowed_hosts=["hooks.slack.com"])
    validate_outbound_url("https://acme.webhook.office.com/x", allowed_hosts=["*.webhook.office.com"])
    with pytest.raises(UnsafeURLError, match="not an allowed host"):
        validate_outbound_url("https://app.smartolt.com", allowed_hosts=["hooks.slack.com"])


@pytest.mark.asyncio
async def test_async_variant_rejects(fake_dns):
    fake_dns["olt.example.com"] = ["10.1.2.3"]
    with pytest.raises(UnsafeURLError):
        await url_safety.assert_outbound_url("https://olt.example.com")


# ── SmartOLT settings endpoint ───────────────────────────────

def test_settings_rejects_unsafe_smartolt_url_with_422():
    from app.modules.settings.router import _validated_smartolt_url
    with pytest.raises(HTTPException) as exc:
        _validated_smartolt_url("http://169.254.169.254/latest/meta-data")
    assert exc.value.status_code == 422
    assert _validated_smartolt_url("https://app.smartolt.com") == "https://app.smartolt.com"


# ── Pollers skip unsafe URLs and escape the OLT id ───────────

def _http_client():
    client = AsyncMock()
    client.get.return_value = MagicMock(status_code=500, text="")
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=client)
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm, client


@pytest.mark.asyncio
async def test_port_sync_skips_tenant_with_unsafe_url(fake_dns):
    from app.tasks import infrastructure_sync
    fake_dns["olt.example.com"] = ["10.1.2.3"]
    cfg = SimpleNamespace(tenant_id=uuid.uuid4(), api_key="k", api_url="https://olt.example.com")
    db = AsyncMock()
    cm, client = _http_client()
    with patch.object(infrastructure_sync.httpx, "AsyncClient", return_value=cm):
        await infrastructure_sync._sync_tenant(db, cfg)
    db.execute.assert_not_awaited()
    client.get.assert_not_awaited()


@pytest.mark.asyncio
async def test_port_sync_escapes_olt_id_in_path():
    from app.tasks import infrastructure_sync
    cfg = SimpleNamespace(tenant_id=uuid.uuid4(), api_key="k", api_url="https://app.smartolt.com/")
    olt = SimpleNamespace(smartolt_olt_id="1/../../admin?x=1")
    db = AsyncMock()
    r = MagicMock()
    r.scalars.return_value.all.return_value = [olt]
    db.execute.return_value = r
    cm, client = _http_client()
    with patch.object(infrastructure_sync.httpx, "AsyncClient", return_value=cm):
        await infrastructure_sync._sync_tenant(db, cfg)
    url = client.get.await_args.args[0]
    assert url == "https://app.smartolt.com/api/v1/olts/1%2F..%2F..%2Fadmin%3Fx%3D1/ports"
