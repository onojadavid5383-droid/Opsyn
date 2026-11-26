"""Explicitly registered collection API; no startup or migration side effects."""
from __future__ import annotations

from typing import Literal
from uuid import UUID, uuid4
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import text

from app.core.database import get_db
from app.dependencies.auth import get_current_user
from app.dependencies.permissions import check_permission
from app.modules.approval.service import can

from .central import CentralError
from .api_contracts import ConnectionRequest, TransferRequest, ForwardRequest, ReviewRequest, IntakeBindingRequest, CaptureRequest, WorkIssuanceRequest, PreparePublicationRequest, DeliveryRequest, FormAccessRequest, CollectorIdentityRequest, CollectorReplaceRequest, CaptureFormRequest, PackageAssignmentRequest, EndAssignmentRequest, DiscoveryRequest, DiscoveryJobRequest, DiscoveryJobStepRequest, PUBLIC_WORK
from .connections import CollectionRuntime, require_collection_schema
from .deployment_bridge import forward_position, review_position
from .receipts import InboxScope
from .review_guard import register_review_guard_handler
from .intake import bind_intake, capture_assigned, receipt_status, require_intake_schema
from .issuance import issue_work
from .publication import prepare_publication, publish_prepared, publication_status
from . import capture_publication
from .delivery import deliver_assignment
from .discovery import discovery_status, prepare_discovery, apply_discovery
from .jobs import create_job, job_status, claim_job, step_job, cancel_job, list_jobs
from .workspace import workspace_items, workspace_receipt, workspace_media
from .publication_workspace import policy_options, publication_list
from .assignment_options import design_choices, connection_choices, target_choices, staff_choices, publication_choices
from .issuance_workspace import issued_assignments, issued_assignment
from .form_access import access_history, apply_access, request_access
from .collector_choices import collector_choices
from .media_guard import inspect, neutral_name
from .collector_identity import (apply_identity, coordinator_setup, identity_events, list_identities,
                                my_identities, replace_identity, request_identity, revoke_identity, self_setup)

PUBLIC_CONNECTION = 'id,profile_id,base_url,project_id,active,created_at'


async def _event(db, tenant, connection, actor, action):
    await db.execute(text('''INSERT INTO fc_inbox.connection_events (id,tenant_id,connection_id,actor_id,action)
        VALUES (:i,:t,:c,:a,:event)'''), {'i': uuid4(), 't': tenant, 'c': connection, 'a': actor, 'event': action})


async def _work(db, caller, work_id):
    item = (await db.execute(text('SELECT * FROM fc_inbox.work_items WHERE tenant_id=:t AND id=:i'),
        {'t': caller.tenant_id, 'i': work_id})).mappings().first()
    if item is None:
        raise HTTPException(404, 'Assigned collection work item not found.')
    if item['assigned_user_id'] == caller.id:
        permitted = await can(db, caller, 'asbuilt.capture')
    elif item['reviewer_user_id'] == caller.id:
        permitted = await can(db, caller, 'deployment.update')
    else:
        raise HTTPException(404, 'Assigned collection work item not found.')
    if not permitted:
        raise HTTPException(403, 'The collection capability for this assignment is not granted.')
    return item


