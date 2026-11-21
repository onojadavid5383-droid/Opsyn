"""IF-4B.26C: ODK Collect setup QR for one App User, rendered server-side; nothing is stored or logged.

Payload (docs.getodk.org/collect-import-export): JSON with `general` and `admin` (required, may be empty) and
`project`, zlib-compressed then Base64. The App User server URL is `<origin>/v1/key/<token>/projects/<id>`
(Central's documented /v1/key/ prefix; to be proven on a real device at 26C-L). Settings not in the payload
are reset to defaults by Collect when scanned, so only these keys are sent.
"""
from __future__ import annotations

import base64
import io
import json
import zlib
from urllib.parse import quote, urlsplit


class SetupUnavailable(RuntimeError):
    """QR rendering is not installed; no credential was disclosed."""


def collect_settings(origin: str, project_id: int, token: str, project_name: str) -> dict:
    url = urlsplit(origin)
    if url.scheme != 'https' or not url.hostname or url.path not in ('', '/') or url.query or url.fragment:
        raise ValueError('invalid origin')
    if type(project_id) is not int or project_id < 1 or not token:
        raise ValueError('invalid project or credential')
    name = ' '.join(project_name.split())[:60] or 'Opsyn collection'
    return {'general': {'server_url': f"{origin.rstrip('/')}/v1/key/{quote(token, safe='')}/projects/{project_id}"},
            'admin': {}, 'project': {'name': name}}


def encode_settings(settings: dict) -> str:
    return base64.b64encode(zlib.compress(json.dumps(settings, separators=(',', ':')).encode('utf-8'))).decode('ascii')


def decode_settings(data: str) -> dict:
    """Test/inspection helper: the inverse of encode_settings."""
    return json.loads(zlib.decompress(base64.b64decode(data, validate=True)).decode('utf-8'))


def render(data: str, kind: str) -> bytes:
    """PNG is served for display and the same-device save (inert content; Collect imports bitmaps). SVG is kept for
    inspection only and is not served by any route."""
    if kind not in ('svg', 'png'):
        raise ValueError('unsupported image kind')
    try:
        import segno
    except ImportError:
        raise SetupUnavailable('Setup QR rendering is not installed.') from None
    out = io.BytesIO()
    code = segno.make(data, error='m', micro=False)
    if kind == 'svg':
        code.save(out, kind='svg', scale=4, border=4, xmldecl=False, title='ODK Collect setup code')
    else:
        code.save(out, kind='png', scale=8, border=4)
    return out.getvalue()
