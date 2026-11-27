"""As-built capture form, phase 2 of the field collection & as-built spec (2026-11-24, decision D5).

One locked form per construction package, generated from the released design -- not from a form-builder snapshot,
so the generic compiler (compiler.py, mapping v1) stays unchanged. The creator's one choice is where the street ->
item list comes from:

  csv       two attachments, streets.csv and items.csv, written from the design when the form is published; a design
            change means a new form version. Teammates do not see each other's captures.
  entities  the items are an ODK Central dataset (one entity per box, its id the box's id); a capture updates its
            entity (captured, label), so after a sync teammates see it. streets.csv stays an attachment.

Flow (spec "Capture statuses and form behaviour"):
  street -> action (capture a listed item / add a new item)
  capture: item (filtered by street, captured ones marked) -> installed? -> no: done
                                                              yes: field id + GPS (+ reason when already captured)
  add:     type -> field id + GPS -> the box it connects to (not for poles and handholes)
Installed vs Adjusted is not asked: Opsyn works it out from the distance (phase 4). captured_at is the device's time
at the end of the capture (reassignment check, phase 9).

Spec: https://getodk.github.io/xforms-spec/ and https://getodk.github.io/xforms-spec/entities
"""
from __future__ import annotations

import base64
import csv
import hashlib
import io
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Any, Iterable
from uuid import UUID

from .compiler import HTML, JR, XF

ENTITIES = 'http://www.opendatakit.org/xforms/entities'
ENTITIES_VERSION = '2024.1.0'
ET.register_namespace('entities', ENTITIES)

SOURCES = ('csv', 'entities')
ADD_TYPES = (('FAT', 'FAT'), ('FDT', 'FDT'), ('CLOSURE', 'Closure'), ('POLE', 'Pole'), ('HANDHOLE', 'Handhole'))
UNLINKED_TYPES = ('POLE', 'HANDHOLE')            # optional structures: they carry no box-to-box cable in this phase
FIELD_ID_PATTERN = '^[A-Za-z0-9][A-Za-z0-9._/-]{0,99}$'   # deployment/submissions.py DEVICE_ID
UNNAMED_STREET = 'Street without a name'
STREETS_FILE, ITEMS_FILE = 'streets.csv', 'items.csv'
VERSION = re.compile(r'^[A-Za-z0-9._-]{1,40}$')
FIELDS = ('street', 'action', 'item', 'installed', 'field_id', 'position', 'recapture_reason', 'new_type',
          'linked_box', 'captured_at', 'package_id')


class CaptureFormError(ValueError):
    pass


@dataclass(frozen=True)
class CaptureForm:
    tenant_id: str
    deployment_id: str
    title: str
    version: str
    source: str

    def __post_init__(self) -> None:
        for name in ('tenant_id', 'deployment_id'):
            value = getattr(self, name)
            try:
                if str(UUID(value)) != value:
                    raise ValueError
            except (ValueError, TypeError, AttributeError):
                raise CaptureFormError(f'{name} must be a canonical UUID.') from None
        if self.source not in SOURCES:
            raise CaptureFormError('The item list comes from a CSV attachment or an ODK Central dataset.')
        if not isinstance(self.title, str) or not self.title.strip():
            raise CaptureFormError('The form needs a title.')
        if not isinstance(self.version, str) or not VERSION.fullmatch(self.version):
            raise CaptureFormError('The form version is 1 to 40 letters, digits, dots, dashes or underscores.')


def _digest(*parts: str) -> str:
    return base64.b32encode(hashlib.sha256(':'.join(parts).encode()).digest()).decode().rstrip('=').lower()


def capture_form_id(tenant_id: str, deployment_id: str) -> str:
    """Stable per package, within Central's 64-character xmlFormId limit (distinct prefix from compiler.py's)."""
    return 'opsyn_cap_' + _digest(str(UUID(tenant_id)), str(UUID(deployment_id)))[:52]


def dataset_name(tenant_id: str, deployment_id: str) -> str:
    """The package's Central dataset; a valid XML name, so it also names the list attachment."""
    return 'opsyn_items_' + _digest(str(UUID(tenant_id)), str(UUID(deployment_id)))[:40]


def items_source(form: CaptureForm) -> str:
    return ITEMS_FILE if form.source == 'csv' else dataset_name(form.tenant_id, form.deployment_id) + '.csv'


def street_key(street: str | None) -> str:
    return 's' + hashlib.sha256((street or '').encode()).hexdigest()[:12]


# ── The list ─────────────────────────────────────────────────

