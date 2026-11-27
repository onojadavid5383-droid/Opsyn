# ============================================================
# OPSYN — tests/unit/test_customer_notifications.py  (gap remediation, Phase 2)
# Outage SMS/WhatsApp go to the affected customers' phone numbers,
# not the literal "broadcast". HTTP and DB are mocked.
# ============================================================

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.tasks import customer_notifications as cn


@pytest.mark.parametrize("raw,expected", [
    ("+234 801 234 5678", "2348012345678"),
    ("0801-234-5678",     "2348012345678"),
    ("2348012345678",     "2348012345678"),
    ("+44 20 7946 0958",  "442079460958"),
    ("12345",             None),
    ("",                  None),
    (None,                None),
    ("not a phone",       None),
])
def test_normalize_phone(raw, expected):
    assert cn.normalize_phone(raw) == expected


def _outage(ids):
    return SimpleNamespace(id=uuid.uuid4(), tenant_id=uuid.uuid4(),
                           reference="OUT-1", affected_customer_ids=ids)


def _db_phones(phones):
    db = AsyncMock()
    r = MagicMock()
    r.scalars.return_value.all.return_value = phones
    db.execute.return_value = r
    db.add = MagicMock()
    return db


@pytest.mark.asyncio
async def test_affected_phones_dedupes_and_skips_invalid():
    db = _db_phones(["08012345678", "+2348012345678", None, "bad", "+447700900123"])
    phones = await cn._affected_phones(db, _outage([str(uuid.uuid4()), "not-a-uuid"]))
    assert phones == ["2348012345678", "447700900123"]


@pytest.mark.asyncio
async def test_affected_phones_empty_without_ids():
    db = _db_phones([])
    assert await cn._affected_phones(db, _outage(None)) == []
    db.execute.assert_not_awaited()


def _http_client():
    client = AsyncMock()
    client.post.return_value = MagicMock(status_code=200, text="ok")
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=client)
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm, client


@pytest.mark.asyncio
async def test_sms_sent_to_numbers_in_batches():
    phones = [f"23480{i:08d}" for i in range(150)]
    cm, client = _http_client()
    settings = SimpleNamespace(TERMII_API_KEY="k", TERMII_SENDER_ID="Opsyn")
    with patch("httpx.AsyncClient", return_value=cm):
        await cn._send_sms("msg", phones, settings)
    sent = [c.kwargs["json"]["to"] for c in client.post.await_args_list]
    assert [len(b) for b in sent] == [100, 50]
    assert all(t != "broadcast" for batch in sent for t in batch)


@pytest.mark.asyncio
async def test_whatsapp_sent_per_number():
    cm, client = _http_client()
    settings = SimpleNamespace(TERMII_API_KEY="k", TERMII_SENDER_ID="Opsyn")
    with patch("httpx.AsyncClient", return_value=cm):
        await cn._send_whatsapp("msg", ["2348012345678", "447700900123"], settings)
    assert [c.kwargs["json"]["to"] for c in client.post.await_args_list] == \
        ["2348012345678", "447700900123"]


@pytest.mark.asyncio
async def test_dispatch_skips_and_logs_when_no_phones():
    db = _db_phones([])
    outage = _outage([])
    rule = SimpleNamespace(id=uuid.uuid4())
    with patch.object(cn, "_send_sms", new_callable=AsyncMock) as send:
        await cn._dispatch_channel(db, outage, rule, "sms", "msg")
    send.assert_not_awaited()
    entry = db.add.call_args.args[0]
    assert entry.status == "skipped"
    assert entry.recipient == "0 affected customer(s)"


@pytest.mark.asyncio
async def test_dispatch_sends_to_affected_customers():
    db = _db_phones(["08012345678"])
    outage = _outage([str(uuid.uuid4())])
    rule = SimpleNamespace(id=uuid.uuid4())
    with patch.object(cn, "_send_sms", new_callable=AsyncMock) as send:
        await cn._dispatch_channel(db, outage, rule, "sms", "msg")
    assert send.await_args.args[1] == ["2348012345678"]
    entry = db.add.call_args.args[0]
    assert entry.status == "sent"
    assert entry.recipient == "1 affected customer(s)"
