# ============================================================
# OPSYN — app/modules/notifications/channels.py
# Team-channel delivery (Slack, Microsoft Teams) for in-app
# notifications. Gap remediation 5.2: the integrations settings
# page stored a webhook_url for both, but nothing ever posted.
#
# Flow:
#   queue_channel_announcement(db, tenant_id, ...)   -- in a request
#     -> held on the session, enqueued only AFTER the transaction
#        commits (a rolled-back action never reaches a channel)
#   Celery "notifications.post_to_channels"           -- in a worker
#     -> loads the tenant's integrations from the DB (the secret
#        webhook URL never travels through the broker), re-validates
#        each URL against the provider's host allowlist, and posts.
#
# A tenant enables a channel by saving its config under
# Settings -> Integrations (tenants.settings.integrations.<key>).
# ============================================================

from __future__ import annotations

import logging
import uuid
from typing import Iterable, Optional

from app.core.url_safety import UnsafeURLError, assert_outbound_url, validate_outbound_url

log = logging.getLogger("opsyn.channels")

# Hosts each provider's incoming webhooks are served from. Teams covers the
# legacy Office 365 connector URLs and the Workflows (Power Automate) ones.
CHANNEL_HOSTS: dict[str, tuple[str, ...]] = {
    "slack": ("hooks.slack.com",),
    "teams": ("*.webhook.office.com", "*.logic.azure.com", "*.api.powerplatform.com"),
}
CHANNEL_KEYS = tuple(CHANNEL_HOSTS)

TASK_NAME = "notifications.post_to_channels"
_PENDING_KEY = "opsyn_channel_announcements"
MAX_TEXT = 1500


# ── Validation (settings save + send time) ────────────────────

def validate_channel_webhook(key: str, url: str) -> str:
    """Raise UnsafeURLError unless `url` is an https webhook on `key`'s hosts."""
    return validate_outbound_url(url, allowed_hosts=CHANNEL_HOSTS[key])


# ── Payloads ──────────────────────────────────────────────────

def _clip(s: Optional[str], n: int = MAX_TEXT) -> str:
    s = (s or "").strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def build_payload(key: str, title: str, body: str, link: Optional[str]) -> dict:
    title, body = _clip(title, 200), _clip(body)
    if key == "slack":
        text = f"*{title}*\n{body}"
        if link:
            text += f"\n<{link}|Open in Opsyn>"
        return {"text": text}
    # Teams: an Adaptive Card, accepted by both connector and Workflows webhooks.
    card = {
        "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
        "type": "AdaptiveCard",
        "version": "1.4",
        "body": [
            {"type": "TextBlock", "text": title, "weight": "Bolder", "wrap": True},
            {"type": "TextBlock", "text": body, "wrap": True},
        ],
    }
    if link:
        card["actions"] = [{"type": "Action.OpenUrl", "title": "Open in Opsyn", "url": link}]
    return {"type": "message", "attachments": [
        {"contentType": "application/vnd.microsoft.card.adaptive", "content": card},
    ]}


def absolute_link(action_url: Optional[str], frontend_url: str) -> Optional[str]:
    if not action_url:
        return None
    if action_url.startswith(("https://", "http://")):
        return action_url
    return frontend_url.rstrip("/") + "/" + action_url.lstrip("/")


# ── Request side: queue until commit ──────────────────────────

def queue_channel_announcement(
    db, tenant_id: Optional[uuid.UUID], title: str, body: str, action_url: str = "",
) -> None:
    """Hold an announcement on the session; post it after a successful commit.

    No-op outside a real AsyncSession (unit tests with mocks) or without a
    tenant. Never raises: channel delivery must not break the user's action.
    """
    try:
        from sqlalchemy import event
        from sqlalchemy.ext.asyncio import AsyncSession
        if tenant_id is None or not isinstance(db, AsyncSession):
            return
        sync = db.sync_session
        pending = sync.info.get(_PENDING_KEY)
        if pending is None:
            pending = sync.info[_PENDING_KEY] = []
            event.listen(sync, "after_commit", _flush_pending, once=True)
            event.listen(sync, "after_rollback", _drop_pending, once=True)
        pending.append((str(tenant_id), _clip(title, 200), _clip(body), action_url or ""))
    except Exception:
        log.exception("channel_announcement_queue_failed")


def _drop_pending(sync_session) -> None:
    sync_session.info.pop(_PENDING_KEY, None)


def _flush_pending(sync_session) -> None:
    items = sync_session.info.pop(_PENDING_KEY, None) or []
    if not items:
        return
    try:
        from app.core.celery_app import celery_app
        for args in items:
            celery_app.send_task(TASK_NAME, args=list(args))
    except Exception:
        log.exception("channel_announcement_enqueue_failed", extra={"count": len(items)})


# ── Worker side: deliver ──────────────────────────────────────

def configured_channels(tenant_settings: Optional[dict]) -> Iterable[tuple[str, str]]:
    integrations = (tenant_settings or {}).get("integrations") or {}
    for key in CHANNEL_KEYS:
        url = (integrations.get(key) or {}).get("webhook_url")
        if url:
            yield key, url


async def post_to_channel(client, key: str, url: str, payload: dict) -> None:
    """POST one payload. Re-checks the URL (DNS may have changed since save);
    redirects are not followed, so a webhook host can't bounce us inward."""
    await assert_outbound_url(url, allowed_hosts=CHANNEL_HOSTS[key])
    resp = await client.post(url, json=payload, follow_redirects=False)
    if not (200 <= resp.status_code < 300):
        raise RuntimeError(f"{key} webhook returned {resp.status_code}")


async def deliver(tenant_settings: Optional[dict], title: str, body: str,
                  link: Optional[str]) -> dict[str, str]:
    """Post to every configured channel; returns {key: 'sent'|'skipped: …'|'failed: …'}."""
    import httpx
    results: dict[str, str] = {}
    channels = list(configured_channels(tenant_settings))
    if not channels:
        return results
    async with httpx.AsyncClient(timeout=10) as client:
        for key, url in channels:
            try:
                await post_to_channel(client, key, url, build_payload(key, title, body, link))
                results[key] = "sent"
            except UnsafeURLError as exc:
                results[key] = f"skipped: {exc}"
                log.warning("channel_webhook_rejected", extra={"channel": key, "reason": str(exc)})
            except Exception as exc:
                results[key] = f"failed: {exc}"
                log.warning("channel_post_failed", extra={"channel": key, "error": str(exc)})
    return results
