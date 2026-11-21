"""Reproducible publication artifacts and explicit, hash-pinned ODK validation.

Integrity hashes detect accidental corruption; they are not signatures or access
control. No external form is published and no validation success is fabricated.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile
from uuid import UUID
import xml.etree.ElementTree as ET

from .compiler import HTML, XF, MAPPING_VERSION, ExportContext, PublishedForm, compile_form, publication_form_id


class ArtifactError(ValueError):
    """Artifact integrity or manifest contract failed."""


class ValidatorError(RuntimeError):
    """The validator could not be safely identified or executed."""


@dataclass(frozen=True)
class PublicationArtifact:
    xml: bytes
    manifest: bytes

    def files(self) -> dict[str, bytes]:
        return {'form.xml': self.xml, 'manifest.json': self.manifest}


@dataclass(frozen=True)
class OdkValidation:
    valid: bool
    exit_code: int
    stdout: str
    stderr: str
    jar_sha256: str
    xml_sha256: str


def _json_bytes(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'),
                      allow_nan=False).encode('utf-8')


def build_artifact(form: PublishedForm, context: ExportContext) -> PublicationArtifact:
    xml = compile_form(form, context)
    manifest = {
        'artifact_format': 1,
        'mapping_version': MAPPING_VERSION,
        'publication': {
            'tenant_id': form.tenant_id, 'schema_id': form.schema_id,
            'version_id': form.version_id, 'version_number': form.version_number,
        },
        'source_snapshot_sha256': hashlib.sha256(_json_bytes(form.field_snapshot)).hexdigest(),
        'policy_reference_sha256': hashlib.sha256(context.policy_reference.encode('utf-8')).hexdigest(),
        'xml_sha256': hashlib.sha256(xml).hexdigest(),
        'field_keys': sorted(context.allowed_field_keys),
        'captured_media_fields': sorted(f['field_key'] for f in form.field_snapshot
                                        if f['field_type'] in ('image', 'file')),
        # Mapping v1 has no static media/lookups; captured files belong to instances.
        'resources': [],
    }
    return PublicationArtifact(xml=xml, manifest=_json_bytes(manifest))


def verify_artifact(artifact: PublicationArtifact) -> None:
    """Check the supported manifest and XML digest before consumption."""
    try:
        manifest = json.loads(artifact.manifest)
        if not isinstance(manifest, dict):
            raise ValueError('manifest must be an object')
        if manifest.get('artifact_format') != 1 or manifest.get('mapping_version') != MAPPING_VERSION:
            raise ValueError('unsupported artifact format/mapping')
        for key in ('source_snapshot_sha256', 'policy_reference_sha256', 'xml_sha256'):
            if not isinstance(manifest.get(key), str) or not re.fullmatch('[0-9a-f]{64}', manifest[key]):
                raise ValueError(f'invalid {key}')
        if manifest['xml_sha256'] != hashlib.sha256(artifact.xml).hexdigest():
            raise ValueError('XML fingerprint mismatch')
        publication = manifest.get('publication')
        if not isinstance(publication, dict) or set(publication) != {
            'tenant_id', 'schema_id', 'version_id', 'version_number',
        }:
            raise ValueError('missing publication provenance')
        for name in ('tenant_id', 'schema_id', 'version_id'):
            if not isinstance(publication[name], str) or str(UUID(publication[name])) != publication[name]:
                raise ValueError('invalid publication UUID')
        if type(publication['version_number']) is not int or publication['version_number'] < 1:
            raise ValueError('invalid published version')
        if not isinstance(manifest.get('field_keys'), list) or not manifest['field_keys']:
            raise ValueError('missing field list')
        if manifest.get('resources') != []:
            raise ValueError('static resources are not supported in mapping v1')
        if not isinstance(manifest.get('captured_media_fields'), list):
            raise ValueError('missing captured media manifest')
        if b'<!DOCTYPE' in artifact.xml or b'<!ENTITY' in artifact.xml:
            raise ValueError('declarations are not supported in generated artifacts')
        root = ET.fromstring(artifact.xml)
        instance = root.find(f'{{{HTML}}}head/{{{XF}}}model/{{{XF}}}instance')
        if instance is None or len(instance) != 1 or instance[0].tag != 'data':
            raise ValueError('invalid generated form instance')
        data = instance[0]
        expected_id = publication_form_id(publication['tenant_id'], publication['schema_id'])
        if data.get('id') != expected_id or data.get('version') != str(publication['version_number']):
            raise ValueError('manifest identity does not match the XML instance')
        keys = [child.tag for child in data if child.tag != 'meta']
        if len(keys) != len(set(keys)) or sorted(keys) != manifest['field_keys']:
            raise ValueError('manifest fields do not match the XML instance')
        uploads = root.findall(f'{{{HTML}}}body/{{{XF}}}upload')
        media = sorted(control.get('ref', '').removeprefix('/data/') for control in uploads)
        if media != manifest['captured_media_fields']:
            raise ValueError('captured media manifest does not match the XML controls')
    except (ValueError, TypeError, UnicodeError, KeyError, ET.ParseError) as error:
        raise ArtifactError(str(error)) from error


def validate_with_odk(
    artifact: PublicationArtifact, *, java_path: Path, jar_path: Path,
    expected_jar_sha256: str, timeout_seconds: float = 60,
) -> OdkValidation:
    """Run an explicitly chosen local validator; absent/failed tooling raises.

    A normal validator rejection returns valid=False. Output is diagnostic and
    may contain field labels: callers must apply their normal evidence policy.
    """
    verify_artifact(artifact)
    try:
        if not isinstance(expected_jar_sha256, str) or not re.fullmatch('[0-9a-fA-F]{64}', expected_jar_sha256):
            raise ValueError('An explicit SHA-256 validator pin is required.')
        if not java_path.is_file() or not jar_path.is_file():
            raise ValueError('Java executable and ODK validator JAR must exist.')
        if not math.isfinite(timeout_seconds) or timeout_seconds <= 0 or timeout_seconds > 300:
            raise ValueError('Validator timeout must be greater than zero and at most 300 seconds.')
        digest = hashlib.sha256(jar_path.read_bytes()).hexdigest()
        if digest != expected_jar_sha256.lower():
            raise ValueError('ODK validator fingerprint does not match the explicit pin.')
        with tempfile.TemporaryDirectory(prefix='opsyn-xform-') as directory:
            source = Path(directory) / 'form.xml'
            source.write_bytes(artifact.xml)
            process = subprocess.run(
                [str(java_path.resolve()), '-Djava.awt.headless=true', '-jar', str(jar_path.resolve()), str(source)],
                capture_output=True, text=True, encoding='utf-8', errors='replace',
                timeout=timeout_seconds, check=False, shell=False,
            )
        if process.returncode not in (0, 1):
            raise ValidatorError(f'ODK validator execution failed with exit code {process.returncode}.')
        return OdkValidation(process.returncode == 0, process.returncode,
                             process.stdout, process.stderr, digest,
                             hashlib.sha256(artifact.xml).hexdigest())
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        raise ValidatorError(str(error)) from error
