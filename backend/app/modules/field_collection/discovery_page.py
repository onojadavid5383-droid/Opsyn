"""Bounded OData identity discovery; nextLink is inspected, never followed."""
from dataclasses import dataclass
import json
import re
from urllib.parse import parse_qsl, urlsplit
from uuid import UUID

from .receipts import ReceiptError, source_id

PAGE_SIZE = 5
PAGE_BYTES = 262144
CURSOR_LIMIT = 4096


class DiscoveryError(ValueError):
    pass


@dataclass(frozen=True)
class DiscoveryPage:
    candidates: tuple[str, ...]
    scanned: int
    next_cursor: str | None


def valid_cursor(value):
    return (isinstance(value, str) and 0 < len(value) <= CURSOR_LIMIT
            and all(33 <= ord(c) <= 126 for c in value))


def _canonical_uuid(value):
    try:
        return isinstance(value, str) and str(UUID(value)) == value
    except ValueError:
        return False


def query(actor_id, reference_field, code_field, cursor=None):
    if (type(actor_id) is not int or actor_id < 1
            or any(not isinstance(k, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,63}', k)
                   for k in (reference_field, code_field)) or reference_field == code_field
            or (cursor is not None and not valid_cursor(cursor))):
        raise DiscoveryError('Unsupported discovery scope or cursor.')
    result = {'$top': str(PAGE_SIZE), '$filter': f'__system/submitterId eq {actor_id}',
              '$select': f'__id,{reference_field},{code_field},__system/submitterId'}
    if cursor is not None:
        result['$skiptoken'] = cursor
    return result


def parse_page(content, *, origin, path, actor_id, work_id, reference_field, code_field, asset_code, cursor=None,
               previous_references=()):
    accepted = {str(work_id), *previous_references}  # see reissue.previous_references
    expected = query(actor_id, reference_field, code_field)
    try:
        if len(content) > PAGE_BYTES:
            raise ValueError('oversized discovery page')
        data = json.loads(content)
        rows = data['value']
        if not isinstance(rows, list) or len(rows) > PAGE_SIZE:
            raise ValueError('unbounded discovery rows')
        candidates, seen = [], set()
        for row in rows:
            identity = source_id(row['__id'])
            if identity in seen:
                raise ValueError('duplicate source identity')
            seen.add(identity)
            submitter = row['__system']['submitterId']
            # Central's OData metadata declares submitterId as Edm.String,
            # unlike the integer IDs in its submission-management REST API.
            if not isinstance(submitter, str) or submitter != str(actor_id):
                raise ValueError('source ignored collector filter')
            reference = row[reference_field]
            # A reference that is not a canonical UUID cannot name any assignment (e.g. a collector's typo, found by
            # the 26C-L live test): it is scanned and skipped, never captured, and must not block the collector's other
            # submissions. Every other check still refuses the whole page.
            if not _canonical_uuid(reference):
                continue
            if reference in accepted:
                if row.get(code_field) != asset_code:
                    raise ValueError('reported box does not match assignment')
                candidates.append(identity)
        next_cursor = None
        link = data.get('@odata.nextLink')
        if link is not None:
            if not isinstance(link, str) or len(link) > 16384:
                raise ValueError('invalid continuation')
            url = urlsplit(link)
            if (url.username or url.password or url.fragment or url.path != path
                    or (url.scheme and f'{url.scheme}://{url.netloc}' != origin)
                    or (not url.scheme and url.netloc)):
                raise ValueError('foreign continuation target')
            pairs = parse_qsl(url.query, keep_blank_values=True, strict_parsing=True)
            values = dict(pairs)
            if (len(pairs) != len(values) or set(values) != set(expected) | {'$skiptoken'}
                    or any(values[k] != v for k, v in expected.items())
                    or not valid_cursor(values['$skiptoken']) or values['$skiptoken'] == cursor
                    or not rows):
                raise ValueError('changed or looping discovery continuation')
            next_cursor = values['$skiptoken']
        return DiscoveryPage(tuple(candidates), len(rows), next_cursor)
    except (ValueError, TypeError, KeyError, ReceiptError):
        raise DiscoveryError('Discovery response does not match the bounded assigned feed.') from None
