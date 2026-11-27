# ============================================================
# OPSYN CELERY TASK — Outage Customer Notifications
# app/tasks/customer_notifications.py
#
# Fires when an outage is logged/received.
# Loads matching auto-rules, sends via SMS (Termii) or Email.
# Logs all attempts to outage_notification_log.
# ============================================================

from __future__ import annotations

import asyncio
import uuid
import structlog

from app.core.celery_app import celery_app

log = structlog.get_logger(__name__)

SEVERITY_RANK = {"critical": 4, "high": 3, "warning": 2, "low": 1}

# Termii's bulk endpoint accepts at most 100 numbers per request.
SMS_BATCH_SIZE = 100
# Country code applied to local numbers written with a leading 0
# (e.g. 08012345678 -> 2348012345678). Termii is a Nigerian provider.
DEFAULT_COUNTRY_CODE = "234"


@celery_app.task(name="notifications.send_outage_notifications", bind=True, max_retries=2, default_retry_delay=60)
def send_outage_notifications(self, outage_id: str, tenant_id: str) -> None:
    """Evaluate auto-rules for an outage and send customer notifications."""
    try:
        asyncio.run(_send_notifications(outage_id, tenant_id))
    except Exception as exc:
        log.error("customer_notif_failed", outage_id=outage_id, error=str(exc))
        raise self.retry(exc=exc)


async def _send_notifications(outage_id: str, tenant_id: str) -> None:
    from app.tasks._db import make_task_session
    from app.modules.all_modules import OutageIncident
    from app.modules.shifts.models import OutageNotificationRule
    from sqlalchemy import select

    engine, db = await make_task_session()
    try:
        outage = (await db.execute(
            select(OutageIncident).where(OutageIncident.id == uuid.UUID(outage_id))
        )).scalar_one_or_none()

        if not outage:
            return

        rules = (await db.execute(
            select(OutageNotificationRule).where(
                OutageNotificationRule.tenant_id == uuid.UUID(tenant_id),
                OutageNotificationRule.is_auto.is_(True),
                OutageNotificationRule.is_active.is_(True),
            )
        )).scalars().all()

        outage_sev_rank = SEVERITY_RANK.get(outage.severity, 1)

        for rule in rules:
            rule_sev_rank = SEVERITY_RANK.get(rule.min_severity, 1)
            if outage_sev_rank < rule_sev_rank:
                continue
            if (outage.affected_subscribers or 0) < (rule.min_subscribers or 0):
                continue

            channels = rule.channels or ["sms"]
            msg = _render_template(rule.message_template or _default_template(), outage)

            for channel in channels:
                await _dispatch_channel(db, outage, rule, channel, msg)

        await db.commit()
    except Exception:
        await db.rollback()
        raise
    finally:
        await db.close()
        await engine.dispose()


def _render_template(template: str, outage) -> str:
    return (template
            .replace("{reference}",   outage.reference or "")
            .replace("{title}",       outage.title or "")
            .replace("{severity}",    outage.severity or "")
            .replace("{status}",      outage.status or "")
            .replace("{olt}",         outage.olt_reference or "N/A")
            .replace("{subscribers}", str(outage.affected_subscribers or 0)))


def _default_template() -> str:
    return (
        "Opsyn Network Alert: {reference} — {title}. "
        "Severity: {severity}. Affected area: {olt}. "
        "We are working to resolve this. Apologies for the inconvenience."
    )


def normalize_phone(raw) -> str | None:
    """Return a Termii-style international number (digits only, no '+'),
    or None if `raw` can't be one. Accepts '+234 801 234 5678',
    '0801-234-5678', '2348012345678'."""
    if not raw or not isinstance(raw, str):
        return None
    digits = "".join(ch for ch in raw if ch.isdigit())
    if not raw.strip().startswith("+") and digits.startswith("0"):
        digits = DEFAULT_COUNTRY_CODE + digits[1:]
    if not (10 <= len(digits) <= 15) or digits.startswith("0"):
        return None
    return digits


async def _affected_phones(db, outage) -> list[str]:
    """Phone numbers of the outage's affected customers (same tenant, not
    deleted), normalised and de-duplicated, in a stable order."""
    from sqlalchemy import select
    from app.modules.customers.models import Customer

    ids = []
    for raw in outage.affected_customer_ids or []:
        try:
            ids.append(uuid.UUID(str(raw)))
        except (ValueError, TypeError):
            continue
    if not ids:
        return []

    rows = (await db.execute(
        select(Customer.phone).where(
            Customer.id.in_(ids),
            Customer.tenant_id == outage.tenant_id,
            Customer.is_deleted.is_(False),
        )
    )).scalars().all()

    phones: list[str] = []
    for p in rows:
        n = normalize_phone(p)
        if n and n not in phones:
            phones.append(n)
    return phones


