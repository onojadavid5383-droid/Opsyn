"""Bounded raw-source evidence preparation; never a deployment acceptance rule."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from uuid import UUID
import xml.etree.ElementTree as ET

from .artifact import PublicationArtifact, verify_artifact
from .compiler import HTML, XF, publication_form_id
from .media_guard import inspect, unsafe_name

MAX_XML = 2 * 1024 * 1024
MAX_MEDIA = 10 * 1024 * 1024
MAX_TOTAL_MEDIA = 25 * 1024 * 1024


class ReceiptError(ValueError):
    """Invalid trusted receipt envelope; no local acknowledgement is allowed."""


def source_id(value: str) -> str:
    try:
        if not isinstance(value, str) or not value.startswith('uuid:') or str(UUID(value[5:])) != value[5:]:
            raise ValueError('invalid id')
    except (ValueError, TypeError, AttributeError):
        raise ReceiptError('Central instance/revision ID must be a canonical uuid: identifier.') from None
    return value


def safe_filename(value: str) -> bool:
    return (isinstance(value, str) and 0 < len(value) <= 255 and value not in ('.', '..')
            and not any(c in '/\\' or ord(c) < 32 or ord(c) == 127 for c in value))


@dataclass(frozen=True)
class InboxScope:
    tenant_id: str
    connection_id: str
    project_id: int

    def validate(self) -> None:
        try:
            if any(str(UUID(value)) != value for value in (self.tenant_id, self.connection_id)):
                raise ValueError('invalid scope')
            if type(self.project_id) is not int or self.project_id < 1:
                raise ValueError('invalid project')
        except (ValueError, TypeError, AttributeError):
            raise ReceiptError('Inbox scope requires canonical tenant/connection UUIDs and a positive project ID.') from None


@dataclass(frozen=True)
class Attachment:
    name: str
    content: bytes | None
    media_type: str = 'application/octet-stream'


@dataclass(frozen=True)
class SubmissionSnapshot:
    instance_id: str
    revision_id: str
    xml: bytes
    attachments: tuple[Attachment, ...]
    metadata: dict


@dataclass(frozen=True)
class PreparedReceipt:
    scope: InboxScope
    form_id: str
    form_version: str
    schema_version_id: str
    snapshot: SubmissionSnapshot
    reported_values: dict[str, str | None]
    expected_media: tuple[str, ...]
    issues: tuple[str, ...]
    fingerprint: str


def prepare_receipt(artifact: PublicationArtifact, scope: InboxScope, source: SubmissionSnapshot) -> PreparedReceipt:
    """Keep malformed XML as review evidence but reject untrusted scope/size/name envelopes.

    Values remain reported strings. Domain type/geometry/current-authority checks
    belong to the existing form/deployment services at the later review boundary.
    """
    verify_artifact(artifact)
    scope.validate()
    manifest = json.loads(artifact.manifest)
    publication = manifest['publication']
    if scope.tenant_id != publication['tenant_id']:
        raise ReceiptError('Receipt tenant does not match the published form.')
    source_id(source.instance_id)
    source_id(source.revision_id)
    if not isinstance(source.xml, bytes) or len(source.xml) > MAX_XML:
        raise ReceiptError('Submission XML exceeds the bounded receipt limit.')
    if not isinstance(source.attachments, tuple) or len(source.attachments) > 100:
        raise ReceiptError('Attachment collection must be bounded and immutable.')
    if not isinstance(source.metadata, dict):
        raise ReceiptError('Source metadata must be a JSON object.')
    try:
        metadata = json.dumps(source.metadata, sort_keys=True, separators=(',', ':'), allow_nan=False)
    except (TypeError, ValueError):
        raise ReceiptError('Source metadata must be valid JSON.') from None
    if len(metadata.encode('utf-8')) > 65536:
        raise ReceiptError('Source metadata exceeds the receipt limit.')
    names: set[str] = set()
    media_hashes = []
    total = 0
    for media in source.attachments:
        if not isinstance(media, Attachment) or not safe_filename(media.name) or media.name in names:
            raise ReceiptError('Attachment names must be unique safe filename components.')
        names.add(media.name)
        if media.content is not None and not isinstance(media.content, bytes):
            raise ReceiptError('Attachment content must be bytes or explicitly missing.')
        size = len(media.content) if media.content is not None else 0
        total += size
        if size > MAX_MEDIA or total > MAX_TOTAL_MEDIA:
            raise ReceiptError('Attachment bytes exceed the receipt limits.')
        if not isinstance(media.media_type, str) or len(media.media_type) > 255 or any(ord(c) < 32 for c in media.media_type):
            raise ReceiptError('Invalid attachment media type.')
        media_hashes.append((media.name, hashlib.sha256(media.content).hexdigest() if media.content is not None else None,
                             media.media_type))

    form_id = publication_form_id(scope.tenant_id, publication['schema_id'])
    form_version = str(publication['version_number'])
    issues: set[str] = set()
    values: dict[str, str | None] = {}
    expected_media: set[str] = set()
    try:
        text = source.xml.decode('utf-8')
        if '\x00' in text or '<!DOCTYPE' in text or '<!ENTITY' in text:
            raise ValueError('unsupported XML declaration/encoding')
        root = ET.fromstring(text)
        if sum(1 for _ in root.iter()) > 512:
            raise ValueError('too many XML nodes')
        if root.tag != 'data' or root.get('id') != form_id:
            issues.add('form_identity_mismatch')
        if root.get('version') != form_version:
            issues.add('form_version_mismatch')
        metas = [child for child in root if child.tag.rsplit('}', 1)[-1] == 'meta']
        ids = [child.text for meta in metas for child in meta if child.tag.rsplit('}', 1)[-1] == 'instanceID']
        if len(metas) != 1 or ids != [source.revision_id]:
            issues.add('instance_identity_mismatch')
        expected_fields = set(manifest['field_keys'])
        for child in root:
            if child in metas:
                continue
            if child.tag not in expected_fields:
                issues.add('unexpected_fields')
                continue
            if child.tag in values or len(child):
                issues.add('duplicate_or_nested_fields')
            values[child.tag] = child.text
        if set(values) != expected_fields:
            issues.add('missing_fields')
        definition = ET.fromstring(artifact.xml)
        binds = definition.findall(f'{{{HTML}}}head/{{{XF}}}model/{{{XF}}}bind')
        for bind in binds:
            key = bind.get('nodeset', '').removeprefix('/data/')
            if bind.get('required') == 'true()' and not (values.get(key) or '').strip():
                issues.add('missing_required:' + key)
        # Photo controls are mediatype image/*; free file controls */* (compiler). Bytes decide, not names/types.
        image_fields = {control.get('ref', '').removeprefix('/data/')
                        for control in definition.findall(f'{{{HTML}}}body/{{{XF}}}upload')
                        if control.get('mediatype') == 'image/*'}
        content = {media.name: media.content for media in source.attachments}
        for key in manifest['captured_media_fields']:
            name = values.get(key)
            if name:
                if not safe_filename(name):
                    issues.add('unsafe_media_reference')
                else:
                    expected_media.add(name)
                    if unsafe_name(name):
                        issues.add('unsafe_media_name:' + key)
                    if content.get(name) is not None and not inspect(content[name], image_only=key in image_fields).allowed:
                        issues.add('unsafe_media_content:' + key)
    except (UnicodeError, ValueError, ET.ParseError):
        issues.add('invalid_xml')
        values = {}
    if names - expected_media:
        issues.add('unexpected_media')
    observation = {'xml_sha256': hashlib.sha256(source.xml).hexdigest(),
                   'media': sorted(media_hashes), 'metadata': metadata}
    fingerprint = hashlib.sha256(json.dumps(observation, sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest()
    return PreparedReceipt(scope, form_id, form_version, publication['version_id'], source,
                           values, tuple(sorted(expected_media)), tuple(sorted(issues)), fingerprint)
