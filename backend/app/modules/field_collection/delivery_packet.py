"""Minimal assignment values for manual field-client entry; not a Collect import file."""
import hashlib
import json
import math
from uuid import UUID
import xml.etree.ElementTree as ET

from .artifact import verify_artifact
from .compiler import HTML, publication_form_id


def make_packet(item, artifact, asset_code, reference_field):
    verify_artifact(artifact)
    manifest = json.loads(artifact.manifest)
    pub = manifest['publication']
    if (not isinstance(asset_code, str) or not asset_code.strip() or len(asset_code) > 255
            or reference_field not in manifest['field_keys']
            or item['code_field'] not in manifest['field_keys'] or item['position_field'] not in manifest['field_keys']
            or item['form_id'] != publication_form_id(pub['tenant_id'], pub['schema_id'])
            or item['form_version'] != str(pub['version_number'])
            or reference_field in (item['code_field'], item['position_field'])
            or type(item['max_accuracy_m']) not in (int, float)
            or not math.isfinite(item['max_accuracy_m']) or item['max_accuracy_m'] <= 0):
        raise ValueError('Assignment values or mappings do not meet the delivery contract.')
    title = ET.fromstring(artifact.xml).findtext(f'{{{HTML}}}head/{{{HTML}}}title')
    packet = {'format': 'opsyn.collection-assignment.v1', 'entry_method': 'manual',
        'work_item_id': str(UUID(str(item['id']))),
        'form': {'id': item['form_id'], 'version': item['form_version'], 'title': title,
                 'xml_sha256': manifest['xml_sha256']},
        'entry_values': {reference_field: str(item['id']), item['code_field']: asset_code},
        'capture': {'position_field': item['position_field'], 'max_accuracy_m': item['max_accuracy_m']}}
    encoded = json.dumps(packet, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()
    if len(encoded) > 16384:
        raise ValueError('Assignment brief exceeds the bounded delivery contract.')
    return packet, hashlib.sha256(encoded).hexdigest()