def item_rows(groups: Iterable[dict[str, Any]]) -> list[dict[str, str]]:
    """design/streets.by_street() groups -> one row per box: what the item list (CSV or entity) holds."""
    rows = []
    for g in groups:
        for i in g['items']:
            captured = i.get('capture_status') is not None
            label = f"{i['code']} ({i['type']})"
            if i.get('borrowed_from'):
                label += f" - from {i['borrowed_from']}"
            rows.append({'name': str(UUID(i['id'])), 'label': label + (' - captured' if captured else ''),
                         'street': street_key(g['street']), 'code': i['code'], 'type': i['type'],
                         'borrowed_from': i.get('borrowed_from') or '', 'captured': 'yes' if captured else 'no'})
    return rows


def street_rows(groups: Iterable[dict[str, Any]]) -> list[dict[str, str]]:
    return [{'name': street_key(g['street']), 'label': g['street'] or UNNAMED_STREET} for g in groups]


def to_csv(rows: list[dict[str, str]], columns: tuple[str, ...]) -> bytes:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=columns, extrasaction='ignore', lineterminator='\n')
    writer.writeheader()
    for r in rows:
        writer.writerow(r)
    return out.getvalue().encode('utf-8')


ITEM_COLUMNS = ('name', 'label', 'street', 'code', 'type', 'borrowed_from', 'captured')
# An entity's properties: the dataset holds every column but name and label (those are the entity's own)
ENTITY_PROPERTIES = ITEM_COLUMNS[2:]
STREET_COLUMNS = ('name', 'label')


def attachments(form: CaptureForm, groups: list[dict[str, Any]]) -> dict[str, bytes]:
    """The files the form needs on Central. With entities, the item list is the dataset, not a file."""
    files = {STREETS_FILE: to_csv(street_rows(groups), STREET_COLUMNS)}
    if form.source == 'csv':
        files[ITEMS_FILE] = to_csv(item_rows(groups), ITEM_COLUMNS)
    return files


# ── The form ─────────────────────────────────────────────────

def _bind(model: ET.Element, key: str, kind: str, **attrs: str) -> None:
    ET.SubElement(model, f'{{{XF}}}bind', {'nodeset': f'/data/{key}', 'type': kind, **attrs})


def _label(parent: ET.Element, text: str, hint: str | None = None) -> None:
    ET.SubElement(parent, f'{{{XF}}}label').text = text
    if hint:
        ET.SubElement(parent, f'{{{XF}}}hint').text = hint


def _static(body: ET.Element, key: str, label: str, choices: Iterable[tuple[str, str]]) -> None:
    control = ET.SubElement(body, f'{{{XF}}}select1', {'ref': f'/data/{key}'})
    _label(control, label)
    for value, text in choices:
        item = ET.SubElement(control, f'{{{XF}}}item')
        ET.SubElement(item, f'{{{XF}}}label').text = text
        ET.SubElement(item, f'{{{XF}}}value').text = value


def _from_file(body: ET.Element, key: str, label: str, nodeset: str, hint: str | None = None) -> None:
    control = ET.SubElement(body, f'{{{XF}}}select1', {'ref': f'/data/{key}'})
    _label(control, label, hint)
    itemset = ET.SubElement(control, f'{{{XF}}}itemset', {'nodeset': nodeset})
    ET.SubElement(itemset, f'{{{XF}}}value', {'ref': 'name'})
    ET.SubElement(itemset, f'{{{XF}}}label', {'ref': 'label'})