async def _dispatch_channel(db, outage, rule, channel: str, message: str) -> None:
    """Send notification via the specified channel and log the result."""
    from app.modules.shifts.models import OutageNotificationLog
    from app.core.config import settings

    status        = "sent"
    error_message = None
    recipient     = None

    try:
        if channel in ("sms", "whatsapp"):
            phones = await _affected_phones(db, outage)
            recipient = f"{len(phones)} affected customer(s)"
            if not phones:
                status        = "skipped"
                error_message = "No affected customers with a valid phone number."
            elif channel == "sms":
                await _send_sms(message, phones, settings)
            else:
                await _send_whatsapp(message, phones, settings)
        elif channel == "email":
            recipient = getattr(settings, "OUTAGE_NOTIFICATION_EMAIL", None)
            await _send_email(message, outage, settings)
        else:
            status        = "skipped"
            error_message = f"Unknown channel: {channel}"
    except Exception as exc:
        status        = "failed"
        error_message = str(exc)[:500]
        log.warning("customer_notif_channel_failed", channel=channel, outage=outage.reference, error=str(exc))

    log_entry = OutageNotificationLog(
        tenant_id     = outage.tenant_id,
        outage_id     = outage.id,
        rule_id       = rule.id,
        channel       = channel,
        recipient     = recipient,
        status        = status,
        error_message = error_message,
    )
    db.add(log_entry)
    await db.flush()


async def _send_sms(message: str, phones: list[str], settings) -> None:
    """Send SMS to the given numbers via Termii's bulk API, in batches."""
    import httpx
    termii_key = getattr(settings, "TERMII_API_KEY", None)
    if not termii_key:
        log.info("sms_skipped_no_termii_key")
        return

    async with httpx.AsyncClient(timeout=10) as client:
        for i in range(0, len(phones), SMS_BATCH_SIZE):
            resp = await client.post(
                "https://api.ng.termii.com/api/sms/send/bulk",
                json={
                    "api_key": termii_key,
                    "to":      phones[i:i + SMS_BATCH_SIZE],
                    "from":    getattr(settings, "TERMII_SENDER_ID", "Opsyn"),
                    "sms":     message,
                    "type":    "plain",
                    "channel": "generic",
                },
            )
            if resp.status_code not in (200, 201):
                raise RuntimeError(f"Termii SMS failed: {resp.status_code} {resp.text[:200]}")


async def _send_whatsapp(message: str, phones: list[str], settings) -> None:
    """Send WhatsApp to each number via Termii (single-recipient endpoint)."""
    import httpx
    termii_key = getattr(settings, "TERMII_API_KEY", None)
    if not termii_key:
        return

    async with httpx.AsyncClient(timeout=10) as client:
        for phone in phones:
            resp = await client.post(
                "https://api.ng.termii.com/api/sms/send",
                json={
                    "api_key": termii_key,
                    "to":      phone,
                    "from":    getattr(settings, "TERMII_SENDER_ID", "Opsyn"),
                    "sms":     message,
                    "type":    "plain",
                    "channel": "whatsapp",
                },
            )
            if resp.status_code not in (200, 201):
                raise RuntimeError(f"Termii WhatsApp failed: {resp.status_code} {resp.text[:200]}")


async def _send_email(message: str, outage, settings) -> None:
    """Send email notification via SMTP."""
    import smtplib
    from email.mime.text import MIMEText
    from email.mime.multipart import MIMEMultipart

    smtp_host = getattr(settings, "SMTP_HOST", None)
    smtp_from = getattr(settings, "FROM_EMAIL", None)
    notif_to  = getattr(settings, "OUTAGE_NOTIFICATION_EMAIL", None)

    if not all([smtp_host, smtp_from, notif_to]):
        log.info("email_notif_skipped_no_smtp_config")
        return

    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"[{outage.severity.upper()}] Network Outage: {outage.reference}"
    msg["From"]    = f"Opsyn Alerts <{smtp_from}>"
    msg["To"]      = notif_to
    msg.attach(MIMEText(message, "plain"))

    with smtplib.SMTP(smtp_host, getattr(settings, "SMTP_PORT", 587)) as server:
        server.starttls()
        if getattr(settings, "SMTP_USER", None):
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.sendmail(smtp_from, [notif_to], msg.as_string())
