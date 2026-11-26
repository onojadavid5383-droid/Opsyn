"""Build and publish one package's as-built capture form (field collection & as-built, phase 2).

  preview()   the form XML and its attachments as they would be published now, built from the released design
              (design/streets.by_street) -- nothing is written
  publish()   with entities: the package's dataset is created and synced first; then the form is published through
              Central's draft with its attachments, and recorded in capture_forms

The version is the content: a hash of the XML (built without a version) and its attachments, so publishing an
unchanged list again reuses the Central form, and a design change gives a new version that collectors update to.
Publishing is for holders of fieldwork.assign (the data department, who also assign packages).
"""
from __future__ import annotations

import hashlib
import re
from typing import Any
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import text

from .capture_form import (ENTITY_PROPERTIES, CaptureForm, CaptureFormError, attachments, capture_form_id,
                           compile_capture_form, dataset_name, item_rows)
from .central import CentralError

# Entity updates from forms with offline branches (entities-version 2024.1.0) need a recent Central; confirm against
# the ODK release notes for the server in use before lowering this.
MIN_ENTITIES_CENTRAL = (2024, 3)
_CENTRAL_VERSION = re.compile(r'v(\d{4})\.(\d+)')


async def _package(db, tenant_id: UUID, deployment_id: UUID) -> Any:
    row = (await db.execute(text('''SELECT d.id, d.design_id, d.package_number, d.label, d.status, g.name AS design_name
        FROM deployments d JOIN designs g ON g.id = d.design_id
        WHERE d.tenant_id = :t AND d.id = :d'''), {'t': tenant_id, 'd': deployment_id})).first()
    if row is None:
        raise HTTPException(404, 'Construction package not found.')
    if row.status != 'IN_PROGRESS':
        raise HTTPException(409, f'{row.package_number} is {row.status.lower()}: capture forms are for packages in construction.')
    return row


def _form(tenant_id: UUID, package: Any, source: str, version: str) -> CaptureForm:
    title = f'As-built {package.package_number}' + (f' - {package.label}' if package.label else '')
    try:
        return CaptureForm(str(tenant_id), str(package.id), title, version, source)
    except CaptureFormError as error:
        raise HTTPException(422, str(error)) from None


def content_version(form: CaptureForm, files: dict[str, bytes]) -> str:
    unversioned = compile_capture_form(_with_version(form, '0'))
    h = hashlib.sha256(unversioned)
    for name in sorted(files):
        h.update(name.encode() + b'\0' + files[name])
    return 'c' + h.hexdigest()[:16]


def _with_version(form: CaptureForm, version: str) -> CaptureForm:
    return CaptureForm(form.tenant_id, form.deployment_id, form.title, version, form.source)


async def build(db, tenant_id: UUID, deployment_id: UUID, source: str) -> dict[str, Any]:
    from app.modules.design import streets
    package = await _package(db, tenant_id, deployment_id)
    groups = await streets.by_street(db, package.design_id, package.id)
    if not any(g['items'] for g in groups):
        raise HTTPException(409, f'{package.package_number} has no boxes to capture.')
    draft = _form(tenant_id, package, source, '0')
    files = attachments(draft, groups)
    form = _with_version(draft, content_version(draft, files))
    return {'package': package, 'form': form, 'xml': compile_capture_form(form), 'files': files,
            'rows': item_rows(groups), 'unnamed': sum(len(g['items']) for g in groups if g['street'] is None)}


async def preview(db, tenant_id: UUID, deployment_id: UUID, source: str) -> dict[str, Any]:
    out = await build(db, tenant_id, deployment_id, source)
    form = out['form']
    return {'package_id': str(deployment_id), 'package_number': out['package'].package_number, 'source': source,
            'form_id': capture_form_id(form.tenant_id, form.deployment_id), 'version': form.version,
            'title': form.title, 'items': len(out['rows']), 'unnamed_items': out['unnamed'],
            'dataset': dataset_name(form.tenant_id, form.deployment_id) if source == 'entities' else None,
            'attachments': sorted(out['files']),
            'warning': ("Teams will not see each other's captures: the list is a file fixed when the form is published."
                        if source == 'csv' else None)}


async def central_supports_entities(adapter) -> bool:
    response = await adapter._get('/version.txt')
    found = _CENTRAL_VERSION.search(response.text if response.status_code == 200 else '')
    return found is not None and (int(found.group(1)), int(found.group(2))) >= MIN_ENTITIES_CENTRAL


