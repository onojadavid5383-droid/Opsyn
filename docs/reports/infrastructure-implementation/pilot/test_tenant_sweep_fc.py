"""U32 validation: the sweep's record probe over field-collection routes with tenant-A FC records.

Reuses the restructuring session's sweep module unchanged (its `world` fixture and helpers); only adds
sweep_fc_world's records and probes the field-collection routes the base probe cannot fill. Since U33 it sends
the same valid bodies/query parameters (`_body`, `_params`) and applies the same rule: a record route must answer
403 or 404; anything else, 422 included, means the lookup let another tenant's record through.
"""
from pathlib import Path
from uuid import uuid4

from sweep_fc_world import fc_world
from tests.integration.test_tenant_sweep_api import (  # noqa: F401
    PREFIX,
    _body,
    _fill,
    _params,
    _routes,
    world,
)

FC = '/api/v1/field-collection/'
# Contracts whose validity lives in a Python validator, not the OpenAPI schema, so `_body` cannot build them.
# CaptureRequest.instance_id must be 'uuid:' + a canonical UUID (receipts.source_id).
BODY_OVERRIDES = {
    ('POST', FC+'work-items/{work_item_id}/capture'): lambda: {'instance_id': f'uuid:{uuid4()}'},
}


def _valid_body(method, path):
    override = BODY_OVERRIDES.get((method, path))
    return override() if override else _body(method, path)


async def _fc(world, db_session):  # noqa: F811
    tid = '00000000-0000-0000-0000-000000000001'
    ids, markers = await fc_world(db_session, tid, world['ids']['design_id'], world['ids']['asset_id'], 'U32')
    await db_session.flush()
    return {**world['ids'], **ids}, world['markers'] | markers, tid


async def test_fc_records_exist_for_tenant_a_and_the_detector_sees_them(client, world, db_session):  # noqa: F811
    ids, _markers, _ = await _fc(world, db_session)
    resp = await client.get(f"{PREFIX}/field-collection/work-items/{ids['work_item_id']}", headers=world['a'])
    assert resp.status_code == 200, resp.text[:300]
    assert ids['work_item_id'] in resp.text


async def test_tenant_b_admin_cannot_reach_tenant_a_field_collection_records(client, world, db_session):  # noqa: F811
    ids, markers, _ = await _fc(world, db_session)
    leaks, crashes, probed = [], [], []
    for method, path in _routes():
        if not path.startswith(FC):
            continue
        url = _fill(path, ids)
        if url is None or url == path:
            continue
        async with db_session.begin_nested():
            resp = await client.request(method, url, headers=world['b'], json=_valid_body(method, path),
                                        params=_params(method, path))
        probed.append(f'{resp.status_code} {method} {path}')
        if resp.status_code >= 500:
            crashes.append(f'{method} {path}: {resp.status_code} {resp.text[:120]}')
        elif resp.status_code < 300:
            seen = sorted(m for m in markers if m in resp.text)
            leaks.append(f'{method} {path}: {resp.status_code} shows {seen}')
        elif resp.status_code not in (403, 404):
            leaks.append(f'{method} {path}: {resp.status_code} -- not refused as a tenant-A record (expected 404): '
                         f'{resp.text[:160]}')
    Path('/tmp/tenant_sweep_fc.txt').write_text(  # evidence for the harness
        '\n'.join(sorted(probed) + ['', 'CRASHES:'] + crashes + ['', 'LEAKS:'] + leaks))
    # Every field-collection route with a path parameter must be fillable from ids (23 at IF-4B.25A).
    expected = sum(1 for _, path in _routes() if path.startswith(FC) and '{' in path)
    assert expected >= 23 and len(probed) == expected, f'probed {len(probed)} of {expected} record routes'
    assert leaks == [], '\n'.join(leaks)
    assert crashes == [], '\n'.join(crashes)