def build_router(runtime: CollectionRuntime | None, *, inbox=None, publication_runtime=None, availability=None) -> APIRouter:
    async def available(response: Response):
        response.headers['Cache-Control'] = 'no-store'
        if runtime is None:
            raise HTTPException(503, 'Field collection is unavailable. Ask your administrator to configure the integration.',
                                headers={'Cache-Control': 'no-store'})
        if availability is not None:
            availability.require_ready()
    router = APIRouter(dependencies=[Depends(available)])

    async def ready(db=Depends(get_db), caller=Depends(get_current_user)):
        await require_collection_schema(db)
        return caller

    async def administrator(caller=Depends(check_permission('settings.admin')), db=Depends(get_db)):
        await require_collection_schema(db)
        return caller

    async def publication_ready(caller=Depends(ready)):
        if publication_runtime is None:
            raise HTTPException(503, 'Trusted export policies and pinned validator must be configured first.')
        return caller

    async def publisher(caller=Depends(check_permission('forms.admin')), db=Depends(get_db)):
        await require_collection_schema(db)
        return caller

    @router.get('/issuance-options/designs')
    async def assignment_designs(after: UUID | None = None, limit: int = Query(25, ge=1, le=50),
                                 db=Depends(get_db), caller=Depends(ready)):
        return await design_choices(db, caller, after, limit)

    @router.get('/issuance-options/connections')
    async def assignment_connections(design_id: UUID, after: UUID | None = None,
                                     limit: int = Query(25, ge=1, le=50), db=Depends(get_db), caller=Depends(ready)):
        return await connection_choices(db, caller, design_id, runtime, after, limit)

    @router.get('/issuance-options/targets')
    async def assignment_targets(design_id: UUID, after: UUID | None = None,
                                 limit: int = Query(25, ge=1, le=50), db=Depends(get_db), caller=Depends(ready)):
        return await target_choices(db, caller, design_id, after, limit)

    @router.get('/issuance-options/staff')
    async def assignment_staff(design_id: UUID, after: UUID | None = None,
                               limit: int = Query(25, ge=1, le=50), db=Depends(get_db), caller=Depends(ready)):
        return await staff_choices(db, caller, design_id, after, limit)

    @router.get('/issuance-options/publications')
    async def assignment_publications(design_id: UUID, connection_id: UUID, after: UUID | None = None,
                                      limit: int = Query(25, ge=1, le=50), db=Depends(get_db), caller=Depends(ready)):
        return await publication_choices(db, caller, design_id, connection_id, runtime, after, limit)

    @router.get('/issuance-options/collectors')
    async def assignment_collectors(design_id: UUID, connection_id: UUID,
                                     after: int | None = Query(None, ge=1, le=2**53-1),
                                     limit: int = Query(25, ge=1, le=50), db=Depends(get_db), caller=Depends(ready)):
        try:
            return await collector_choices(db, caller, design_id, connection_id, runtime, after, limit)
        except CentralError:
            raise HTTPException(502, 'The approved collection server could not provide collector choices.') from None

    @router.get('/issued-assignments')
    async def issued(after: UUID | None = None, limit: int = Query(25, ge=1, le=50),
                     db=Depends(get_db), caller=Depends(ready)):
        return await issued_assignments(db, caller, after, limit)

    @router.get('/issued-assignments/{work_item_id}')
    async def issued_detail(work_item_id: UUID, db=Depends(get_db), caller=Depends(ready)):
        return {'success': True, 'data': await issued_assignment(db, caller, work_item_id)}

    # IF-4B.26: explicit, audited collector form access. Intent first (no provider I/O), then apply.
    @router.get('/issued-assignments/{work_item_id}/form-access')
    async def form_access_history(work_item_id: UUID, db=Depends(get_db), caller=Depends(ready)):
        return {'success': True, 'data': await access_history(db, caller, work_item_id)}

    @router.post('/issued-assignments/{work_item_id}/form-access', status_code=201)
    async def form_access_request(work_item_id: UUID, body: FormAccessRequest, db=Depends(get_db), caller=Depends(ready)):
        return {'success': True, 'data': await request_access(db, caller, work_item_id, body)}

    @router.post('/issued-assignments/{work_item_id}/form-access/{access_id}/apply')
    async def form_access_apply(work_item_id: UUID, access_id: UUID, db=Depends(get_db), caller=Depends(ready)):
        return {'success': True, 'data': await apply_access(db, caller, work_item_id, access_id, runtime)}

    # IF-4B.26C collector onboarding. Setup codes are credentials: no-store, nosniff, a sandboxing CSP, never cached.
    def credential_image(content, kind, *, attachment=False):
        headers = {'Cache-Control': 'no-store, no-cache, must-revalidate, private', 'Pragma': 'no-cache',
                   'X-Content-Type-Options': 'nosniff', 'Content-Security-Policy': "default-src 'none'; sandbox",
                   'Referrer-Policy': 'no-referrer',
                   'Content-Disposition': 'attachment; filename="odk-collect-setup.png"' if attachment else 'inline'}
        return Response(content=content, media_type='image/svg+xml' if kind == 'svg' else 'image/png', headers=headers)

    @router.get('/collector-identities')
    async def collector_identities(design_id: UUID, connection_id: UUID, after: UUID | None = None,
                                   limit: int = Query(25, ge=1, le=50), db=Depends(get_db), caller=Depends(ready)):
        return await list_identities(db, caller, design_id, connection_id, after, limit)

    @router.post('/collector-identities', status_code=201)
    async def collector_identity_request(body: CollectorIdentityRequest, db=Depends(get_db), caller=Depends(ready)):
        return {'success': True, 'data': await request_identity(db, caller, body)}

    @router.post('/collector-identities/{identity_id}/apply')
    async def collector_identity_apply(identity_id: UUID, db=Depends(get_db), caller=Depends(ready)):
        return {'success': True, 'data': await apply_identity(db, caller, identity_id, runtime)}

    @router.post('/collector-identities/{identity_id}/revoke')
    async def collector_identity_revoke(identity_id: UUID, db=Depends(get_db), caller=Depends(ready)):
        return {'success': True, 'data': await revoke_identity(db, caller, identity_id)}

    @router.post('/collector-identities/{identity_id}/replace', status_code=201)
    async def collector_identity_replace(identity_id: UUID, body: CollectorReplaceRequest,
                                         db=Depends(get_db), caller=Depends(ready)):
        return {'success': True, 'data': await replace_identity(db, caller, identity_id, body)}

    @router.get('/collector-identities/{identity_id}/events')
    async def collector_identity_events(identity_id: UUID, db=Depends(get_db), caller=Depends(ready)):
        return {'success': True, 'data': await identity_events(db, caller, identity_id)}

    @router.get('/collector-identities/{identity_id}/setup-qr')
    async def collector_identity_setup(identity_id: UUID, request: Request, db=Depends(get_db), caller=Depends(ready)):
        host = request.client.host if request.client else None
        return credential_image(await coordinator_setup(db, caller, identity_id, runtime, host), 'png')

    @router.get('/me/collector-identities')
    async def own_collector_identities(db=Depends(get_db), caller=Depends(ready)):
        return {'success': True, 'data': await my_identities(db, caller)}

    @router.get('/me/setup-qr')
    async def own_setup(connection_id: UUID, request: Request, save: bool = False,
                        db=Depends(get_db), caller=Depends(ready)):
        host = request.client.host if request.client else None
        image = await self_setup(db, caller, connection_id, runtime, host, save=save)
        return credential_image(image, 'png', attachment=save)

    @router.get('/publication-policies')
    async def policies(after: str | None = Query(None, pattern=r'^[a-z][a-z0-9_-]{0,63}$'),
                       limit: int = Query(50, ge=1, le=100),
                       db=Depends(get_db), caller=Depends(publisher)):
        if publication_runtime is None:
            raise HTTPException(503, 'Trusted export policies and pinned validator must be configured first.')
        return await policy_options(db, caller, publication_runtime, runtime, after=after, limit=limit)

    @router.get('/publications')
    async def publications(after: UUID | None = None, limit: int = Query(50, ge=1, le=100),
                           db=Depends(get_db), caller=Depends(publisher)):
        return await publication_list(db, caller, after=after, limit=limit)

    @router.post('/publications', status_code=201)
    async def prepare(body: PreparePublicationRequest, db=Depends(get_db), caller=Depends(publication_ready)):
        return {'success': True, 'data': await prepare_publication(db, caller.tenant_id, caller.id, body, runtime, publication_runtime)}

    @router.get('/publications/{publication_id}')
    async def publication(publication_id: UUID, db=Depends(get_db), caller=Depends(publication_ready)):
        return {'success': True, 'data': await publication_status(db, caller.tenant_id, caller.id, publication_id)}

    @router.post('/publications/{publication_id}/publish')
    async def publish(publication_id: UUID, body: ForwardRequest, db=Depends(get_db), caller=Depends(publication_ready)):
        return {'success': True, 'data': await publish_prepared(db, caller.tenant_id, caller.id, publication_id, runtime, publication_runtime)}

    # ── As-built capture forms (field collection phase 2) ──
    async def package_viewer(caller=Depends(ready), db=Depends(get_db)):
        for feature in ('fieldwork.assign', 'asbuilt.review', 'deployment.update'):
            if await can(db, caller, feature):
                return caller
        raise HTTPException(403, 'Seeing capture forms needs field assignment, as-built review or deployment rights.')

    @router.get('/packages/{deployment_id}/capture-form')
    async def capture_form_preview(deployment_id: UUID, source: Literal['csv', 'entities'] = Query(...),
                                   db=Depends(get_db), caller=Depends(package_viewer)):
        return {'success': True, 'data': await capture_publication.preview(db, caller.tenant_id, deployment_id, source)}

    @router.get('/packages/{deployment_id}/capture-form.xml')
    async def capture_form_xml(deployment_id: UUID, source: Literal['csv', 'entities'] = Query(...),
                               db=Depends(get_db), caller=Depends(package_viewer)):
        out = await capture_publication.build(db, caller.tenant_id, deployment_id, source)
        return Response(out['xml'], media_type='application/xml', headers={'Cache-Control': 'no-store'})

    @router.get('/packages/{deployment_id}/capture-forms')
    async def capture_forms(deployment_id: UUID, db=Depends(get_db), caller=Depends(package_viewer)):
        return {'success': True, 'data': await capture_publication.published(db, caller.tenant_id, deployment_id)}

    @router.post('/packages/{deployment_id}/capture-forms', status_code=201)
    async def capture_form_publish(deployment_id: UUID, body: CaptureFormRequest, db=Depends(get_db),
                                   caller=Depends(ready)):
        return {'success': True, 'data': await capture_publication.publish(
            db, caller.tenant_id, caller, deployment_id, body.connection_id, body.source, runtime)}

    # ── Package assignments (field collection phase 3) ──
    async def _access_after(db, caller, deployment_id):
        """Central access follows the assignment; the assignment stands even when Central can't be reached."""
        try:
            return {'synced': await capture_publication.sync_access(db, caller.tenant_id, deployment_id, runtime)}
        except HTTPException as error:
            return {'error': str(error.detail)}

    @router.get('/packages/{deployment_id}/assignments')
    async def package_assignments(deployment_id: UUID, db=Depends(get_db), caller=Depends(package_viewer)):
        from app.modules.deployment import assignments
        return {'success': True, 'data': await assignments.listing(db, caller.tenant_id, deployment_id)}

    @router.post('/packages/{deployment_id}/assignments', status_code=201)
    async def package_assign(deployment_id: UUID, body: PackageAssignmentRequest, db=Depends(get_db),
                             caller=Depends(ready)):
        from app.modules.deployment import assignments
        out = await assignments.assign(db, caller.tenant_id, caller, deployment_id, team_id=body.team_id,
                                       user_id=body.user_id)
        return {'success': True, 'data': {**out, 'access': await _access_after(db, caller, deployment_id)}}

    @router.post('/package-assignments/{assignment_id}/end')
    async def package_assignment_end(assignment_id: UUID, body: EndAssignmentRequest, db=Depends(get_db),
                                     caller=Depends(ready)):
        from app.modules.deployment import assignments
        out = await assignments.end(db, caller.tenant_id, caller, assignment_id, body.reason)
        # access stays open through the grace window; phase 9 removes it when the window closes
        return {'success': True, 'data': {**out, 'access': await _access_after(db, caller, UUID(out['package_id']))}}

    @router.post('/packages/{deployment_id}/form-access/sync')
    async def package_access_sync(deployment_id: UUID, db=Depends(get_db), caller=Depends(ready)):
        if not await can(db, caller, 'fieldwork.assign'):
            raise HTTPException(403, "Changing form access needs the 'fieldwork.assign' permission.")
        await capture_publication.require_package(db, caller.tenant_id, deployment_id)
        return {'success': True, 'data': await capture_publication.sync_access(db, caller.tenant_id, deployment_id, runtime)}

    @router.post('/packages/{deployment_id}/capture-intake')
    async def package_capture_intake(deployment_id: UUID, db=Depends(get_db), caller=Depends(ready)):
        """Phase 4: read the package's ODK capture submissions into the review queue."""
        from . import capture_intake
        if not (await can(db, caller, 'asbuilt.review') or await can(db, caller, 'deployment.update')):
            raise HTTPException(403, 'Reading captures needs as-built review or deployment rights.')
        return {'success': True, 'data': await capture_intake.pull(db, caller.tenant_id, deployment_id, runtime)}

    @router.post('/grace/close')
    async def grace_close(db=Depends(get_db), caller=Depends(ready)):
        """Phase 9: remove Central access where a reassignment's 48-hour window has closed."""
        if not await can(db, caller, 'fieldwork.assign'):
            raise HTTPException(403, "Closing field access needs the 'fieldwork.assign' permission.")
        return {'success': True, 'data': await capture_publication.close_expired(db, caller.tenant_id, runtime)}

    @router.get('/progress')
    async def field_progress(db=Depends(get_db), caller=Depends(ready)):
        """Phase 10: captured vs proposed per street, package and project -- team leads see their teams' packages."""
        from app.modules.deployment import field_progress as fp
        return {'success': True, 'data': await fp.progress(db, caller.tenant_id, caller)}

    @router.get('/me/packages')
    async def my_packages(db=Depends(get_db), caller=Depends(ready)):
        from app.modules.deployment import assignments
        return {'success': True, 'data': await assignments.my_packages(db, caller.tenant_id, caller.id)}

    @router.get('/profiles')
    async def profiles(caller=Depends(administrator)):
        return {'success': True, 'data': runtime.profiles(caller.tenant_id)}

    @router.post('/connections', status_code=201)
    async def create_connection(body: ConnectionRequest, db=Depends(get_db), caller=Depends(administrator)):
        profile = runtime.profile(caller.tenant_id, body.profile_id)
        row = (await db.execute(text(f'''INSERT INTO fc_inbox.connections
            (id,tenant_id,profile_id,base_url,project_id,created_by) VALUES (:i,:t,:profile,:url,:p,:a)
            ON CONFLICT (tenant_id,profile_id) DO NOTHING RETURNING {PUBLIC_CONNECTION}'''),
            {'i': uuid4(), 't': caller.tenant_id, 'profile': profile.profile_id,
             'url': profile.config.base_url.rstrip('/'), 'p': profile.config.project_id, 'a': caller.id})).mappings().first()
        created = row is not None
        if row is None:
            row = (await db.execute(text(f'''SELECT {PUBLIC_CONNECTION} FROM fc_inbox.connections
                WHERE tenant_id=:t AND profile_id=:p'''), {'t': caller.tenant_id, 'p': profile.profile_id})).mappings().one()
        if row['base_url'] != profile.config.base_url.rstrip('/') or row['project_id'] != profile.config.project_id:
            raise HTTPException(409, 'Approved profile changed; reconcile the existing connection.')
        if created:
            await _event(db, caller.tenant_id, row['id'], caller.id, 'CREATED')
        return {'success': True, 'data': {**row, 'reused': not created}}

    @router.get('/connections')
    async def connections(after: UUID | None = None, limit: int = Query(50, ge=1, le=100),
                          db=Depends(get_db), caller=Depends(administrator)):
        rows = (await db.execute(text(f'''SELECT {PUBLIC_CONNECTION} FROM fc_inbox.connections
            WHERE tenant_id=:t AND (CAST(:after AS uuid) IS NULL OR id>CAST(:after AS uuid))
            ORDER BY id LIMIT :n'''), {'t': caller.tenant_id, 'after': after, 'n': limit + 1})).mappings().all()
        return {'success': True, 'data': [dict(row) for row in rows[:limit]], 'has_more': len(rows) > limit}

    @router.patch('/connections/{connection_id}')
    async def set_transfer(connection_id: UUID, body: TransferRequest, db=Depends(get_db), caller=Depends(administrator)):
        row = (await db.execute(text(f'''SELECT {PUBLIC_CONNECTION} FROM fc_inbox.connections
            WHERE tenant_id=:t AND id=:c FOR UPDATE'''), {'t': caller.tenant_id, 'c': connection_id})).mappings().first()
        if row is None:
            raise HTTPException(404, 'Collection connection not found.')
        if body.active:
            profile = runtime.profile(caller.tenant_id, row['profile_id'])
            if profile.config.base_url.rstrip('/') != row['base_url'] or profile.config.project_id != row['project_id']:
                raise HTTPException(409, 'Approved profile changed; reconcile before enabling transfer.')
        if row['active'] != body.active:
            await db.execute(text('UPDATE fc_inbox.connections SET active=:active WHERE tenant_id=:t AND id=:c'),
                             {'active': body.active, 't': caller.tenant_id, 'c': connection_id})
            await _event(db, caller.tenant_id, connection_id, caller.id,
                         'TRANSFER_ENABLED' if body.active else 'TRANSFER_DISABLED')
        return {'success': True, 'data': {**row, 'active': body.active}}

    @router.post('/work-items', status_code=201)
    async def issue(body: WorkIssuanceRequest, db=Depends(get_db), caller=Depends(ready)):
        return {'success': True, 'data': await issue_work(db, caller.tenant_id, caller.id, body, runtime)}

    @router.get('/work-items')
    async def work_items(after: UUID | None = None, limit: int = Query(50, ge=1, le=100),
                         db=Depends(get_db), caller=Depends(ready)):
        capture, review = await can(db, caller, 'asbuilt.capture'), await can(db, caller, 'deployment.update')
        if not (capture or review):
            raise HTTPException(403, 'No collection capture or review capability is granted.')
        rows = (await db.execute(text(f'''SELECT {PUBLIC_WORK} FROM fc_inbox.work_items
            WHERE tenant_id=:t AND ((:capture AND assigned_user_id=:u) OR (:review AND reviewer_user_id=:u))
              AND (CAST(:after AS uuid) IS NULL OR id>CAST(:after AS uuid)) ORDER BY id LIMIT :n'''),
            {'t': caller.tenant_id, 'u': caller.id, 'capture': capture, 'review': review,
             'after': after, 'n': limit + 1})).mappings().all()
        return {'success': True, 'data': await workspace_items(db, caller, rows[:limit], capture=capture, review=review),
                'has_more': len(rows) > limit}

    @router.get('/work-items/{work_item_id}')
    async def work_item(work_item_id: UUID, db=Depends(get_db), caller=Depends(ready)):
        item = await _work(db, caller, work_item_id)
        items = await workspace_items(db, caller, [item])
        if not items:
            raise HTTPException(404, 'Assigned collection work item not found.')
        return {'success': True, 'data': items[0]}

    @router.post('/work-items/{work_item_id}/deliveries', status_code=201)
    async def delivery(work_item_id: UUID, body: DeliveryRequest, response: Response,
                       db=Depends(get_db), caller=Depends(ready)):
        item = await _work(db, caller, work_item_id)
        scope = InboxScope(str(caller.tenant_id), str(item['connection_id']), item['project_id'])
        result = await deliver_assignment(db, scope, caller.id, work_item_id, body, runtime)
        response.headers['Cache-Control'] = 'no-store'
        response.headers['Pragma'] = 'no-cache'
        return {'success': True, 'data': result}

    @router.get('/work-items/{work_item_id}/receipts')
    async def receipts(work_item_id: UUID, after: UUID | None = None, limit: int = Query(50, ge=1, le=100),
                       db=Depends(get_db), caller=Depends(ready)):
        await _work(db, caller, work_item_id)
        return await receipt_status(db, caller.tenant_id, work_item_id, after, limit)

    @router.get('/work-items/{work_item_id}/receipts/{receipt_id}')
    async def receipt_detail(work_item_id: UUID, receipt_id: UUID, db=Depends(get_db), caller=Depends(ready)):
        item = await _work(db, caller, work_item_id)
        return {'success': True, 'data': await workspace_receipt(db, item, receipt_id)}

    @router.get('/work-items/{work_item_id}/receipts/{receipt_id}/media/{observation_id}/{name}')
    async def receipt_media(work_item_id: UUID, receipt_id: UUID, observation_id: UUID, name: str,
                            db=Depends(get_db), caller=Depends(ready)):
        item = await _work(db, caller, work_item_id)
        content = await workspace_media(db, item, receipt_id, observation_id, name)
        verdict = inspect(content, image_only=False)
        if not verdict.allowed:  # quarantined: never served, whatever its name or reported type
            raise HTTPException(409, 'This attachment was quarantined (' + verdict.reason + '); it cannot be downloaded.')
        return Response(content=content, media_type=verdict.mime, headers={
            'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
            'Content-Security-Policy': "default-src 'none'; sandbox",
            'Content-Disposition': "attachment; filename*=UTF-8''" + quote(neutral_name(content, verdict.mime), safe='')})

    @router.get('/work-items/{work_item_id}/discovery')
    async def discovery(work_item_id: UUID, db=Depends(get_db), caller=Depends(ready)):
        item = await _work(db, caller, work_item_id)
        scope = InboxScope(str(caller.tenant_id), str(item['connection_id']), item['project_id'])
        return {'success': True, 'data': await discovery_status(db, scope, caller.id, work_item_id)}

    @router.post('/work-items/{work_item_id}/discovery-pages', status_code=201)
    async def prepare_page(work_item_id: UUID, body: DiscoveryRequest, db=Depends(get_db), caller=Depends(ready)):
        item = await _work(db, caller, work_item_id)
        scope = InboxScope(str(caller.tenant_id), str(item['connection_id']), item['project_id'])
        return {'success': True, 'data': await prepare_discovery(db, scope, caller.id, work_item_id, body, runtime)}

    @router.post('/work-items/{work_item_id}/discovery-pages/{page_id}/capture')
    async def capture_page(work_item_id: UUID, page_id: UUID, body: ForwardRequest,
                           db=Depends(get_db), caller=Depends(ready)):
        item = await _work(db, caller, work_item_id)
        if inbox is None:
            raise HTTPException(503, 'The restricted evidence inbox must be configured first.')
        scope = InboxScope(str(caller.tenant_id), str(item['connection_id']), item['project_id'])
        return {'success': True, 'data': await apply_discovery(db, scope, caller.id, work_item_id, page_id, runtime, inbox)}

    @router.post('/work-items/{work_item_id}/intake-binding')
    async def configure_intake(work_item_id: UUID, body: IntakeBindingRequest, db=Depends(get_db), caller=Depends(ready)):
        item = await _work(db, caller, work_item_id)
        scope = InboxScope(str(caller.tenant_id), str(item['connection_id']), item['project_id'])
        return {'success': True, 'data': await bind_intake(db, scope, caller.id, work_item_id, body.reference_field)}

    async def job_scope(work_item_id, db, caller):
        item = await _work(db, caller, work_item_id)
        return InboxScope(str(caller.tenant_id), str(item['connection_id']), item['project_id'])

    @router.post('/work-items/{work_item_id}/discovery-jobs', status_code=201)
    async def create_discovery_job(work_item_id: UUID, body: DiscoveryJobRequest,
                                   db=Depends(get_db), caller=Depends(ready)):
        scope = await job_scope(work_item_id, db, caller)
        return {'success': True, 'data': await create_job(db, scope, caller.id, work_item_id, body)}

    @router.get('/work-items/{work_item_id}/discovery-jobs')
    async def discovery_jobs(work_item_id: UUID, after: UUID | None = None,
                             limit: int = Query(50, ge=1, le=100),
                             db=Depends(get_db), caller=Depends(ready)):
        scope = await job_scope(work_item_id, db, caller)
        return await list_jobs(db, scope, caller.id, work_item_id, after=after, limit=limit)

    @router.get('/work-items/{work_item_id}/discovery-jobs/{job_id}')
    async def discovery_job(work_item_id: UUID, job_id: UUID, db=Depends(get_db), caller=Depends(ready)):
        scope = await job_scope(work_item_id, db, caller)
        return {'success': True, 'data': await job_status(db, scope, caller.id, work_item_id, job_id)}

    @router.post('/work-items/{work_item_id}/discovery-jobs/{job_id}/claim')
    async def claim_discovery_job(work_item_id: UUID, job_id: UUID, body: ForwardRequest, response: Response,
                                 db=Depends(get_db), caller=Depends(ready)):
        scope = await job_scope(work_item_id, db, caller)
        response.headers['Cache-Control'] = 'no-store'
        response.headers['Pragma'] = 'no-cache'
        return {'success': True, 'data': await claim_job(db, scope, caller.id, work_item_id, job_id)}

    @router.post('/work-items/{work_item_id}/discovery-jobs/{job_id}/step')
    async def step_discovery_job(work_item_id: UUID, job_id: UUID, body: DiscoveryJobStepRequest,
                                db=Depends(get_db), caller=Depends(ready)):
        scope = await job_scope(work_item_id, db, caller)
        if inbox is None:
            raise HTTPException(503, 'The restricted evidence inbox must be configured first.')
        return {'success': True, 'data': await step_job(db, scope, caller.id, work_item_id, job_id, body, runtime, inbox)}

    @router.post('/work-items/{work_item_id}/discovery-jobs/{job_id}/cancel')
    async def cancel_discovery_job(work_item_id: UUID, job_id: UUID, body: ForwardRequest,
                                  db=Depends(get_db), caller=Depends(ready)):
        scope = await job_scope(work_item_id, db, caller)
        return {'success': True, 'data': await cancel_job(db, scope, caller.id, work_item_id, job_id)}

    @router.get('/work-items/{work_item_id}/intake-binding')
    async def intake_binding(work_item_id: UUID, db=Depends(get_db), caller=Depends(ready)):
        await _work(db, caller, work_item_id)
        await require_intake_schema(db)
        row = (await db.execute(text('''SELECT work_item_id,reference_field,created_at FROM fc_inbox.intake_bindings
            WHERE tenant_id=:t AND work_item_id=:w'''), {'t': caller.tenant_id, 'w': work_item_id})).mappings().first()
        if row is None:
            raise HTTPException(404, 'Intake binding not found.')
        return {'success': True, 'data': dict(row)}

    @router.post('/work-items/{work_item_id}/capture')
    async def capture(work_item_id: UUID, body: CaptureRequest, db=Depends(get_db), caller=Depends(ready)):
        item = await _work(db, caller, work_item_id)
        if inbox is None:
            raise HTTPException(503, 'The restricted evidence inbox must be configured first.')
        scope = InboxScope(str(caller.tenant_id), str(item['connection_id']), item['project_id'])
        result = await capture_assigned(db, scope, caller.id, work_item_id, body.instance_id, runtime, inbox)
        return {'success': True, 'data': result}

    @router.post('/work-items/{work_item_id}/receipts/{receipt_id}/forward')
    async def forward(work_item_id: UUID, receipt_id: UUID, body: ForwardRequest,
                      db=Depends(get_db), caller=Depends(ready)):
        item = await _work(db, caller, work_item_id)
        if item['assigned_user_id'] != caller.id:
            raise HTTPException(403, 'This work item is assigned to another capturer.')
        scope = InboxScope(str(caller.tenant_id), str(item['connection_id']), item['project_id'])
        try:
            async with await runtime.adapter(db, caller.tenant_id, item['connection_id']) as adapter:
                result = await forward_position(db, scope, caller.id, work_item_id, receipt_id, adapter)
        except CentralError:
            raise HTTPException(503, 'Collection provider is unavailable; transfer was not acknowledged.') from None
        return {'success': True, 'data': result}

    @router.post('/work-items/{work_item_id}/receipts/{receipt_id}/review')
    async def review(work_item_id: UUID, receipt_id: UUID, body: ReviewRequest,
                     db=Depends(get_db), caller=Depends(ready)):
        item = await _work(db, caller, work_item_id)
        scope = InboxScope(str(caller.tenant_id), str(item['connection_id']), item['project_id'])
        result = await review_position(db, scope, caller.id, work_item_id, receipt_id, body.decision, body.note)
        return {'success': True, 'data': result}

    return router


def register_collection_api(app, runtime: CollectionRuntime | None, *, inbox=None, publication_runtime=None,
                            availability=None, prefix='/api/v1/field-collection'):
    """Explicit owner integration hook; never called automatically on import."""
    if getattr(app.state, 'field_collection_api_registered', False):
        raise ValueError('Collection API is already registered.')
    register_review_guard_handler(app)
    app.include_router(build_router(runtime, inbox=inbox, publication_runtime=publication_runtime,
                                  availability=availability), prefix=prefix, tags=['Field collection'])
    app.state.field_collection_api_registered = True
