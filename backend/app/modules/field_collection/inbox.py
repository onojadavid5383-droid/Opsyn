"""Durable raw receipts; no automatic DDL, acceptance or operational mutations.

Pools must use a restricted application role. The trusted service caller must
authorize connection/project scope; a tenant UUID is not user authentication.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from uuid import UUID, uuid4

import asyncpg

from .artifact import PublicationArtifact, verify_artifact
from .compiler import publication_form_id
from .receipts import InboxScope, PreparedReceipt, ReceiptError, SubmissionSnapshot, prepare_receipt


@dataclass(frozen=True)
class InboxResult:
    receipt_id: str
    observation_id: str
    status: str
    duplicate: bool


class ReceiptInbox:
    def __init__(self, pool: asyncpg.Pool):
        self.pool = pool

    async def register_publication(self, scope: InboxScope, artifact: PublicationArtifact) -> None:
        """Register an already authorized publication mapping; never replace it."""
        verify_artifact(artifact)
        scope.validate()
        publication = json.loads(artifact.manifest)['publication']
        if publication['tenant_id'] != scope.tenant_id:
            raise ReceiptError('Publication mapping tenant mismatch.')
        form_id = publication_form_id(scope.tenant_id, publication['schema_id'])
        digest = hashlib.sha256(artifact.xml).hexdigest()
        async with self.pool.acquire() as connection, connection.transaction():
            await connection.execute("SELECT set_config('app.tenant_id', $1, true)", scope.tenant_id)
            args = (UUID(scope.tenant_id), UUID(scope.connection_id), scope.project_id, form_id,
                    str(publication['version_number']))
            await connection.execute('''
                INSERT INTO fc_inbox.publications VALUES ($1,$2,$3,$4,$5,$6,$7)
                ON CONFLICT DO NOTHING
            ''', *args, UUID(publication['version_id']), digest)
            row = await connection.fetchrow('''
                SELECT schema_version_id, xml_sha256 FROM fc_inbox.publications
                WHERE tenant_id=$1 AND connection_id=$2 AND project_id=$3 AND form_id=$4 AND form_version=$5
            ''', *args)
            if row is None or str(row['schema_version_id']) != publication['version_id'] or row['xml_sha256'] != digest:
                raise ReceiptError('An immutable publication mapping already exists with different provenance.')
            if await connection.fetchval("SELECT to_regclass('fc_inbox.publication_artifacts') IS NOT NULL"):
                await connection.execute('''INSERT INTO fc_inbox.publication_artifacts
                    (tenant_id,connection_id,project_id,form_id,form_version,artifact_xml,artifact_manifest)
                    VALUES ($1,$2,$3,$4,$5,$6,$7) ON CONFLICT DO NOTHING''', *args, artifact.xml, artifact.manifest)
                stored = await connection.fetchrow('''SELECT artifact_xml,artifact_manifest FROM fc_inbox.publication_artifacts
                    WHERE tenant_id=$1 AND connection_id=$2 AND project_id=$3 AND form_id=$4 AND form_version=$5''', *args)
                if bytes(stored['artifact_xml']) != artifact.xml or bytes(stored['artifact_manifest']) != artifact.manifest:
                    raise ReceiptError('The stored publication artifact is immutable and has different provenance.')

    async def require_restricted_pool(self) -> None:
        async with self.pool.acquire() as connection:
            privileged = await connection.fetchval('''SELECT rolsuper OR rolbypassrls FROM pg_roles
                WHERE rolname=current_user''')
            if privileged is not False:
                raise ReceiptError('Collection intake requires a restricted evidence-inbox database role.')

    async def _write_media(self, connection: asyncpg.Connection, prepared: PreparedReceipt, observation_id: UUID) -> None:
        media = {item.name: item for item in prepared.snapshot.attachments}
        for name in sorted(set(prepared.expected_media) | set(media)):
            item = media.get(name)
            await connection.execute('''
                INSERT INTO fc_inbox.media (tenant_id,observation_id,name,media_type,content)
                VALUES ($1,$2,$3,$4,$5)
            ''', UUID(prepared.scope.tenant_id), observation_id, name,
                item.media_type if item else 'application/octet-stream', item.content if item else None)

    async def capture(self, scope: InboxScope, artifact: PublicationArtifact, snapshot: SubmissionSnapshot) -> InboxResult:
        prepared = prepare_receipt(artifact, scope, snapshot)
        tenant = UUID(scope.tenant_id)
        key = (tenant, UUID(scope.connection_id), scope.project_id, prepared.form_id,
               snapshot.instance_id, snapshot.revision_id)
        # All HTTP calls/normalization happen before this short transaction.
        async with self.pool.acquire() as connection, connection.transaction():
            await connection.execute("SELECT set_config('app.tenant_id', $1, true)", scope.tenant_id)
            registered = await connection.fetchrow('''
                SELECT schema_version_id, xml_sha256 FROM fc_inbox.publications
                WHERE tenant_id=$1 AND connection_id=$2 AND project_id=$3 AND form_id=$4 AND form_version=$5
            ''', *key[:4], prepared.form_version)
            if (registered is None or str(registered['schema_version_id']) != prepared.schema_version_id
                    or registered['xml_sha256'] != hashlib.sha256(artifact.xml).hexdigest()):
                raise ReceiptError('Receipt requires an exact registered tenant-owned publication.')
            await connection.execute('''
                INSERT INTO fc_inbox.receipts
                    (id,tenant_id,connection_id,project_id,form_id,instance_id,revision_id,
                     form_version,original_xml,expected_media,issues,status)
                VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,'PENDING_MEDIA')
                ON CONFLICT (tenant_id,connection_id,project_id,form_id,instance_id,revision_id) DO NOTHING
            ''', uuid4(), *key, prepared.form_version, snapshot.xml, list(prepared.expected_media), list(prepared.issues))
            row = await connection.fetchrow('''
                SELECT * FROM fc_inbox.receipts WHERE tenant_id=$1 AND connection_id=$2 AND project_id=$3
                AND form_id=$4 AND instance_id=$5 AND revision_id=$6 FOR UPDATE
            ''', *key)
            receipt_id = row['id']
            observation = await connection.fetchval('''
                INSERT INTO fc_inbox.observations
                    (id,tenant_id,receipt_id,fingerprint,raw_xml,source_metadata,reported_values,issues)
                VALUES ($1,$2,$3,$4,$5,$6::jsonb,$7::jsonb,$8)
                ON CONFLICT (tenant_id,receipt_id,fingerprint) DO NOTHING RETURNING id
            ''', uuid4(), tenant, receipt_id, prepared.fingerprint, snapshot.xml,
                json.dumps(snapshot.metadata, allow_nan=False), json.dumps(prepared.reported_values), list(prepared.issues))
            duplicate = observation is None
            if duplicate:
                observation = await connection.fetchval('''
                    SELECT id FROM fc_inbox.observations WHERE tenant_id=$1 AND receipt_id=$2 AND fingerprint=$3
                ''', tenant, receipt_id, prepared.fingerprint)
            else:
                await self._write_media(connection, prepared, observation)
            complete = await connection.fetch('''
                SELECT m.name, count(DISTINCT m.content_sha256) AS hashes
                FROM fc_inbox.media m JOIN fc_inbox.observations o
                  ON o.tenant_id=m.tenant_id AND o.id=m.observation_id
                WHERE o.tenant_id=$1 AND o.receipt_id=$2 AND o.xml_sha256=$3 AND m.content IS NOT NULL
                GROUP BY m.name
            ''', tenant, receipt_id, row['original_xml_sha256'])
            conflict = (row['status'] == 'CONFLICT' or row['original_xml_sha256'] != hashlib.sha256(snapshot.xml).hexdigest()
                        or row['form_version'] != prepared.form_version or any(item['hashes'] > 1 for item in complete))
            issues = set(row['issues']) | set(prepared.issues)
            if conflict:
                issues.add('conflicting_source_evidence')
                status = 'CONFLICT'
            elif issues:
                status = 'REVIEW_REQUIRED'
            elif set(row['expected_media']) - {item['name'] for item in complete}:
                status = 'PENDING_MEDIA'
            else:
                status = 'RECEIVED'
            await connection.execute('''
                UPDATE fc_inbox.receipts SET status=$3,issues=$4,updated_at=clock_timestamp()
                WHERE tenant_id=$1 AND id=$2
            ''', tenant, receipt_id, status, sorted(issues))
        # A result is returned only after the transaction commits successfully.
        return InboxResult(str(receipt_id), str(observation), status, duplicate)
