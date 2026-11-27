"""Bounded ODK Central publication adapter, with no Opsyn route or DB writes.

Caller must authorize publication and resolve a tenant-owned server/project
connection. This adapter enforces connection/artifact consistency, not RBAC.
Existing forms are never overwritten; version upgrades need a future draft flow.
API: https://docs.getodk.org/central-api-form-management/
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import logging
from pathlib import Path
import re
import ssl
from urllib.parse import quote, urlsplit, urlencode
from uuid import UUID

import httpx

from .artifact import OdkValidation, PublicationArtifact, verify_artifact
from .compiler import publication_form_id
from .receipts import MAX_MEDIA, MAX_TOTAL_MEDIA, MAX_XML, Attachment, SubmissionSnapshot, safe_filename, source_id
from .discovery_page import PAGE_BYTES, DiscoveryError, parse_page, query as discovery_query


# IF-4B.26C: App User tokens appear in Central URL paths (/v1/sessions/{token}, /v1/key/{token}/...). httpx logs
# request URLs at INFO; this filter redacts those path segments on every httpx/httpcore logger before any handler.
_SECRET_PATH = re.compile(r'(/v1/(?:sessions|key)/)[^/\s"\'>]+')


class _RedactCentralSecrets(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:  # noqa: BLE001 -- never let a malformed record bypass redaction
            message = str(record.msg)
        if '/v1/sessions/' in message or '/v1/key/' in message:
            record.msg, record.args = _SECRET_PATH.sub(r'\1[REDACTED]', message), ()
        return True


_REDACTOR = _RedactCentralSecrets()
for _name in ('httpx', 'httpcore', 'httpcore.http11', 'httpcore.http2', 'httpcore.connection', 'httpcore.proxy'):
    _logger = logging.getLogger(_name)
    if _REDACTOR not in _logger.filters:
        _logger.addFilter(_REDACTOR)
CENTRAL_DISPLAY_NAME_MAX = 64
_TOKEN = re.compile(r"[A-Za-z0-9!$&'()*+,;=:@._~-]{1,256}")  # RFC 3986 path characters; no '/', '%' or backslash


class CentralError(RuntimeError):
    """Sanitized Central connection/publication failure."""


class PublicationConflict(CentralError):
    """An existing remote form cannot be safely reused or replaced."""


class AccessUncertain(CentralError):
    """A remote grant/revoke outcome could not be confirmed by readback; reconcile, never re-write blindly."""


class AccessRefused(CentralError):
    """Central refused the grant/revoke write itself; nothing was changed remotely."""



class ProvisioningUncertain(CentralError):
    """An App User create/revoke outcome could not be confirmed; reconcile by readback, never repeat blindly."""


class ProvisioningRefused(CentralError):
    """Central refused the App User change; nothing was changed."""

@dataclass(frozen=True)
class CentralConfig:
    base_url: str
    project_id: int
    tenant_id: str
    bearer_token: str = field(repr=False)
    allowed_origins: frozenset[str]
    tls_ca_file: Path | None = None
    connection_id: str | None = None

    def __post_init__(self) -> None:
        try:
            url = urlsplit(self.base_url)
            if (url.scheme != 'https' or not url.hostname or url.username or url.password
                    or url.query or url.fragment or url.path not in ('', '/')
                    or self.base_url.rstrip('/') not in self.allowed_origins):
                raise ValueError('not an allowed HTTPS origin')
            if type(self.project_id) is not int or self.project_id < 1:
                raise ValueError('invalid project')
            if str(UUID(self.tenant_id)) != self.tenant_id:
                raise ValueError('invalid tenant')
            if self.connection_id is not None and str(UUID(self.connection_id)) != self.connection_id:
                raise ValueError('invalid connection')
            if (not isinstance(self.bearer_token, str) or not self.bearer_token
                    or any(ord(c) < 33 or ord(c) > 126 for c in self.bearer_token)):
                raise ValueError('invalid token')
        except (ValueError, TypeError, AttributeError):
            raise CentralError('Central requires an allowlisted HTTPS origin, tenant, positive project ID and valid scoped token.') from None


@dataclass(frozen=True)
class PublicationReceipt:
    tenant_id: str
    project_id: int
    xml_form_id: str
    version: str
    source_version_id: str
    xml_sha256: str
    reused: bool


def _instance_ok(value) -> bool:
    """A canonical uuid: instance id (receipts.source_id), as a yes/no."""
    try:
        return source_id(value) == value
    except Exception:
        return False


class CentralAdapter:
    def __init__(self, config: CentralConfig, *, transport: httpx.AsyncBaseTransport | None = None):
        self.config = config
        try:
            tls = ssl.create_default_context(cafile=str(config.tls_ca_file)) if config.tls_ca_file else True
        except (OSError, ssl.SSLError):
            raise CentralError('Configured Central CA certificate could not be loaded.') from None
        self._client = httpx.AsyncClient(
            base_url=config.base_url.rstrip('/'), timeout=httpx.Timeout(30),
            follow_redirects=False, trust_env=False, transport=transport,
            headers={'Authorization': f'Bearer {config.bearer_token}'},
            verify=tls,
        )

    async def __aenter__(self) -> CentralAdapter:
        return self

    async def __aexit__(self, *args: object) -> None:
        await self._client.aclose()

    async def _get(self, path: str) -> httpx.Response:
        try:
            response = await self._client.get(path, follow_redirects=False)
        except httpx.HTTPError:
            raise CentralError('Central read failed; reconcile before retrying publication.') from None
        if response.status_code not in (200, 404):
            # Never include response bodies, request objects or tokens in errors.
            raise CentralError(f'Central read refused (HTTP {response.status_code}).')
        return response

    async def _matching_existing(self, path: str, version: str, xml_sha256: str) -> bool:
        response = await self._get(path)
        if response.status_code == 404:
            return False
        try:
            metadata = response.json()
        except ValueError:
            raise CentralError('Central returned invalid form metadata.') from None
        if (not isinstance(metadata, dict) or metadata.get('version') != version
                or not metadata.get('publishedAt')):
            raise PublicationConflict('Existing Central form is unpublished or has a different version; it was not modified.')
        xml = await self._get(path + '.xml')
        if xml.status_code != 200 or hashlib.sha256(xml.content).hexdigest() != xml_sha256:
            raise PublicationConflict('Existing Central form XML differs; it was not modified.')
        return True

    async def _download(self, path: str, limit: int) -> tuple[bytes, str] | None:
        """Bound streamed source bytes; never log URLs, bodies or access keys."""
        try:
            async with self._client.stream('GET', path, follow_redirects=False) as response:
                if response.status_code == 404:
                    return None
                if response.status_code != 200:
                    raise CentralError(f'Central evidence read refused (HTTP {response.status_code}).')
                declared = response.headers.get('content-length')
                if declared is not None:
                    try:
                        size = int(declared)
                        if size < 0 or size > limit:
                            raise ValueError('invalid size')
                    except ValueError:
                        raise CentralError('Central evidence exceeds the bounded download limit.') from None
                content = bytearray()
                async for chunk in response.aiter_bytes(chunk_size=65536):
                    if len(content) + len(chunk) > limit:
                        raise CentralError('Central evidence exceeds the bounded download limit.')
                    content.extend(chunk)
                return bytes(content), response.headers.get('content-type', 'application/octet-stream')
        except httpx.HTTPError:
            raise CentralError('Central evidence download failed; source capture was not acknowledged.') from None

    async def list_collectors(self, *, after: int | None = None, limit: int = 25) -> dict:
        """Bound the unpaged source directory and discard all credential fields."""
        if (type(limit) is not int or not 1 <= limit <= 50
                or (after is not None and (type(after) is not int or not 1 <= after <= 2**53-1))):
            raise CentralError('Collector directory bounds are invalid.')
        response = await self._download(f'/v1/projects/{self.config.project_id}/app-users', 1048576)
        if response is None:
            raise CentralError('The approved collector directory is unavailable.')
        try:
            rows = json.loads(response[0])
            if not isinstance(rows, list) or len(rows) > 1000:
                raise ValueError
            seen, public = set(), []
            for row in rows:
                if not isinstance(row, dict):
                    raise ValueError
                identity, label, project = row.get('id'), row.get('displayName'), row.get('projectId')
                token = row.get('token')
                if (type(identity) is not int or not 1 <= identity <= 2**53-1 or identity in seen
                        or type(project) is not int or project != self.config.project_id
                        or not isinstance(label, str) or not 1 <= len(label) <= 256
                        or any(ord(char) < 32 or ord(char) == 127 for char in label)
                        or (token is not None and (not isinstance(token, str) or not 1 <= len(token) <= 8192))):
                    raise ValueError
                seen.add(identity)
                public.append({'id': identity, 'display_name': label,
                    'active': bool(token) and row.get('deletedAt') is None})
        except (ValueError, TypeError, KeyError):
            raise CentralError('Central returned an invalid or oversized collector directory.') from None
        public = sorted((row for row in public if after is None or row['id'] > after), key=lambda row: row['id'])
        page = public[:limit]
        more = len(public) > limit
        return {'success': True, 'data': page, 'has_more': more,
            'next_cursor': page[-1]['id'] if more and page else None}

    async def require_published(self, artifact: PublicationArtifact) -> None:
        """Read-only assignment preflight; never creates or updates a remote form."""
        verify_artifact(artifact)
        manifest = json.loads(artifact.manifest)
        pub = manifest['publication']
        if pub['tenant_id'] != self.config.tenant_id:
            raise CentralError('Publication tenant does not match the connection.')
        form_id = publication_form_id(pub['tenant_id'], pub['schema_id'])
        path = f'/v1/projects/{self.config.project_id}/forms/{quote(form_id, safe="")}'
        response = await self._get(path)
        if response.status_code == 404:
            raise PublicationConflict('The exact form must be published before issuing work.')
        try:
            metadata = response.json()
        except ValueError:
            raise CentralError('Central returned invalid form metadata.') from None
        if (not isinstance(metadata, dict) or metadata.get('version') != str(pub['version_number'])
                or not metadata.get('publishedAt')):
            raise PublicationConflict('The published Central form version differs.')
        xml = await self._download(path + '.xml', MAX_XML)
        if xml is None or hashlib.sha256(xml[0]).hexdigest() != manifest['xml_sha256']:
            raise PublicationConflict('The published Central form XML differs.')

    async def collector_form_access(self, actor_id: int, artifact: PublicationArtifact) -> bool:
        """Require open form and an explicit app-user grant; never return actors/tokens."""
        verify_artifact(artifact)
        pub = json.loads(artifact.manifest)['publication']
        if pub['tenant_id'] != self.config.tenant_id or type(actor_id) is not int or actor_id < 1:
            raise CentralError('Collector/form scope does not match the connection.')
        form_id = publication_form_id(pub['tenant_id'], pub['schema_id'])
        base = f'/v1/projects/{self.config.project_id}/forms/{form_id}'
        metadata = await self._download(base, 1048576)
        grants = await self._download(base + '/assignments/app-user', 1048576)
        if metadata is None or grants is None:
            return False
        try:
            form, actors = json.loads(metadata[0]), json.loads(grants[0])
            if not isinstance(form, dict) or not isinstance(actors, list) or len(actors) > 1000:
                raise ValueError('invalid source access metadata')
            if (form.get('xmlFormId') != form_id or form.get('version') != str(pub['version_number'])
                    or form.get('state') != 'open' or not form.get('publishedAt')):
                return False
            return any(isinstance(actor, dict) and type(actor.get('id')) is int and actor['id'] == actor_id
                       and actor.get('type') == 'field_key' and actor.get('deletedAt') is None for actor in actors)
        except (ValueError, TypeError):
            raise CentralError('Central returned invalid collector access metadata.') from None

    async def _form_grantees(self, base: str) -> set[int]:
        """Active app-user grantees of one form; bounded; never returns or logs tokens."""
        grants = await self._download(base + '/assignments/app-user', 1048576)
        if grants is None:
            raise CentralError('The exact Central form was not found; access was not changed.')
        try:
            actors = json.loads(grants[0])
            if not isinstance(actors, list) or len(actors) > 1000:
                raise ValueError('invalid grant list')
            active = set()
            for actor in actors:
                if not isinstance(actor, dict) or type(actor.get('id')) is not int:
                    raise ValueError('invalid grantee')
                if actor.get('type') == 'field_key' and actor.get('deletedAt') is None:
                    active.add(actor['id'])
            return active
        except (ValueError, TypeError):
            raise CentralError('Central returned invalid collector access metadata.') from None

    async def set_form_access(self, actor_id: int, artifact: PublicationArtifact, *, grant: bool) -> bool:
        """Grant or revoke one App User's access to the exact published form (IF-4B.26).

        Read first and write only when the state differs (False = already as requested). A lost or
        failed response is reconciled by readback, never by a second blind write; an unconfirmed
        outcome raises AccessUncertain. Grants require the exact published version."""
        verify_artifact(artifact)
        pub = json.loads(artifact.manifest)['publication']
        if (pub['tenant_id'] != self.config.tenant_id or type(actor_id) is not int
                or not 1 <= actor_id <= 2**53-1 or type(grant) is not bool):
            raise CentralError('Collector/form scope does not match the connection.')
        form_id = publication_form_id(pub['tenant_id'], pub['schema_id'])
        base = f'/v1/projects/{self.config.project_id}/forms/{form_id}'
        metadata = await self._download(base, 1048576)
        if metadata is None:
            raise CentralError('The exact Central form was not found; access was not changed.')
        try:
            form = json.loads(metadata[0])
            if not isinstance(form, dict) or form.get('xmlFormId') != form_id:
                raise ValueError('identity mismatch')
        except (ValueError, TypeError):
            raise CentralError('Central returned invalid form metadata.') from None
        if grant and (form.get('version') != str(pub['version_number']) or not form.get('publishedAt')):
            raise PublicationConflict('The Central form is not the exact published version; access was not granted.')
        if (actor_id in await self._form_grantees(base)) == grant:
            return False
        try:
            response = await self._client.request('POST' if grant else 'DELETE',
                                                  f'{base}/assignments/app-user/{actor_id}', follow_redirects=False)
            status = response.status_code
        except httpx.HTTPError:
            status = None
        if status is not None and status not in (200, 201, 204, 409, 404):
            raise AccessRefused(f'Central refused the access change (HTTP {status}).')
        # Success, a lost response, 409 (already assigned) or 404 (already absent): the readback decides.
        try:
            confirmed = (actor_id in await self._form_grantees(base)) == grant
        except CentralError:
            confirmed = False
        if not confirmed:
            raise AccessUncertain('The Central access change could not be confirmed; reconcile before retrying.')
        return True

    async def discover_page(self, artifact, *, actor_id, work_id, reference_field, code_field, asset_code, cursor=None,
                            previous_references=()):
        verify_artifact(artifact)
        pub = json.loads(artifact.manifest)['publication']
        if pub['tenant_id'] != self.config.tenant_id:
            raise CentralError('Discovery tenant does not match the connection.')
        form_id = publication_form_id(pub['tenant_id'], pub['schema_id'])
        path = f'/v1/projects/{self.config.project_id}/forms/{form_id}.svc/Submissions'
        try:
            params = discovery_query(actor_id, reference_field, code_field, cursor)
            response = await self._download(path + '?' + urlencode(params), PAGE_BYTES)
            if response is None:
                raise CentralError('The published discovery feed is unavailable.')
            return parse_page(response[0], origin=self.config.base_url.rstrip('/'), path=path,
                actor_id=actor_id, work_id=work_id, reference_field=reference_field, code_field=code_field,
                asset_code=asset_code, cursor=cursor, previous_references=previous_references)
        except DiscoveryError:
            raise CentralError('Central discovery scope/continuation could not be verified.') from None

    async def capture_submission(self, artifact: PublicationArtifact, instance_id: str) -> SubmissionSnapshot:
        """Read one current revision using version-pinned XML and media endpoints.

        No source acknowledgement/checkpoint or deployment mutation occurs here.
        A missing media slot remains explicit so subsequent capture can fill it.
        """
        verify_artifact(artifact)
        manifest = json.loads(artifact.manifest)
        publication = manifest['publication']
        if publication['tenant_id'] != self.config.tenant_id:
            raise CentralError('Capture tenant does not match the Central connection.')
        source_id(instance_id)
        form_id = publication_form_id(publication['tenant_id'], publication['schema_id'])
        path = f'/v1/projects/{self.config.project_id}/forms/{form_id}/submissions/{quote(instance_id, safe="")}'
        metadata_bytes = await self._download(path, 65536)
        if metadata_bytes is None:
            raise CentralError('Central submission is unavailable.')
        try:
            metadata = json.loads(metadata_bytes[0])
            if not isinstance(metadata, dict) or metadata.get('instanceId') != instance_id or metadata.get('deletedAt'):
                raise ValueError('unexpected metadata')
            revision = source_id(metadata['currentVersion']['instanceId'])
        except (ValueError, TypeError, KeyError):
            raise CentralError('Central returned inconsistent submission identity metadata.') from None
        version_path = path + '/versions/' + quote(revision, safe='')
        xml = await self._download(version_path + '.xml', MAX_XML)
        media_bytes = await self._download(version_path + '/attachments', 65536)
        if xml is None or media_bytes is None:
            raise CentralError('Central submission revision is unavailable; retry without advancing a checkpoint.')
        try:
            listing = json.loads(media_bytes[0])
            if not isinstance(listing, list) or len(listing) > 100:
                raise ValueError('invalid list')
            seen: set[str] = set()
            for item in listing:
                name = item['name']
                if not safe_filename(name) or name in seen or type(item['exists']) is not bool:
                    raise ValueError('invalid attachment')
                seen.add(name)
        except (ValueError, TypeError, KeyError):
            raise CentralError('Central returned an invalid attachment manifest.') from None
        attachments = []
        total = 0
        for item in listing:
            content = await self._download(version_path + '/attachments/' + quote(item['name'], safe=''),
                                           min(MAX_MEDIA, MAX_TOTAL_MEDIA - total)) if item['exists'] else None
            if content is None:
                attachments.append(Attachment(item['name'], None))
            else:
                total += len(content[0])
                attachments.append(Attachment(item['name'], content[0], content[1]))
        return SubmissionSnapshot(instance_id, revision, xml[0], tuple(attachments), metadata)

    async def collector_active(self, actor_id: int) -> bool:
        """Check current app-user authority without persisting or logging its token."""
        if type(actor_id) is not int or actor_id < 1:
            raise CentralError('Collector identity must be a positive integer.')
        response = await self._download(f'/v1/projects/{self.config.project_id}/app-users/{actor_id}', 65536)
        if response is None:
            return False
        try:
            actor = json.loads(response[0])
            if not isinstance(actor, dict) or actor.get('id') != actor_id or actor.get('projectId') != self.config.project_id:
                raise ValueError('identity mismatch')
            return bool(isinstance(actor.get('token'), str) and actor['token'] and not actor.get('deletedAt'))
        except (TypeError, ValueError):
            raise CentralError('Central returned inconsistent collector metadata.') from None


    # IF-4B.26C: App User provisioning and revocation. Tokens are returned only by `app_user_token`, to a caller that
    # renders them immediately; they are never logged, stored or included in errors.
    async def _app_users(self) -> list[dict]:
        response = await self._download(f'/v1/projects/{self.config.project_id}/app-users', 1048576)
        if response is None:
            raise CentralError('The approved collector directory is unavailable.')
        try:
            rows = json.loads(response[0])
            if not isinstance(rows, list) or len(rows) > 1000:
                raise ValueError
            result = []
            for row in rows:
                if (not isinstance(row, dict) or type(row.get('id')) is not int or not 1 <= row['id'] <= 2**53-1
                        or row.get('projectId') != self.config.project_id or not isinstance(row.get('displayName'), str)):
                    raise ValueError
                result.append({'id': row['id'], 'display_name': row['displayName'],
                               'live': bool(row.get('token')) and row.get('deletedAt') is None})
            return result
        except (ValueError, TypeError):
            raise CentralError('Central returned an invalid or oversized collector directory.') from None

    async def find_app_user(self, tag: str) -> int | None:
        """The App User created for one Opsyn identity, found by its unique display tag."""
        if not re.fullmatch(r'opsyn-[0-9a-f]{32}', tag):
            raise CentralError('Collector identity tag is invalid.')
        found = [row['id'] for row in await self._app_users() if row['display_name'].endswith(f'[{tag}]')]
        if len(found) > 1:
            raise CentralError('Central holds more than one App User for one Opsyn identity; reconcile on Central.')
        return found[0] if found else None

    async def create_app_user(self, label: str, tag: str) -> tuple[int, bool]:
        """Create one App User for an Opsyn identity; (actor_id, created). Read first; confirm by readback only.

        The create response carries the new token, so it is never parsed: the identity's tag decides."""
        if (not isinstance(label, str) or not 1 <= len(label) <= 180
                or any(ord(char) < 32 or ord(char) == 127 for char in label)):
            raise CentralError('Collector label is invalid.')
        existing = await self.find_app_user(tag)
        if existing is not None:
            return existing, False
        # Central limits displayName to 64 characters (400.13, found by the 26C-L live test). The tag must stay whole
        # (readback matches it), so only the human label is shortened.
        suffix = f' [{tag}]'
        name = label[:CENTRAL_DISPLAY_NAME_MAX - len(suffix)].rstrip() + suffix
        try:
            response = await self._client.post(f'/v1/projects/{self.config.project_id}/app-users',
                                               json={'displayName': name}, follow_redirects=False)
            status = response.status_code
        except httpx.HTTPError:
            status = None
        try:
            created = await self.find_app_user(tag)
        except CentralError:
            created = None
        if created is not None:
            return created, True
        if status is not None and 400 <= status < 500:
            raise ProvisioningRefused(f'Central refused to create the App User (HTTP {status}).')
        raise ProvisioningUncertain('The App User could not be confirmed on Central; apply again to reconcile.')

    async def app_user_token(self, actor_id: int) -> str | None:
        """The live token of one App User of this project, or None once revoked or removed. Never log the result."""
        if type(actor_id) is not int or not 1 <= actor_id <= 2**53-1:
            raise CentralError('Collector identity must be a positive integer.')
        response = await self._download(f'/v1/projects/{self.config.project_id}/app-users/{actor_id}', 65536)
        if response is None:
            return None
        try:
            actor = json.loads(response[0])
            if not isinstance(actor, dict) or actor.get('id') != actor_id or actor.get('projectId') != self.config.project_id:
                raise ValueError('identity mismatch')
            token = actor.get('token')
            if not token or actor.get('deletedAt') is not None:
                return None
            if not isinstance(token, str) or not _TOKEN.fullmatch(token):
                raise ValueError('invalid credential shape')
            return token
        except (TypeError, ValueError):
            raise CentralError('Central returned inconsistent collector metadata.') from None

    async def revoke_app_user(self, actor_id: int) -> bool:
        """Revoke one App User's access (DELETE /v1/sessions/{token}); False if already revoked.

        Read first; a lost or failed response is reconciled by readback, never by a blind second write."""
        token = await self.app_user_token(actor_id)
        if token is None:
            return False
        try:
            response = await self._client.delete(f'/v1/sessions/{quote(token, safe="")}', follow_redirects=False)
            status = response.status_code
        except httpx.HTTPError:
            status = None
        del token
        try:
            revoked = await self.app_user_token(actor_id) is None
        except CentralError:
            revoked = False
        if revoked:
            return True
        if status is not None and 400 <= status < 500 and status != 404:
            raise ProvisioningRefused(f'Central refused to revoke the App User (HTTP {status}).')
        raise ProvisioningUncertain('The App User revocation could not be confirmed; apply again to reconcile.')

    async def ensure_published(self, artifact: PublicationArtifact, validation: OdkValidation) -> PublicationReceipt:
        verify_artifact(artifact)
        manifest = json.loads(artifact.manifest)
        publication = manifest['publication']
        digest = hashlib.sha256(artifact.xml).hexdigest()
        if publication['tenant_id'] != self.config.tenant_id:
            raise CentralError('Publication tenant does not match the configured Central connection.')
        if not validation.valid or validation.exit_code != 0 or validation.xml_sha256 != digest:
            raise CentralError('Publication requires successful ODK validation bound to this exact XML.')
        try:
            form_id = publication_form_id(publication['tenant_id'], publication['schema_id'])
            if type(publication['version_number']) is not int or publication['version_number'] < 1:
                raise ValueError('invalid version')
            version = str(publication['version_number'])
        except (ValueError, TypeError, AttributeError):
            raise CentralError('Publication identity is invalid.') from None
        path = f'/v1/projects/{self.config.project_id}/forms/{form_id}'

        def receipt(reused: bool) -> PublicationReceipt:
            return PublicationReceipt(self.config.tenant_id, self.config.project_id, form_id,
                                      version, publication['version_id'], digest, reused)

        if await self._matching_existing(path, version, digest):
            return receipt(True)
        try:
            response = await self._client.post(
                f'/v1/projects/{self.config.project_id}/forms', params={'publish': 'true'},
                content=artifact.xml, headers={'Content-Type': 'application/xml'}, follow_redirects=False,
            )
        except httpx.HTTPError:
            # A lost response may follow a successful write. Read; never blindly POST again.
            if await self._matching_existing(path, version, digest):
                return receipt(True)
            raise CentralError('Central publication outcome is uncertain; reconcile before retry.') from None
        if response.status_code == 409:
            if await self._matching_existing(path, version, digest):
                return receipt(True)
            raise PublicationConflict('Central reported a publication conflict; no replacement was attempted.')
        if response.status_code not in (200, 201):
            raise CentralError(f'Central publication refused (HTTP {response.status_code}).')
        if not await self._matching_existing(path, version, digest):
            raise CentralError('Central publication could not be confirmed by readback.')
        return receipt(False)

    # ── As-built capture forms (field collection phase 2) ─────
    # A capture form carries list attachments, so it goes through Central's draft: create (or replace) the draft,
    # upload each attachment, publish it under its version, then confirm by readback. With entities, the package's
    # dataset is created first so Central links the item list attachment to it.
    # API: https://docs.getodk.org/central-api-form-management/#working-with-drafts and .../central-api-dataset-management/

    async def _send(self, method: str, path: str, *, ok: tuple[int, ...] = (200, 201), **kwargs) -> httpx.Response:
        try:
            response = await self._client.request(method, path, follow_redirects=False, **kwargs)
        except httpx.HTTPError:
            raise CentralError('Central write outcome is uncertain; reconcile before retrying.') from None
        if response.status_code not in ok:
            raise CentralError(f'Central refused the request (HTTP {response.status_code}).')
        return response

    async def publish_capture_form(self, form_id: str, version: str, xml: bytes, files: dict[str, bytes],
                                   datasets: tuple[str, ...] = ()) -> PublicationReceipt:
        """Publish one package's capture form with its attachments; a form already published at this exact version
        and XML is reused, never replaced."""
        from .capture_form import VERSION
        if not re.fullmatch(r'opsyn_cap_[a-z2-7]{1,54}', form_id or '') or not VERSION.fullmatch(version or ''):
            raise CentralError('Capture form identity is invalid.')
        names = list(files)
        if any(not safe_filename(n) or not n.endswith(".csv") for n in names) or len(set(names)) != len(names):
            raise CentralError('Capture form attachments must be distinct, safe CSV file names.')
        digest = hashlib.sha256(xml).hexdigest()
        base = f'/v1/projects/{self.config.project_id}/forms'
        path = f'{base}/{form_id}'

        def receipt(reused: bool) -> PublicationReceipt:
            return PublicationReceipt(self.config.tenant_id, self.config.project_id, form_id, version, form_id, digest, reused)

        exists = (await self._get(path)).status_code == 200
        if exists:
            try:
                if await self._matching_existing(path, version, digest):
                    return receipt(True)
            except PublicationConflict:
                pass                                    # an older version: a new draft replaces it below
        headers = {'Content-Type': 'application/xml'}
        if exists:
            await self._send('POST', f'{path}/draft', content=xml, headers=headers)
        else:
            await self._send('POST', base, params={'publish': 'false'}, content=xml, headers=headers)
        for name, content in files.items():
            await self._send('POST', f'{path}/draft/attachments/{quote(name, safe="")}', content=content,
                             headers={'Content-Type': 'text/csv'})
        # an entity list attachment is linked to its dataset explicitly: Central (v2026.3.1, Nov 25 E2E) does not
        # link a draft's <dataset>.csv on its own, and Collect then gets no item list
        for name in datasets:
            if not re.fullmatch(r'opsyn_items_[a-z2-7]{1,40}', name):
                raise CentralError('Dataset name is invalid.')
            await self._send('PATCH', f'{path}/draft/attachments/{quote(name + ".csv", safe="")}', json={'dataset': True})
        await self._send('POST', f'{path}/draft/publish', params={'version': version})
        if not await self._matching_existing(path, version, digest):
            raise CentralError('Central publication could not be confirmed by readback.')
        return receipt(False)

    async def ensure_dataset(self, name: str, properties: tuple[str, ...]) -> bool:
        """Create the dataset and its properties when missing; → True when it was created."""
        if not re.fullmatch(r'opsyn_items_[a-z2-7]{1,40}', name or ''):
            raise CentralError('Dataset name is invalid.')
        path = f'/v1/projects/{self.config.project_id}/datasets'
        created = (await self._get(f'{path}/{name}')).status_code == 404
        if created:
            await self._send('POST', path, json={'name': name})
        current = (await self._get(f'{path}/{name}')).json()
        have = {p.get('name') for p in current.get('properties') or [] if isinstance(p, dict)}
        for prop in properties:
            if prop not in have:
                await self._send('POST', f'{path}/{name}/properties', json={'name': prop})
        return created

    async def sync_entities(self, name: str, rows: list[dict[str, str]], properties: tuple[str, ...]) -> dict[str, int]:
        """Make the dataset hold one entity per row (its uuid the row's name). A field capture is never undone:
        an entity marked captured on Central stays captured."""
        if not re.fullmatch(r'opsyn_items_[a-z2-7]{1,40}', name or ''):
            raise CentralError('Dataset name is invalid.')
        path = f'/v1/projects/{self.config.project_id}/datasets/{name}/entities'
        counts = {'created': 0, 'updated': 0, 'unchanged': 0}
        for row in rows:
            uuid = str(UUID(row['name']))
            data = {k: row.get(k, '') for k in properties}
            found = await self._get(f'{path}/{uuid}')
            if found.status_code == 404:
                await self._send('POST', path, json={'uuid': uuid, 'label': row['label'], 'data': data})
                counts['created'] += 1
                continue
            try:
                current = found.json()['currentVersion']
                version, have, label = current['version'], current.get('data') or {}, current.get('label')
            except (ValueError, KeyError, TypeError):
                raise CentralError('Central returned invalid entity metadata.') from None
            if have.get('captured') == 'yes':
                data['captured'], row = 'yes', {**row, 'label': label}
            if label == row['label'] and all(have.get(k, '') == v for k, v in data.items()):
                counts['unchanged'] += 1
                continue
            await self._send('PATCH', f'{path}/{uuid}', params={'baseVersion': version},
                             json={'label': row['label'], 'data': data})
            counts['updated'] += 1
        return counts

    async def capture_form_access(self, form_id: str) -> set[int]:
        """App Users granted the capture form (field collection phase 3)."""
        if not re.fullmatch(r'opsyn_cap_[a-z2-7]{1,54}', form_id or ''):
            raise CentralError('Capture form identity is invalid.')
        return await self._form_grantees(f'/v1/projects/{self.config.project_id}/forms/{form_id}')

    async def set_capture_form_access(self, actor_id: int, form_id: str, *, grant: bool) -> bool:
        """Grant or revoke one App User's access to a package's capture form; same rules as set_form_access: read
        first, write only on a difference, confirm by readback, never write blindly twice."""
        if (not re.fullmatch(r'opsyn_cap_[a-z2-7]{1,54}', form_id or '') or type(actor_id) is not int
                or not 1 <= actor_id <= 2**53-1 or type(grant) is not bool):
            raise CentralError('Collector/form scope does not match the connection.')
        base = f'/v1/projects/{self.config.project_id}/forms/{form_id}'
        if (actor_id in await self._form_grantees(base)) == grant:
            return False
        try:
            response = await self._client.request('POST' if grant else 'DELETE',
                                                  f'{base}/assignments/app-user/{actor_id}', follow_redirects=False)
            code = response.status_code
        except httpx.HTTPError:
            code = None
        if code is not None and code not in (200, 201, 204, 409, 404):
            raise AccessRefused(f'Central refused the access change (HTTP {code}).')
        try:
            confirmed = (actor_id in await self._form_grantees(base)) == grant
        except CentralError:
            confirmed = False
        if not confirmed:
            raise AccessUncertain('The Central access change could not be confirmed; reconcile before retrying.')
        return True

    async def capture_form_submissions(self, form_id: str) -> list[dict]:
        """The capture form's submissions: instance id, Central submitter and creation time (phase 4). Bounded."""
        if not re.fullmatch(r'opsyn_cap_[a-z2-7]{1,54}', form_id or ''):
            raise CentralError('Capture form identity is invalid.')
        listing = await self._download(f'/v1/projects/{self.config.project_id}/forms/{form_id}/submissions', 4194304)
        if listing is None:
            return []
        try:
            rows = json.loads(listing[0])
            if not isinstance(rows, list) or len(rows) > 10000:
                raise ValueError('invalid listing')
            out = []
            for row in rows:
                instance, submitter = row.get('instanceId'), row.get('submitterId')
                if not _instance_ok(instance) or type(submitter) is not int:
                    raise ValueError('invalid submission row')
                out.append({'instance_id': instance, 'submitter_id': submitter, 'created_at': row.get('createdAt')})
            return out
        except (ValueError, TypeError, AttributeError):
            raise CentralError('Central returned an invalid submission listing.') from None

    async def capture_submission_xml(self, form_id: str, instance_id: str) -> bytes | None:
        if not re.fullmatch(r'opsyn_cap_[a-z2-7]{1,54}', form_id or '') or not _instance_ok(instance_id):
            raise CentralError('Capture submission identity is invalid.')
        got = await self._download(f'/v1/projects/{self.config.project_id}/forms/{form_id}/submissions/'
                                   f'{quote(instance_id, safe="")}.xml', MAX_XML)
        return None if got is None else got[0]
