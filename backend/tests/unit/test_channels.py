# ============================================================
# OPSYN — tests/unit/test_channels.py   (gap remediation, Phase 5.2)
# Slack / Teams channel delivery: URL allowlist, payload shapes,
# after-commit queueing, worker delivery. No network, fake DNS.
# ============================================================

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import url_safety
from app.core.url_safety import UnsafeURLError
from app.modules.notifications import channels

SLACK = "https://hooks.slack.com/services/T000/B000/XXXX"
TEAMS = "https://acme.webhook.office.com/webhookb2/abc/IncomingWebhook/def"


@pytest.fixture(autouse=True)
def fake_dns(monkeypatch):
    table = {"hooks.slack.com": ["3.33.1.1"], "acme.webhook.office.com": ["52.96.0.1"],
             "evil.example.com": ["10.0.0.1"], "app.smartolt.com": ["104.21.32.1"]}

    def resolve(host):
        if host not in table:
            raise OSError("NXDOMAIN")
        return table[host]
    monkeypatch.setattr(url_safety, "_resolve", resolve)
    return table


# ── URL allowlist ─────────────────────────────────────────────

def test_valid_webhooks_accepted():
    assert channels.validate_channel_webhook("slack", SLACK) == SLACK
    assert channels.validate_channel_webhook("teams", TEAMS) == TEAMS


@pytest.mark.parametrize("key,url", [
    ("slack", "http://hooks.slack.com/services/x"),      # not https
    ("slack", "https://app.smartolt.com/x"),             # public, but not Slack
    ("slack", TEAMS),                                    # wrong provider
    ("teams", "https://evil.example.com/x"),
    ("teams", "https://127.0.0.1/x"),
])
def test_invalid_webhooks_rejected(key, url):
    with pytest.raises(UnsafeURLError):
        channels.validate_channel_webhook(key, url)


# ── Payloads ──────────────────────────────────────────────────

def test_slack_payload():
    p = channels.build_payload("slack", "Task escalated", "Note here", "https://app/x")
    assert p == {"text": "*Task escalated*\nNote here\n<https://app/x|Open in Opsyn>"}


def test_teams_payload_is_adaptive_card():
    p = channels.build_payload("teams", "T", "B", "https://app/x")
    att = p["attachments"][0]
    assert p["type"] == "message"
    assert att["contentType"] == "application/vnd.microsoft.card.adaptive"
    assert att["content"]["actions"][0]["url"] == "https://app/x"


def test_payload_text_is_clipped():
    p = channels.build_payload("slack", "t", "x" * 5000, None)
    assert len(p["text"]) < channels.MAX_TEXT + 20


@pytest.mark.parametrize("action,expected", [
    ("/tasks/1", "https://opsyn.example/tasks/1"),
    ("tasks/1", "https://opsyn.example/tasks/1"),
    ("https://elsewhere/x", "https://elsewhere/x"),
    ("", None),
])
def test_absolute_link(action, expected):
    assert channels.absolute_link(action, "https://opsyn.example/") == expected


def test_configured_channels_reads_tenant_settings():
    s = {"integrations": {"slack": {"webhook_url": SLACK, "channel": "#ops"},
                          "teams": {}, "pagerduty": {"api_key": "k"}}}
    assert list(channels.configured_channels(s)) == [("slack", SLACK)]
    assert list(channels.configured_channels(None)) == []


# ── Request side: queued until commit ─────────────────────────

def test_queue_is_noop_for_mock_sessions_and_missing_tenant():
    channels.queue_channel_announcement(AsyncMock(), uuid.uuid4(), "t", "b")   # no raise
    channels.queue_channel_announcement(AsyncSession(), None, "t", "b")


def test_queue_enqueues_only_after_commit():
    db = AsyncSession()
    tid = uuid.uuid4()
    with patch("app.core.celery_app.celery_app.send_task") as send:
        channels.queue_channel_announcement(db, tid, "Escalated", "Body", "/tasks/1")
        channels.queue_channel_announcement(db, tid, "Second", "Body 2", "")
        sync = db.sync_session
        assert event.contains(sync, "after_commit", channels._flush_pending)
        send.assert_not_called()                      # nothing before commit
        channels._flush_pending(sync)                 # what after_commit runs
    assert [c.kwargs["args"][1] for c in send.call_args_list] == ["Escalated", "Second"]
    assert all(c.args[0] == channels.TASK_NAME for c in send.call_args_list)
    assert channels._PENDING_KEY not in sync.info


def test_rollback_drops_queued_announcements():
    db = AsyncSession()
    with patch("app.core.celery_app.celery_app.send_task") as send:
        channels.queue_channel_announcement(db, uuid.uuid4(), "t", "b")
        channels._drop_pending(db.sync_session)        # what after_rollback runs
        channels._flush_pending(db.sync_session)
    send.assert_not_called()


def test_enqueue_failure_never_raises():
    db = AsyncSession()
    with patch("app.core.celery_app.celery_app.send_task", side_effect=RuntimeError("broker down")):
        channels.queue_channel_announcement(db, uuid.uuid4(), "t", "b")
        channels._flush_pending(db.sync_session)       # logged, not raised


# ── Worker side: delivery ─────────────────────────────────────

def _http(status=200):
    client = AsyncMock()
    client.post.return_value = MagicMock(status_code=status)
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=client)
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm, client


@pytest.mark.asyncio
async def test_deliver_posts_to_each_configured_channel():
    s = {"integrations": {"slack": {"webhook_url": SLACK}, "teams": {"webhook_url": TEAMS}}}
    cm, client = _http()
    with patch("httpx.AsyncClient", return_value=cm):
        out = await channels.deliver(s, "T", "B", "https://app/x")
    assert out == {"slack": "sent", "teams": "sent"}
    urls = [c.args[0] for c in client.post.await_args_list]
    assert urls == [SLACK, TEAMS]
    assert all(c.kwargs["follow_redirects"] is False for c in client.post.await_args_list)


@pytest.mark.asyncio
async def test_deliver_skips_url_that_is_no_longer_safe(fake_dns):
    fake_dns["hooks.slack.com"] = ["10.9.9.9"]           # DNS changed since save
    s = {"integrations": {"slack": {"webhook_url": SLACK}}}
    cm, client = _http()
    with patch("httpx.AsyncClient", return_value=cm):
        out = await channels.deliver(s, "T", "B", None)
    assert out["slack"].startswith("skipped")
    client.post.assert_not_awaited()


@pytest.mark.asyncio
async def test_deliver_reports_http_failure_without_raising():
    s = {"integrations": {"slack": {"webhook_url": SLACK}}}
    cm, _ = _http(status=500)
    with patch("httpx.AsyncClient", return_value=cm):
        out = await channels.deliver(s, "T", "B", None)
    assert out["slack"].startswith("failed")


@pytest.mark.asyncio
async def test_deliver_nothing_configured_makes_no_client():
    with patch("httpx.AsyncClient") as client_cls:
        assert await channels.deliver({}, "T", "B", None) == {}
    client_cls.assert_not_called()


# ── Celery registration ───────────────────────────────────────

def test_channel_task_is_registered():
    from app.core.celery_app import celery_app
    celery_app.loader.import_default_modules()
    assert channels.TASK_NAME in celery_app.tasks
