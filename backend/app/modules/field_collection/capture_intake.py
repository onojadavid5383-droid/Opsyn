"""Capture intake (field collection & as-built, phase 4): a package's capture-form submissions on ODK Central ->
one ASBUILT_CAPTURE submission each (deployment/captures.py), recorded under the Opsyn collector whose App User sent
it. Each instance is recorded once (its op id derives from tenant, connection, form and instance); a refused one is
reported with its reason and tried again on the next pull, nothing else is affected (a savepoint per instance).

parse_capture() reads only the capture form's own fields from the submission XML, refusing DOCTYPE/ENTITY
declarations, a different form, or more nodes than the form can produce.
"""
from __future__ import annotations

import hashlib
import xml.etree.ElementTree as ET
from types import SimpleNamespace
from typing import Any
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import text

from .capture_form import FIELDS
from .central import CentralError
from .position import geopoint

MAX_ACCURACY_M = 15.0          # GPS accuracy a capture may report; a worse fix is refused and captured again
MAX_NODES = 64


class CaptureParseError(ValueError):
    pass


def parse_capture(xml: bytes, form_id: str, instance_id: str) -> dict[str, Any]:
    """Submission XML -> the capture dict submit_capture() takes."""
    try:
        source = xml.decode('utf-8')
        if '\x00' in source or '<!DOCTYPE' in source or '<!ENTITY' in source:
            raise ValueError('unsupported XML declaration')
        root = ET.fromstring(source)
        if sum(1 for _ in root.iter()) > MAX_NODES:
            raise ValueError('too many nodes')
    except (UnicodeDecodeError, ValueError, ET.ParseError):
        raise CaptureParseError('The submission is not a readable capture.') from None
    if root.tag != 'data' or root.get('id') != form_id:
        raise CaptureParseError('The submission belongs to another form.')
    if (root.findtext('meta/instanceID') or '') != instance_id:
        raise CaptureParseError('The submission identity does not match.')
    v = {k: (root.findtext(k) or '').strip() for k in FIELDS}
    if v['action'] not in ('capture', 'add'):
        raise CaptureParseError('The submission says neither "capture" nor "add".')
    out: dict[str, Any] = {'action': v['action'], 'street': v['street'] or None, 'captured_at': v['captured_at'] or None,
                           'package_id': v['package_id'] or None, 'recapture_reason': v['recapture_reason'] or None}
    located = v['action'] == 'add' or v['installed'] == 'yes'
    if located:
        try:
            out['position'] = geopoint(v['position'], MAX_ACCURACY_M)
        except ValueError as error:
            raise CaptureParseError(str(error)) from None
        out['field_id'] = v['field_id']
    if v['action'] == 'capture':
        out |= {'item_id': v['item'], 'installed': v['installed'] == 'yes'}
    else:
        out |= {'item_id': None, 'new_type': v['new_type'], 'linked_box_id': v['linked_box'] or None}
    return out


def op_id(tenant_id: UUID, connection_id: Any, form_id: str, instance_id: str) -> str:
    return 'cap:' + hashlib.sha256(f'{tenant_id}:{connection_id}:{form_id}:{instance_id}'.encode()).hexdigest()


async def pull(db, tenant_id: UUID, deployment_id: UUID, runtime) -> dict[str, Any]:
    """Read every submission of the package's capture form(s) and record the new ones for review."""
    from app.modules.deployment import captures
    from app.modules.design.service import load_design
    pkg = (await db.execute(text('SELECT design_id FROM deployments WHERE tenant_id = :t AND id = :d'),
                            {'t': tenant_id, 'd': deployment_id})).first()
    if pkg is None:
        raise HTTPException(404, 'Construction package not found.')
    forms = (await db.execute(text('''SELECT DISTINCT connection_id, form_id FROM capture_forms
        WHERE tenant_id = :t AND deployment_id = :d'''), {'t': tenant_id, 'd': deployment_id})).all()
    counts: dict[str, Any] = {'recorded': 0, 'already': 0, 'refused': []}
    from .capture_publication import sync_access
    if (await db.execute(text('''SELECT 1 FROM package_assignments WHERE deployment_id = :d AND expired_at IS NOT NULL
            AND access_revoked_at IS NULL LIMIT 1'''), {'d': deployment_id})).first():
        await sync_access(db, tenant_id, deployment_id, runtime)          # phase 9: closed windows lose access first
    for f in forms:
        actors = dict((await db.execute(text('''SELECT central_actor_id, user_id FROM fc_inbox.collector_identities
            WHERE tenant_id = :t AND connection_id = :c AND central_actor_id IS NOT NULL'''),
            {'t': tenant_id, 'c': f.connection_id})).all())
        try:
            async with await runtime.adapter(db, tenant_id, f.connection_id) as adapter:
                listed = await adapter.capture_form_submissions(f.form_id)
                for s in listed:
                    oid = op_id(tenant_id, f.connection_id, f.form_id, s['instance_id'])
                    if (await db.execute(text('SELECT 1 FROM field_submissions WHERE tenant_id = :t AND client_op_id = :o'),
                                         {'t': tenant_id, 'o': oid})).first():
                        counts['already'] += 1
                        continue
                    user = actors.get(s['submitter_id'])
                    if user is None:
                        counts['refused'].append({'instance_id': s['instance_id'],
                                                  'reason': 'Sent by an ODK app user Opsyn did not provision'})
                        continue
                    xml = await adapter.capture_submission_xml(f.form_id, s['instance_id'])
                    try:
                        capture = parse_capture(xml or b'', f.form_id, s['instance_id'])
                        async with db.begin_nested():
                            design = await load_design(db, tenant_id, str(pkg.design_id))
                            await captures.submit_capture(db, tenant_id, SimpleNamespace(id=user), design, capture, oid,
                                                          note=f'ODK submission {s["instance_id"]}')
                        counts['recorded'] += 1
                    except (CaptureParseError, HTTPException) as error:
                        reason = str(error.detail) if isinstance(error, HTTPException) else str(error)
                        counts['refused'].append({'instance_id': s['instance_id'], 'reason': reason})
        except CentralError as error:
            raise HTTPException(503, f'ODK Central: {error}') from None
    return counts