def compile_capture_form(form: CaptureForm) -> bytes:
    """Deterministic UTF-8 XForm for one package's as-built capture."""
    entities = form.source == 'entities'
    items = "instance('items')/root/item"
    picked = f"{items}[name = /data/item]"
    capture, add = "/data/action = 'capture'", "/data/action = 'add'"
    installed = f"{capture} and /data/installed = 'yes'"
    located = f"({installed}) or {add}"

    root = ET.Element(f'{{{HTML}}}html')
    head = ET.SubElement(root, f'{{{HTML}}}head')
    ET.SubElement(head, f'{{{HTML}}}title').text = form.title
    model = ET.SubElement(head, f'{{{XF}}}model', {f'{{{ENTITIES}}}entities-version': ENTITIES_VERSION} if entities else {})
    primary = ET.SubElement(model, f'{{{XF}}}instance')
    data = ET.SubElement(primary, 'data', {'xmlns': '', 'id': capture_form_id(form.tenant_id, form.deployment_id),
                                           'version': form.version})
    for key in FIELDS:
        ET.SubElement(data, key)
    if entities:
        ET.SubElement(data, 'captured')
    meta = ET.SubElement(data, 'meta')
    ET.SubElement(meta, 'instanceID')
    if entities:
        entity = ET.SubElement(meta, 'entity', {'dataset': dataset_name(form.tenant_id, form.deployment_id), 'id': '',
                                                'update': '', 'baseVersion': '', 'trunkVersion': '', 'branchId': ''})
        ET.SubElement(entity, 'label')
    ET.SubElement(model, f'{{{XF}}}instance', {'id': 'streets', 'src': f'jr://file-csv/{STREETS_FILE}'})
    ET.SubElement(model, f'{{{XF}}}instance', {'id': 'items', 'src': f'jr://file-csv/{items_source(form)}'})

    _bind(model, 'street', 'string', required='true()')
    _bind(model, 'action', 'string', required='true()')
    _bind(model, 'item', 'string', required='true()', relevant=capture)
    _bind(model, 'installed', 'string', required='true()', relevant=f'{capture} and /data/item != \'\'')
    _bind(model, 'field_id', 'string', required='true()', relevant=located,
          constraint=f"regex(., '{FIELD_ID_PATTERN}')",
          **{f'{{{JR}}}constraintMsg': 'Letters, digits, dots, dashes, underscores or slashes; up to 100.'})
    _bind(model, 'position', 'geopoint', required='true()', relevant=located)
    _bind(model, 'recapture_reason', 'string', required='true()', relevant=f"{installed} and {picked}/captured = 'yes'")
    _bind(model, 'new_type', 'string', required='true()', relevant=add)
    unlinked = ' and '.join(f"/data/new_type != '{t}'" for t in UNLINKED_TYPES)
    _bind(model, 'linked_box', 'string', required=f'{add} and {unlinked}', relevant=add)
    _bind(model, 'captured_at', 'dateTime', **{f'{{{JR}}}preload': 'timestamp', f'{{{JR}}}preloadParams': 'end'})
    _bind(model, 'package_id', 'string', calculate=f"'{form.deployment_id}'", readonly='true()')
    ET.SubElement(model, f'{{{XF}}}bind', {'nodeset': '/data/meta/instanceID', 'type': 'string', 'readonly': 'true()',
                                           f'{{{JR}}}preload': 'uid'})
    if entities:
        # the picked entity is updated (marked captured) when a listed item was captured; adds and "not installed" leave
        # the list alone. Its base version is the one on the phone; trunk/branch let offline updates follow each other.
        for attr, expr in (('id', '/data/item'), ('update', f"if({installed}, '1', '')"),
                           ('baseVersion', f'{picked}/__version'), ('trunkVersion', f'{picked}/__trunkVersion'),
                           ('branchId', f'{picked}/__branchId')):
            ET.SubElement(model, f'{{{XF}}}bind', {'nodeset': f'/data/meta/entity/@{attr}', 'type': 'string',
                                                   'readonly': 'true()', 'calculate': expr})
        ET.SubElement(model, f'{{{XF}}}bind', {'nodeset': '/data/captured', 'type': 'string', 'calculate': "'yes'",
                                               f'{{{ENTITIES}}}saveto': 'captured'})
        ET.SubElement(model, f'{{{XF}}}bind', {'nodeset': '/data/meta/entity/label', 'type': 'string', 'readonly': 'true()',
                                               'calculate': f"concat({picked}/code, ' (', {picked}/type, ') - captured')"})

    body = ET.SubElement(root, f'{{{HTML}}}body')
    _from_file(body, 'street', 'Street', "instance('streets')/root/item")
    _static(body, 'action', 'What are you recording?', (('capture', 'An item on the list'), ('add', 'Add new item')))
    _from_file(body, 'item', 'Item', f"{items}[street = /data/street]",
               'Every proposed item on this street, borrowed ones included. Captured items are marked.')
    _static(body, 'installed', 'Installed?', (('yes', 'Yes'), ('no', 'No')))
    for key, label, hint in (('field_id', 'Field ID', 'The id on the physical label'),
                             ('position', 'GPS position', None),
                             ('recapture_reason', 'Why is it captured again?', None)):
        control = ET.SubElement(body, f'{{{XF}}}input', {'ref': f'/data/{key}'})
        _label(control, label, hint)
    _static(body, 'new_type', 'Type of the new item', ADD_TYPES)
    _from_file(body, 'linked_box', 'The box it connects to', items)
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)