async def publish(db, tenant_id: UUID, caller: Any, deployment_id: UUID, connection_id: UUID, source: str, runtime) -> dict[str, Any]:
    from app.modules.approval.service import can
    if not await can(db, caller, 'fieldwork.assign'):
        raise HTTPException(403, "Publishing a package's capture form needs the 'fieldwork.assign' permission.")
    out = await build(db, tenant_id, deployment_id, source)
    form, rows = out['form'], out['rows']
    form_id = capture_form_id(form.tenant_id, form.deployment_id)
    synced = None
    try:
        async with await runtime.adapter(db, tenant_id, connection_id) as adapter:
            if source == 'entities':
                if not await central_supports_entities(adapter):
                    raise HTTPException(409, 'This ODK Central does not support entity updates from forms; '
                                             'use the CSV list or upgrade Central.')
                name = dataset_name(form.tenant_id, form.deployment_id)
                await adapter.ensure_dataset(name, ENTITY_PROPERTIES)
                synced = await adapter.sync_entities(name, rows, ENTITY_PROPERTIES)
            receipt = await adapter.publish_capture_form(
                form_id, form.version, out['xml'], out['files'],
                datasets=(dataset_name(form.tenant_id, form.deployment_id),) if source == 'entities' else ())
    except CentralError as error:
        raise HTTPException(503, f'ODK Central: {error}') from None
    await db.execute(text('''INSERT INTO capture_forms (tenant_id, deployment_id, connection_id, source, form_id, version,
            xml_sha256, items, published_by)
        VALUES (:t, :d, :c, :s, :f, :v, :h, :n, :by)
        ON CONFLICT (tenant_id, connection_id, form_id, version) DO NOTHING'''),
        {'t': tenant_id, 'd': deployment_id, 'c': connection_id, 's': source, 'f': form_id, 'v': form.version,
         'h': receipt.xml_sha256, 'n': len(rows), 'by': caller.id})
    access = await sync_access(db, tenant_id, deployment_id, runtime)      # phase 3: the package's collectors
    return {'package_id': str(deployment_id), 'form_id': form_id, 'version': form.version, 'source': source,
            'reused': receipt.reused, 'items': len(rows), 'entities': synced, 'access': access}


async def require_package(db, tenant_id: UUID, deployment_id: UUID) -> None:
    """The package must be the caller's tenant's: another tenant gets 404, never an empty answer (tenant sweep U32)."""
    if (await db.execute(text('SELECT 1 FROM deployments WHERE tenant_id = :t AND id = :d'),
                         {'t': tenant_id, 'd': deployment_id})).first() is None:
        raise HTTPException(404, 'Construction package not found.')


async def published(db, tenant_id: UUID, deployment_id: UUID) -> list[dict[str, Any]]:
    await require_package(db, tenant_id, deployment_id)
    rows = (await db.execute(text('''SELECT connection_id, source, form_id, version, items, published_by, published_at
        FROM capture_forms WHERE tenant_id = :t AND deployment_id = :d ORDER BY published_at DESC'''),
        {'t': tenant_id, 'd': deployment_id})).mappings().all()
    return [{**r, 'connection_id': str(r['connection_id']), 'published_at': r['published_at'].isoformat(),
             'published_by': str(r['published_by']) if r['published_by'] else None} for r in rows]


async def sync_access(db, tenant_id: UUID, deployment_id: UUID, runtime) -> list[dict[str, Any]]:
    """Make each published capture form of the package open to exactly the collectors who hold the package (assigned,
    directly or by team, or in a grace window) and have an active App User on that connection. Only App Users Opsyn
    provisioned are revoked; any other grant on Central is left alone. Phase 3."""
    from app.modules.deployment import assignments
    from .central import AccessUncertain
    forms = (await db.execute(text('''SELECT DISTINCT connection_id, form_id FROM capture_forms
        WHERE tenant_id = :t AND deployment_id = :d'''), {'t': tenant_id, 'd': deployment_id})).all()
    if not forms:                         # no form on Central: a closed window has no access left to remove
        await db.execute(text('''UPDATE package_assignments SET access_revoked_at = clock_timestamp()
            WHERE deployment_id = :d AND expired_at IS NOT NULL AND access_revoked_at IS NULL'''), {'d': deployment_id})
        return []
    users = await assignments.collectors(db, deployment_id)
    out = []
    for f in forms:
        ids = (await db.execute(text('''SELECT user_id, central_actor_id, state FROM fc_inbox.collector_identities
            WHERE tenant_id = :t AND connection_id = :c AND central_actor_id IS NOT NULL'''),
            {'t': tenant_id, 'c': f.connection_id})).all()
        known = {r.central_actor_id for r in ids}
        wanted = {r.central_actor_id for r in ids if r.state == 'ACTIVE' and r.user_id in users}
        without_app_user = len(set(users) - {r.user_id for r in ids if r.state == 'ACTIVE'})
        granted = revoked = 0
        try:
            async with await runtime.adapter(db, tenant_id, f.connection_id) as adapter:
                current = await adapter.capture_form_access(f.form_id)
                for actor in sorted(wanted - current):
                    granted += await adapter.set_capture_form_access(actor, f.form_id, grant=True)
                for actor in sorted((current & known) - wanted):
                    revoked += await adapter.set_capture_form_access(actor, f.form_id, grant=False)
        except AccessUncertain as error:
            raise HTTPException(503, f'ODK Central: {error}') from None
        except CentralError as error:
            raise HTTPException(503, f'ODK Central: {error}') from None
        out.append({'connection_id': str(f.connection_id), 'form_id': f.form_id, 'granted': granted,
                    'revoked': revoked, 'collectors': len(wanted), 'without_app_user': without_app_user})
    # phase 9: every form of the package now matches its holders, so windows that closed have their access removed
    await db.execute(text('''UPDATE package_assignments SET access_revoked_at = clock_timestamp()
        WHERE deployment_id = :d AND expired_at IS NOT NULL AND access_revoked_at IS NULL'''), {'d': deployment_id})
    return out


async def close_expired(db, tenant_id: UUID, runtime) -> list[dict[str, Any]]:
    """Remove Central access for every package whose grace window closed and whose access is not yet removed."""
    packages = (await db.execute(text('''SELECT DISTINCT deployment_id FROM package_assignments
        WHERE tenant_id = :t AND expired_at IS NOT NULL AND access_revoked_at IS NULL'''), {'t': tenant_id})).scalars().all()
    return [{'package_id': str(p), 'access': await sync_access(db, tenant_id, p, runtime)} for p in packages]
