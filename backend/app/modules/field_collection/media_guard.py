"""Content-based guard for field-captured attachments (phone -> ODK Central -> Opsyn).

A collector controls an attachment's bytes, its name and the content type Central reports, so none of them is trusted.
The bytes decide: only JPEG and PNG photos, text-only PDFs and plain UTF-8 text are evidence. Everything else is
quarantined: executables, scripts, HTML/SVG/XML, archives (APK/JAR/Office XML), OLE macro documents, shortcuts, PDFs
with active content, and images whose declared dimensions would exhaust a reviewer's browser (decompression bombs).
Names are checked for executable extensions and for invisible/bidi characters that disguise an extension, and every
download or forwarded copy gets a neutral name derived from the detected type, never the collector's name.
"""
from __future__ import annotations

import hashlib
import re
import struct
import unicodedata
from dataclasses import dataclass

MAX_PIXELS = 50_000_000  # ~50 MP: larger than any phone photo, far below a browser-exhausting bomb
MAX_SIDE = 20_000
_EXTENSION = {'image/jpeg': 'jpg', 'image/png': 'png', 'application/pdf': 'pdf', 'text/plain': 'txt'}
_BLOCKED_MAGIC = (
    (b'MZ', 'windows executable'), (b'\x7fELF', 'linux executable'), (b'#!', 'script'),
    (b'PK\x03\x04', 'zip/apk/jar/office archive'), (b'PK\x05\x06', 'zip archive'), (b'PK\x07\x08', 'zip archive'),
    (b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1', 'ole macro document'), (b'Rar!', 'rar archive'), (b'7z\xbc\xaf\x27\x1c', '7z archive'),
    (b'\x1f\x8b', 'gzip archive'), (b'MSCF', 'cab archive'), (b'\xca\xfe\xba\xbe', 'java class / mach-o'),
    (b'\xfe\xed\xfa\xce', 'mach-o'), (b'\xfe\xed\xfa\xcf', 'mach-o'), (b'\xce\xfa\xed\xfe', 'mach-o'),
    (b'\xcf\xfa\xed\xfe', 'mach-o'), (b'dex\n', 'android dex'), (b'L\x00\x00\x00\x01\x14\x02\x00', 'windows shortcut'),
    (b'{\\rtf', 'rtf document'), (b'\x00asm', 'webassembly'),
)
_MARKUP = re.compile(rb'^\s*(<|\xef\xbb\xbf\s*<)', re.S)
_PDF_ACTIVE = re.compile(rb'/(JavaScript|JS|Launch|OpenAction|AA|EmbeddedFile|RichMedia|XFA|SubmitForm|ImportData)\b')
_EXECUTABLE_NAME = re.compile(
    r'\.(exe|scr|com|bat|cmd|pif|msi|msp|cpl|dll|sys|js|jse|vbs|vbe|wsf|wsh|hta|ps1|psm1|sh|bash|zsh|run|bin|elf|apk|'
    r'aab|dex|jar|class|app|dmg|pkg|deb|rpm|lnk|url|reg|inf|scf|iso|img|vhd|html?|xhtml|svgz?|xml|xsl|php|asp|aspx|'
    r'jsp|py|pl|rb|docm|xlsm|pptm|dotm|xltm|zip|rar|7z|gz|tgz|tar|cab|swf)$', re.I)


@dataclass(frozen=True)
class Verdict:
    mime: str | None          # detected type when allowed
    reason: str | None        # why it is quarantined (None when allowed)

    @property
    def allowed(self) -> bool:
        return self.reason is None


def _png_size(data: bytes):
    if len(data) >= 24 and data[12:16] == b'IHDR':
        return struct.unpack('>II', data[16:24])
    return None


def _jpeg_size(data: bytes):
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            return None
        marker = data[i + 1]
        if marker == 0xFF:  # fill byte before a marker
            i += 1
            continue
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        length = struct.unpack('>H', data[i + 2:i + 4])[0]
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack('>HH', data[i + 5:i + 9])
            return width, height
        i += 2 + length
    return None


def inspect(data: bytes, *, image_only: bool) -> Verdict:
    """Classify attachment bytes. `image_only` for photo fields (only JPEG/PNG are acceptable there)."""
    if not isinstance(data, bytes) or not data:
        return Verdict(None, 'empty or invalid content')
    for magic, family in _BLOCKED_MAGIC:
        if data.startswith(magic):
            return Verdict(None, family)
    if data.startswith(b'\x89PNG\r\n\x1a\n') or data.startswith(b'\xff\xd8\xff'):
        mime = 'image/png' if data[0] == 0x89 else 'image/jpeg'
        size = _png_size(data) if mime == 'image/png' else _jpeg_size(data)
        if size is None:
            return Verdict(None, 'image header unreadable')
        width, height = size
        if not (0 < width <= MAX_SIDE and 0 < height <= MAX_SIDE) or width * height > MAX_PIXELS:
            return Verdict(None, 'image dimensions exceed the decompression-bomb limit')
        return Verdict(mime, None)
    if image_only:
        return Verdict(None, 'not a JPEG or PNG photo')
    if data.startswith(b'%PDF-'):
        if _PDF_ACTIVE.search(data):
            return Verdict(None, 'pdf with active content')
        return Verdict('application/pdf', None)
    if _MARKUP.match(data[:64]):
        return Verdict(None, 'markup (html/svg/xml) can carry script')
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError:
        return Verdict(None, 'unrecognised binary content')
    if any(unicodedata.category(c) == 'Cc' and c not in '\t\n\r' for c in text):
        return Verdict(None, 'binary control characters in text')
    return Verdict('text/plain', None)


def unsafe_name(name: str) -> str | None:
    """Why an attachment name is unsafe to show or save, or None. Separators/controls are refused earlier."""
    if any(unicodedata.category(c) in ('Cf', 'Cc', 'Zl', 'Zp', 'Co', 'Cs') for c in name):
        return 'invisible or bidi characters can disguise the extension'
    if _EXECUTABLE_NAME.search(name.rstrip(' .')) or name != name.rstrip(' .'):
        return 'executable or active-content extension'
    return None


def neutral_name(data: bytes, mime: str) -> str:
    """Download/forward name from the detected type and content hash; the collector's name is never reused."""
    return f'field-evidence-{hashlib.sha256(data).hexdigest()[:12]}.{_EXTENSION[mime]}'
